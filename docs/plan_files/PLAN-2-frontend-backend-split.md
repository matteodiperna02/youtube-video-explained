# Plan: separate frontend and backend (TODO item 2)

Goal: two separate applications in one repository, as in a real software project. The **backend** is a FastAPI service that only speaks JSON under `/api` (plus the CLI, the PocketFlow core and the database). The **frontend** is a React + TypeScript single-page application that talks to the backend **only through `/api`**. The requirements are in [TODO.md](../../TODO.md), item 2. This plan says how to get there.

Decisions taken with the author on 2026-12-18:

- Frontend: **SPA with React + TypeScript + Vite** (not Jinja in a separate service, not only a folder move).
- Style: **Tailwind CSS + shadcn/ui**, a full restyle done with the rewrite (not a port of `app.css`).

## 1. Context: what exists today

| Where | What it does | What changes |
|---|---|---|
| `app/web/main.py` | one FastAPI app: API routers, page router, `/static`, CSRF cookie middleware that also reads language and theme | API only; language and theme move to the frontend |
| `app/web/routes/{auth,analyses,history,system}.py` | JSON API, 23 tests in `tests/test_api.py` | stays; a few endpoints added (section 4) |
| `app/web/routes/pages.py` (467 lines) | 9 Jinja pages, form POSTs with post/redirect/get, HTMX fragments, preferences, settings, avatar upload, report download | removed; every feature becomes a React page over the API |
| `app/web/templates/` (13 files), `templating.py` | Jinja layout, sidebar with the last 8 videos, icons | removed |
| `app/web/static/` | `app.css` (1,838 lines), `app.js` (303 lines), vendored Pico.css and HTMX | removed; replaced by Tailwind + shadcn/ui and React |
| `app/web/i18n.py` (264 lines) | UI texts EN/IT, English text as key; cookies `lang`, `theme`, `sidebar` | UI texts move to the frontend; the error messages the API returns stay in the backend |
| `app/web/errors.py` | JSON errors under `/api`, HTML error pages elsewhere | JSON only |
| `app/utils/render.py`, `app/utils/templates/report.{md,html}.j2` | Markdown / standalone HTML export of a report (API `?format=`, CLI) | stays: it is backend export, not a page |
| `tests/test_pages.py`, `tests/test_account_ui.py` (27 tests) | test the HTML pages | removed; the behaviours they check move to API tests and frontend tests |
| `app/config.py` | `PROJECT_ROOT = parents[1]`, `.env` and relative paths resolved from it | root moves to `backend/`, `.env` stays at the repository root |
| `scripts/start.sh`, `stop.sh` | one command: deps, Docker, MySQL, migrations, uvicorn | also starts the frontend dev server |

What the API **cannot** do today, but the pages do:

1. Daily quota and limits of the home page (`remaining_today`, `daily_analysis_limit`, `max_video_seconds`).
2. Avatar of the current user (`UserOut` has only `id` and `email`); upload, removal and download of the picture.
3. Change password.
4. Download a report as a file (`Content-Disposition`): today `GET /api/history/{id}?format=md` returns the text inline.
5. Error messages in the **interface** language: analysis errors are in the summary language; account errors are English only (the pages translate them with `i18n.py`); no `field` to highlight the wrong form field.

## 2. Decisions

1. **Monorepo with two top folders.** `backend/` (Python, uv) and `frontend/` (Node, npm). Root keeps what belongs to both: `docs/`, `scripts/`, `docker-compose.yml`, `docker/`, `.env.example`, `README.md`, `LICENSE`, `worklog.md`. Files are moved with `git mv`, so `git log --follow` keeps the history.
2. **The Python package name stays `app`.** Only its folder moves (`app/` → `backend/app/`); imports, Alembic revisions and tests do not change. Commands run from `backend/` (`cd backend && uv run ...`).
3. **Same origin, cookies unchanged.** In development Vite (`:5173`) proxies `/api`, `/docs`, `/openapi.json` to FastAPI (`:8000`); in a production-like run FastAPI serves the built `frontend/dist` (setting `FRONTEND_DIST`, off by default). So the session cookie (HttpOnly, SameSite=Lax) and the double-submit CSRF cookie keep working as they are: **no CORS, no tokens in `localStorage`**. Serving the frontend from a separate host (nginx container, CDN) is a Phase 9 choice; it would need `CORS_ORIGINS` and `SameSite` review, noted there.
4. **The API stays at `/api`, not `/api/v1`.** One client, built and deployed with the backend: versioning brings nothing now. The OpenAPI schema is the contract.
5. **Typed client generated from OpenAPI.** `openapi-typescript` generates `src/api/schema.d.ts` from the backend's schema; `openapi-fetch` uses it. A change in a Pydantic model that breaks the frontend breaks `tsc`. The schema is exported without a running server (`python -m app.web.openapi > ../frontend/openapi.json`) and a test checks the committed file is up to date.
6. **Frontend stack.**

   | Need | Choice | Why |
   |---|---|---|
   | Build, dev server | Vite | standard for React SPAs, proxy built in |
   | UI | React 19, TypeScript `strict` | the author's choice |
   | Routing | React Router (library mode) | the 9 pages map to 8 routes; `?next=` and `?q=` in the URL |
   | Server state | TanStack Query | polling of the job (`refetchInterval`), cache of the history, invalidation after analyze / remove |
   | Style | Tailwind CSS v4 + shadcn/ui (Radix), `lucide-react` icons | the author's choice; the current icons are already drawn after Lucide |
   | Forms | react-hook-form + zod (shadcn `Form`) | client checks before the request; server `field` errors shown on the field |
   | Texts | i18next + react-i18next, English text as key (same idea as `i18n.py`) | the Italian dictionary of `i18n.py` is ported, not rewritten |
   | Tests | Vitest + React Testing Library + MSW | no backend, no network |
   | Lint, format | ESLint (typescript-eslint, react-hooks) + Prettier | |

   Exact versions: the latest stable ones on the day of the setup, pinned by `package-lock.json`. Node ≥ 22 (`.nvmrc`, `engines`).
7. **Who owns which text.** Interface texts: the frontend. Error messages returned by the API: the backend, in the language of the request's `Accept-Language` (`it` / `en`, the SPA sends its interface language); the frontend shows `message` and uses `code` and `field` only for logic. One source for every message, no copy of error texts in TypeScript.
8. **Preferences in the browser.** Theme, interface language and collapsed sidebar go to `localStorage`; the first language comes from `navigator.language`. No `POST /preferences`. An inline script in `index.html` applies the theme before React starts, so the page never flashes white in dark mode.
9. **Look.** shadcn/ui with a theme of CSS variables built on the current brand (teal `#0f766e` of the favicon), light and dark. Same information architecture as today (header, collapsible sidebar with "Recent", same pages and flows): this item changes the technology and the look, not the features. Each page is designed before it is written (UX first, premium SaaS feel), using the `ui-ux-pro-max` skill for the design system.
10. **Feature parity is the exit criterion.** Every feature of today's pages (section 5.4) exists in the SPA before the Jinja pages are deleted. Until then both run side by side (`:8000` Jinja, `:5173` React) to compare them.
11. **Not in this item:** the features of TODO items 3-8 (PDF, new loading screen, Analytics, divider, actions on Recent, favicon). The new frontend is built so that they are easy to add later, nothing more.

## 3. Target layout

```
youtube-video-explained/
├── backend/
│   ├── app/                     # unchanged package: cli, core, db, services, utils, web, logs/
│   │   └── web/                 # API only: main.py, deps.py, errors.py, schemas.py, messages.py, openapi.py, routes/
│   ├── tests/
│   ├── experiments/
│   ├── main.py                  # CLI entry point
│   ├── alembic.ini
│   ├── pyproject.toml, uv.lock, .python-version
│   └── data/                    # local stores (git-ignored, moved by hand)
├── frontend/
│   ├── index.html
│   ├── public/                  # favicon
│   ├── src/
│   │   ├── main.tsx, App.tsx, routes.tsx
│   │   ├── api/                 # schema.d.ts (generated), client.ts (openapi-fetch + CSRF + errors), queries.ts
│   │   ├── components/ui/       # shadcn/ui components (generated, then owned)
│   │   ├── components/          # AppShell, Header, Sidebar, UserMenu, VideoCard, ...
│   │   ├── pages/               # Landing, Home, Job, Report, History, Login, Register, Settings, NotFound
│   │   ├── i18n/                # en.json (keys), it.json (ported from i18n.py), report labels
│   │   ├── lib/                 # youtube id parsing, time formatting, preferences
│   │   └── styles/globals.css   # Tailwind, theme variables
│   ├── tests/                   # or *.test.tsx next to the code
│   ├── openapi.json             # exported from the backend, committed
│   ├── package.json, package-lock.json, vite.config.ts, tsconfig*.json, eslint.config.js, components.json
│   └── .nvmrc
├── docs/  scripts/  docker/  docker-compose.yml
├── .env.example                 # still one .env at the root, for docker compose and the backend
└── README.md  LICENSE  worklog.md
```

## 4. Backend changes

### Step 1. Move the Python project into `backend/`

- `git mv app tests experiments main.py alembic.ini pyproject.toml uv.lock .python-version backend/`.
- `backend/app/config.py`: `BACKEND_ROOT = parents[1]` (relative `DATA_DIR`, `LOGS_DIR` resolve from it, so `data/` → `backend/data/`, logs stay in `backend/app/logs/`); `REPO_ROOT = BACKEND_ROOT.parent`; `load_dotenv(REPO_ROOT / ".env")`.
- `alembic.ini`: `script_location = %(here)s/app/db/migrations` still right (relative to `backend/`).
- `.gitignore`: `app/logs/` → `backend/app/logs/`, add `frontend/node_modules/`, `frontend/dist/`.
- Local untracked data moved by hand once: `data/` → `backend/data/`, `app/logs/` → `backend/app/logs/` (written in the worklog for the author).
- `pyproject.toml` (`pythonpath`, `testpaths`), ruff config: still relative, check.
- `scripts/start.sh`, `stop.sh`, `docker/mysql/init`, README commands: `cd backend` where needed.
- **Checkpoint:** `cd backend && uv run pytest` green (SQLite and MySQL), `alembic check` clean, the Jinja site still works from `backend/`.

### Step 2. Complete the API

New and changed endpoints (all under the CSRF dependency like today; all documented in OpenAPI with examples and error responses):

| Method and path | Body / query | Answer | Replaces |
|---|---|---|---|
| `GET /api/auth/me` | | `UserOut` + `avatar_url: str \| null` | avatar in the header |
| `POST /api/auth/login`, `register` | | `UserOut` with `avatar_url` | |
| `GET /api/analyses/quota` | | `{daily_limit, remaining_today, max_video_seconds}` | home page values |
| `GET /api/history/{id}` | `format=json\|md\|html`, new `download=true` | with `download`, `Content-Disposition: attachment; filename="<video>_<lang>.<ext>"` | `/reports/{id}/download` |
| `POST /api/account/password` | `{current_password, new_password}` | `204`; other sessions closed, this one kept (`keep_token`) | `/settings/password` |
| `PUT /api/account/avatar` | multipart `avatar` (≤ `MAX_BYTES`) | `UserOut` | `/settings/avatar` |
| `DELETE /api/account/avatar` | | `UserOut` | `/settings/avatar/remove` |
| `GET /api/account/avatar/{name}` | | WebP, `Cache-Control: private, immutable`, owner only, else `404` | `/avatars/{name}` |

Errors:

- `ErrorDetail` gets `field: str | None` (set from `FieldError.field`), so the SPA marks the right field.
- `AccountError` / `FieldError` get a stable `code` (`invalid_email`, `email_taken`, `password_too_short`, `password_too_long`, `wrong_password`, ...) instead of the single `invalid_account`. Current API clients only read `code` for `invalid_credentials` and `csrf_failed`, which do not change.
- New `app/web/messages.py`: the Italian translations of the account messages, taken from `i18n.py` (the only part of it the backend keeps). `message` follows `Accept-Language` for account and analysis errors, also the job error in `GET /api/analyses/{id}` (today it follows the summary language). Fallback English.
- Validation `422` keeps FastAPI's body; the SPA validates with zod first, so it rarely sees it.

Also:

- `app/web/openapi.py`: `python -m app.web.openapi` prints the schema without starting the server (builds the app with a fake backend).
- Tests in `tests/test_api.py` (or a new `tests/test_api_account.py`) for every new endpoint and error: quota, download headers, password change (wrong current, mismatch is client-side, other sessions closed), avatar upload / wrong type / too large / remove / owner-only download, `Accept-Language` messages, `field` in errors, schema export up to date with `frontend/openapi.json`. The cases of `test_pages.py` and `test_account_ui.py` that check backend behaviour (CSRF on forms, safe `next`, avatar privacy) are rewritten here.
- **Checkpoint:** all tests green, the Jinja pages still there and working.

### Step 3 (end of the work). Remove the Jinja pages

Only after the parity check (step 9):

- Delete `routes/pages.py`, `templating.py`, `templates/`, `static/`, the page parts of `i18n.py` and `errors.py` (HTML error pages, `error_page`), the `lang`/`theme` code in the middleware, `tests/test_pages.py`, `tests/test_account_ui.py`. Keep the CSRF cookie middleware.
- `create_app`: if `settings.frontend_dist` is set and exists, mount it: static files, and every `GET` outside `/api`, `/docs`, `/openapi.json` answers `index.html` (client-side routes). Otherwise `GET /` returns a short JSON pointing to `/docs`. Unknown `/api/...` paths stay JSON `404`.
- Dependencies no longer needed by the backend: `python-multipart` stays (avatar upload); `jinja2` stays (report export).
- **Checkpoint:** backend tests green, `grep -r "templates\|htmx\|pico" backend/app` finds only the report export.

## 5. Frontend

### Step 4. Scaffold

- `npm create vite@latest frontend -- --template react-ts`; TypeScript `strict`, path alias `@/`.
- Tailwind v4 (`@tailwindcss/vite`), `npx shadcn@latest init`, theme variables (brand teal, neutrals, `destructive`, radius), dark mode with the `.dark` class on `<html>`.
- ESLint + Prettier, Vitest + Testing Library + MSW, scripts: `dev`, `build`, `preview`, `lint`, `format`, `typecheck`, `test`, `gen:api`.
- `vite.config.ts`: proxy `/api`, `/docs`, `/openapi.json` → `http://127.0.0.1:8000`.
- `index.html`: favicon (the current SVG), inline theme script (decision 8), `<html lang>`.

### Step 5. Foundations

- **API client** (`src/api/client.ts`): `openapi-fetch` with the generated types; `credentials: "same-origin"`; a middleware that reads the `csrftoken` cookie and sets `X-CSRF-Token` on unsafe methods (if the cookie is missing: `GET /api/auth/csrf` first) and sends `Accept-Language`; errors turned into one `ApiError {status, code, message, field}`; `401` → clears the user query and redirects to `/login?next=<current path>`.
- **Queries** (`src/api/queries.ts`): `useMe`, `useQuota`, `useHistory(search, limit)`, `useReport(id)`, `useJob(id)` (polls every 2 s while `queued`/`running`, stops on `done`/`error`), mutations `login`, `register`, `logout`, `analyze`, `forgetReport`, `changePassword`, `uploadAvatar`, `removeAvatar` with the right invalidations (sidebar "Recent" = `useHistory(limit 8)`).
- **Routing and guards:** public routes (`/` landing when logged out, `/login`, `/register`), private routes (home, `/jobs/:id`, `/reports/:id`, `/history`, `/settings`) behind a `RequireAuth` that waits for `useMe` and redirects with a safe `next` (same rule as `safe_next`). Unknown routes → `NotFound`. A route error boundary shows a friendly page, never a stack.
- **i18n:** `en.json` / `it.json` from `i18n.py` (a one-off script converts the dictionary), report labels (`LABELS` of `render.py`, chosen by the **summary** language as today) in `src/i18n/report.ts`. Interpolation `{language}` → `{{language}}`.
- **Preferences:** a small `usePreferences` hook (theme `light|dark|system`, language, sidebar), `localStorage`, applied to `<html>`.
- **Formatting:** dates in the browser's time zone (`Intl.DateTimeFormat`), durations `h:mm:ss` like `format_timestamp`, YouTube id parsing for the home preview (same patterns as `app/utils/youtube.py`, tested on the same cases).

### Step 6. App shell

- Header: brand; logged out: theme toggle, language switch, "Log in", "Sign up"; logged in: user menu (avatar or initial, email, Settings, dark mode switch, language EN/IT, Log out) with shadcn `DropdownMenu`.
- Sidebar: "New analysis", "History", "Recent" (last 8), collapse to an icon rail on desktop (remembered), drawer (`Sheet`) on phones with backdrop and `Esc`, current page highlighted.
- Footer: the AI disclaimer, link to the API docs.
- Skip link, focus management on route change, `document.title` per page, `aria-current`.

### Step 7. Pages

Each page: design first (layout, states: loading with skeletons, empty, error), then code, then tests.

| Route | Page | Must do (parity with today) |
|---|---|---|
| `/` (guest) | Landing | product presentation, daily limit, sign up / log in |
| `/` (user) | Home | link field with live recognition and thumbnail preview; summary language (default: interface language); `remaining_today` of `daily_limit`, max video hours; welcome after sign up (`?welcome=1`); errors `422` / `429` on the field; busy button; answer `200` (cache) → report, `202` → job page |
| `/jobs/:id` | Job | thumbnail, link, summary language; real states only: queued → running → ready, no invented percentages; elapsed time from `created_at`; polling; `aria-live`; on `done` → report (replace history entry); on `error` the message, "Try again" (same link and language), "Analyze another video"; "you can leave this page" + link to history |
| `/reports/:id` | Report | title, channel, duration, language badge, "Watch on YouTube"; copy as Markdown (`format=md`); download Markdown / JSON (`download=true`); "Summary in the other language" (analyze with the other language); player as a thumbnail facade, YouTube loads only on click; timestamps start the player there; contents list that follows the scroll; notices for automatic subtitles and low speech; TL;DR, key points, sections, conclusions, description; model and prompt version; "Remove from history" with a confirmation dialog → history with a "removed" toast. Summary texts in the summary language (`lang` attribute), tools in the interface language |
| `/history` | History | search while typing (300 ms debounce) kept in `?q=`; list with thumbnail, title, channel, length, language, local date; empty states (no videos / no match) |
| `/login` | Login | email, password with show/hide; `next`; `401` message |
| `/register` | Register | email, password, confirmation (checked in the browser), server `field` errors; logs in and goes to `/?welcome=1` |
| `/settings` | Settings | profile picture: upload on choose, preview, remove, size and type errors; change password with field errors and success toast; theme and language |
| `*` | Not found | link home |

### Step 8. Frontend tests

- Vitest + Testing Library + MSW handlers built on the generated types:
  - client: CSRF header on POST/PUT/DELETE, `Accept-Language`, `ApiError` mapping, `401` redirect with `next`;
  - guards and safe `next` (`//evil.example`, `https://...` refused);
  - home: link recognition, `200` → report, `202` → job, `429` message;
  - job: polling stops on `done` and navigates, error state with retry;
  - report: renders every section, timestamp click, remove flow;
  - history: debounce and `?q=`;
  - register and settings: field errors on the right field;
  - i18n: `it.json` has every key of `en.json` (test fails on a missing translation);
  - YouTube id parsing: same cases as `tests/test_utils.py`.
- `npm run typecheck`, `lint`, `test`, `build` all green.
- End-to-end with Playwright against the real backend stays in Phase 8 (roadmap 8.4), not here.

### Step 9. Parity check

Both frontends on at the same time (Jinja on `:8000`, React on `:5173`, same database). For every row of the table in step 7: same result, in light and dark theme, Italian and English, desktop and phone width; keyboard only; no console errors. No paid analysis: use videos already in the cache (the author runs new analyses at the end). Only then step 3.

## 6. Scripts and documentation

### Step 10. Scripts

- `scripts/start.sh`: as today (uv sync in `backend/`, `.env`, Docker, MySQL, migrations), plus `npm ci` in `frontend/` when `node_modules` is missing or older than `package-lock.json`, then uvicorn (`:8000`) and `npm run dev` (`:5173`) together; Ctrl+C stops both (trap); the browser opens `:5173`. Option `--prod`: `npm run build` and uvicorn with `FRONTEND_DIST=frontend/dist`, one port.
- `scripts/stop.sh`: unchanged behaviour (MySQL).
- `.env.example`: `FRONTEND_DIST` (empty by default) with a comment.

### Step 11. Documentation

- `README.md`: layout, quick start (`scripts/start.sh`), backend and frontend commands, links.
- `docs/architecture.md`: layer diagram with the SPA as a separate client, folder tree (`backend/`, `frontend/`), sequence 2.2 (web analysis) through the SPA, development proxy and production serving, who owns texts.
- `docs/design.md`, `docs/database.md`: paths `app/...` → `backend/app/...` where they are written as paths.
- `worklog.md`: one section for this item (what was done, decisions, differences from the plan, checks, what is left to the author). No new pages in `docs/phases/` (pre-Phase 8 work goes in the worklog).
- `TODO.md`: item 2 ticked, link to this plan; note for items 3-7 that they now land in `frontend/`.

## 7. Order of work and checkpoints

| # | Step | Done when |
|---|---|---|
| 1 | Move Python into `backend/` | all backend tests green, Jinja site works, `alembic check` clean |
| 2 | Complete the API | new API tests green, schema exported, Jinja site still works |
| 4-5 | Frontend scaffold and foundations | `typecheck`, `lint`, `test`, `build` green; login works through the proxy |
| 6 | App shell | header, sidebar, themes, languages on every width |
| 7-8 | Pages and their tests, one page at a time | each page's tests green |
| 9 | Parity check | every row of the step 7 table checked |
| 3 | Remove the Jinja pages, serve `dist` | backend tests green, `--prod` run works on one port |
| 10-11 | Scripts, docs, worklog, TODO | updated |

The repository works at the end of every step: nothing is deleted before its replacement exists.

## 8. Risks and how they are handled

| Risk | Handling |
|---|---|
| Moving files breaks paths (`.env`, `DATA_DIR`, logs, Alembic, scripts) | step 1 alone, with its own checkpoint; `BACKEND_ROOT` / `REPO_ROOT` in one place |
| Features lost in the rewrite (many small ones live in `app.js`) | parity table (step 7) is the checklist; Jinja kept until step 9 |
| Pages no longer work without JavaScript | accepted with the SPA choice; noted in the docs |
| The frontend drifts from the API | generated types + test that `openapi.json` is current; `tsc` fails on a breaking change |
| CSRF or cookies break with two dev servers | same origin through the Vite proxy; client tests on the header; manual check of login/logout/analyze |
| Flash of the wrong theme at load | inline script in `index.html` before the bundle |
| Error texts duplicated in two languages and two codebases | backend owns error messages (`Accept-Language`), frontend owns interface texts; i18n key test |
| Restyle and rewrite at once make the work long | one page at a time, each finished (design, code, tests) before the next; the shell first |
| Bundle size | route-level code splitting (`lazy`), shadcn components copied only when used; check `vite build` output |
| Node not installed on the author's other machines | `start.sh` checks `node`/`npm` and the version, with a clear message |

## 9. Out of scope

- TODO items 3-8: PDF, new loading screen, Analytics page, divider above "Recent", actions on "Recent", favicon. The SPA makes them easier; they are separate plans.
- Separate hosting of the frontend, Dockerfiles, CORS (Phase 9).
- Playwright end-to-end tests, CI (Phase 8).
- New API features beyond parity with today's pages.

## 10. Check left to the author

No paid calls during the work (OpenAI budget). At the end the author:

1. Runs `scripts/start.sh`, signs up, analyzes one short and one long video from the new interface, then one already in the cache.
2. Goes through every page in Italian and English, light and dark, on desktop and phone width.
3. Runs `scripts/start.sh --prod` and checks the same site on a single port.
