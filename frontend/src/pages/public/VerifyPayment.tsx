// Trang CÔNG KHAI /verify — cổng xác minh yêu cầu thanh toán, tầng 1 (đặc tả bản nộp MoMo, P1). Không cần đăng nhập.
// - Mã đọc từ phần sau dấu # (QR/đường dẫn của doanh nghiệp: /verify#CF-XXXXX-XXXXX — trình duyệt KHÔNG gửi phần này lên máy
//   chủ ⇒ mã không vào log truy cập) hoặc từ ?code= (dán tay). Tra mã: POST /api/public/verify {code} (mã trong body).
// - KHÔNG đặt mascot ở trang này (đặc tả): tín hiệu tin cậy là tên miền + dữ liệu khớp, không phải hình ảnh thương hiệu.
// - Ba màu: VALID xanh · ALREADY_PAID / EXPIRED vàng · NOT_FOUND đỏ. VALID + ISSUED ⇒ "Thanh toán qua MoMo" (MoMo MOCK).
import { useCallback, useEffect, useState, type FormEvent, type ReactNode } from "react"
import { Navigate, useLocation, useNavigate, useParams } from "react-router-dom"
import { mockPayPublic, verifyPaymentCode } from "@/api/client"
import type { PublicMockPayResult, PublicVerifyResult } from "@/api/types"
import { errText, inputCls } from "@/components/ui"
import PortalDetail from "./PortalDetail"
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

/** Chuẩn hoá ô nhập về dạng CF-XXXXX-XXXXX (mã cũ 8 ký tự: XXXX-XXXX). Máy chủ chấp nhận cả không gạch / chữ thường. */
export function tidy(raw: string): string {
  let s = raw.toUpperCase().replace(/[\s\-_.]/g, "")
  if (s.startsWith("CF") && s.length > 10) s = s.slice(2)
  s = s.replace(ALPHA, "").slice(0, 10)
  if (s.length <= 8 && raw.replace(/[^0-9A-Za-z]/g, "").length <= 8 && !/^cf/i.test(raw.trim())) {
    return s.length > 4 ? `${s.slice(0, 4)}-${s.slice(4)}` : s
  }
  return `CF-${s.slice(0, 5)}${s.length > 5 ? `-${s.slice(5)}` : ""}`
}
const codeLen = (c: string) => c.replace(/^CF-?/, "").replace(/-/g, "").length

function codeFromLocation(hash: string, search: string): string {
  const h = decodeURIComponent(hash.replace(/^#/, "")).replace(/^code=/, "")
  if (h) return h
  return new URLSearchParams(search).get("code") ?? ""
}

function Row({ label, children }: { label: string; children: ReactNode }) {
  return (
    <div className="flex justify-between gap-4 border-b border-black/5 py-1.5 text-sm last:border-0">
      <span className="text-slate-600">{label}</span>
      <span className="text-right font-medium text-slate-900">{children}</span>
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
  if (!confirm) {
    return (
      <button type="button" onClick={() => setConfirm(true)}
        className="mt-3 w-full rounded-lg bg-[#a50064] px-3 py-2.5 text-sm font-semibold text-white hover:opacity-90">
        Thanh toán qua MoMo
      </button>
    )
  }
  return (
    <div className="mt-3 space-y-2 rounded-lg border border-pink-200 bg-white p-3 text-slate-800">
      <div className="text-sm">Xác nhận thanh toán <b>{vnd(r.so_tien)}</b> cho {r.doanh_nghiep}?</div>
      <p className="text-xs text-slate-500">Đây là cổng MoMo <b>MÔ PHỎNG</b> của bản demo — không có tiền thật. Sản phẩm thật sẽ chuyển sang trang của cổng thanh toán.</p>
      {err && <div role="alert" className="rounded border border-red-200 bg-red-50 p-2 text-xs text-red-800">{err}</div>}
      <div className="flex flex-wrap gap-2">
        <button type="button" disabled={busy} onClick={() => pay("success")}
          className="flex-1 rounded-lg bg-[#a50064] px-3 py-2 text-sm font-semibold text-white hover:opacity-90 disabled:opacity-50">
          {busy ? "Đang xử lý..." : `Xác nhận trả ${vnd(r.so_tien)}`}
        </button>
        <button type="button" disabled={busy} onClick={() => setConfirm(false)}
          className="rounded-lg border border-slate-300 px-3 py-2 text-sm text-slate-700 hover:bg-slate-50 disabled:opacity-50">Huỷ</button>
      </div>
      <button type="button" disabled={busy} onClick={() => pay("fail")}
        className="text-xs text-slate-500 underline hover:text-slate-700 disabled:opacity-50">
        Mô phỏng thất bại (chỉ để demo)
      </button>
    </div>
  )
}

const TONE = {
  VALID: { box: "border-green-300 bg-green-50 text-green-900", title: "✓ Yêu cầu thanh toán HỢP LỆ" },
  ALREADY_PAID: { box: "border-amber-300 bg-amber-50 text-amber-900", title: "Yêu cầu này ĐÃ ĐƯỢC THANH TOÁN" },
  EXPIRED: { box: "border-amber-300 bg-amber-50 text-amber-900", title: "Yêu cầu này KHÔNG CÒN HIỆU LỰC" },
} as const

function Result({ r, code, onPaid, extra }: { r: PublicVerifyResult; code: string; onPaid: (m: PublicMockPayResult) => void; extra?: ReactNode }) {
  if (r.ket_qua === "NOT_FOUND") {
    return (
      <div role="alert" className="rounded-xl border-2 border-red-300 bg-red-50 p-4 text-red-900">
        <div className="text-lg font-bold">⚠ KHÔNG TÌM THẤY — CẢNH BÁO LỪA ĐẢO</div>
        {r.canh_bao.map((w) => <p key={w} className="mt-2 text-sm">{w}</p>)}
      </div>
    )
  }
  const tone = TONE[r.ket_qua]
  return (
    <div role="status" className={`rounded-xl border-2 p-4 ${tone.box}`}>
      <div className="text-lg font-bold">{tone.title}</div>
      {r.canh_bao.map((w) => <p key={w} className="mt-2 text-sm font-semibold">{w}</p>)}
      <div className="mt-3 rounded-lg bg-white/70 px-3 py-1">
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
          <p>Đối chiếu <b>số tiền</b> trong tin nhắn với số tiền ở trên. Khác nhau ⇒ đừng chuyển tiền.</p>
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
    <div className="min-h-screen bg-slate-100">
      <div role="note" className="sticky top-0 z-10 border-b border-amber-300 bg-amber-100 px-4 py-2.5 text-center text-sm font-semibold text-amber-950">
        Hãy tự mở trang này bằng địa chỉ chính thức của doanh nghiệp. Không bấm link xác minh trong tin nhắn lạ.
      </div>
      <div className="flex items-start justify-center p-4 sm:pt-12">
        <div className="w-full max-w-md space-y-4 rounded-xl bg-white p-6 text-slate-900 shadow-md">
          <div>
            <h1 className="text-xl font-bold">Xác minh yêu cầu thanh toán</h1>
            <p className="text-sm text-slate-600">
              Nhận được tin nhắn đòi tiền? Nhập <b>mã xác minh</b> in trong tin nhắn để biết yêu cầu là thật hay giả mạo.
            </p>
            <p className="mt-1 text-xs text-slate-500">Địa chỉ trang này: <span className="font-mono">{window.location.host}</span> — hãy chắc đây đúng là địa chỉ doanh nghiệp công bố.</p>
          </div>
          <form onSubmit={submit} className="flex gap-2">
            <label htmlFor="verify-code" className="sr-only">Mã xác minh</label>
            <input id="verify-code" className={`${inputCls} font-mono text-base tracking-wider uppercase`} placeholder="CF-XXXXX-XXXXX"
              autoComplete="off" autoCapitalize="characters" spellCheck={false} inputMode="text" maxLength={14}
              value={input} onChange={(e) => setInput(tidy(e.target.value))} />
            <button type="submit" disabled={busy}
              className="shrink-0 rounded-md bg-slate-900 px-4 py-1.5 text-sm font-semibold text-white hover:bg-slate-700 disabled:opacity-50">
              {busy ? "Đang kiểm tra..." : "Kiểm tra"}
            </button>
          </form>
          {err && <div role="alert" className="rounded-md border border-red-200 bg-red-50 p-3 text-sm text-red-800">{err}</div>}
          {paid && (
            <div role="status" className={`rounded-md border p-3 text-sm ${paid.trang_thai === "SUCCEEDED" ? "border-green-200 bg-green-50 text-green-900" : "border-red-200 bg-red-50 text-red-900"}`}>
              {paid.thong_diep}
            </div>
          )}
          {res && <Result r={res} code={code} onPaid={onPaid} extra={<PortalDetail key={code} code={code} />} />}
          <p className="text-xs text-slate-500">
            Doanh nghiệp không bao giờ yêu cầu bạn chuyển tiền vào tài khoản cá nhân. Khi nghi ngờ, liên hệ doanh nghiệp qua kênh chính thức.
            (Hệ thống demo — dữ liệu giả lập.)
          </p>
        </div>
      </div>
    </div>
  )
}

/** Đường cũ /xac-minh/:code (tin nhắn/QR đã gửi trước đặc tả P1) ⇒ /verify#mã (mã rời khỏi đường dẫn gửi lên máy chủ). */
export function LegacyVerifyRedirect() {
  const { code } = useParams()
  return <Navigate to={{ pathname: "/verify", hash: code ? tidy(code) : "" }} replace />
}
