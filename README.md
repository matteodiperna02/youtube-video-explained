# YouTube-video-explained

Turn any YouTube video into a clear, structured report: a short overview, the key points, sections with clickable timestamps and the conclusions, in Italian or English. Paste a link in the web app (or use the command line), follow the analysis live, and find every report again in your history.

Built step by step with [PocketFlow](https://github.com/The-Pocket/PocketFlow) (LLM workflows), Python, FastAPI and MySQL on the backend, and React + TypeScript on the frontend. Every phase, from requirements to deploy, is documented in this repository.

> **Status:** Phase 7 implemented, then the frontend and backend split and the TODO items 1-8: a React + TypeScript single-page app ([`frontend/`](frontend/)) on top of a FastAPI JSON API ([`backend/`](backend/)), MySQL 8, accounts, per-user history, projects, PDF export, live analysis progress, a personal Analytics page and a log of every LLM call. 346 backend tests, 95 frontend tests and a browser test, run by GitHub Actions on every push (coverage 97% backend, 91% frontend); a screenshot tour in [docs/demo.md](docs/demo.md). Real-video checks are pending (the checklists are in `TODO.md`, kept out of git). Phase 8 (tests and CI) is done. Next: user roles and the admin area (TODO items 9-11), questions on a report with its sources (TODO 14), deploy and release. Full table: [Phases](#phases).

## Contents

1. [Demo](#demo)
2. [Features](#features)
3. [How it works](#how-it-works)
4. [Tech stack](#tech-stack)
5. [Quick start](#quick-start)
6. [Configuration](#configuration)
7. [Using the web app](#using-the-web-app)
8. [Command line](#command-line)
9. [Web API](#web-api)
10. [Development](#development)
11. [Database](#database)
12. [Analysis log](#analysis-log)
13. [Repository layout](#repository-layout)
14. [Documentation](#documentation)
15. [Phases](#phases)
16. [Troubleshooting](#troubleshooting)
17. [License](#license)

## Demo

Paste a link, follow the analysis, read the report. The complete tour, with a screenshot for every step (sign up, errors, downloads and PDF, history, projects, settings, dark theme, phone), is in **[docs/demo.md](docs/demo.md)**.

| | |
| --- | --- |
| ![Home page: a YouTube link pasted, the video recognized, the summary language](docs/images/demo/03-new-analysis.png) | ![Analysis page: the real stages with their times, a long video summarized in parts](docs/images/demo/04-analysis-progress.png) |
| **1. Paste a link.** The video is recognized as you type; choose the summary language. | **2. Follow the analysis.** The real stages with their times; long videos are summarized in parts. |
| ![Report page: summary, actions and the video player with the table of contents](docs/images/demo/06-report.png) | ![Sections of the report, each with a timestamp that plays the video from that moment](docs/images/demo/07-report-sections.png) |
| **3. Read the report.** Summary, key points and conclusions; copy it, download it (PDF, Markdown, JSON), or get it in the other language. | **4. Jump to any moment.** Each section has a timestamp that plays the video from there. |
| ![Sidebar: rename, move to a project or delete a video](docs/images/demo/12-move-to-project.png) | ![Analytics: spending, hours of video, savings of the cache and analyses per day](docs/images/demo/15-analytics.png) |
| **5. Organize.** Rename videos, group them in projects, delete them, search the history. | **6. Analytics.** What your analyses did and cost: spending, hours of video, savings of the cache, analyses per day. |

Screenshots from the real app with a demo account: the report shown is a real one made by the app; the other videos and the numbers are sample data.

## Features

**Reports**
- Any single-video link: `watch`, `youtu.be`, `shorts`, `live`, `embed`, mobile links, or the bare 11-character id. Playlists and channels are refused with a clear message.
- Report with video data (title, channel, length, date, description, thumbnail) and a summary: TL;DR, key points, sections with real timestamps, conclusions.
- Summary in Italian or English, whatever the language of the video.
- Videos up to 3 hours (`MAX_VIDEO_SECONDS`). Long videos are split into chunks and summarized in parallel (Map-Reduce): a 3-hour transcript takes about 30 seconds and $0.08.
- Cache: a video is processed once per language and prompt version. Asking again, from any account, gives the saved report at no cost.
- Export as PDF, Markdown, standalone HTML or JSON.

**Web app**
- Sign up and log in with email and password; profile picture; password change.
- Home page with a preview of the recognized video while you type, the summary language and how many new analyses you have left today.
- Live progress of the analysis, as it really goes: video details, transcript, summary (for long videos, "part 3 of 8"), saving, each with its time; on errors, the step where it stopped and "Try again".
- Report page with an embedded player that loads YouTube only when you click: every timestamp jumps to that moment. Table of contents that follows your reading, copy, download, the same video in the other language.
- History with search by name; remove a report from your history.
- Rename a video for yourself (pencil), delete it (trash), group videos in **projects** (folder), from the sidebar; each project has its own page.
- **Analytics** page with your own numbers for the last 7, 30 or 90 days or for all time: videos analyzed, real spending, hours of video summarized, money saved by the cache, average time and cost, tokens, analyses per day (new, from the cache, failed), failures by reason, summary languages.
- Light, dark or system theme; English or Italian interface; collapsible sidebar with your projects and recent videos; works on phones.

**Limits and safety**
- At most `DAILY_ANALYSIS_LIMIT` new analyses per user in 24 hours (reports from the cache are free) and `MAX_CONCURRENT_JOBS` analyses at the same time on the server.
- Passwords hashed with Argon2; session tokens stored only as SHA-256 hashes; HttpOnly session cookie and CSRF protection on every write.
- One transcript request to YouTube per video: the transcript is saved and reused.
- Every edge case (private video, no subtitles, too long, YouTube blocking, failed summary…) has an understandable message in both languages, never a traceback.

**For the author**
- A log of every analysis and every LLM call: model, times, tokens, real cost (failed and retried calls included), prompts and responses. Read it from the command line or as one Markdown file per analysis.

## How it works

```mermaid
flowchart LR
    browser["Web app<br/>(React, frontend/)"] -- "JSON over /api" --> api["FastAPI<br/>backend/app/web"]
    cli["CLI<br/>backend/main.py"] --> services
    api --> services["Services<br/>analysis, accounts, jobs"]
    services --> flow["PocketFlow flow<br/>backend/app/core"]
    flow --> yt[(YouTube)]
    flow --> openai[(OpenAI)]
    services --> db[(MySQL 8)]
```

1. The web app sends the link and the language to `POST /api/analyses`. If the report is already cached it comes back at once; otherwise the API creates a **job** and answers right away.
2. A background worker runs the PocketFlow flow: check the link → cache → metadata → transcript (saved) → one LLM call for short videos, or Map-Reduce for long ones → report saved and added to the user's history.
3. The web app polls the job every 2 seconds and opens the report when it is ready.

The CLI calls the same services directly. Details: [docs/architecture.md](docs/architecture.md) (layers, sequences, how frontend and backend work together) and [docs/design.md](docs/design.md) (the flow and its nodes).

## Tech stack

| Part | Technologies |
| --- | --- |
| LLM workflow | PocketFlow, OpenAI Responses API (default model `gpt-5.4-mini`) with structured outputs (Pydantic) |
| YouTube | `youtube-transcript-api` for transcripts; oEmbed for metadata |
| Backend | Python 3.12 (managed by [uv](https://docs.astral.sh/uv/)), FastAPI, Uvicorn, SQLAlchemy 2, Alembic, PyMySQL, Argon2, Pillow, Jinja2 (report exports), fpdf2 with the Geist fonts (PDF export) |
| Database | MySQL 8.4 in Docker; without it, files (CLI only); SQLite in the tests |
| Frontend | React 19, TypeScript 5.9 (strict), Vite 8, Tailwind CSS v4, shadcn/ui, React Router, TanStack Query, `openapi-fetch` + `openapi-typescript`, i18next, react-hook-form + zod, sonner, lucide-react |
| Tests and quality | pytest, pytest-cov, Playwright (browser test), ruff; Vitest with v8 coverage, Testing Library, MSW, oxlint, Prettier; pre-commit; GitHub Actions |

## Quick start

**Requirements:** [uv](https://docs.astral.sh/uv/) (it installs Python 3.12), [Node.js](https://nodejs.org/) 22 or newer, [Docker Desktop](https://www.docker.com/products/docker-desktop/) for MySQL, and an [OpenAI API key](https://platform.openai.com/api-keys). macOS or Linux (the scripts are bash).

```bash
git clone <this repository> && cd youtube-video-explained
cp .env.example .env        # set OPENAI_API_KEY, MYSQL_ROOT_PASSWORD, MYSQL_PASSWORD
                            # (and the same password inside DATABASE_URL and TEST_DATABASE_URL)
scripts/start.sh            # opens http://127.0.0.1:5173/
```

`scripts/start.sh` does everything in order: `uv sync` (backend), `npm ci` (frontend, only when needed), starts Docker and MySQL, waits until MySQL is healthy, applies the migrations, then runs the API on port 8000 and the Vite dev server on port 5173, and opens the browser. If `.env` is missing it creates it from `.env.example` and stops, so you can fill it in.

| Command | What it does |
| --- | --- |
| `scripts/start.sh` | Development: API with auto-reload on `:8000` + Vite on `:5173`. Open http://127.0.0.1:5173/. Ctrl+C stops both servers. |
| `scripts/start.sh --prod` | Builds the frontend once; the API serves it on one port: http://127.0.0.1:8000/. |
| `scripts/start.sh --port 8765` | API on another port (Vite forwards to it). |
| `scripts/start.sh --no-browser` | Does not open the browser. |
| `scripts/stop.sh` | Stops the API, Vite and MySQL. The data are kept. |
| `scripts/stop.sh --wipe` | Also deletes the MySQL data (asks first). |

MySQL keeps running after Ctrl+C, so the next start is fast. API documentation (Swagger UI) is at http://127.0.0.1:5173/docs in development, or `/docs` on the API port.

## Configuration

All settings live in one `.env` file at the repository root, read by Docker Compose and by the backend. [`.env.example`](.env.example) lists them with comments. Relative paths start from `backend/`.

| Variable | Default | Meaning |
| --- | --- | --- |
| `OPENAI_API_KEY` | — | Required for new analyses. Without it the pages work, but new analyses fail. |
| `LLM_MODEL` | `gpt-5.4-mini` | OpenAI model. Costs are computed for `gpt-5.4-mini`, `gpt-5.4-nano`, `gpt-5.4`, `gpt-5.5`. |
| `LLM_REASONING_EFFORT` | `low` | `none`, `low`, `medium`, `high` (reasoning models only). |
| `MAX_VIDEO_SECONDS` | `10800` | Longest video accepted (3 hours). |
| `DATA_DIR` | `data` | Transcripts and reports when there is no database; profile pictures. |
| `CHUNK_MAX_TOKENS` | `6000` | Size of a chunk in Map-Reduce (about 28 minutes of speech). |
| `CHUNK_OVERLAP_SECONDS` | `30` | Overlap between chunks. |
| `MAP_CONCURRENCY` | `4` | Chunks summarized in parallel (`1` = one at a time). |
| `MYSQL_ROOT_PASSWORD`, `MYSQL_PASSWORD` | `change-me…` | MySQL passwords used by Docker Compose. Change them. |
| `MYSQL_DATABASE`, `MYSQL_USER`, `MYSQL_TEST_DATABASE`, `MYSQL_PORT` | `yve`, `yve_app`, `yve_test`, `3306` | MySQL database, user, test database and port (bound to `127.0.0.1` only). |
| `DATABASE_URL` | MySQL `yve` | Without it the app uses files and has no accounts (CLI only). |
| `TEST_DATABASE_URL` | MySQL `yve_test` | Optional: the database tests also run on MySQL (they always run on SQLite). |
| `SESSION_DAYS` | `30` | How long a login lasts. |
| `FRONTEND_DIST` | empty | Built frontend for the API to serve on one port (`start.sh --prod` sets it). Empty: the API serves only `/api` and `/docs`. |
| `PDF_FALLBACK_FONT` | empty | Font file for the scripts the PDF font (Geist) lacks, such as Japanese. Empty: macOS Arial Unicode or Linux Noto CJK / DejaVu if present; otherwise those characters are left out. |
| `DAILY_ANALYSIS_LIMIT` | `20` | New analyses per user in 24 hours. |
| `MAX_CONCURRENT_JOBS` | `2` | Analyses running at the same time. |
| `COOKIE_SECURE` | `false` | Set to `true` behind HTTPS: cookies are then sent only over HTTPS. |
| `LLM_LOG` | `true` | Log every analysis and LLM call. |
| `LLM_LOG_PAYLOADS` | `true` | Also keep prompts and responses (they contain the whole transcript). |
| `LLM_LOG_PAYLOAD_DAYS` | `30` | Prompts, responses and Markdown log files older than this are deleted. The numbers are kept. |
| `LOGS_DIR` | `app/logs` | Folder of the Markdown log files (ignored by git). |

Never commit `.env`: it is ignored by git.

## Using the web app

1. Open http://127.0.0.1:5173/ (or the `--prod` address) and **sign up** with an email and a password of 8 to 128 characters.
2. On the **home page**, paste a YouTube link. The video preview appears as soon as the link is recognized. Choose the summary language and press **Analyze**.
3. A cached video opens at once. A new one opens the **analysis page**: the title of the video, the stages it really goes through with their times (for long videos, how many parts are summarized out of how many), usually 10 to 60 seconds. On an error you see where it stopped and why, and **Try again**.
4. On the **report page**, click a timestamp to play the video from that moment. Use the table of contents, copy the report, download it (PDF, Markdown, JSON), or open it in the other language.
5. **History** lists every video you analyzed, newest first, with search by name. Removing a report from your history does not delete it for others.
6. In the sidebar, point at a recent video for three icons: the **pencil** renames it in place (Enter saves, Escape cancels; an empty name brings back the YouTube title), the **folder** moves it to a project or makes a new one, the **trash** deletes it from your history after a confirmation. The name is only yours: the report and its downloads keep the title of the video. **Projects** are folders: create one with **+**, open it to see its videos, rename or delete it (its videos stay in your history). On phones the icons are always visible.
7. **Analytics** (sidebar) shows what your analyses did and cost: choose the period (7, 30, 90 days or all), point at a column of the chart for that day, or open it as a table. The numbers come from the analysis log, so they start with your first logged analysis; only you see them.
8. **Settings**: profile picture (PNG, JPEG, WebP or GIF, at most 5 MB), password, theme and language. The theme, the language and the sidebar state are saved in the browser.

## Command line

Run from `backend/`. Reports are written to `backend/output/` by default.

```bash
cd backend
uv run python main.py register --email you@example.com     # create an account (asks for the password)
uv run python main.py login --email you@example.com        # the session lasts SESSION_DAYS days
uv run python main.py whoami
uv run python main.py analyze --url <youtube-url> --lang it --format md   # md, html, json or pdf; --out <file>
uv run python main.py history [--search <text>] [--limit N]
uv run python main.py show <id>                             # reopen a saved report, no new LLM calls
uv run python main.py forget <id>                           # remove it from your history
uv run python main.py logout
uv run python main.py logs                                  # analysis log, see below
uv run python main.py -v analyze --url …                    # -v shows the progress logs
```

Without `DATABASE_URL` the CLI still works, with no accounts: transcripts and reports are saved as files in `DATA_DIR`.

## Web API

FastAPI, JSON only, under `/api`. Interactive documentation at `/docs`, schema at `/openapi.json` (also saved in [`frontend/openapi.json`](frontend/openapi.json)).

| Method and path | Login | Purpose |
| --- | --- | --- |
| `GET /api/health` | | Health check, with the database status |
| `GET /api/limits` | | Daily limit and longest video accepted |
| `GET /api/auth/csrf` | | Sets the CSRF cookie and returns the token |
| `POST /api/auth/register` | | Create an account and log in |
| `POST /api/auth/login` | | Log in |
| `POST /api/auth/logout` | ✓ | Log out |
| `GET /api/auth/me` | ✓ | Current user |
| `POST /api/account/password` | ✓ | Change your password (other sessions are closed) |
| `PUT /api/account/avatar` | ✓ | Upload your profile picture (multipart field `avatar`) |
| `DELETE /api/account/avatar` | ✓ | Remove your profile picture |
| `GET /api/account/avatar/{name}` | ✓ | Your profile picture |
| `GET /api/analyses/quota` | ✓ | New analyses left today |
| `POST /api/analyses` | ✓ | Analyze `{url, language}`: `200` with the report if cached, otherwise `202` with a `job_id` |
| `GET /api/analyses/{job_id}` | ✓ | Job status: `queued`, `running`, `done` (with the report) or `error` (with the code); `progress`: current stage, stages reached with their start, chunks done out of total, video details |
| `GET /api/history` | ✓ | Your analyzed videos, newest first (`search` filters by the name shown, `limit` up to 200, `project_id` keeps one project) |
| `GET /api/history/{report_id}` | ✓ | A report: `format=json` (default), `md`, `html` or `pdf`; `download=true` to save it as a file |
| `GET /api/history/{report_id}/entry` | ✓ | Your entry of a report: the name shown, the YouTube title, the project |
| `PATCH /api/history/{report_id}` | ✓ | Rename `{title}` (null or empty: the YouTube title) and/or move `{project_id}` (null: no project) |
| `DELETE /api/history/{report_id}` | ✓ | Remove a report from your history |
| `GET`, `POST /api/projects` | ✓ | Your projects (by name, with their number of videos); create one `{name}` |
| `GET`, `PATCH`, `DELETE /api/projects/{project_id}` | ✓ | A project; rename it `{name}`; delete it (its videos stay in the history) |
| `GET /api/analytics?period=7\|30\|90\|all&tz=` | ✓ | Your analytics in the period (days in the IANA time zone `tz`, default UTC): numbers only |

**Authentication.** Login sets an HttpOnly session cookie. Every `POST`, `PUT`, `PATCH` and `DELETE` must also send the value of the `csrftoken` cookie in the `X-CSRF-Token` header (double-submit). The web app does this for you.

**Errors.** Always `{"error": {"code": "...", "message": "...", "field": "..." | null}}` with the right HTTP status. `code` is stable and meant for programs; `message` is in the language of `Accept-Language` (Italian or English); `field` names the input the error belongs to. Analysis codes: `invalid_url`, `unsupported_url`, `video_not_found`, `video_unplayable`, `age_restricted`, `video_too_long`, `no_transcript`, `youtube_blocked`, `youtube_unavailable`, `summary_failed`, `daily_limit` (HTTP 429), `job_interrupted`, `internal_error`. Account codes: `invalid_email`, `password_too_short`, `password_too_long`, `email_taken`, `invalid_credentials`, `wrong_password`, `same_password`, `invalid_avatar`. History and project codes: `report_not_found`, `invalid_title`, `project_not_found`, `project_name_taken` (HTTP 409), `invalid_project_name`.

## Development

### Backend (`backend/`)

```bash
docker compose up -d db                 # from the repo root
cd backend
uv sync                                 # create .venv and install dependencies
uv run alembic upgrade head             # apply the migrations
uv run uvicorn app.web.main:create_app --factory --reload   # API on http://127.0.0.1:8000
uv run pytest                           # tests (SQLite; also MySQL when TEST_DATABASE_URL is set)
uv run pytest --cov                     # with coverage (fails under 90%)
uv run --group e2e pytest -m e2e        # browser test on frontend/dist (npm run build first; once: uv run --group e2e playwright install chromium)
uv run ruff check . && uv run ruff format .
uv run python -m app.utils.call_llm     # one real LLM call, to check the key (costs a fraction of a cent)
uv run alembic revision --autogenerate -m "<what changes>"   # after changing app/db/models.py
uv run alembic check                    # models and migrations agree
```

The tests make no network calls and no paid calls: YouTube and OpenAI are replaced by fakes or recorded answers.

### Frontend (`frontend/`)

```bash
cd frontend
npm ci                                  # install dependencies
npm run dev                             # http://127.0.0.1:5173 (needs the API on :8000)
npm test                                # Vitest + Testing Library; the API is answered by MSW
npm run test:watch
npm run test:coverage                   # with coverage floors; HTML report in coverage/
npm run typecheck                       # tsc, strict
npm run lint                            # oxlint
npm run format                          # Prettier (format:check in CI)
npm run build                           # dist/
```

### Checks before a commit and in CI

`uvx pre-commit install` (from the repo root) runs Ruff, Prettier, oxlint and a few file checks before each commit; `uvx pre-commit run --all-files` runs them on everything. GitHub Actions ([ci.yml](.github/workflows/ci.yml)) runs the backend on SQLite and MySQL with the migrations check, the frontend checks and build, and the browser test, on every push to `main` and every pull request. Details: [08-tests-ci.md](docs/phases/08-tests-ci.md).

The Vite dev server forwards `/api`, `/docs` and `/openapi.json` to the API (`BACKEND_URL`, default `http://127.0.0.1:8000`), so the browser sees one origin and cookies work exactly as in production. More conventions in [`frontend/README.md`](frontend/README.md): API calls, texts and translations, components, tests.

### API contract

The frontend's types are generated from the API schema. After any change to an endpoint or to a model in `backend/app/web/schemas.py`:

```bash
cd frontend && npm run gen:api          # exports frontend/openapi.json and regenerates src/api/schema.d.ts
```

A backend test fails while `frontend/openapi.json` is out of date, and `npm run typecheck` then shows every frontend line that no longer matches the API.

### Texts and languages

- Interface texts are written in English inside `t('...')`; the Italian translation goes in `frontend/src/i18n/it.json`. A test fails when a translation is missing.
- Error messages belong to the backend, which answers in the language of `Accept-Language` (`backend/app/web/messages.py`, analysis errors in `backend/app/core/errors.py`).
- Report labels follow the summary language, not the interface language.

### Production build

```bash
cd frontend && npm run build
FRONTEND_DIST=../frontend/dist uv run --directory ../backend uvicorn app.web.main:create_app --factory
```

or simply `scripts/start.sh --prod`. FastAPI then serves the app on its own port: `/assets` with a one-year cache (file names contain a hash), every other non-API path gets `index.html` (so deep links such as `/reports/12` work), and unknown API paths still get a JSON 404. Behind HTTPS set `COOKIE_SECURE=true`. The server must run as a single process (jobs and locks are in memory). Deploy is Phase 9.

## Database

MySQL 8.4 runs in the `db` container ([docker-compose.yml](docker-compose.yml)), reachable only from this machine. The database is `yve`, the test database `yve_test`. Tables: `users`, `sessions`, `videos`, `transcripts`, `reports`, `user_reports` (history), `projects`, `analysis_jobs`, and the analysis log `analysis_runs`, `llm_calls`, `llm_call_payloads`. The models are in [`backend/app/db/models.py`](backend/app/db/models.py), the migrations in `backend/app/db/migrations/`. Full reference (ER and logical schema, columns, sample rows): [docs/database.md](docs/database.md).

Open a MySQL shell inside the container (credentials come from the container, nothing to type):

```bash
docker compose exec db sh -c 'mysql -u"$MYSQL_USER" -p"$MYSQL_PASSWORD" "$MYSQL_DATABASE"'
```

Useful queries:

```sql
SHOW TABLES;
DESCRIBE reports;                  -- columns of a table
SHOW CREATE TABLE user_reports\G   -- indexes, foreign keys, ON DELETE CASCADE
SELECT id, youtube_id, title FROM videos;
SELECT r.id, v.title, r.language, r.cost_usd, r.created_at
  FROM reports r JOIN videos v ON v.id = r.video_id;
SELECT u.email, v.title, ur.requested_at
  FROM user_reports ur
  JOIN users u   ON u.id = ur.user_id
  JOIN reports r ON r.id = ur.report_id
  JOIN videos v  ON v.id = r.video_id
  ORDER BY ur.requested_at DESC;
```

One query without opening the shell:

```bash
docker compose exec db sh -c 'mysql -u"$MYSQL_USER" -p"$MYSQL_PASSWORD" "$MYSQL_DATABASE" -e "SHOW TABLES;"'
```

Graphical clients (DBeaver, MySQL Workbench, a VS Code MySQL extension): host `127.0.0.1`, port `3306` (`MYSQL_PORT`), database `yve`, user `yve_app`, password `MYSQL_PASSWORD` from `.env`. DBeaver and Workbench can also draw the ER diagram.

## Analysis log

Every analysis (from the web or the CLI, new, cached or failed) is a **run**, and every request to OpenAI is an **LLM call**, saved with model, times, tokens, real cost (retries and rejected answers included), outcome, prompts and response. The log is for the author only: no web page shows its content. The **Analytics** page shows each user only the numbers of their own runs.

```bash
cd backend
uv run python main.py logs [--status done|cached|error|running] [--video <id>] [--limit N]
uv run python main.py logs show <RUN>          # the calls of one run (the first 8 characters of the id are enough)
uv run python main.py logs show <RUN> --full   # with prompts and responses
uv run python main.py logs purge [--days N]    # delete old prompts and responses; numbers stay
```

Each analysis is also one Markdown file, `backend/app/logs/<countdown>_YYYY-MM-DD/HH-MM_<Video-title>.md`, updated while the analysis runs. Day folders sort newest first by name. Without MySQL these files are the whole log. Turn it off, or keep only the numbers, with `LLM_LOG` and `LLM_LOG_PAYLOADS`.

## Repository layout

```
backend/                Python project, managed with uv
├── main.py             command line
├── pyproject.toml, uv.lock, alembic.ini
├── app/
│   ├── config.py       settings from the repo-root .env
│   ├── core/           PocketFlow flow and nodes, prompts, schemas, error codes
│   ├── utils/          call_llm, YouTube, chunking, language, report rendering (Jinja2 templates, PDF with fpdf2)
│   ├── db/             SQLAlchemy models, stores and repositories, Alembic migrations
│   ├── services/       use cases shared by CLI and web: analysis, accounts, avatars, jobs, LLM log, analytics
│   ├── cli/            CLI commands
│   └── web/            FastAPI: routes (auth, account, analyses, history, projects, analytics, system), errors and
│                       their translations, OpenAPI export, serving of the built frontend
├── tests/
└── experiments/        learning exercises and measurements
frontend/               React + TypeScript single-page app, built with Vite
├── index.html          applies theme and language before the app loads
├── openapi.json        API schema the types are generated from
└── src/
    ├── api/            generated types, typed client (CSRF, language, errors), TanStack Query hooks
    ├── components/     app shell, sidebar, menus, forms; ui/ = shadcn/ui components
    ├── pages/          one file per page, with its tests
    ├── i18n/           Italian texts (English is the key), report labels
    ├── lib/            preferences, YouTube links, formatting
    ├── styles/         Tailwind theme (light and dark)
    └── test/           MSW server, fixtures, render helper
scripts/                start.sh, stop.sh
docker/mysql/init/      creates the test database at the first MySQL start
docker-compose.yml      MySQL for development and tests
docs/                   architecture, design, database, demo (images/demo/), one page per phase, plans
reference/              PocketFlow material studied in Phase 0
worklog.md              what was done in every phase, with decisions and checks
```

## Documentation

| Document | Content |
| --- | --- |
| [docs/architecture.md](docs/architecture.md) | Layers and dependency rules, folders, frontend and backend (proxy, production serving, authentication, API contract), main sequences, data schema |
| [docs/design.md](docs/design.md) | Requirements in short, the PocketFlow flow and its nodes, utilities, differences between design and implementation |
| [docs/database.md](docs/database.md) | ER and logical schema, every column, constraints, sample rows |
| [docs/demo.md](docs/demo.md) | Complete tour of the app, one screenshot per step |
| [docs/phases/](docs/phases/) | One page per phase and the [complete roadmap](docs/phases/complete-roadmap.md) |
| [docs/plan_files/](docs/plan_files/) | Plans of the work after Phase 7: [analysis log](docs/plan_files/PLAN-1-llm-log.md), [frontend and backend split](docs/plan_files/PLAN-2-frontend-backend-split.md) |
| [worklog.md](worklog.md) | Everything done, phase by phase: decisions, differences from the plan, checks, what is left |
| [frontend/README.md](frontend/README.md) | Frontend commands and conventions |

## Phases

Each phase has a page in [`docs/phases/`](docs/phases/) and a git tag. The rows marked "TODO n" are the requests of the author collected after Phase 7c in `TODO.md` (kept out of git), each with its manual checks; plans of the bigger ones are in [`docs/plan_files/`](docs/plan_files/).

| # | Phase | Status | Docs |
| --- | --- | --- | --- |
| 0 | Setup and PocketFlow study | Done | [00-setup](docs/phases/00-setup.md) |
| 1 | Requirements analysis | Done | [01-analysis](docs/phases/01-analysis.md) |
| 2 | System design | Done | [02-design](docs/phases/02-design.md) |
| 3 | Core backend (CLI) | Implemented, real-video check pending | [03-backend-cli](docs/phases/03-backend-cli.md) |
| 4 | Summary quality and Map-Reduce | Implemented, 5-video comparison pending | [04-quality-map-reduce](docs/phases/04-quality-map-reduce.md) |
| 5 | MySQL, accounts and history | Implemented, real-video check pending | [05-mysql-accounts](docs/phases/05-mysql-accounts.md) |
| 6 | Web API (FastAPI) | Implemented, real-video check pending | [06-web-api](docs/phases/06-web-api.md) |
| 7 | Web frontend | Implemented, then replaced by the React app | [07-web-frontend](docs/phases/07-web-frontend.md) |
| 7b | UI/UX review | Implemented | [07b-ui-ux-review](docs/phases/07b-ui-ux-review.md) |
| 7c | App shell, account menu, settings, Italian interface | Implemented | [worklog](worklog.md) |
| TODO 1 | Log of every analysis and LLM call | Implemented, real-video check pending | [PLAN-1](docs/plan_files/PLAN-1-llm-log.md) |
| TODO 2 | Frontend and backend split (React + TypeScript) | Implemented, real-video check pending | [PLAN-2](docs/plan_files/PLAN-2-frontend-backend-split.md) |
| TODO 3 | PDF download of the report | Implemented, browser and PDF viewer check pending | [worklog](worklog.md) |
| TODO 4 | Loading screen with the real stages of the analysis | Implemented, real-analysis check pending | [worklog](worklog.md) |
| TODO 5 | Analytics page (the user's own numbers) | Implemented, browser check pending | [worklog](worklog.md) |
| TODO 6 | Divider above "Recent" in the sidebar | Implemented, browser check pending | [worklog](worklog.md) |
| TODO 7 | Rename, delete and group videos in projects | Implemented, browser check pending | [worklog](worklog.md) |
| TODO 8 | Favicon from the header logo | Implemented, browser check pending | [worklog](worklog.md) |
| TODO 12 | Logout lands on the landing page from any page | Fixed, browser check pending | [worklog](worklog.md) |
| TODO 13 | Demo in the documentation (screenshots of every step) | Implemented | [demo](docs/demo.md) |
| 8 | Tests and CI (coverage, pre-commit, GitHub Actions) | Implemented, first CI run on GitHub pending | [08-tests-ci](docs/phases/08-tests-ci.md) |
| TODO 9 | User roles: normal user and admin | To do, plan to write | |
| TODO 10 | Analytics of a normal user limited to their own | Done since TODO 5; test to add with the roles | |
| TODO 11 | Admin: analytics of all users and observability of the AI costs | To do after TODO 9, plan to write | |
| TODO 14 | Questions on a report with the sources cited by the video (RAG) | To do after TODO 9-11, plan to write | |
| 9 | Deploy (Docker image, hosting, HTTPS, YouTube proxy, monitoring) | To do | [roadmap](docs/phases/complete-roadmap.md) |
| 10 | Final docs and release `v1.0` | To do | [roadmap](docs/phases/complete-roadmap.md) |

## Troubleshooting

| Problem | What to do |
| --- | --- |
| `Port 8000 is busy` or `Port 5173 is busy` | Another server is still running: `scripts/stop.sh`, or `scripts/start.sh --port <n>` for the API. |
| `MySQL is not healthy` | `docker compose logs db`. A wrong password after changing `.env` means the volume was created with the old one: `scripts/stop.sh --wipe` (deletes the data). |
| New analyses fail at once | `OPENAI_API_KEY` is empty or wrong: check it with `uv run python -m app.utils.call_llm` in `backend/`. |
| `youtube_blocked` | YouTube is limiting requests from your IP. Wait, or try another network; reports already cached keep working. |
| `no_transcript` | The video has no subtitles (not even automatic ones), so it cannot be summarized. |
| `Node.js … is too old` | Install Node 22 or newer (see [`frontend/.nvmrc`](frontend/.nvmrc)). |
| A backend test about `openapi.json` fails | The API changed: `cd frontend && npm run gen:api`. |
| `--prod` stops with an error about `index.html` | `FRONTEND_DIST` points to a folder without a build: `cd frontend && npm run build`. |
| Blank page in the browser | The web app needs JavaScript; check the browser console, and that the API answers on `/api/health`. |

## License

[MIT](LICENSE)
