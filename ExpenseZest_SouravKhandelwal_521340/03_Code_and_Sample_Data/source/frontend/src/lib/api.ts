let csrf = ""

export function setCsrf(token: string) {
  csrf = token
}

export class ApiError extends Error {
  status: number
  problems: string[]
  code?: string
  constructor(status: number, problems: string[], code?: string) {
    super(problems.join(" "))
    this.status = status
    this.problems = problems
    this.code = code
  }
}

type Listener = (e: ApiError) => void
const authListeners = new Set<Listener>()
export const onAuthError = (fn: Listener) => {
  authListeners.add(fn)
  return () => authListeners.delete(fn)
}

async function request<T>(method: string, url: string, body?: unknown): Promise<T> {
  const headers: Record<string, string> = {}
  let payload: BodyInit | undefined
  if (body instanceof FormData) payload = body
  else if (body !== undefined) {
    headers["Content-Type"] = "application/json"
    payload = JSON.stringify(body)
  }
  if (method !== "GET") headers["X-CSRF-Token"] = csrf
  const res = await fetch(url, { method, headers, body: payload, credentials: "same-origin" })
  const type = res.headers.get("content-type") || ""
  const data = type.includes("application/json") ? await res.json() : await res.text()
  if (!res.ok) {
    const detail = typeof data === "object" ? data.detail : data
    const problems: string[] =
      detail && typeof detail === "object" && Array.isArray(detail.problems)
        ? detail.problems
        : [typeof detail === "string" && detail ? detail : `Request failed (${res.status}).`]
    const err = new ApiError(res.status, problems, typeof data === "object" ? data.code : undefined)
    if (res.status === 401 || err.code === "password_change_required") authListeners.forEach(fn => fn(err))
    throw err
  }
  if (data && typeof data === "object" && typeof (data as { csrf?: string }).csrf === "string") {
    csrf = (data as { csrf: string }).csrf
  }
  return data as T
}

export const api = {
  get: <T>(url: string) => request<T>("GET", url),
  post: <T>(url: string, body?: unknown) => request<T>("POST", url, body ?? {}),
  put: <T>(url: string, body?: unknown) => request<T>("PUT", url, body ?? {}),
  patch: <T>(url: string, body?: unknown) => request<T>("PATCH", url, body ?? {}),
  del: <T>(url: string) => request<T>("DELETE", url),
  upload: <T>(url: string, file: File, field = "file") => {
    const fd = new FormData()
    fd.append(field, file)
    return request<T>("POST", url, fd)
  },
}

export const errorText = (e: unknown) =>
  e instanceof ApiError ? e.problems.join(" ") : e instanceof Error ? e.message : "Something went wrong."
