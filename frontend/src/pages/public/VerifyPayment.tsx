// Trang CÔNG KHAI /verify — cổng xác minh yêu cầu thanh toán, tầng 1 (đặc tả bản nộp MoMo, P1). Không cần đăng nhập.
// - Mã đọc từ phần sau dấu # (QR/đường dẫn của doanh nghiệp: /verify#CF-XXXXX-XXXXX — trình duyệt KHÔNG gửi phần này lên máy
//   chủ ⇒ mã không vào log truy cập) hoặc từ ?code= (dán tay). Tra mã: POST /api/public/verify {code} (mã trong body).
// - KHÔNG đặt mascot ở trang này (đặc tả): tín hiệu tin cậy là tên miền + dữ liệu khớp, không phải hình ảnh thương hiệu.
// - Ba màu: VALID xanh · ALREADY_PAID / EXPIRED vàng · NOT_FOUND đỏ. VALID + ISSUED ⇒ "Thanh toán qua MoMo" (MoMo MOCK).
import { useCallback, useEffect, useState, type FormEvent, type ReactNode } from "react"
import { Navigate, useLocation, useNavigate, useParams } from "react-router-dom"
import { ApiError, mockPayPublic, momoApi, verifyPaymentCode } from "@/api/client"
import type { PublicMockPayResult, PublicVerifyResult } from "@/api/types"
import { errText, inputCls } from "@/components/ui"
import PortalDetail from "./PortalDetail"
import ThemeSwitch from "@/components/ThemeSwitch"
import { REQUEST_STATUS_LABEL, fmtDate, vnd } from "@/components/format"

const STATUS_TEXT: Record<string, string> = {
  ISSUED: "Đang chờ thanh toán",
  PENDING: "Đang chờ cổng thanh toán xác nhận",
  SUCCEEDED: "Đã thanh toán",
  FAILED: "Thanh toán thất bại",
  EXPIRED: "Đã hết hạn",
  CANCELLED: "Đã huỷ",
}
const ALPHA = /[^23456789ABCDEFGHJKMNPQRSTUVWXYZ]/g   // bảng chữ của mã (bỏ 0/O/1/I/L)

/** Chuẩn hoá ô nhập về dạng CF-XXXXX-XXXXX (mã cũ 8 ký tự: XXXX-XXXX). Máy chủ chấp nhận cả không gạch / chữ thường.
 *  Chạy lại sau MỖI phím gõ ⇒ phải bất biến: tidy(tidy(x)) === tidy(x). Tiền tố "CF" chỉ nhận khi có dấu phân cách ngay sau
 *  (CF-…) hoặc tổng > 10 ký tự — vì mã cũ cũng có thể bắt đầu bằng chữ CF (mã demo CFDM-K9QX). */
export function tidy(raw: string): string {
  const up = raw.toUpperCase().trimStart()
  let s = up.replace(/[\s\-_.]/g, "")
  const prefixed = /^CF[\s\-_.]/.test(up) || (s.startsWith("CF") && s.length > 10)
  if (prefixed) s = s.slice(2)
  s = s.replace(ALPHA, "")
  if (!prefixed) {
    if (s.length <= 8) return s.length > 4 ? `${s.slice(0, 4)}-${s.slice(4)}` : s   // mã cũ (hoặc đang gõ dở)
    if (s.startsWith("CF")) return s                                                // CF… gõ liền, chưa đủ ⇒ để nguyên
  }
  s = s.slice(0, 10)
  return `CF-${s.slice(0, 5)}${s.length > 5 ? `-${s.slice(5)}` : ""}`
}
// Địa chỉ hiện trên nhãn tin cậy: máy chạy thử (localhost/127.0.0.1/::1) ⇒ tên miền GIẢ LẬP cho dễ hiểu;
// mọi nơi khác ⇒ đúng host thật (không bao giờ hiện tên cố định trên bản thật).
const DEMO_DOMAIN = (import.meta.env.VITE_DEMO_DOMAIN as string | undefined) || "glauxflow.click"   // = tên miền thật của bản triển khai
function pageHost(): string {
  const h = window.location.hostname
  return h === "localhost" || h === "127.0.0.1" || h === "[::1]" || h.endsWith(".localhost") ? DEMO_DOMAIN : window.location.host
}
const codeLen = (c: string) => c.replace(/^CF-/, "").replace(/-/g, "").length   // chỉ bỏ tiền tố "CF-" (mã cũ CFDM-… giữ nguyên)

// MoMo SANDBOX: trước khi sang trang MoMo, nhớ {mã, orderId} trong sessionStorage của TAB này (mã không đi qua MoMo).
// MoMo trả khách về /verify?partnerCode=…&orderId=…&resultCode=… ⇒ chỉ xử lý khi orderId khớp cái đã nhớ; kết quả lấy từ
// máy chủ (máy chủ tự hỏi MoMo), KHÔNG tin resultCode trên URL.
const MOMO_KEY = "glauxflow.momoPending"
function momoReturn(search: string): { code: string; order_id: string } | null {
  const orderId = new URLSearchParams(search).get("orderId")
  if (!orderId) return null
  try {
    const p = JSON.parse(sessionStorage.getItem(MOMO_KEY) ?? "null") as { code?: string; order_id?: string } | null
    return p?.code && p.order_id === orderId ? { code: p.code, order_id: orderId } : null
  } catch {
    return null
  }
}

function codeFromLocation(hash: string, search: string): string {
  const h = decodeURIComponent(hash.replace(/^#/, "")).replace(/^code=/, "")
  if (h) return h
  return new URLSearchParams(search).get("code") ?? ""
}

function Row({ label, children }: { label: string; children: ReactNode }) {
  return (
    <div className="flex justify-between gap-4 border-b border-line py-2 text-sm last:border-0">
      <span className="text-muted">{label}</span>
      <span className="text-right font-semibold text-fg">{children}</span>
    </div>
  )
}

/** Thanh toán MoMo MOCK: bước xác nhận số tiền ⇒ gọi máy chủ ⇒ báo kết quả rồi tra lại trạng thái. */
function MockPay({ r, code, onDone }: { r: PublicVerifyResult; code: string; onDone: (m: PublicMockPayResult) => void }) {
  const [confirm, setConfirm] = useState(false)
  const [busy, setBusy] = useState(false)
  const [err, setErr] = useState<string | null>(null)
  async function pay(ket_qua: "success" | "fail") {
    setBusy(true)
    setErr(null)
    try {
      onDone(await mockPayPublic(code, ket_qua))
    } catch (e) {
      setErr(errText(e))
    } finally {
      setBusy(false)
    }
  }
  /** MoMo SANDBOX: máy chủ tạo đơn (số tiền của yêu cầu) ⇒ sang trang test của MoMo. Máy chủ chưa bật (404) ⇒ khung MOCK. */
  async function startMomo() {
    setBusy(true)
    setErr(null)
    try {
      const o = await momoApi.create(code)
      sessionStorage.setItem(MOMO_KEY, JSON.stringify({ code, order_id: o.order_id }))
      window.location.assign(o.pay_url)
    } catch (e) {
      if (e instanceof ApiError && e.status === 404) setConfirm(true)
      else setErr(errText(e))
      setBusy(false)
    }
  }
  if (!confirm) {
    return (
      <>
        {err && <div role="alert" className="mt-3 rounded-lg border border-rose-200 bg-rose-50 p-2 text-xs text-rose-800">{err}</div>}
        <button type="button" onClick={startMomo} disabled={busy}
          className="mt-3 w-full rounded-full bg-[#a50064] px-3 py-2.5 text-sm font-semibold text-white shadow-[0_10px_30px_-12px_rgba(165,0,100,.7)] transition hover:opacity-90 disabled:cursor-wait disabled:opacity-60">
          {busy ? "Đang chuyển sang MoMo…" : "Thanh toán qua MoMo"}
        </button>
      </>
    )
  }
  return (
    <div className="mt-3 space-y-2 rounded-2xl border border-line bg-fg/[0.04] p-3 text-fg">
      <div className="text-sm">Xác nhận thanh toán <b>{vnd(r.so_tien)}</b> cho {r.doanh_nghiep}?</div>
      <p className="text-xs text-muted">Đây là cổng MoMo <b>MÔ PHỎNG</b> của bản demo — không có tiền thật. Sản phẩm thật sẽ chuyển sang trang của cổng thanh toán.</p>
      {err && <div role="alert" className="rounded-lg border border-rose-200 bg-rose-50 p-2 text-xs text-rose-800">{err}</div>}
      <div className="flex flex-wrap gap-2">
        <button type="button" disabled={busy} onClick={() => pay("success")}
          className="flex-1 rounded-full bg-[#a50064] px-3 py-2 text-sm font-semibold text-white hover:opacity-90 disabled:opacity-50">
          {busy ? "Đang xử lý..." : `Xác nhận trả ${vnd(r.so_tien)}`}
        </button>
        <button type="button" disabled={busy} onClick={() => setConfirm(false)}
          className="rounded-full border border-line px-4 py-2 text-sm text-fg transition hover:bg-fg/[0.06] disabled:opacity-50">Huỷ</button>
      </div>
      <button type="button" disabled={busy} onClick={() => pay("fail")}
        className="text-xs text-muted underline hover:text-fg disabled:opacity-50">
        Mô phỏng thất bại (chỉ để demo)
      </button>
    </div>
  )
}

const TONE = {
  // màu theo token (emerald/amber/rose đã ánh xạ sáng/tối trong index.css) ⇒ đọc rõ ở cả hai chế độ
  VALID: { box: "border-emerald-200 bg-emerald-50 text-emerald-800", title: "✓ Yêu cầu thanh toán HỢP LỆ" },
  ALREADY_PAID: { box: "border-amber-200 bg-amber-50 text-amber-800", title: "Yêu cầu này ĐÃ ĐƯỢC THANH TOÁN" },
  EXPIRED: { box: "border-amber-200 bg-amber-50 text-amber-800", title: "Yêu cầu này KHÔNG CÒN HIỆU LỰC" },
} as const

function Result({ r, code, onPaid, extra }: { r: PublicVerifyResult; code: string; onPaid: (m: PublicMockPayResult) => void; extra?: ReactNode }) {
  if (r.ket_qua === "NOT_FOUND") {
    return (
      <div role="alert" className="rounded-2xl border-2 border-rose-200 bg-rose-50 p-4 text-rose-800">
        <div className="text-lg font-bold">⚠ KHÔNG TÌM THẤY — CẢNH BÁO LỪA ĐẢO</div>
        {r.canh_bao.map((w) => <p key={w} className="mt-2 text-sm">{w}</p>)}
      </div>
    )
  }
  const tone = TONE[r.ket_qua]
  return (
    <div role="status" className={`rounded-2xl border-2 p-4 ${tone.box}`}>
      <div className="text-lg font-bold">{tone.title}</div>
      {r.canh_bao.map((w) => <p key={w} className="mt-2 text-sm font-semibold">{w}</p>)}
      <div className="mt-3 rounded-xl border border-line bg-surface px-3 py-1">
        <Row label="Doanh nghiệp">{r.doanh_nghiep}</Row>
        {r.so_hoa_don && <Row label="Số hoá đơn">{r.so_hoa_don}</Row>}
        <Row label={r.ket_qua === "VALID" ? "Số tiền còn phải trả" : "Số tiền"}>{vnd(r.so_tien)}</Row>
        {r.han && <Row label="Hạn thanh toán">{fmtDate(r.han)}</Row>}
        <Row label="Trạng thái">{STATUS_TEXT[r.trang_thai ?? ""] ?? REQUEST_STATUS_LABEL[r.trang_thai ?? ""] ?? r.trang_thai}</Row>
        {r.nguoi_duyet && <Row label="Người duyệt">{r.nguoi_duyet}</Row>}
        {r.phat_hanh_luc && <Row label="Phát hành lúc">{fmtDate(r.phat_hanh_luc)}</Row>}
      </div>
      {r.ket_qua === "VALID" && (
        <div className="mt-3 text-sm">
          <p className="text-fg">Đối chiếu <b>số tiền</b> trong tin nhắn với số tiền ở trên. Khác nhau ⇒ đừng chuyển tiền.</p>
          {r.co_the_thanh_toan && <MockPay r={r} code={code} onDone={onPaid} />}
          {extra}
        </div>
      )}
    </div>
  )
}

export default function VerifyPayment() {
  const loc = useLocation()
  const nav = useNavigate()
  const code = codeFromLocation(loc.hash, loc.search)
  const [input, setInput] = useState(code ? tidy(code) : "")
  const [busy, setBusy] = useState(false)
  const [err, setErr] = useState<string | null>(null)
  const [res, setRes] = useState<PublicVerifyResult | null>(null)
  const [paid, setPaid] = useState<PublicMockPayResult | null>(null)

  const check = useCallback((c: string, keepPaid = false) => {
    setBusy(true)
    setErr(null)
    if (!keepPaid) { setRes(null); setPaid(null) }
    verifyPaymentCode(c)
      .then(setRes)
      .catch((e) => setErr(errText(e)))
      .finally(() => setBusy(false))
  }, [])

  useEffect(() => {
    if (!code) return
    setInput(tidy(code))
    check(code)
  }, [code, check])

  // quay về từ MoMo: bỏ tham số MoMo khỏi địa chỉ (đưa mã về sau dấu #), rồi nhờ máy chủ xác nhận với MoMo
  const [momoBack] = useState(() => momoReturn(loc.search))
  useEffect(() => {
    if (!momoBack) return
    nav({ pathname: "/verify", hash: tidy(momoBack.code) }, { replace: true })
    momoApi.confirm(momoBack.code, momoBack.order_id)
      .then((m) => { setPaid(m); check(momoBack.code, true) })
      .catch((e) => setErr(errText(e)))
      .finally(() => sessionStorage.removeItem(MOMO_KEY))
  }, [momoBack, nav, check])

  function onPaid(m: PublicMockPayResult) {
    setPaid(m)
    check(code, true)                            // tra lại ⇒ hiện "đã thanh toán" / "không còn hiệu lực"
  }

  function submit(e: FormEvent) {
    e.preventDefault()
    const c = tidy(input)
    if (![8, 10].includes(codeLen(c))) {
      setErr("Mã xác minh có dạng CF-XXXXX-XXXXX (10 ký tự sau CF).")
      return
    }
    // mã đi vào phần sau dấu # (không gửi lên máy chủ) — không bao giờ đặt mã vào đường dẫn/query gửi đi
    nav({ pathname: "/verify", hash: c }, { replace: true })
  }

  return (
    <div className="relative min-h-screen overflow-hidden bg-canvas text-fg">
      {/* quầng màu loang phía sau thẻ kính (giống trang đăng nhập) */}
      <div aria-hidden className="pointer-events-none fixed inset-0" style={{ background: "radial-gradient(45% 40% at 25% 20%, rgba(58,88,119,.45), transparent 70%), radial-gradient(40% 40% at 80% 85%, rgba(169,195,223,.16), transparent 70%)" }} />
      <div role="note" className="sticky top-0 z-20 border-b border-amber-200 bg-amber-50/90 px-4 py-2.5 text-center text-sm font-semibold text-amber-800 backdrop-blur">
        <span aria-hidden="true">⚠ </span>Hãy tự mở trang này bằng địa chỉ chính thức của doanh nghiệp. Không bấm link xác minh trong tin nhắn lạ.
      </div>
      <ThemeSwitch className="absolute right-4 top-14 z-10" />
      <main className="relative flex items-start justify-center px-4 pb-12 pt-16 sm:pt-20">
        <div className="w-full max-w-lg space-y-5 rounded-3xl border border-line bg-surface/80 p-7 shadow-[0_40px_100px_-40px_rgba(0,0,0,.55)] backdrop-blur-xl">
          <div className="text-center">
            <span className="mx-auto grid h-12 w-12 place-items-center rounded-2xl bg-accent-soft text-accent" aria-hidden="true">
              <svg width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round"><path d="M12 3l7 3v5c0 4.5-3 8.3-7 10-4-1.7-7-5.5-7-10V6z" /><path d="M9 12l2 2 4-4" /></svg>
            </span>
            <h1 className="mt-3 text-2xl font-bold tracking-tight">Xác minh yêu cầu thanh toán</h1>
            <p className="mx-auto mt-1.5 max-w-sm text-sm text-muted text-balance">
              Nhận được tin nhắn đòi tiền? Nhập <b className="text-fg">mã xác minh</b> in trong tin nhắn để biết yêu cầu là thật hay giả mạo.
            </p>
            {/* tín hiệu tin cậy = TÊN MIỀN (đặc tả: không dùng mascot/hình thương hiệu ở trang này).
                Bản thật luôn hiện ĐÚNG địa chỉ trình duyệt đang mở (trang giả không giả được); chạy thử trên máy thì hiện
                tên miền giả lập (VITE_DEMO_DOMAIN) thay vì "localhost" cho dễ hiểu — chủ dự án 03/12. */}
            <div className="mt-3 inline-flex max-w-full items-center gap-2 rounded-full border border-line bg-fg/[0.04] py-1 pl-2.5 pr-3 text-xs">
              <svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" aria-hidden="true" className="shrink-0 text-emerald-700"><rect x="5" y="11" width="14" height="10" rx="2" /><path d="M8 11V7a4 4 0 0 1 8 0v4" /></svg>
              <span className="text-muted">Địa chỉ trang:</span><span className="truncate font-mono font-semibold text-fg">{pageHost()}</span>
            </div>
            <p className="mt-1.5 text-xs text-muted">Chỉ tin trang có đúng địa chỉ này.</p>
          </div>
          <form onSubmit={submit} className="space-y-2.5">
            <label htmlFor="verify-code" className="sr-only">Mã xác minh</label>
            <input id="verify-code" className={`${inputCls} h-12 rounded-full! text-center font-mono text-lg tracking-[0.14em] uppercase`} placeholder="CF-XXXXX-XXXXX"
              autoComplete="off" autoCapitalize="characters" spellCheck={false} inputMode="text" maxLength={14}
              value={input} onChange={(e) => setInput(tidy(e.target.value))} />
            <button type="submit" disabled={busy}
              className="h-12 w-full rounded-full bg-fg px-5 text-sm font-semibold text-canvas transition hover:bg-accent hover:text-on-accent disabled:cursor-wait disabled:opacity-60">
              {busy ? "Đang kiểm tra…" : "Kiểm tra"}
            </button>
          </form>
          {err && <div role="alert" className="rounded-xl border border-rose-200 bg-rose-50 p-3 text-sm text-rose-800">{err}</div>}
          {paid && (
            <div role="status" className={`rounded-xl border p-3 text-sm ${paid.trang_thai === "SUCCEEDED" ? "border-emerald-200 bg-emerald-50 text-emerald-800" : "border-rose-200 bg-rose-50 text-rose-800"}`}>
              {paid.thong_diep}
            </div>
          )}
          {res && <Result r={res} code={code} onPaid={onPaid} extra={<PortalDetail key={code} code={code} />} />}
          <ul className="space-y-1.5 border-t border-line pt-4 text-xs text-muted">
            <li className="flex gap-2"><span aria-hidden="true" className="text-emerald-700">✓</span>Doanh nghiệp không bao giờ yêu cầu bạn chuyển tiền vào tài khoản cá nhân.</li>
            <li className="flex gap-2"><span aria-hidden="true" className="text-emerald-700">✓</span>Khi nghi ngờ, liên hệ doanh nghiệp qua kênh chính thức.</li>
            <li className="flex gap-2"><span aria-hidden="true">·</span>Hệ thống demo, dữ liệu giả lập.</li>
          </ul>
        </div>
      </main>
    </div>
  )
}

/** Đường cũ /xac-minh/:code (tin nhắn/QR đã gửi trước đặc tả P1) ⇒ /verify#mã (mã rời khỏi đường dẫn gửi lên máy chủ). */
export function LegacyVerifyRedirect() {
  const { code } = useParams()
  return <Navigate to={{ pathname: "/verify", hash: code ? tidy(code) : "" }} replace />
}
