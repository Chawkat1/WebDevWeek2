# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this
repository. It covers the whole application: all three services and the standing rules for
working in this repo. `rag_setup/CLAUDE.md` is a separate, narrower file scoped specifically to
the RAG ingestion pipeline (parsing/chunking/embedding documents offline) — read that one too if
the task touches `rag_setup/`.

## What this project is

ControlChat: a full-stack RAG chatbot that answers questions against a CIS Controls v8 document
corpus, with citation-backed answers, a feedback pipeline, regeneration/version history, and a
first-run guided tour. Three independent services, one shared MongoDB with strict per-collection
ownership:

- **`backend/`** — FastAPI + MongoDB. Chat, RAG retrieval (Weaviate + a ColBERT reranker),
  streaming answers (SSE), feedback, regeneration/version history. Owns the `chats` collection
  exclusively. Python deps live in `rag_setup/pyproject.toml` + `rag_setup/uv.lock` — backend has
  no manifest of its own, it runs inside rag_setup's uv-managed environment:
  `uv run --no-sync uvicorn backend.main:app --reload --app-dir ..`, invoked from `rag_setup/`.
- **`my-project/`** — React + Vite + TypeScript + Tailwind + shadcn/ui frontend.
- **`auth-service/`** — separate .NET Web API (ASP.NET Core). Real Google OAuth2, issues JWT
  access tokens (HS256, 15 min) and opaque refresh tokens (30 days, HttpOnly/Secure/SameSite=Lax
  cookie). Owns the `users` collection exclusively — FastAPI has read-only access to it, .NET has
  no access to `chats` at all. A `/api/auth/dev-login` endpoint exists for curl/testing without
  real Google credentials (404s outside Development).

GitHub repo: `Chawkat1/WebDevWeek2` (public), default branch `main`. Active work happens on the
`FrontEnd` branch; as of this writing `main` still only has the initial commit — no PR has been
opened yet, which is a real outstanding gap against the project's delivery checklist.

## How to run everything locally

See the root `README.md`'s "Running locally" section for the exact commands and env vars — it is
kept up to date and is the source of truth for setup steps. Summary: Mongo via Docker (a
non-default port, 27018, to route around a pre-existing native Mongo install — see README for
why), FastAPI from `rag_setup/` via `uv run`, the .NET service via `dotnet run`, the frontend via
`npm run dev`. A few things worth knowing that aren't always obvious from the commands alone:

- **`--reload` is unreliable** for the FastAPI process — if a backend change doesn't seem to take
  effect (especially after renaming/moving files), kill the `uvicorn`/`uv` processes and restart
  clean rather than trusting the reloader.
- Same caution applies to the Vite dev server after renaming/moving frontend files while it's
  running — its HMR module graph can go stale and produce a blank white screen; a full stop/start
  fixes it.
- The Claude-in-Chrome browser extension has been disconnected for most of this project's
  sessions so far — don't assume live browser verification is available; ask the user to check
  the browser/console themselves when it matters, and say explicitly when something is untested
  in-browser rather than claiming it works.
- Gemini's free-tier daily quota (20 requests/day) is easy to exhaust through normal testing — a
  Gemini-model request failing with 503/429 is very likely quota/rate-limiting, not a code bug.
  Switch to the `qwen` model (local via Ollama, no quota) to keep verifying without waiting a day.

## Standing rules for this repo

- **Auth/login/OAuth/session logic is off-limits** unless a task explicitly says otherwise — it's
  fully working and confirmed (real Google OAuth, session persistence, logout all tested live).
  Don't touch it as a side effect of unrelated work.
- When work is split into ordered stages/features, **stop after each one and wait for explicit
  confirmation** before starting the next.
- For each stage/feature, report: files created/modified, how to test it manually, and any new
  endpoints/env vars/secrets.
- Only commit when explicitly asked. Only push when explicitly asked — and even then, confirm
  scope carefully; this user draws a hard line between "commit/clean the branch" and "push it,"
  treating them as separate authorizations.
- Match the literal scope of a cleanup/refactor instruction carefully before executing it broadly
  — e.g. a blanket "ignore every .md file" instruction still needed a manual carve-out for this
  file and for README.md files in subfolders. When an instruction is a blanket rule but the repo
  has known exceptions, surface them before acting rather than executing literally.
- When generating a Word document deliverable, match established templates exactly (fonts, colors,
  heading sizes, table styles) rather than approximating — check with python-docx what an existing
  reference document actually uses before building a new one from scratch.

## What's been built (all confirmed working by the user)

1. **Inline citations** — raw chunk-id markers in answer text remapped to the Sources panel's
   sequential 1-5 numbering, clickable to scroll-to/highlight the matching source card. Sources
   persist to MongoDB (`SourceDoc` on `MessageDoc`) so they survive a reload, not just live in the
   SSE stream.
2. **Feedback pipeline** — thumbs up/down under each assistant message; thumbs-down opens a modal
   requiring a reason chip (+ optional comment), thumbs-up submits instantly. Dedicated
   `message_feedback` Mongo collection, upsert-by-message-id. Endpoint:
   `POST /api/messages/{id}/feedback`.
3. **Regeneration version history** — regenerating an assistant message archives the outgoing
   answer into a `versions` array (oldest first) instead of overwriting it; the message's own
   top-level `content`/`sources`/`status` is always the *current* answer. ◀ N/M ▶ cycling control.
   Only a `status: "complete"` prior answer gets archived — a failed attempt (e.g. a transient
   Gemini 503) is discarded rather than occupying a version slot. This guard exists on both the
   backend (`chat_repository.py`'s `reset_message_for_regeneration`) and the frontend's optimistic
   local archiving (`useChat.ts`'s `regenerateMessage`) — keep both in sync if this logic changes.
4. **First-run guided tour** — spotlight tour, `localStorage["onboardingTour"]`-gated, one flag
   per step (sidebar, composer, citation, feedback). Sidebar+composer show once at page load
   (sidebar skipped on mobile — off-canvas there until the hamburger menu opens). Citation/feedback
   spotlights wait for `[data-citation-marker]` / `[data-feedback-marker]` to actually appear in
   the DOM. See `my-project/src/features/onboarding/`.
5. **Collapsible sources accordion** — `SourcePanel.tsx` uses a native `<details>`/`<summary>`
   element, collapsed by default, showing "Sources (N)". Clicking an inline citation force-opens
   it (`panel.open = true`) via plain DOM traversal before scrolling/highlighting, since a closed
   `<details>` hides its content and `scrollIntoView` on a hidden element is a no-op.

No backend/DB changes were needed for the guided tour or the accordion — both are client-side only.

## Real bugs hit and fixed (worth knowing before touching related code again)

- `display: contents` on a wrapper div makes `getBoundingClientRect()` return a zero-size rect —
  broke the onboarding tour's spotlight targeting for the feedback buttons. Fixed by putting the
  `data-feedback-marker` attribute on `FeedbackButtons`'s real root div instead of a wrapper.
- Renaming/moving frontend files while Vite's dev server was still running left its HMR module
  graph stale, causing a white-screen crash on reload. Fixed by fully killing and restarting both
  the `npm run dev` and `vite` processes.
- A failed regeneration attempt (transient Gemini 503/429) was being archived into version history
  as a blank, useless entry. Fixed by only archiving a prior answer if its status was `"complete"`.

## DevSecOps CI/CD pipeline — in progress, staged, stop after each stage

Explicitly scoped as infrastructure only — not touching auth/chat/RAG/citation/feedback
application logic. Building in 4 stages, stopping for confirmation after each.

Decisions already made with the user (don't re-litigate):
- SAST: **CodeQL** (native GitHub, free on this public repo, zero secrets).
- SCA: GitHub's native **`dependency-review-action`** (zero secrets, purpose-built for "fail PR on
  new Critical/High from a dependency change").
- Staging environment does not exist yet — Stage 3 (DAST/ZAP) is being built as a
  `workflow_dispatch`-triggered workflow (manual target URL) rather than wired to a real deploy
  event.

Status: **Stage 1 (CodeQL) is built and pushed** (`.github/workflows/codeql.yml` +
`.github/codeql/codeql-config.yml`, scoped to `backend/` and `my-project/src/` only). The user
still needs to check one thing in the GitHub UI: **Settings → Code security and analysis → Code
scanning → the pull-request check-failure threshold**, since CodeQL's native severity axis is
error/warning/note, not literally "Critical/High" — that repo setting (not YAML) is what makes it
actually block a PR. Also needs "CodeQL" added as a required status check under branch protection
for `main`. **Stage 2 (SCA), Stage 3 (DAST), Stage 4 (wire together + README) — not started.**

After Stage 4: remind the user that automated scanners don't catch business-logic flaws
(auth/authorization bypass, IDOR on chat history endpoints, etc.) and those need manual testing
separately — the user asked for this reminder up front.

## Deliverables context (this is a graded internship/bootcamp project)

The brief (see `tasks.txt`, gitignored but present locally — do not delete it) required, due
Friday 24th of July: a public GitHub repo with a self-reviewed PR against `main`; a working full
happy-path app; an AI customization artifact checked into the repo (this file and
`rag_setup/CLAUDE.md` both fill this role — **never gitignore or delete either one**); a README
with under-5-minute setup steps (done, see README.md's "Running locally"); a final written report
(objectives, tech stack, AI/RAG integration, AI tooling used, challenges, lessons, business value)
— `Frontend_Engineering_Report.docx` (gitignored, local only, generated via python-docx to match
an existing report's exact template) covers the frontend and backend-architecture side, deliberately
excluding RAG internals, which belong in a separate report; a 3-slide deck (`slides.md`, gitignored,
local only); and a 5-minute live demo. One known gap: no PR has been opened against `main` yet.

## Repo hygiene notes

`.gitignore` blanket-ignores `*.txt` and `*.md` except for any file literally named `README.md`
(any folder) and any file literally named `CLAUDE.md` (any folder, via `!**/CLAUDE.md`) — this is
intentional: scratch notes, planning dumps, and writeup artifacts (slides, reports) stay on disk
for local continuity between sessions but are never pushed, while setup docs and AI-tooling
artifacts always are. Before broadening or narrowing that ignore rule, re-check this section —
it was deliberately scoped after finding that a naive "ignore every .md file" instruction would
have also hidden this file and the README files.
