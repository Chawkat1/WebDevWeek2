# WebDevWeek2

A dual-backend RAG chat app: a React frontend, a FastAPI service (chat/RAG), and a .NET Web API
service (auth), sharing one MongoDB instance under strict per-collection ownership. The two
backends are never merged and never proxy through each other -- the frontend calls each directly
for its own domain.

```
[ React UI ]  --chat/RAG (Bearer JWT)-->  [ FastAPI  ]  --owns-->  chats
[ React UI ]  --auth (cookies)-------->   [ .NET Api ]  --owns-->  users
                                                                (single shared MongoDB)
```

## MongoDB ownership

One MongoDB instance (`rag_app` database), two collections, one owner each:

| Collection | Owner (reads + writes) | Other side's access |
|---|---|---|
| `users` | `.NET` (`auth-service/RagAuth.Infrastructure/Mongo/MongoUserRepository.cs`) | FastAPI: **read-only**, via `backend/repositories/users_readonly.py` -- that file contains only `find_one` calls, nothing else, on purpose (grep it for `insert_one`/`update_one`/`delete_one` to confirm) |
| `chats` | FastAPI (`backend/repositories/chat_repository.py`) | .NET: **no access at all** -- nothing in `auth-service/` references a `chats` collection |

Each `chats` document stores `user_id` as a **plain string reference** to a `users._id`
(a Mongo `ObjectId`, stored on the chat side as its hex string) -- never an embedded user object,
and `users` documents never embed a chat array. Messages *are* embedded inside their owning chat
document (`chats.messages: [...]`), which is a different, unrelated modeling choice: messages
have no existence or meaning outside their chat, so embedding them is the idiomatic Mongo
approach and isn't what the "don't embed" rule above is about.

Local dev note: this machine has a pre-existing, unrelated native `mongod.exe` Windows service
already bound to `127.0.0.1:27017` (found while testing this integration -- confirmed via
`tasklist`/`netstat`, not assumed). Because of how Windows vs. WSL2 resolve "localhost"
differently, a native Windows process (the .NET service) and a WSL-hosted process (FastAPI) can
each reach a *different* thing on the identical-looking `localhost:27017`, invisibly. This
project's own MongoDB (a `mongo:7` Docker container) is therefore published on **27018**, not
27017, so both services unambiguously reach the same instance regardless of which side of the
WSL/Windows boundary they run on: `docker run -d --name mongodb -p 27018:27017 mongo:7`.

## JWT verification between services

**Chosen method: shared HS256 secret** (not RS256/JWKS) -- simpler to stand up and verify
end-to-end for this phase; revisit if/when the auth service needs to hand out tokens to more
than one downstream verifier.

- `.NET` (`RagAuth.Infrastructure/Auth/JwtTokenService.cs`) issues access tokens signed HS256
  with `Jwt:SigningSecret` (config key; env var override `Jwt__SigningSecret`). Claims: `sub`
  (user id), `email`, `iss` (`Jwt:Issuer`, default `rag-auth-service`), `exp`/`nbf`. Access
  tokens are short-lived (`Jwt:AccessTokenMinutes`, default 15); a separate opaque refresh token
  (not a JWT) is issued alongside it, stored server-side only as a SHA-256 hash embedded on the
  user document, and handed to the browser as an **HttpOnly, Secure, SameSite=Lax** cookie
  scoped to `/api/auth` -- never in a JSON body, never in `localStorage`.
- FastAPI (`backend/core/auth.py`) only ever **verifies** -- never issues -- using the identical
  secret from the `JWT_SIGNING_SECRET` env var (`backend/core/config.py`), decoded via PyJWT with
  the algorithm pinned to HS256 and `iss` validated against `JWT_ISSUER`.
- **Both services must be configured with the byte-identical secret value**, under their own
  respective env var names (they're different frameworks with different config conventions --
  this is one shared value under two different variable names, not a shared variable):
  - FastAPI: `JWT_SIGNING_SECRET` in `rag_setup/.env`
  - .NET: `Jwt__SigningSecret` (environment variable) or `Jwt:SigningSecret` in `appsettings.json`
  - Both default to the literal string `dev-insecure-shared-secret-change-me-32bytes` out of the
    box, so local dev works with zero configuration -- **must** be overridden to a real random
    secret before this ever runs anywhere but a local machine.
- FastAPI rejects a request with a missing/malformed `Authorization` header, an expired token, or
  a bad signature identically: a clean `401` with no partial processing (see
  `backend/core/auth.py`'s `get_current_user` dependency) -- verified live, see below.

## Google OAuth setup (not yet configured with real credentials)

`auth-service/RagAuth.Api/appsettings.json`'s `Google` section ships placeholder values
(`REPLACE_WITH_REAL_GOOGLE_CLIENT_ID`/`_SECRET`) -- creating the actual OAuth app registration
needs a Google Cloud Console project, which only the project owner can create. To wire up real
Google login:

1. Google Cloud Console -> new project (or existing) -> OAuth consent screen -> OAuth Client ID
   (Web application) -> add authorized redirect URI `https://localhost:7099/api/auth/google/callback`.
2. Set `Google__ClientId` / `Google__ClientSecret` env vars (or edit `appsettings.Development.json`,
   gitignored) for the .NET service -- never commit real values to `appsettings.json`.
3. `GET /api/auth/login/google` then redirects to Google's consent screen for real; on success,
   `GoogleComplete` creates/fetches the user and hands the browser back to the frontend with
   `#access_token=...` in the URL fragment (see `src/lib/auth-client.ts`'s module-init code).

Until then, `POST /api/auth/dev-login` (Development-environment-only, 404s otherwise) is a
stand-in that exercises the exact same user-creation/token-issuance/cookie code path with a
plain `{email, displayName}` body instead of a real Google identity -- this is what was used to
verify the integration end-to-end this session (see "Verification results" below).

## Running locally

```bash
# Mongo (shared, once)
docker run -d --name mongodb -p 27018:27017 mongo:7

# FastAPI (from rag_setup/, needs Weaviate + Ollama already running -- see rag_setup/CLAUDE.md)
uv run --no-sync uvicorn backend.main:app --reload --app-dir ..

# .NET auth service
cd auth-service/RagAuth.Api && dotnet run --launch-profile https

# Frontend
cd my-project && npm run dev
```

FastAPI: `http://localhost:8000/api`. .NET: `https://localhost:7099/api/auth` -- run
`dotnet dev-certs https --trust` once (non-interactive on this machine; may prompt on others).
Frontend: `https://localhost:5173` (not http -- see "Known local-dev friction points" below for
why this matters, not just cosmetic) -- its self-signed cert (from `@vitejs/plugin-basic-ssl`)
needs a **one-time manual accept** in your browser (open the URL, "Advanced" -> "Proceed"); this
one specifically can't be scripted (see that section). Frontend env vars (`.env.local` in
`my-project/`): `VITE_API_BASE_URL`, `VITE_AUTH_API_BASE_URL` -- both default sensibly for local
dev if unset.

## Known local-dev friction points (read before assuming something's broken)

- **The frontend must be https, not http.** The refresh-token cookie is `SameSite=Lax` (per the
  architecture spec). Browsers determine "site" using *scheme + registrable domain*
  ("schemeful same-site") -- so `http://localhost:5173` and `https://localhost:7099` count as
  cross-*site*, not just cross-origin, even though the hostname is identical, and `SameSite=Lax`
  cookies are withheld on any cross-site `fetch`/XHR regardless of method. This was found by
  actually driving a login through a real browser (`curl`, used earlier for most of this
  session's verification, doesn't enforce `SameSite` at all, so it never would have caught this).
  Fixed by serving Vite over https too (`my-project/vite.config.ts`, `@vitejs/plugin-basic-ssl`)
  so both origins share a scheme -- the cookie policy itself stays `SameSite=Lax` exactly as
  specified, nothing was loosened to `SameSite=None` to route around this.
- **Vite's self-signed dev cert needs a one-time manual trust/accept, and this genuinely cannot
  be scripted.** Windows requires interactive confirmation for any write to the "Trusted Root"
  certificate store (confirmed by trying `certutil -addstore`, PowerShell's `Import-Certificate`,
  and the raw `X509Store` API directly -- all three hang on the same OS-level dialog, by design,
  as anti-malware protection against silent root CA installation). Chrome's own certificate-
  warning interstitial is also not something browser automation can click through. Open
  `https://localhost:5173` once yourself, accept the warning, and it's remembered for that
  browser profile from then on.
- **This machine's Mongo port choice (27018, not 27017) is a workaround for a pre-existing,
  unrelated native `mongod.exe` Windows service, not a permanent convention this project commits
  to.** It's a real, confirmed local collision (see "MongoDB ownership" above), not a
  hypothetical one -- but it's specific to *this* machine's existing installed software, not
  something a teammate's machine or CI will necessarily have. Both services now log their
  resolved Mongo target and current collection document counts loudly on every startup (grep
  logs for `Mongo OK`) specifically so a future mismatch on a different machine -- same failure
  shape, different port numbers -- shows up immediately in the first log lines instead of
  requiring the `netstat`/`tasklist` cross-referencing this session needed to diagnose it the
  first time. If a fresh environment has no such conflict, there's no reason to keep the
  non-default port -- it exists to route around a specific, verified obstacle on this machine,
  not as a rule.

## Verification results (this session)

- Login via `/api/auth/dev-login` created a real `users` document in the shared Mongo instance
  (confirmed by querying the container directly, not just trusting the API response).
- A chat created via FastAPI with a valid Bearer JWT stored the correct `user_id` reference;
  `users` remained completely unwritten by FastAPI throughout (confirmed by inspecting the
  collection before/after).
- FastAPI accepted the valid token, and rejected a request with no token, a tampered token, and
  an expired-but-correctly-signed token -- all three with a clean `401` (see `backend/core/auth.py`).
- SSE streaming (`GET /api/messages/{id}/stream`) still delivered tokens incrementally after the
  JWT-verification dependency was added -- confirmed by timestamping every SSE event; auth is a
  plain FastAPI `Depends` that runs once before the stream starts, not middleware wrapping the
  response body, so it cannot buffer it.
- Grepped both codebases for cross-collection writes: zero matches (see `users_readonly.py`'s
  docstring and the ownership table above).
- **Not verified this session** (needs real Google Cloud Console credentials from the project
  owner -- see "Google OAuth setup"): the actual "Sign in with Google" redirect/callback
  round-trip. Everything downstream of "a user is logged in" was verified via `/dev-login`
  instead, which exercises the identical code path.
- **A real gap was found via live browser testing (not just curl), then fixed**: login itself
  (`devLogin()` from the browser console, a real cross-origin `fetch` from `http://localhost:5173`
  to `https://localhost:7099`) worked end-to-end. But a subsequent **page reload** failed to
  restore the session -- `POST /api/auth/refresh` came back `401` even though the refresh-token
  cookie had just been set. Root cause and fix: see "Known local-dev friction points" above
  (schemeful same-site + `SameSite=Lax`, fixed by serving Vite over https). **Server-side pieces
  of the fix are confirmed live** (both services now start correctly on the matching-scheme
  config, CORS accepts the new origin); **the final click-through confirmation is a manual,
  one-time step for whoever runs this locally** (accepting Vite's self-signed cert in-browser --
  see the same section for exactly why that step specifically can't be scripted).
- **Hardening added, not just documentation**: both services now assert Mongo connectivity at
  startup and log the resolved target + `chats`/`users` document counts (`backend/repositories/
  db.py`'s `init_db()`, `RagAuth.Api/Program.cs`'s startup block) -- a silent split-brain like the
  one this session found by accident would now fail loudly or show an obviously wrong count in
  the very first log lines on both sides, every restart.

## Auth plumbing audit (2026-07-23)

A full pass over the login -> token issuance -> verification -> logout chain, comparing code
against the architecture spec and this README. Two real bugs found and fixed (not just flagged):

- **Logout could silently fail to end the session (high severity, fixed).** `POST /api/auth/
  logout` was `[Authorize]`-protected, but the access token is short-lived (15 min) and
  memory-only -- if it had already expired (very plausible: idle tab, or a fresh page load before
  `/refresh` completes) when the user clicked logout, `[Authorize]` rejected the request with
  `401` *before the action body ever ran*, so the refresh token was never revoked and the cookie
  was never cleared. Fixed: `Logout()` no longer requires `[Authorize]`; `AuthService.
  LogoutAsync` now identifies the session from the refresh cookie itself (reusing
  `FindByRefreshTokenHashAsync`, the same lookup `/refresh` already used) rather than a
  claims-derived userId. Verified live: calling `/logout` with **no** `Authorization` header at
  all, relying purely on the refresh cookie, now returns `204`, clears the cookie, and flips
  `revoked: true` on the matching Mongo document -- confirmed a second `/refresh` with the same
  (now-revoked) cookie correctly gets `401`.
- **Vite port drift (high severity for reliability, fixed).** Nothing enforced that the frontend
  actually runs on `5173`, the exact port both backends hardcode into their CORS allow-lists --
  Vite silently falls back to the next free port if `5173` is taken, and every request to either
  backend then fails with a generic, undiagnosable "Failed to fetch." This happened for real
  mid-session (an orphaned dev server from an earlier run left `5173` occupied). Fixed:
  `vite.config.ts` now sets `server.strictPort: true`, so a port conflict is a loud, immediate
  startup error instead of a silent drift that only surfaces later as a mystery fetch failure.
- **Doc/code disagreement (low severity, noted, not fixed):** `GoogleAuthOptions.cs`'s docstring
  references a comment in `appsettings.Development.json` that doesn't exist there. Misleading
  pointer only, no functional impact -- left as-is rather than inventing content to match it.
- **Confirmed correct, no changes needed:** Google callback path (`Program.cs` vs. this README's
  documented redirect URI) · access token stored in memory only, never `localStorage` · refresh
  cookie flags (`HttpOnly`/`Secure`/`SameSite=Lax`/scoped `Path`) · every chat/message FastAPI
  route requires a valid Bearer token, with missing/expired/tampered tokens all mapping to clean
  `401`s · the SSE stream endpoint's auth check is a plain `Depends` resolved before
  `EventSourceResponse` is constructed, not middleware, so it cannot buffer the stream.
- **Still unverified (unchanged, blocked on real Google credentials):** the actual "Sign in with
  Google" redirect/callback round-trip, and by extension whether `LoginGoogle()`'s relative
  `RedirectUri` resolves correctly in that live flow.
