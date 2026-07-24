/**
 * Talks to the .NET auth service exclusively -- a separate base URL from api-client.ts's
 * FastAPI target, per the dual-backend architecture (the frontend calls each backend directly
 * for its own domain; nothing here is proxied through FastAPI, nor is any chat/RAG call routed
 * through .NET).
 *
 * The access token lives in memory only (a module-level variable, not localStorage/
 * sessionStorage) -- readable by attachAuthHeader() below so api-client.ts/chatApi.ts can send
 * it as a Bearer token without importing React or a context from a plain `fetch` wrapper. The
 * refresh token never appears here at all: it's an HttpOnly cookie set directly by the .NET
 * service's Set-Cookie header, invisible to this (or any) JS, sent automatically by the browser
 * on `credentials: "include"` requests to the auth base URL.
 *
 * Google-login handoff: after a successful /api/auth/google/complete redirect, the .NET service
 * sends the browser back to this app with `#access_token=...` in the URL fragment (never a
 * query string, and never sent to any server on subsequent requests -- see the .NET
 * AuthController's GoogleComplete docstring). The module-init block at the bottom picks that up
 * once, on first import, so nothing outside this file has to know the fragment exists.
 */
export const AUTH_API_BASE_URL: string =
  import.meta.env.VITE_AUTH_API_BASE_URL ?? "https://localhost:7099/api/auth";

export interface AuthUser {
  id: string;
  email: string;
  displayName: string;
  avatarUrl: string | null;
  createdAt: string;
}

interface TokenResponse {
  accessToken: string;
  user: AuthUser;
}

let accessToken: string | null = null;
let currentUser: AuthUser | null = null;

function setSession(response: TokenResponse) {
  accessToken = response.accessToken;
  currentUser = response.user;
}

function clearSession() {
  accessToken = null;
  currentUser = null;
}

export function getAccessToken(): string | null {
  return accessToken;
}

export function getCurrentUser(): AuthUser | null {
  return currentUser;
}

/** Merges an Authorization header into an existing fetch init, if (and only if) we have a
 * token -- used by api-client.ts/chatApi.ts for every FastAPI request that needs a logged-in
 * user. Does nothing (no header added) when logged out; FastAPI itself is what rejects that
 * with a 401, this layer doesn't pre-empt that decision. */
export function attachAuthHeader(headers: HeadersInit = {}): HeadersInit {
  if (!accessToken) return headers;
  return { ...headers, Authorization: `Bearer ${accessToken}` };
}

async function authFetch<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(`${AUTH_API_BASE_URL}${path}`, {
    credentials: "include", // sends/receives the HttpOnly refresh-token cookie
    headers: { "Content-Type": "application/json", ...attachAuthHeader(init?.headers) },
    ...init,
  });
  if (!response.ok) {
    throw new Error(`Auth request to ${path} failed: ${response.status} ${response.statusText}`);
  }
  if (response.status === 204 || response.headers.get("content-length") === "0") {
    return undefined as T;
  }
  return response.json() as Promise<T>;
}

/** Redirect-based -- there is no JSON response to await here, the browser leaves this app
 * entirely until the .NET service's /google/complete redirect brings it back (see the
 * module-init fragment handling below). */
export function redirectToGoogleLogin(): void {
  window.location.href = `${AUTH_API_BASE_URL}/login/google`;
}

/** Development-only convenience (mirrors the .NET service's own dev-login endpoint, which 404s
 * outside Development) -- lets the whole chain be exercised without real Google credentials. */
export async function devLogin(email: string, displayName: string): Promise<AuthUser> {
  const response = await authFetch<TokenResponse>("/dev-login", {
    method: "POST",
    body: JSON.stringify({ email, displayName }),
  });
  setSession(response);
  return response.user;
}

export async function fetchCurrentUser(): Promise<AuthUser | null> {
  try {
    const user = await authFetch<AuthUser>("/me");
    currentUser = user;
    return user;
  } catch {
    return null;
  }
}

/** Exchanges the HttpOnly refresh cookie for a new access token -- called on app load (to
 * restore a session after a page reload, since the access token itself was only ever in
 * memory) and can be called again on a 401 from FastAPI to retry once transparently. */
export async function refreshSession(): Promise<AuthUser | null> {
  try {
    const response = await authFetch<TokenResponse>("/refresh", { method: "POST" });
    setSession(response);
    return response.user;
  } catch {
    clearSession();
    return null;
  }
}

export async function logout(): Promise<void> {
  try {
    await authFetch<void>("/logout", { method: "POST" });
  } finally {
    clearSession();
  }
}

// Module-init: runs once, the first time anything imports this file (App.tsx does, transitively,
// via chatApi.ts/api-client.ts) -- picks the access token out of a Google-login redirect's URL
// fragment, if present, then scrubs it from the visible URL so a page refresh/share-link doesn't
// carry it. Falls back to refreshSession() otherwise, so a page reload with a still-valid refresh
// cookie silently restores the session instead of looking logged-out until the user acts.
//
// Exposed as an awaitable promise (not fire-and-forget) so useAuth() knows exactly when this
// initial check has settled, instead of guessing with a timeout -- the app should show a loading
// state until this resolves, then either the login screen or the real app, never a flash of one
// before switching to the other.
function initSession(): Promise<AuthUser | null> {
  const hash = window.location.hash;
  if (hash.startsWith("#access_token=")) {
    const token = decodeURIComponent(hash.slice("#access_token=".length));
    accessToken = token;
    window.history.replaceState(null, "", window.location.pathname + window.location.search);
    return fetchCurrentUser();
  }
  return refreshSession();
}

export const sessionReady: Promise<AuthUser | null> = initSession();
