// Cổng xác minh TẦNG 2 (đặc tả bản nộp P2): "Xem chi tiết hồ sơ" bằng mã + OTP — khách không cần tạo tài khoản.
// OTP gửi tới kênh liên lạc ĐÃ LƯU trong hồ sơ (trang chỉ thấy bản che bớt). Bản demo không gửi SMS: máy chủ trả OTP để hiện
// khung "📱 Mô phỏng SMS" (DEMO_SHOW_OTP). Token 15 phút chỉ giữ trong bộ nhớ trang (đóng tab là mất), gắn với ĐÚNG MỘT yêu cầu.
// Phản hồi gửi từ đây là dữ liệu chưa kiểm chứng: nhân viên xem rồi mới xử lý, không bao giờ tự thành "đã thanh toán".
import { useState, type FormEvent } from "react"
import { fillVerifyCode, portalApi } from "@/api/client"
import type { PortalCaseDetail, PortalOtpOut } from "@/api/types"
import { errText, inputCls } from "@/components/ui"
import { fmtDate, vnd } from "@/components/format"

type Step = "idle" | "otp" | "detail"

export default function PortalDetail({ code }: { code: string }) {
  const [step, setStep] = useState<Step>("idle")
  const [otpInfo, setOtpInfo] = useState<PortalOtpOut | null>(null)
  const [otp, setOtp] = useState("")
  const [token, setToken] = useState<string | null>(null)
  const [detail, setDetail] = useState<PortalCaseDetail | null>(null)
  const [busy, setBusy] = useState(false)
  const [err, setErr] = useState<string | null>(null)
  const [text, setText] = useState("")
  const [sent, setSent] = useState<string | null>(null)

  async function run<T>(fn: () => Promise<T>): Promise<T | undefined> {
    setBusy(true)
    setErr(null)
    try {
      return await fn()
    } catch (e) {
      setErr(errText(e))
      return undefined
    } finally {
      setBusy(false)
    }
  }

  async function askOtp() {
    const r = await run(() => portalApi.requestOtp(code))
    if (r) { setOtpInfo(r); setOtp(""); setStep("otp") }
  }

  async function confirm(e: FormEvent) {
    e.preventDefault()
    const r = await run(() => portalApi.confirmOtp(code, otp))
    if (!r) return
    setToken(r.token)
    const d = await run(() => portalApi.detail(r.token))
    if (d) { setDetail(d); setStep("detail") }
  }

  async function respond(e: FormEvent) {
    e.preventDefault()
    if (!token || !text.trim()) return
    const r = await run(() => portalApi.respond(token, text.trim()))
    if (r) { setSent(r.thong_diep); setText("") }
  }

  const errBox = err && <div role="alert" className="mt-2 rounded-md border border-red-200 bg-red-50 p-2 text-sm text-red-800">{err}</div>

  if (step === "idle") {
    return (
      <div className="mt-3 border-t border-green-200 pt-3">
        <button type="button" disabled={busy} onClick={askOtp}
          className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm font-semibold text-slate-800 hover:bg-slate-50 disabled:opacity-50">
          {busy ? "Đang gửi mã OTP..." : "Xem chi tiết hồ sơ (cần mã OTP)"}
        </button>
        <p className="mt-1 text-xs text-slate-600">Mã OTP được gửi tới kênh liên lạc doanh nghiệp đã lưu trong hồ sơ của bạn.</p>
        {errBox}
      </div>
    )
  }

  if (step === "otp") {
    return (
      <div className="mt-3 space-y-2 border-t border-green-200 pt-3 text-slate-800">
        <p className="text-sm">Đã gửi mã OTP tới <b className="font-mono">{otpInfo?.gui_toi}</b>. Mã có hiệu lực {Math.round((otpInfo?.het_han_sau_giay ?? 300) / 60)} phút.</p>
        {otpInfo?.mo_phong && otpInfo.otp_mo_phong && (
          <div className="rounded-lg border border-dashed border-sky-400 bg-sky-50 p-2 text-sm text-sky-900" aria-label="Mô phỏng SMS">
            <div className="text-xs font-semibold">📱 Mô phỏng SMS (chỉ có ở bản demo — sản phẩm thật gửi qua kênh đã đăng ký)</div>
            <div className="mt-1">GlauxFlow: Mã OTP xem chi tiết yêu cầu thanh toán của bạn là <b className="font-mono text-base tracking-widest">{otpInfo.otp_mo_phong}</b>. Không chia sẻ mã này cho ai.</div>
          </div>
        )}
        <form onSubmit={confirm} className="flex gap-2">
          <label htmlFor="otp" className="sr-only">Mã OTP</label>
          <input id="otp" className={`${inputCls} font-mono tracking-widest`} inputMode="numeric" autoComplete="one-time-code" maxLength={6}
            placeholder="6 chữ số" value={otp} onChange={(e) => setOtp(e.target.value.replace(/\D/g, "").slice(0, 6))} />
          <button type="submit" disabled={busy || otp.length !== 6}
            className="shrink-0 rounded-md bg-slate-900 px-4 py-1.5 text-sm font-semibold text-white hover:bg-slate-700 disabled:opacity-50">
            {busy ? "Đang kiểm tra..." : "Xác nhận"}
          </button>
        </form>
        <button type="button" disabled={busy} onClick={askOtp} className="text-xs text-slate-600 underline disabled:opacity-50">Gửi lại mã OTP</button>
        {errBox}
      </div>
    )
  }

  const d = detail!
  return (
    <div className="mt-3 space-y-3 border-t border-green-200 pt-3 text-slate-800">
      <div className="rounded-lg bg-white/80 p-3">
        <div className="text-sm font-bold">Chi tiết hoá đơn {d.hoa_don.so_hoa_don}</div>
        <div className="mt-1 grid grid-cols-2 gap-x-4 gap-y-1 text-sm">
          <span className="text-slate-600">Giá trị hoá đơn</span><span className="text-right font-medium">{vnd(d.hoa_don.so_tien)}</span>
          <span className="text-slate-600">Đã thanh toán (đã xác minh)</span><span className="text-right font-medium">{vnd(d.da_thanh_toan_xac_minh)}</span>
          <span className="text-slate-600">Còn phải trả</span><span className="text-right font-bold">{vnd(d.con_phai_tra)}</span>
          {d.hoa_don.han && <><span className="text-slate-600">Hạn hoá đơn</span><span className="text-right">{fmtDate(d.hoa_don.han)}</span></>}
        </div>
      </div>
      <div>
        <div className="text-sm font-semibold">Các khoản đã được xác minh</div>
        {d.lich_su_thanh_toan.length === 0 ? <p className="text-sm text-slate-600">Chưa có khoản thanh toán nào được xác minh.</p> : (
          <ul className="mt-1 space-y-1 text-sm">
            {d.lich_su_thanh_toan.map((p, i) => (
              <li key={i} className="flex justify-between gap-2 rounded bg-white/70 px-2 py-1">
                <span>{fmtDate(p.xac_minh_luc)} · <span className="font-mono text-xs">{p.ma_giao_dich}</span></span><b>{vnd(p.so_tien)}</b>
              </li>
            ))}
          </ul>
        )}
        <p className="mt-1 text-xs text-slate-600">{d.ghi_chu}</p>
      </div>
      <div>
        <div className="text-sm font-semibold">Thư giải trình của doanh nghiệp</div>
        {/* K12/P4: thư ĐÃ DUYỆT; máy chủ không giữ mã rõ ⇒ ghép mã khách vừa nhập ngay trên trang (không gửi đi đâu) */}
        {d.thu_giai_trinh ? (
          <div className="mt-1 rounded bg-white/80 p-2 text-sm">
            {d.thu_giai_trinh.tieu_de && <div className="mb-1 font-semibold">{d.thu_giai_trinh.tieu_de}</div>}
            <p className="whitespace-pre-line">{fillVerifyCode(d.thu_giai_trinh.noi_dung, code, d.thu_giai_trinh.cho_ma_xac_minh ?? undefined)}</p>
            {d.thu_giai_trinh.duyet_luc && <div className="mt-1 text-xs text-slate-600">Đã được doanh nghiệp duyệt ngày {fmtDate(d.thu_giai_trinh.duyet_luc)}</div>}
          </div>
        )
          : <p className="text-sm text-slate-600">Chưa có thư giải trình đã được duyệt cho hồ sơ này.</p>}
      </div>
      <form onSubmit={respond} className="space-y-2">
        <label htmlFor="portal-resp" className="text-sm font-semibold">Gửi phản hồi cho doanh nghiệp</label>
        <textarea id="portal-resp" className={inputCls} rows={3} maxLength={2000} value={text} onChange={(e) => setText(e.target.value)}
          placeholder="Ví dụ: Tôi đã chuyển 1.000.000đ ngày 12/11, mã giao dịch MOMO-..." />
        <button type="submit" disabled={busy || !text.trim()}
          className="rounded-md bg-slate-900 px-4 py-1.5 text-sm font-semibold text-white hover:bg-slate-700 disabled:opacity-50">
          {busy ? "Đang gửi..." : "Gửi phản hồi"}
        </button>
        <p className="text-xs text-slate-600">Phản hồi được chuyển cho nhân viên phụ trách xem xét. Khoản bạn báo đã chuyển chỉ được tính sau khi doanh nghiệp xác minh giao dịch.</p>
        {sent && <div role="status" className="rounded-md border border-green-200 bg-green-50 p-2 text-sm text-green-900">{sent}</div>}
      </form>
      {errBox}
    </div>
  )
}
