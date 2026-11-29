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
