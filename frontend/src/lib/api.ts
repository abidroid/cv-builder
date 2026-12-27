/**
 * Every call to the backend, and nothing else.
 *
 * All requests go through `send`, so the base URL, the token and the error
 * handling live in one place. There is no React in this file.
 */
import type {
  FileFormat,
  ProfileUpdate,
  Session,
  SessionSummary,
  TemplateName,
  User,
} from "@/lib/types"

const API_URL = (process.env.NEXT_PUBLIC_API_URL ?? "http://127.0.0.1:8000").replace(/\/$/, "")
const TOKEN_KEY = "cv-builder-token"

// ---------- Token ----------

const listeners = new Set<() => void>()
const notify = () => listeners.forEach((listener) => listener())

/**
 * The login token in localStorage, so it survives a page reload.
 *
 * `subscribe` lets React notice a login or logout, also from another tab.
 */
export const tokenStore = {
  get: (): string | null => localStorage.getItem(TOKEN_KEY),
  set(token: string): void {
    localStorage.setItem(TOKEN_KEY, token)
    notify()
  },
  clear(): void {
    localStorage.removeItem(TOKEN_KEY)
    notify()
  },
  subscribe(listener: () => void): () => void {
    listeners.add(listener)
    window.addEventListener("storage", listener)
    return () => {
      listeners.delete(listener)
      window.removeEventListener("storage", listener)
    }
  },
}

// ---------- Errors ----------

/** An error answer of the API: `{"error": {"code", "message", "request_id"}}`. */
export class ApiError extends Error {
  constructor(
    /** HTTP status; 0 if the server could not be reached. */
    readonly status: number,
    readonly code: string,
    message: string,
    readonly requestId: string | null = null,
  ) {
    super(message)
    this.name = "ApiError"
  }
}

/** Turn a failed response into an `ApiError`, whatever its body looks like. */
export async function toApiError(response: Response): Promise<ApiError> {
  const requestId = response.headers.get("X-Request-ID")
  try {
    const { error } = await response.json()
    return new ApiError(response.status, error.code, error.message, error.request_id)
  } catch {
    // Not our JSON, e.g. an error page of the hosting provider.
    const message = `The server answered with an error (${response.status}). Please try again.`
    return new ApiError(response.status, "http_error", message, requestId)
  }
}

/** Text to show for any error. */
export function errorMessage(error: unknown): string {
  return error instanceof ApiError ? error.message : "Something went wrong. Please try again."
}

/** Repeat a failed read twice, but only if waiting can help (server or network trouble). */
export function shouldRetry(failures: number, error: Error): boolean {
  const temporary = error instanceof ApiError && (error.status === 0 || error.status >= 500)
  return temporary && failures < 2
}

// ---------- Sending ----------

/** Send a request with the token and return the response if it succeeded. */
async function send(path: string, init: RequestInit = {}): Promise<Response> {
  const headers = new Headers(init.headers)
  const token = tokenStore.get()
  if (token) headers.set("Authorization", `Bearer ${token}`)

  let response: Response
  try {
    response = await fetch(`${API_URL}${path}`, { ...init, headers })
  } catch {
    throw new ApiError(0, "network_error", "Cannot reach the server. Check your connection.")
  }
  if (!response.ok) {
    // The token expired. A wrong password is also 401, but then no token was sent.
    if (response.status === 401 && token) tokenStore.clear()
    throw await toApiError(response)
  }
  return response
}

/** Send a request and read the JSON answer. */
async function request<T>(path: string, init?: RequestInit): Promise<T> {
  return (await (await send(path, init)).json()) as T
}

/** Build a request with a JSON body. */
function json(method: string, body: unknown): RequestInit {
  return { method, headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) }
}

// ---------- Account ----------

/** Create an account. */
export function signup(data: { email: string; full_name: string; password: string }) {
  return request<User>("/auth/signup", json("POST", data))
}

/** Log in and remember the token. The backend expects a form with `username`, not JSON. */
export async function login(email: string, password: string): Promise<void> {
  // An old token would make a wrong password look like an expired login.
  tokenStore.clear()
  const body = new URLSearchParams({ username: email, password })
  const answer = await request<{ access_token: string }>("/auth/login", { method: "POST", body })
  tokenStore.set(answer.access_token)
}

/** The account the token belongs to. */
export function getMe() {
  return request<User>("/auth/me")
}

/** Delete the account with all its sessions. */
export async function deleteAccount(): Promise<void> {
  await send("/me", { method: "DELETE" })
}

// ---------- Sessions ----------

/** The user's sessions, newest first. */
export function listSessions() {
  return request<SessionSummary[]>("/sessions")
}

/** Everything about one session. */
export function getSession(id: string) {
  return request<Session>(`/sessions/${id}`)
}

/** Start a session. The answer comes after the analysis, which can take a minute. */
export function startSession(form: FormData) {
  // No Content-Type here: the browser adds it with the boundary between the parts.
  return request<Session>("/sessions", { method: "POST", body: form })
}

/** Answer the open question. `questionId` stops a double click from answering the next one. */
export function sendAnswer(id: string, questionId: string, text: string) {
  return request<Session>(`/sessions/${id}/answers`, json("POST", { question_id: questionId, text }))
}

/** Save the complete profile after editing. */
export function saveProfile(id: string, profile: ProfileUpdate) {
  return request<Session>(`/sessions/${id}/profile`, json("PUT", profile))
}

/** Start writing the CV. Answers at once (202); the work goes on in the background. */
export async function generateCv(id: string): Promise<void> {
  await send(`/sessions/${id}/generate`, json("POST", { template: "classic" }))
}

/** Start writing the cover letter. Like `generateCv`, it answers before the work is done. */
export async function writeCoverLetter(id: string): Promise<void> {
  await send(`/sessions/${id}/cover-letter`, { method: "POST" })
}

/** Fetch a finished file. A plain link cannot send the token, so we fetch it. */
export async function downloadFile(
  id: string,
  document: "cv" | "cover-letter",
  format: FileFormat,
  template: TemplateName,
): Promise<Blob> {
  return (await send(`/sessions/${id}/${document}.${format}?template=${template}`)).blob()
}

/** Delete a session for good. */
export async function deleteSession(id: string): Promise<void> {
  await send(`/sessions/${id}`, { method: "DELETE" })
}
