// Client API: gắn JWT, xử lý 401 (xoá phiên → về trang đăng nhập), lỗi dạng {"detail": "..."}.
const BASE = import.meta.env.VITE_API_BASE_URL ?? "/api"
const KEY = "collectflow.session"

export interface Session {
  token: string
  user: { id: string; full_name: string; role: "admin" | "finance_staff"; approval_limit: number }
}

export function loadSession(): Session | null {
  try {
    const raw = localStorage.getItem(KEY)
    return raw ? (JSON.parse(raw) as Session) : null
  } catch {
    return null
  }
}
export function saveSession(s: Session | null) {
  try {
    if (s) localStorage.setItem(KEY, JSON.stringify(s))
    else localStorage.removeItem(KEY)
  } catch {
    /* bỏ qua */
  }
}

export class ApiError extends Error {
  status: number
  constructor(status: number, message: string) {
    super(message)
    this.status = status
  }
}

let onUnauthorized: () => void = () => {}
export function setUnauthorizedHandler(fn: () => void) {
  onUnauthorized = fn
}

function detailText(d: unknown): string {
  if (typeof d === "string") return d
  if (Array.isArray(d)) return d.map((x) => (x && typeof x === "object" && "msg" in x ? String((x as { msg: unknown }).msg) : JSON.stringify(x))).join("; ")
  return d ? JSON.stringify(d) : ""
}

async function request<T>(method: string, path: string, body?: unknown, opts: { form?: FormData; timeoutMs?: number } = {}): Promise<T> {
  const headers: Record<string, string> = {}
  const s = loadSession()
  if (s) headers.Authorization = `Bearer ${s.token}`
  let payload: BodyInit | undefined
  if (opts.form) payload = opts.form
  else if (body !== undefined) {
    headers["Content-Type"] = "application/json"
    payload = JSON.stringify(body)
  }
  const ctrl = new AbortController()
  const timer = opts.timeoutMs ? setTimeout(() => ctrl.abort(), opts.timeoutMs) : null
  let res: Response
  try {
    res = await fetch(BASE + path, { method, headers, body: payload, signal: ctrl.signal })
  } catch (e) {
    if (e instanceof DOMException && e.name === "AbortError") throw new ApiError(0, "Quá thời gian chờ: máy chủ chưa phản hồi, hãy thử lại sau.")
    throw new ApiError(0, "Không kết nối được máy chủ. Kiểm tra backend đã chạy chưa.")
  } finally {
    if (timer) clearTimeout(timer)
  }
  if (res.status === 401 && path !== "/auth/login") {
    saveSession(null)
    onUnauthorized()
    throw new ApiError(401, "Phiên đăng nhập đã hết hạn, vui lòng đăng nhập lại.")
  }
  const text = await res.text()
  let data: unknown = null
  try {
    data = text ? JSON.parse(text) : null
  } catch {
    data = text
  }
  if (!res.ok) {
    const d = data && typeof data === "object" && "detail" in data ? detailText((data as { detail: unknown }).detail) : ""
    throw new ApiError(res.status, d || `Lỗi ${res.status}`)
  }
  return data as T
}

export const api = {
  get: <T,>(p: string) => request<T>("GET", p),
  post: <T,>(p: string, b?: unknown, timeoutMs?: number) => request<T>("POST", p, b ?? {}, { timeoutMs }),
  patch: <T,>(p: string, b: unknown) => request<T>("PATCH", p, b),
  put: <T,>(p: string, b: unknown) => request<T>("PUT", p, b),
  upload: <T,>(p: string, f: FormData) => request<T>("POST", p, undefined, { form: f }),
}

export function qs(params: Record<string, string | undefined | null>): string {
  const u = new URLSearchParams()
  for (const [k, v] of Object.entries(params)) if (v) u.set(k, v)
  const s = u.toString()
  return s ? `?${s}` : ""
}

// ---- Cổng xác minh yêu cầu thanh toán (đặc tả bản nộp P1): CÔNG KHAI — không gắn JWT, không đụng phiên đăng nhập.
// Mã luôn đi trong BODY của POST (không nằm trên URL ⇒ không vào log truy cập của máy chủ).
async function publicPost<T>(path: string, body: unknown, headers: Record<string, string> = {}): Promise<T> {
  let res: Response
  try {
    res = await fetch(`${BASE}${path}`, { method: "POST", headers: { "Content-Type": "application/json", ...headers }, body: JSON.stringify(body) })
  } catch {
    throw new ApiError(0, "Không kết nối được máy chủ, hãy thử lại sau.")
  }
  const text = await res.text()
  let data: unknown = null
  try {
    data = text ? JSON.parse(text) : null
  } catch {
    data = null
  }
  if (!res.ok) {
    const d = data && typeof data === "object" && "detail" in data ? detailText((data as { detail: unknown }).detail) : ""
    throw new ApiError(res.status, d || (res.status === 429 ? "Bạn đã thử quá nhiều lần. Vui lòng thử lại sau ít phút." : `Lỗi ${res.status}`))
  }
  return data as T
}

export function verifyPaymentCode(code: string): Promise<import("./types").PublicVerifyResult> {
  return publicPost("/public/verify", { code: code.trim() })
}

// ---- Tầng 2 (đặc tả P2): mã + OTP (mock) ⇒ token 15 phút gắn với ĐÚNG MỘT yêu cầu. Token chỉ giữ trong bộ nhớ trang.
export const portalApi = {
  requestOtp: (code: string) => publicPost<import("./types").PortalOtpOut>("/public/verify/otp/request", { code: code.trim() }),
  confirmOtp: (code: string, otp: string) =>
    publicPost<{ token: string; het_han_sau_giay: number }>("/public/verify/otp/confirm", { code: code.trim(), otp: otp.trim() }),
  respond: (token: string, text: string) =>
    publicPost<{ da_gui: boolean; thong_diep: string }>("/public/case-detail/response", { text }, { Authorization: `Bearer ${token}` }),
  async detail(token: string): Promise<import("./types").PortalCaseDetail> {
    let res: Response
    try {
      res = await fetch(`${BASE}/public/case-detail`, { headers: { Authorization: `Bearer ${token}` } })
    } catch {
      throw new ApiError(0, "Không kết nối được máy chủ, hãy thử lại sau.")
    }
    const data = await res.json().catch(() => null)
    if (!res.ok) throw new ApiError(res.status, (data && detailText((data as { detail: unknown }).detail)) || `Lỗi ${res.status}`)
    return data as import("./types").PortalCaseDetail
  },
}

// ---- K3 — biên lai khách gửi (case-service /cases/{id}/receipts). Tải ảnh có thể chờ mô hình đọc ảnh tới ~2 phút.
export const receiptsApi = {
  list: (caseId: string) => api.get<import("./types").ReceiptCheck[]>(`/cases/${caseId}/receipts`),
  upload: (caseId: string, file: File) => {
    const f = new FormData()
    f.append("file", file)
    return request<import("./types").ReceiptCheck>("POST", `/cases/${caseId}/receipts`, undefined, { form: f, timeoutMs: 180_000 })
  },
  manual: (caseId: string, id: string, body: import("./types").ReceiptManualIn) =>
    api.post<import("./types").ReceiptCheck>(`/cases/${caseId}/receipts/${id}/manual`, body),
  recheck: (caseId: string, id: string) => api.post<import("./types").ReceiptCheck>(`/cases/${caseId}/receipts/${id}/recheck`),
}

/** Ảnh biên lai (cần JWT nên không dùng thẳng <img src>): trả object URL — bên gọi nhớ URL.revokeObjectURL. */
export async function fetchReceiptImage(caseId: string, id: string): Promise<string> {
  const s = loadSession()
  let res: Response
  try {
    res = await fetch(`${BASE}/cases/${caseId}/receipts/${id}/image`, { headers: s ? { Authorization: `Bearer ${s.token}` } : {} })
  } catch {
    throw new ApiError(0, "Không kết nối được máy chủ.")
  }
  if (!res.ok) throw new ApiError(res.status, `Không tải được ảnh (lỗi ${res.status}).`)
  return URL.createObjectURL(await res.blob())
}

// ---- Thanh toán MoMo MOCK công khai: không gắn JWT; KHÔNG gửi số tiền (máy chủ lấy từ yêu cầu thanh toán).
export function mockPayPublic(code: string, ket_qua: "success" | "fail" = "success"): Promise<import("./types").PublicMockPayResult> {
  return publicPost("/public/pay", { code: code.trim(), ket_qua })
}

// ---- K11 — điều tra HÀNG LOẠT (agent-service, qua api-gateway). Trả 202 ngay; tiến độ đọc lại bằng get().
export const batchesApi = {
  create: (body: import("./types").AgentBatchIn) => api.post<import("./types").AgentBatch>("/agent-batches", body, 60_000),
  list: () => api.get<import("./types").AgentBatch[]>("/agent-batches"),
  get: (id: string) => api.get<import("./types").AgentBatch>(`/agent-batches/${id}`),
  cancel: (id: string) => api.post<import("./types").AgentBatch>(`/agent-batches/${id}/cancel`),
}
/** Khớp cấu hình agent-service (AGENT_BATCH_*): máy chủ vẫn là nơi kiểm thật. */
export const BATCH_MAX_ITEMS = 50
export const BATCH_CALLS_PER_CASE = 7
export const BATCH_MAX_CALLS = 350
