# Architecture

Layers, dependencies and data schema. The PocketFlow flow and its nodes are described in [design.md](design.md).

The repository has two projects: [`backend/`](../backend/) (Python: CLI, FastAPI JSON API, PocketFlow core, MySQL) and [`frontend/`](../frontend/) (React + TypeScript single-page app). Python paths such as `app/core` below are relative to `backend/`. The split, its decisions and its steps are in [PLAN-2-frontend-backend-split.md](plan_files/PLAN-2-frontend-backend-split.md).

## 1. Layers

```mermaid
flowchart TB
    spa["Web app in the browser<br/>frontend/ (React, TypeScript)"]

    subgraph interfaces [Interfaces]
        cli["CLI<br/>app/cli"]
        web["JSON API<br/>app/web (FastAPI)"]
    end

    subgraph services [Services]
        analysis["analyze(url, language, user)<br/>app/services/analysis.py"]
        accounts["register, login, history<br/>app/services/accounts.py"]
    end

    subgraph core [PocketFlow core]
        flow["create_flow()<br/>app/core/flow.py"]
        nodes["nodes, prompts, schemas, errors<br/>app/core"]
    end

    subgraph utils [Utilities]
        u["call_llm, youtube, chunking,<br/>language, render<br/>app/utils"]
    end

    subgraph persistence [Persistence]
        stores["TranscriptStore, ReportStore<br/>user and history repositories<br/>app/db"]
    end

    subgraph external [External services]
        openai[(OpenAI)]
        yt[(YouTube Data API<br/>and transcript)]
        mysql[(MySQL 8)]
    end

    spa -- "HTTP /api, JSON, cookies" --> web
    cli --> analysis
    cli --> accounts
    web --> analysis
    web --> accounts
    analysis --> flow
    accounts --> stores
    flow --> nodes
    nodes --> u
    nodes --> stores
    u --> openai
    u --> yt
    stores --> mysql
```

| Layer | Folder | Responsibility | May use |
| --- | --- | --- | --- |
| Web app | `frontend/` (separate project) | Pages, forms, live job progress, preferences, interface texts | The JSON API only, through the generated client |
| Interfaces | `app/cli`, `app/web` | Read the input, return the output and the error messages (the API in JSON, with codes) | Services |
| Services | `app/services` | One complete use case: prepares the shared store, creates the flow with the right stores, runs it and translates the errors | Core, persistence |
| Core | `app/core` | Flow, nodes, prompts, Pydantic schemas, domain errors | Utilities, store interfaces |
| Utilities | `app/utils` | One function per external service or computation | External libraries |
| Persistence | `app/db` | Stores and repositories; SQLAlchemy models and Alembic migrations (Phase 5) | MySQL |

**Dependency rules**

1. Dependencies only go downward: the core does not import FastAPI or the CLI; utilities do not import PocketFlow.
2. CLI and web call the same services: no duplicated logic (roadmap, item 6.1). The frontend holds no business rule the API does not also enforce: its checks (link format, file size) only give faster feedback.
3. Nodes do not create connections: they receive the stores in the constructor. In Phase 3 the store is file-based, in Phase 5 it is MySQL; in tests it is in memory.
4. Configuration is read in a single place (`app/config.py`) from environment variables (RNF-8, RNF-9).

**Folder structure**

```
backend/
├── main.py                # CLI entry point
├── pyproject.toml, uv.lock, alembic.ini
├── tests/, experiments/
└── app/
    ├── config.py              # settings from the repo-root .env; BACKEND_ROOT, REPO_ROOT; relative paths from backend/
    ├── core/
    │   ├── flow.py            # create_flow(report_store, transcript_store)
    │   ├── nodes.py
    │   ├── prompts.py         # PROMPT_VERSION and prompt texts
    │   ├── schemas.py         # VideoInfo, Transcript, Chunk, Summary, Report...
    │   └── errors.py          # AnalysisError and codes
    ├── utils/
    │   ├── call_llm.py        # exists (Phase 0)
    │   ├── youtube.py
    │   ├── chunking.py
    │   ├── language.py
    │   ├── render.py
    │   └── templates/         # report.md.j2, report.html.j2
    ├── db/
    │   ├── stores.py          # interfaces + file and in-memory stores (Phase 3)
    │   ├── database.py        # engine and sessions from DATABASE_URL (Phase 5)
    │   ├── models.py          # SQLAlchemy (Phase 5)
    │   ├── repositories.py    # SQL stores, history, users, sessions (Phase 5), jobs (Phase 6), SqlLlmLog
    │   └── migrations/        # Alembic: initial schema (Phase 5), analysis_jobs (Phase 6), avatar, LLM log
    ├── services/
    │   ├── analysis.py
    │   ├── accounts.py        # register, login, logout (Phase 5)
    │   ├── backend.py         # MySQL if DATABASE_URL is set, otherwise files (Phase 5)
    │   ├── jobs.py            # web analyses: cache, deduplication, daily limit, worker (Phase 6)
    │   └── llm_log.py         # log of every analysis and LLM call: run context, file log
    ├── cli/
    │   └── main.py            # analyze, register, login, logout, whoami, history, show, forget, logs
    └── web/                   # FastAPI JSON API (Phase 6, completed in TODO item 2)
        ├── main.py            # create_app(): lifespan, CSRF cookie middleware, routers, frontend or API home
        ├── deps.py            # session cookie, current user, CSRF check
        ├── errors.py          # JSON errors {code, message, field}, message in the Accept-Language language
        ├── messages.py        # Italian translations of the error messages
        ├── schemas.py         # request and response models (OpenAPI)
        ├── openapi.py         # exports the schema without a database (python -m app.web.openapi)
        ├── frontend.py        # serves frontend/dist when FRONTEND_DIST is set
        └── routes/            # auth, account (password, avatar), analyses (+ quota), history, system (+ limits)

frontend/
├── package.json, vite.config.ts, vitest.config.ts, components.json (shadcn/ui)
├── index.html             # inline script: theme and language before the bundle
├── openapi.json           # API schema, exported from the backend (test: always current)
└── src/
    ├── main.tsx, routes.tsx   # React Router, one lazy chunk per page
    ├── api/               # schema.d.ts (generated), client.ts (CSRF, Accept-Language, errors), queries.ts
    ├── components/        # AppShell, Sidebar, UserMenu, forms, RequireAuth; ui/ = shadcn/ui
    ├── pages/             # landing, home, job, report, history, settings, login, register, errors (+ tests)
    ├── i18n/              # it.json (English text is the key), report labels
    ├── lib/               # preferences (theme, language, sidebar), YouTube links, formatting
    ├── styles/globals.css # Tailwind v4 theme: teal brand, light and dark
    └── test/              # MSW server, fixtures, render helper
```

### 1.1 Frontend and backend

```mermaid
flowchart LR
    subgraph dev [Development]
        b1[Browser] -- "http://127.0.0.1:5173" --> vite[Vite dev server]
        vite -- "/api, /docs, /openapi.json" --> api1[FastAPI :8000]
    end
    subgraph prod [Production: scripts/start.sh --prod]
        b2[Browser] -- "http://127.0.0.1:8000" --> api2[FastAPI]
        api2 -- "/api/*" --> routes[API routes]
        api2 -- "/assets/*, other paths" --> dist[frontend/dist]
    end
```

- **One origin.** In development the browser talks only to Vite, which forwards `/api`, `/docs` and `/openapi.json` to FastAPI. In production FastAPI serves the built app (`FRONTEND_DIST`): files under `/assets` are cached for a year (their names contain a hash), any other path that is not an API path gets `index.html` with `no-cache`, so deep links such as `/reports/12` work. A wrong API path still gets a JSON 404. No CORS is needed in either case, and the cookies are the same.
- **Authentication.** Unchanged from Phase 6: an HttpOnly session cookie, and a double-submit CSRF token: the `csrftoken` cookie, readable by JavaScript, sent back in the `X-CSRF-Token` header by the client middleware on every write (`frontend/src/api/client.ts`).
- **Contract.** `frontend/openapi.json` is exported from the app (`npm run gen:api`) and `openapi-typescript` turns it into `schema.d.ts`; `openapi-fetch` checks paths, parameters and bodies at compile time. A backend test fails when the file is out of date, so an API change cannot silently break the frontend.
- **Server state.** TanStack Query caches the API data (`me`, history, reports, jobs, quota). The job page polls `GET /api/analyses/{id}` every 2 seconds while the job is queued or running. Its `progress` comes from the flow itself: the nodes report the stage they start, the video details and every accepted chunk to a `Progress` object (`app/core/progress.py`, best effort, thread safe) that `JobService` keeps in memory for the last 200 jobs. A 401 anywhere clears `me`, and private pages then redirect to `/login?next=…`.
- **Who owns the texts.** The backend owns the error messages: it answers in the language of `Accept-Language` (Italian or English), with a stable `code` and the `field` the error belongs to, so forms show it under the right input. The frontend owns every interface text (`i18n/it.json`, English as the key; a test checks that every `t()` key has a translation). Report labels follow the summary language, not the interface language.
- **Preferences.** Theme, interface language and sidebar state live in `localStorage` (`yve.theme`, `yve.lang`, `yve.sidebar`); an inline script in `index.html` applies the theme before the first paint, so there is no flash.
- **No JavaScript.** The Phase 7 pages worked without JavaScript; the single-page app does not (a `<noscript>` message says so). This was accepted with the choice of the SPA. The API and the CLI are unaffected.

## 2. Main sequences

### 2.1 Analysis from the CLI (Phases 3-5)

```mermaid
sequenceDiagram
    actor U as User
    participant C as CLI
    participant S as analysis.analyze
    participant F as Flow
    participant Y as YouTube
    participant L as OpenAI
    participant D as Store

    U->>C: analyze --url ... --lang it
    C->>S: analyze(url, "it", user)
    S->>F: run(shared)
    F->>D: CheckCache
    alt report cached
        D-->>F: report
    else new
        F->>Y: metadata (Data API)
        F->>D: transcript saved?
        opt not saved
            F->>Y: transcript (a single request)
            F->>D: save transcript
        end
        F->>L: summary (1 call, or N+1 in the multi branch)
        F->>D: save report
    end
    F->>D: history entry (Phase 5)
    F-->>S: shared["output"]
    S-->>C: rendered report, or AnalysisError
    C-->>U: Markdown, HTML, JSON or PDF file, or error message
```

### 2.2 Web analysis (Phase 6, frontend of TODO item 2)

A new analysis takes from 10 seconds to about a minute, so the API does not keep the request open: it creates a job and the web app polls its status.

```mermaid
sequenceDiagram
    actor P as User
    participant U as Web app (React)
    participant A as FastAPI
    participant J as Background worker
    participant S as analysis.analyze
    participant D as MySQL

    P->>U: paste a link, choose the language
    U->>U: check the link (preview of the video)
    U->>A: POST /api/analyses {url, language} + X-CSRF-Token
    A->>A: check the link (no network)
    A->>D: report cached?
    alt cached
        A->>D: history entry
        A-->>U: 200, report
        U->>P: report page
    else the user already has an active job for this video and language
        A-->>U: 202, the same job_id
    else new
        A->>D: count the user's jobs in 24 h (RNF-7), create job (queued)
        A-->>U: 202, job_id
        U->>P: job page (/jobs/{job_id}): real stages and their times
        A->>J: start the job (after the response)
        J->>J: wait for a free slot and for other jobs on the same video
        J->>D: running
        J->>S: analyze(...)
        S-->>J: report or error
        J->>D: done (report_id) or error (code)
        loop polling every 2 seconds
            U->>A: GET /api/analyses/{job_id}
            A-->>U: status, then the report
        end
        U->>P: report page, or the error with "Try again"
    end
```

As implemented in Phase 6 ([app/services/jobs.py](../backend/app/services/jobs.py)):
- the worker is a FastAPI `BackgroundTasks` in the same process. The job runs in a worker thread, because the flow is blocking (sync nodes, sync database), and an `asyncio` task would freeze the server during the analysis;
- at most `MAX_CONCURRENT_JOBS` analyses run together (a semaphore);
- jobs on the same video and language run one at a time (a lock per key). Two users asking for the same new video get one job each, but the second finds the report of the first in the cache: the video is processed once;
- at startup, jobs left `queued` or `running` by a stopped server are marked `error` (`job_interrupted`);
- the locks are in-process, so the server must run as one process. In Phase 9, if needed, the jobs can move to a real queue (for example `arq` with Redis) without changing the services.

### 2.3 Analysis log (TODO item 1)

Every analysis is a **run** and every request to the model is an **LLM call**, saved with model, times, video, system prompt, user prompt, full response, tokens, cost and outcome. Plan and decisions: [PLAN-1-llm-log.md](plan_files/PLAN-1-llm-log.md); tables: [database.md, section 4.1](database.md#41-analysis-log-todo-item-1).

```mermaid
sequenceDiagram
    participant S as analysis.analyze_async
    participant L as llm_log (context variable)
    participant N as LLM nodes
    participant C as call_llm_structured
    participant D as MySQL (SqlLlmLog)

    S->>D: analysis_runs (running)
    S->>L: current run = this run
    S->>N: flow.run_async(shared)
    loop every request, retries included
        N->>C: prompt, schema, step, chunk_index
        C->>C: OpenAI request (timed)
        C->>D: llm_calls + llm_call_payloads, run totals += tokens and cost
        C-->>N: answer, usage.call_id
        opt our validation refuses the answer
            N->>D: llm_calls.status = rejected (then PocketFlow retries)
        end
    end
    S->>D: analysis_runs: done | cached | error, video, path, report, duration
```

- **No run passed around.** The run is in a `ContextVar`: the asyncio tasks of the parallel Map step copy the context, and the web worker thread runs its own `asyncio.run` inside `analyze`, so every call finds its run. Sequence and attempt numbers are counted by the run under a lock, because PocketFlow does not track attempts in the parallel Map step.
- **Best effort.** The helpers of `llm_log` catch every error of the log and write a warning: a broken log never stops an analysis.
- **Web cache hits.** `JobService.submit` serves a cached report without calling `analyze`, so it writes its own `cached` run with no calls.
- **Retention.** At startup the web server deletes prompts and responses older than `LLM_LOG_PAYLOAD_DAYS` (after `jobs.recover()`); the numbers are kept for the analytics.
- **Reading.** `python main.py logs` (recent runs), `logs show <RUN> [--full]` (calls, and with `--full` prompts and responses), `logs purge`. There is no web page: prompts and responses are for the author only.
- **Markdown files.** Every analysis is also one Markdown file in the backend's `logs/` folder, `app/logs/<countdown>_YYYY-MM-DD/HH-MM_<Video-title>.md` (`LOGS_DIR`, ignored by git). Names use local time; the title has no spaces (`file_slug`); the same video in the same minute gets `_2`. The countdown is the number of days left until 2100-01-01 (`26678_2026-12-17`, then `26677_2026-12-18`), so sorting by name, as VS Code and the Finder do, puts the newest day first. Until the metadata arrive the file is named after the video id, then renamed. Inside the file times are UTC: summary table of the run, table of the calls, then each call with model, times, tokens, cost, system prompt, user prompt and response. `MarkdownLlmLog` rewrites the file at every event, so it can be read while the analysis runs. With MySQL both logs are written (`CompositeLlmLog`, each one best effort on its own); without MySQL the Markdown files are the whole log. Files older than `LLM_LOG_PAYLOAD_DAYS` are deleted with the old payloads.

## 3. Data schema (final, Phase 5)

Drafted in Phase 2.6, made final in Phase 5 with the SQLAlchemy models ([app/db/models.py](../backend/app/db/models.py)) and the first Alembic migration. Compared with the roadmap (item 5.2) there are three extra tables:
- `transcripts`, for RNF-11: the transcript is downloaded once and reused for other languages and prompt versions;
- `sessions`, added in Phase 5: login sessions for the CLI now and for the web cookies in Phase 6;
- `analysis_jobs`, added in Phase 6 with its own migration (`9eebcf9085e6`): web analyses in the background.

All datetimes are UTC, stored as `DATETIME(6)` on MySQL (microseconds, so history entries have a stable order).

Full reference of the implemented database (ER and logical schema, column details, sample rows): [database.md](database.md).

```mermaid
erDiagram
    users ||--o{ user_reports : "has in history"
    users ||--o{ sessions : "logs in with"
    reports ||--o{ user_reports : "appears in"
    videos ||--o{ transcripts : "has"
    videos ||--o{ reports : "has"
    users ||--o{ analysis_jobs : "starts"
    reports |o--o{ analysis_jobs : "produces"

    users {
        bigint id PK
        varchar email UK
        varchar password_hash "Argon2"
        datetime created_at
    }
    sessions {
        bigint id PK
        bigint user_id FK
        char token_hash UK "SHA-256 of the token"
        datetime created_at
        datetime expires_at
    }
    videos {
        bigint id PK
        char youtube_id UK "11 characters"
        varchar title
        varchar channel
        text description
        int duration_seconds
        varchar published_at "as given by YouTube"
        varchar thumbnail_url
        datetime fetched_at
    }
    transcripts {
        bigint id PK
        bigint video_id FK
        varchar language_code
        boolean is_generated
        json segments "start, duration, text"
        datetime fetched_at
    }
    reports {
        bigint id PK
        bigint video_id FK
        char language "it or en"
        varchar prompt_version
        varchar model
        json report "canonical JSON"
        int input_tokens
        int output_tokens
        decimal cost_usd
        datetime created_at
    }
    user_reports {
        bigint id PK
        bigint user_id FK
        bigint report_id FK
        datetime requested_at
        boolean is_favorite
    }
    analysis_jobs {
        char id PK "UUID4"
        bigint user_id FK
        char youtube_id
        char language
        varchar status "queued, running, done, error"
        varchar error_code
        bigint report_id FK "nullable"
        datetime created_at
        datetime updated_at
    }
```

| Table | Constraints and indexes | Notes |
| --- | --- | --- |
| `users` | `UNIQUE(email)` | Only email and password hash (RNF-8). |
| `sessions` | `UNIQUE(token_hash)`, index `user_id` | Only the hash of the token: a copy of the database gives no valid sessions. Expired rows are deleted at every login. Deleting a user deletes their sessions and history (`ON DELETE CASCADE`). |
| `videos` | `UNIQUE(youtube_id)` | Data API metadata, can be updated. |
| `transcripts` | `UNIQUE(video_id, language_code, is_generated)` | `segments` as JSON: the transcript is only needed whole, it is not queried row by row. The video row is created with the transcript (it comes before the report) and filled in when the report is saved. |
| `reports` | `UNIQUE(video_id, language, prompt_version)` | This is the cache key (RF-12). The report is a JSON document; tokens and cost are also stored in columns for statistics and limits. |
| `user_reports` | `UNIQUE(user_id, report_id)`, index `(user_id, requested_at)` | One entry per user-report pair: a new request updates `requested_at`. Deleting from the history (RF-13) deletes the entry, not the report. Search by title goes through `reports` and `videos`. |
| `analysis_jobs` (Phase 6) | indexes `(user_id, created_at)` and `(youtube_id, language, status)`; `report_id` `ON DELETE SET NULL` | The daily limit (RNF-7) counts the user's new jobs in the last 24 hours; reports taken from the cache do not create jobs. The second index finds a job already running for the same video, so two simultaneous requests do not process it twice. |

**Why JSON in the database and not a table per section.** The report is always read and written whole, and its format will change with the prompt versions. MySQL 8 has a native, validated `JSON` type. The columns that are actually queried (language, version, tokens, cost, dates) stay regular columns.
