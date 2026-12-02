// Trang CÔNG KHAI /xac-minh và /xac-minh/:code — khách nhận tin nhắn đòi tiền, kiểm tra trong 5 giây là thật hay giả.
// Không cần đăng nhập, không dùng AppLayout. Tra mã: GET /api/public/verify/{code} (chỉ đọc). Request ISSUED ⇒ nút
// "Thanh toán (MoMo Mock)": POST /api/public/pay/{code} — MÔ PHỎNG, số tiền do máy chủ lấy từ yêu cầu thanh toán.
import { useEffect, useState, type FormEvent, type ReactNode } from "react"
import { useNavigate, useParams } from "react-router-dom"
import { mockPayPublic, verifyPaymentCode } from "@/api/client"
import type { PublicMockPayResult, PublicVerifyResult } from "@/api/types"
import { errText, inputCls } from "@/components/ui"
import { REQUEST_STATUS_LABEL, fmtDate, vnd } from "@/components/format"

const STATUS_TEXT: Record<string, string> = {
  ISSUED: "Đang chờ thanh toán",
  PENDING: "Đang chờ cổng thanh toán xác nhận",
  SUCCEEDED: "Đã thanh toán",
  FAILED: "Thanh toán thất bại",
  EXPIRED: "Đã hết hạn",
  CANCELLED: "Đã huỷ",
}

/** Chuẩn hoá ô nhập: bỏ ký tự lạ, viết hoa, tự chèn gạch sau 4 ký tự (chỉ để dễ đọc — máy chủ chấp nhận cả không gạch). */
function tidy(raw: string): string {
  const s = raw.toUpperCase().replace(/[^0-9A-Z]/g, "").slice(0, 8)
  return s.length > 4 ? `${s.slice(0, 4)}-${s.slice(4)}` : s
}

function Row({ label, children }: { label: string; children: ReactNode }) {
  return (
    <div className="flex justify-between gap-4 border-b border-black/5 py-1.5 text-sm last:border-0">
      <span className="text-slate-600">{label}</span>
      <span className="text-right font-medium text-slate-900">{children}</span>
    </div>
  )
}

/** Thanh toán MoMo MOCK: bước xác nhận số tiền ⇒ gọi máy chủ ⇒ báo kết quả rồi tải lại trạng thái. */
function MockPay({ r, onDone }: { r: PublicVerifyResult; onDone: (m: PublicMockPayResult) => void }) {
  const [confirm, setConfirm] = useState(false)
  const [busy, setBusy] = useState(false)
  const [err, setErr] = useState<string | null>(null)
  async function pay(ket_qua: "success" | "fail") {
    setBusy(true)
    setErr(null)
    try {
      onDone(await mockPayPublic(r.ma ?? "", ket_qua))
    } catch (e) {
      setErr(errText(e))
    } finally {
      setBusy(false)
    }
  }
  if (!confirm) {
    return (
      <button type="button" onClick={() => setConfirm(true)}
        className="mt-2 w-full rounded-md bg-pink-600 px-3 py-2 text-sm font-semibold text-white hover:bg-pink-700">
        Thanh toán (MoMo Mock)
      </button>
    )
  }
  return (
    <div className="mt-2 space-y-2 rounded-lg border border-pink-200 bg-white p-3 text-slate-800">
      <div className="text-sm">Xác nhận thanh toán <b>{vnd(r.so_tien)}</b> cho {r.doanh_nghiep} (mã <span className="font-mono">{r.ma}</span>)?</div>
      <p className="text-xs text-slate-500">Đây là cổng MoMo <b>MÔ PHỎNG</b> của bản demo — không có tiền thật. Sản phẩm thật sẽ chuyển sang trang của cổng thanh toán.</p>
      {err && <div role="alert" className="rounded border border-red-200 bg-red-50 p-2 text-xs text-red-800">{err}</div>}
      <div className="flex flex-wrap gap-2">
        <button type="button" disabled={busy} onClick={() => pay("success")}
          className="flex-1 rounded-md bg-pink-600 px-3 py-2 text-sm font-semibold text-white hover:bg-pink-700 disabled:opacity-50">
          {busy ? "Đang xử lý..." : `Xác nhận trả ${vnd(r.so_tien)}`}
        </button>
        <button type="button" disabled={busy} onClick={() => setConfirm(false)}
          className="rounded-md border border-slate-300 px-3 py-2 text-sm text-slate-700 hover:bg-slate-50 disabled:opacity-50">Huỷ</button>
      </div>
      <button type="button" disabled={busy} onClick={() => pay("fail")}
        className="text-xs text-slate-500 underline hover:text-slate-700 disabled:opacity-50">
        Mô phỏng thất bại (chỉ để demo)
      </button>
    </div>
  )
}

function Result({ r, onPaid }: { r: PublicVerifyResult; onPaid: (m: PublicMockPayResult) => void }) {
  if (!r.hop_le) {
    return (
      <div role="alert" className="rounded-xl border-2 border-red-300 bg-red-50 p-4 text-red-900">
        <div className="text-lg font-bold">⚠ KHÔNG HỢP LỆ — CẢNH BÁO LỪA ĐẢO</div>
        {r.canh_bao.map((w) => <p key={w} className="mt-2 text-sm">{w}</p>)}
        <p className="mt-2 text-xs text-red-800">Doanh nghiệp: {r.doanh_nghiep}</p>
      </div>
    )
  }
  const ok = r.trang_thai === "ISSUED"
  const box = ok ? "border-green-300 bg-green-50 text-green-900" : "border-amber-300 bg-amber-50 text-amber-900"
  return (
    <div role="status" className={`rounded-xl border-2 p-4 ${box}`}>
      <div className="text-lg font-bold">
        {ok ? "✓ Yêu cầu thanh toán HỢP LỆ" : `Yêu cầu có thật nhưng ${(STATUS_TEXT[r.trang_thai ?? ""] ?? r.trang_thai ?? "").toLowerCase()}`}
      </div>
      {r.canh_bao.map((w) => <p key={w} className="mt-2 text-sm font-semibold">{w}</p>)}
      <div className="mt-3 rounded-lg bg-white/70 px-3 py-1">
        <Row label="Mã xác minh"><span className="font-mono">{r.ma}</span></Row>
        <Row label="Doanh nghiệp">{r.doanh_nghiep}</Row>
        <Row label="Số tiền">{vnd(r.so_tien)}</Row>
        <Row label="Trạng thái">{STATUS_TEXT[r.trang_thai ?? ""] ?? REQUEST_STATUS_LABEL[r.trang_thai ?? ""] ?? r.trang_thai}</Row>
        {r.so_hoa_don && <Row label="Số hoá đơn">{r.so_hoa_don}</Row>}
        {r.han && <Row label="Hạn thanh toán">{fmtDate(r.han)}</Row>}
        {r.nguoi_duyet && <Row label="Người duyệt">{r.nguoi_duyet}</Row>}
        {r.phat_hanh_luc && <Row label="Phát hành lúc">{fmtDate(r.phat_hanh_luc)}</Row>}
      </div>
      {ok && (
        <div className="mt-3 text-sm">
          <p>Đối chiếu <b>số tiền</b> trong tin nhắn với số tiền ở trên. Khác nhau ⇒ đừng chuyển tiền.</p>
          {r.co_the_thanh_toan && <MockPay r={r} onDone={onPaid} />}
        </div>
      )}
    </div>
  )
}

export default function VerifyPayment() {
  const { code } = useParams()
  const nav = useNavigate()
  const [input, setInput] = useState(tidy(code ?? ""))
  const [busy, setBusy] = useState(false)
  const [err, setErr] = useState<string | null>(null)
  const [res, setRes] = useState<PublicVerifyResult | null>(null)
  const [paid, setPaid] = useState<PublicMockPayResult | null>(null)
  const [tick, setTick] = useState(0)          // tăng ⇒ tra lại mã (sau khi thanh toán mô phỏng)

  useEffect(() => {
    if (!code) return
    setInput(tidy(code))
    let alive = true
    setBusy(true)
    setErr(null)
    if (tick === 0) setRes(null)
    verifyPaymentCode(code)
      .then((r) => { if (alive) setRes(r) })
      .catch((e) => { if (alive) setErr(errText(e)) })
      .finally(() => { if (alive) setBusy(false) })
    return () => { alive = false }
  }, [code, tick])

  useEffect(() => { setPaid(null); setTick(0) }, [code])

  function onPaid(m: PublicMockPayResult) {
    setPaid(m)
    setTick((t) => t + 1)                       // tải lại trạng thái ⇒ hiện "đã thanh toán"/"thất bại"
  }

  function submit(e: FormEvent) {
    e.preventDefault()
    const c = tidy(input)
    if (c.replace("-", "").length !== 8) {
      setErr("Mã xác minh gồm 8 ký tự (ví dụ K7QM-3XPA).")
      return
    }
    nav(`/xac-minh/${c}`)
  }

  return (
    <div className="flex min-h-screen items-start justify-center bg-slate-100 p-4 sm:items-center">
      <div className="w-full max-w-md space-y-4 rounded-xl bg-white p-6 shadow-md">
        <div>
          <h1 className="text-xl font-bold text-slate-900">Xác minh yêu cầu thanh toán</h1>
          <p className="text-sm text-slate-600">
            Nhận được tin nhắn đòi tiền? Nhập <b>mã xác minh</b> in trong tin nhắn để biết yêu cầu là thật hay giả mạo.
          </p>
        </div>
        <form onSubmit={submit} className="flex gap-2">
          <label htmlFor="verify-code" className="sr-only">Mã xác minh</label>
          <input id="verify-code" className={`${inputCls} font-mono text-base tracking-widest uppercase`} placeholder="K7QM-3XPA"
            autoComplete="off" autoCapitalize="characters" spellCheck={false} inputMode="text" maxLength={9}
            value={input} onChange={(e) => setInput(tidy(e.target.value))} />
          <button type="submit" disabled={busy}
            className="shrink-0 rounded-md bg-indigo-600 px-4 py-1.5 text-sm font-semibold text-white hover:bg-indigo-700 disabled:opacity-50">
            {busy ? "Đang kiểm tra..." : "Kiểm tra"}
          </button>
        </form>
        {err && <div role="alert" className="rounded-md border border-red-200 bg-red-50 p-3 text-sm text-red-800">{err}</div>}
        {paid && (
          <div role="status" className={`rounded-md border p-3 text-sm ${paid.trang_thai === "SUCCEEDED" ? "border-green-200 bg-green-50 text-green-900" : "border-red-200 bg-red-50 text-red-900"}`}>
            {paid.thong_diep}
          </div>
        )}
        {res && <Result r={res} onPaid={onPaid} />}
        <p className="text-xs text-slate-500">
          Doanh nghiệp không bao giờ yêu cầu bạn chuyển tiền vào tài khoản cá nhân. Khi nghi ngờ, liên hệ doanh nghiệp qua kênh chính thức.
          (Hệ thống demo — dữ liệu giả lập.)
        </p>
      </div>
    </div>
  )
}
