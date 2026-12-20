# Database

Reference for the MySQL database added in Phase 5 and extended in Phase 6 (`analysis_jobs`), after Phase 7 (`users.avatar_file`) and by the analysis log (`analysis_runs`, `llm_calls`, `llm_call_payloads`, [section 4.1](#41-analysis-log-todo-item-1)): conceptual (ER) schema, logical schema, physical details and sample rows of every table. How it was built and why is in [phases/05-mysql-accounts.md](phases/05-mysql-accounts.md) and [phases/06-web-api.md](phases/06-web-api.md); how to open a shell and run queries is in the [README](../README.md#querying-the-database).

## 1. Overview

| | |
| --- | --- |
| DBMS | MySQL 8.4 LTS (8.4.13), Docker service `db` ([docker-compose.yml](../docker-compose.yml)) |
| Storage engine | InnoDB (transactions, foreign keys) |
| Character set | `utf8mb4`, collation `utf8mb4_0900_ai_ci` (emoji and any script in titles) |
| Databases | `yve` (development), `yve_test` (tests, reset by every MySQL test run) |
| Application user | `yve_app`: all rights on `yve` and `yve_test` only, never root |
| Schema source | SQLAlchemy models in [app/db/models.py](../backend/app/db/models.py) |
| Migrations | Alembic, [app/db/migrations/versions/](../backend/app/db/migrations/versions/); revisions `386a8b08dd4e` (initial schema, Phase 5), `9eebcf9085e6` (`analysis_jobs`, Phase 6), `5c1f0e2a7b3d` (`users.avatar_file`, Phase 7c) and `7d4e2b9c1a6f` (analysis log, current) |
| Access from code | [app/db/repositories.py](../backend/app/db/repositories.py), chosen by [app/services/backend.py](../backend/app/services/backend.py) when `DATABASE_URL` is set |

The same models also run on in-memory SQLite in the fast tests. The only differences: `BIGINT` keys become `INTEGER` (SQLite auto-increments only `INTEGER PRIMARY KEY`) and `DATETIME(6)` becomes SQLite's text datetime.

All datetimes are UTC without a time zone, written by the application (`utcnow()`). `DATETIME(6)` keeps microseconds, so two history entries written in the same second still have an order.

## 2. Conceptual schema (ER)

Six entities and six relationships. The history is the many-to-many relationship *requests* between users and reports, with its own attributes. ANALYSIS JOB (Phase 6) records a web analysis running in the background.

```mermaid
flowchart LR
    U[USER]
    S[SESSION]
    V[VIDEO]
    T[TRANSCRIPT]
    R[REPORT]
    J[ANALYSIS JOB]

    OPENS{opens}
    REQ{requests}
    HAS{has}
    SUM{summarized in}
    STARTS{starts}
    PROD{produces}

    RA([requested_at]) --- REQ
    RF([is_favorite]) --- REQ

    U ---|"(0,N)"| OPENS
    OPENS ---|"(1,1)"| S
    U ---|"(0,N)"| REQ
    REQ ---|"(0,N)"| R
    V ---|"(0,N)"| HAS
    HAS ---|"(1,1)"| T
    V ---|"(0,N)"| SUM
    SUM ---|"(1,1)"| R
    U ---|"(0,N)"| STARTS
    STARTS ---|"(1,1)"| J
    J ---|"(0,1)"| PROD
    PROD ---|"(0,N)"| R
```

Cardinalities are in (min, max) notation, read from the entity next to them: a user opens from 0 to N sessions, a session belongs to exactly one user.

### Entities

| Entity | Identifier | Attributes | Meaning |
| --- | --- | --- | --- |
| USER | `id` (also unique: `email`) | email, password_hash, created_at | An account. The password is stored only as an Argon2id hash. |
| SESSION | `id` (also unique: `token_hash`) | token_hash, created_at, expires_at | A login. The client keeps the token, the database only its SHA-256. |
| VIDEO | `id` (also unique: `youtube_id`) | youtube_id, title, channel, description, duration_seconds, published_at, thumbnail_url, fetched_at | A YouTube video, shared by all users. |
| TRANSCRIPT | external: VIDEO + language_code + is_generated | language_code, is_generated, segments, fetched_at | A subtitle track, downloaded once and reused (RNF-11). |
| REPORT | external: VIDEO + language + prompt_version | language, prompt_version, model, report, input_tokens, output_tokens, cost_usd, created_at | A summary. Shared by all users: it is the cache. |
| ANALYSIS JOB | `id` (UUID) | youtube_id, language, status, error_code, created_at, updated_at | A web analysis in the background: `queued` → `running` → `done` or `error`. Not linked to VIDEO: the video row may not exist yet when the job starts. |

### Relationships

| Relationship | Between | Cardinality | Notes |
| --- | --- | --- | --- |
| opens | USER – SESSION | 1 : N | Deleting a user deletes its sessions. |
| requests (history) | USER – REPORT | N : M | Attributes `requested_at`, `is_favorite`. Asking again for the same report updates `requested_at`, it does not add a second entry. |
| has | VIDEO – TRANSCRIPT | 1 : N | One track per (language, manual/auto-generated). Today the flow saves one track per video. |
| summarized in | VIDEO – REPORT | 1 : N | One report per (language, prompt version): `it` and `en`, and a new report when the prompt changes. |
| starts | USER – ANALYSIS JOB | 1 : N | Deleting a user deletes their jobs. |
| produces | ANALYSIS JOB – REPORT | N : 1, optional | Only a `done` job has a report. Several jobs can point to the same report (two languages are two reports; the same report again comes from the cache, without a job). |

Business rules that the schema alone does not enforce (checked by the code):
- `language` is `it` or `en` (Pydantic `Literal` in [app/core/schemas.py](../backend/app/core/schemas.py));
- a user sees a report only through their own history (`HistoryRepository.get_report`);
- expired sessions are refused, and deleted at the next login of any user;
- a video longer than `MAX_VIDEO_SECONDS` never gets a report;
- `analysis_jobs.status` is one of `queued`, `running`, `done`, `error`; `report_id` is set only with `done`, `error_code` only with `error` (`JobRepository`);
- at most one active job per user, video and language; at most `DAILY_ANALYSIS_LIMIT` new jobs per user in 24 hours (`JobService.submit`).

## 3. Logical schema

The N:M relationship becomes the table `user_reports`; the 1:N relationships become foreign keys on the N side. Every table has a surrogate key `id` (`BIGINT AUTO_INCREMENT`), except `analysis_jobs`, whose key is a random UUID: the client sees it in URLs, and a counter would let a user guess how many analyses the others run. The natural keys are `UNIQUE` constraints.

Relational notation (PK = primary key, UQ = unique, FK → referenced table):

```text
users        (id PK, email UQ, password_hash, created_at)
sessions     (id PK, user_id FK → users, token_hash UQ, created_at, expires_at)
videos       (id PK, youtube_id UQ, title, channel, description, duration_seconds,
              published_at, thumbnail_url, fetched_at)
transcripts  (id PK, video_id FK → videos, language_code, is_generated, segments, fetched_at)
              UQ (video_id, language_code, is_generated)
reports      (id PK, video_id FK → videos, language, prompt_version, model, report,
              input_tokens, output_tokens, cost_usd, created_at)
              UQ (video_id, language, prompt_version)
user_reports (id PK, user_id FK → users, report_id FK → reports, requested_at, is_favorite,
              custom_title, project_id FK → projects (nullable))
              UQ (user_id, report_id)
projects     (id PK, user_id FK → users, name, created_at)
              UQ (user_id, name)
analysis_jobs (id PK, user_id FK → users, youtube_id, language, status, error_code,
              report_id FK → reports (nullable), created_at, updated_at)
analysis_runs (id PK, source, user_id FK → users (nullable), job_id FK → analysis_jobs
              (nullable), youtube_id, video_title, video_duration_seconds, language,
              prompt_version, model, reasoning_effort, app_version, status, error_code,
              error_detail, path, chunks, report_id FK → reports (nullable), calls,
              input_tokens, output_tokens, cost_usd, started_at, finished_at, duration_ms)
llm_calls    (id PK, run_id FK → analysis_runs (nullable), seq, step, chunk_index, attempt,
              model, response_model, reasoning_effort, max_output_tokens, output_schema,
              status, error, response_id, input_tokens, cached_input_tokens, output_tokens,
              reasoning_tokens, cost_usd, started_at, finished_at, duration_ms)
llm_call_payloads (call_id PK FK → llm_calls, system_prompt, user_prompt, response_text,
              created_at)
```

The three log tables are described in [section 4.1](#41-analysis-log-todo-item-1); the diagram below shows the tables of the application data.

```mermaid
erDiagram
    users ||--o{ sessions : "user_id"
    users ||--o{ user_reports : "user_id"
    reports ||--o{ user_reports : "report_id"
    users ||--o{ projects : "user_id"
    projects |o--o{ user_reports : "project_id"
    videos ||--o{ transcripts : "video_id"
    videos ||--o{ reports : "video_id"
    users ||--o{ analysis_jobs : "user_id"
    reports |o--o{ analysis_jobs : "report_id"

    users {
        bigint id PK
        varchar(254) email UK
        varchar(255) password_hash
        datetime(6) created_at
    }
    sessions {
        bigint id PK
        bigint user_id FK
        char(64) token_hash UK
        datetime(6) created_at
        datetime(6) expires_at
    }
    videos {
        bigint id PK
        char(11) youtube_id UK
        varchar(500) title "nullable"
        varchar(255) channel "nullable"
        text description "nullable"
        int duration_seconds "nullable"
        varchar(32) published_at "nullable"
        varchar(500) thumbnail_url "nullable"
        datetime(6) fetched_at
    }
    transcripts {
        bigint id PK
        bigint video_id FK
        varchar(16) language_code
        tinyint(1) is_generated
        json segments
        datetime(6) fetched_at
    }
    reports {
        bigint id PK
        bigint video_id FK
        char(2) language
        varchar(16) prompt_version
        varchar(64) model
        json report
        int input_tokens
        int output_tokens
        decimal cost_usd "DECIMAL(10,6), nullable"
        datetime(6) created_at
    }
    user_reports {
        bigint id PK
        bigint user_id FK
        bigint report_id FK
        datetime(6) requested_at
        tinyint(1) is_favorite
        varchar(200) custom_title "nullable"
        bigint project_id FK "nullable"
    }
    projects {
        bigint id PK
        bigint user_id FK
        varchar(60) name
        datetime(6) created_at
    }
    analysis_jobs {
        char(36) id PK "UUID4"
        bigint user_id FK
        char(11) youtube_id
        char(2) language
        varchar(16) status
        varchar(32) error_code "nullable"
        bigint report_id FK "nullable"
        datetime(6) created_at
        datetime(6) updated_at
    }
```

The schema is in third normal form, with one deliberate exception: the `report` JSON repeats the video metadata and the token counts. The JSON is the canonical report ([01-analysis.md, section 7](phases/01-analysis.md#7-report-format-15)), returned as it is by `show` and by the web API. The repeated values are columns too, so they can be filtered and summed in SQL (costs per day, videos per channel). The reasons are in [architecture.md, section 3](architecture.md#3-data-schema-final-phase-5).

## 4. Tables in detail

Columns are `NOT NULL` unless marked *null*. No column has a default in the database: values such as `created_at` and `is_favorite` are filled in by SQLAlchemy, so a manual `INSERT` must give them.

### `users`

| Column | Type | Description |
| --- | --- | --- |
| `id` | `BIGINT` PK | |
| `email` | `VARCHAR(254)` UQ | Lower case, trimmed, validated (`normalize_email`). 254 is the maximum length of an address. |
| `password_hash` | `VARCHAR(255)` | Argon2id hash (`$argon2id$v=19$m=65536,t=3,p=4$…`). Recomputed at login if the library parameters change. |
| `created_at` | `DATETIME(6)` | Registration time. |

### `sessions`

| Column | Type | Description |
| --- | --- | --- |
| `id` | `BIGINT` PK | |
| `user_id` | `BIGINT` FK → `users.id`, `ON DELETE CASCADE` | Index `ix_sessions_user_id`. |
| `token_hash` | `CHAR(64)` UQ | SHA-256 (hex) of the random token. A copy of the database does not give access to the accounts. |
| `created_at` | `DATETIME(6)` | Login time. |
| `expires_at` | `DATETIME(6)` | `created_at` + `SESSION_DAYS` (30 by default). |

### `videos`

| Column | Type | Description |
| --- | --- | --- |
| `id` | `BIGINT` PK | |
| `youtube_id` | `CHAR(11)` UQ | The 11-character YouTube ID: the natural key used by the cache. |
| `title` | `VARCHAR(500)` *null* | From oEmbed. Truncated to 500 characters. *Null* until a report is saved. |
| `channel` | `VARCHAR(255)` *null* | From oEmbed. |
| `description` | `TEXT` *null* | Needs the YouTube Data API (open point): *null* in the reduced oEmbed mode. |
| `duration_seconds` | `INT` *null* | From the transcript (end of the last segment) in oEmbed mode. |
| `published_at` | `VARCHAR(32)` *null* | As given by YouTube (ISO 8601 text), not parsed. *Null* in oEmbed mode. |
| `thumbnail_url` | `VARCHAR(500)` *null* | |
| `fetched_at` | `DATETIME(6)` | Last metadata update: rewritten every time a report of the video is saved. |

The row is created by the first write that needs it (usually the transcript, before the report exists), so `title` can be *null* for a short time.

### `transcripts`

| Column | Type | Description |
| --- | --- | --- |
| `id` | `BIGINT` PK | |
| `video_id` | `BIGINT` FK → `videos.id`, `ON DELETE CASCADE` | |
| `language_code` | `VARCHAR(16)` | YouTube language code (`en`, `it`, `pt-BR`, …). |
| `is_generated` | `TINYINT(1)` | 1 = subtitles generated by YouTube, 0 = manual. |
| `segments` | `JSON` | `[{"start": float, "duration": float, "text": str}, …]`, as downloaded. |
| `fetched_at` | `DATETIME(6)` | Download time. With more tracks, the flow uses the most recent one. |

Unique `(video_id, language_code, is_generated)`: saving the same track again overwrites it. This index also serves the foreign key on `video_id`.

### `reports`

| Column | Type | Description |
| --- | --- | --- |
| `id` | `BIGINT` PK | The id shown by `history` and used by `show <id>`. |
| `video_id` | `BIGINT` FK → `videos.id`, `ON DELETE CASCADE` | |
| `language` | `CHAR(2)` | Summary language: `it` or `en`. |
| `prompt_version` | `VARCHAR(16)` | `PROMPT_VERSION` in [app/core/prompts.py](../backend/app/core/prompts.py) (now `v2`). A new version means new reports; the old ones stay. |
| `model` | `VARCHAR(64)` | LLM that wrote the summary (`gpt-5.4-mini`). |
| `report` | `JSON` | Canonical report: `{video, summary, meta}` (example in [section 5.2](#52-a-full-report-value)). |
| `input_tokens` | `INT` | Sum over all LLM calls (Map-Reduce included). |
| `output_tokens` | `INT` | |
| `cost_usd` | `DECIMAL(10,6)` *null* | Exact decimal, not float, so sums do not drift. *Null* if the model has no price in the table. |
| `created_at` | `DATETIME(6)` | |

Unique `(video_id, language, prompt_version)` is the **cache key**: before calling the LLM, the flow looks for this triple (`CheckCache`).

### `user_reports` (history)

| Column | Type | Description |
| --- | --- | --- |
| `id` | `BIGINT` PK | |
| `user_id` | `BIGINT` FK → `users.id`, `ON DELETE CASCADE` | |
| `report_id` | `BIGINT` FK → `reports.id`, `ON DELETE CASCADE` | Index `ix_user_reports_report_id`. |
| `requested_at` | `DATETIME(6)` | Last time the user asked for this report: the history is sorted by it. |
| `is_favorite` | `TINYINT(1)` | Not used yet (planned for the web UI). |
| `custom_title` | `VARCHAR(200)`, nullable | The name the user gave the video (TODO item 7). `NULL`: the title of the video. Only this user sees it: the shared report keeps its title. |
| `project_id` | `BIGINT` FK → `projects.id`, `ON DELETE SET NULL`, nullable | The user's project the video is in (at most one). Index `ix_user_reports_project_id`. |

Unique `(user_id, report_id)`: one entry per user and report. Index `ix_user_reports_user_id_requested_at` serves the history query (`WHERE user_id = ? ORDER BY requested_at DESC`). The name and the project belong to the entry: asking for the video again keeps them, removing it from the history forgets them.

### `projects` (TODO item 7)

Folders of a user's reports, like the projects of the Claude app.

| Column | Type | Description |
| --- | --- | --- |
| `id` | `BIGINT` PK | |
| `user_id` | `BIGINT` FK → `users.id`, `ON DELETE CASCADE` | |
| `name` | `VARCHAR(60)` | 1-60 characters, spaces tidied up. |
| `created_at` | `DATETIME(6)` | |

Unique `(user_id, name)`; the API also refuses the same name with other letter case. Deleting a project sets `project_id` to `NULL` in its entries (the repository does it too, because SQLite does not enforce `ON DELETE SET NULL` by default): the videos stay in the history. Migration `3b8f6d2e9a41`.

### `analysis_jobs` (Phase 6)

| Column | Type | Description |
| --- | --- | --- |
| `id` | `CHAR(36)` PK | Random UUID4, generated by the application. It is the `job_id` of the API. |
| `user_id` | `BIGINT` FK → `users.id`, `ON DELETE CASCADE` | Who started the analysis. |
| `youtube_id` | `CHAR(11)` | Video to analyze. A value, not a foreign key: the `videos` row is created later, by the flow. |
| `language` | `CHAR(2)` | Summary language: `it` or `en`. |
| `status` | `VARCHAR(16)` | `queued` (waiting for a free worker or for another job on the same video), `running`, `done`, `error`. |
| `error_code` | `VARCHAR(32)` *null* | Domain error code with `error` (`youtube_blocked`, `video_too_long`, `summary_failed`, `job_interrupted`, …): the API turns it into a message in the job's language. |
| `report_id` | `BIGINT` FK → `reports.id`, `ON DELETE SET NULL` *null* | The report produced, with `done`. Index `ix_analysis_jobs_report_id`. |
| `created_at` | `DATETIME(6)` | Request time: the daily limit counts the jobs of the last 24 hours. |
| `updated_at` | `DATETIME(6)` | Last status change. |

Indexes:
- `ix_analysis_jobs_user_id_created_at` `(user_id, created_at)`: the daily limit (RNF-7), `WHERE user_id = ? AND created_at >= ?`. It also serves the foreign key on `user_id`;
- `ix_analysis_jobs_youtube_id_language_status` `(youtube_id, language, status)`: finds an active job for the same video and language (deduplication).

Reports taken from the cache create no job, so they do not count toward the limit. At startup the web server marks the jobs left `queued` or `running` by a stopped process as `error` / `job_interrupted`.

### 4.1 Analysis log (TODO item 1)

Written by [app/services/llm_log.py](../backend/app/services/llm_log.py) and `SqlLlmLog` in [app/db/repositories.py](../backend/app/db/repositories.py); read with `python main.py logs`. Plan and decisions: [PLAN-1-llm-log.md](plan_files/PLAN-1-llm-log.md).

```mermaid
erDiagram
    users |o--o{ analysis_runs : "user_id (SET NULL)"
    analysis_jobs |o--o{ analysis_runs : "job_id (SET NULL)"
    reports |o--o{ analysis_runs : "report_id (SET NULL)"
    analysis_runs |o--o{ llm_calls : "run_id (CASCADE)"
    llm_calls ||--o| llm_call_payloads : "call_id (CASCADE)"
```

- An **analysis run** is one request to analyze a video: from the CLI or the web, new, served from the cache, or failed. A web request that is refused before any work (bad link, daily limit) or that joins a job already active is not a run.
- An **LLM call** is one request sent to OpenAI. Retries and answers refused by our validation are calls too, so the sums of `llm_calls` are the real spending; `reports.cost_usd` is only the cost of the answers that made the report.
- The texts (prompts contain the transcript) are in `llm_call_payloads`, so the analytics queries never read them and the retention deletes them while the numbers stay.

#### `analysis_runs`

| Column | Type | Description |
| --- | --- | --- |
| `id` | `CHAR(36)` PK | UUID4. Its first 8 characters appear in the CLI log lines (`[run 1a2b3c4d]`) and in `logs`. |
| `source` | `VARCHAR(8)` | `cli` or `web`. |
| `user_id` | `BIGINT` FK → `users.id`, `ON DELETE SET NULL` *null* | Who asked; *null* from the CLI without login. |
| `job_id` | `CHAR(36)` FK → `analysis_jobs.id`, `ON DELETE SET NULL` *null* | The web job; *null* from the CLI and for web reports served from the cache. |
| `youtube_id` | `CHAR(11)` *null* | *null* when the link was not valid. |
| `video_title`, `video_duration_seconds` | `VARCHAR(500)`, `INT` *null* | Copies: the `videos` row may not exist (error before the metadata). |
| `language` | `CHAR(2)` | Summary language. |
| `prompt_version`, `model`, `reasoning_effort`, `app_version` | `VARCHAR` | Configuration at the start of the run. |
| `status` | `VARCHAR(16)` | `running`, then `done`, `cached` or `error`. |
| `error_code`, `error_detail` | `VARCHAR(32)`, `TEXT` *null* | Domain error code and technical detail; `internal_error` + the exception for a bug. |
| `path`, `chunks` | `VARCHAR(16)`, `INT` *null* | `single` or `map_reduce`, number of chunks; *null* from the cache. |
| `report_id` | `BIGINT` FK → `reports.id`, `ON DELETE SET NULL` *null* | Report produced or served. |
| `calls`, `input_tokens`, `output_tokens`, `cost_usd` | `INT`, `INT`, `INT`, `DECIMAL(10,6)` | Totals of the run's calls, updated in SQL at every call (also calls that end after the run failed). `cost_usd` is *null* if a call had no known price. |
| `started_at`, `finished_at`, `duration_ms` | `DATETIME(6)`, `DATETIME(6)` *null*, `INT` *null* | `finished_at` is *null* while running. |

Indexes: `ix_analysis_runs_user_id_started_at` (analytics of one user, TODO item 5; also serves the FK), `ix_analysis_runs_youtube_id_language`, `ix_analysis_runs_status_started_at`, `ix_analysis_runs_job_id`, `ix_analysis_runs_report_id`.

#### `llm_calls`

| Column | Type | Description |
| --- | --- | --- |
| `id` | `BIGINT` PK | |
| `run_id` | `CHAR(36)` FK → `analysis_runs.id`, `ON DELETE CASCADE` *null* | *null* for a manual call outside an analysis (`python -m app.utils.call_llm`). |
| `seq` | `INT` | Order in the run, from 1. |
| `step` | `VARCHAR(32)` | `summarize_whole`, `summarize_low_speech`, `map`, `combine`, `manual`. |
| `chunk_index` | `INT` *null* | Chunk of the Map step, from 0 (`logs show` prints it from 1). |
| `attempt` | `INT` | From 1, counted per (run, step, chunk): PocketFlow does not track it in the parallel Map step. |
| `model`, `response_model` | `VARCHAR(64)` | Requested model and the dated snapshot that answered. |
| `reasoning_effort`, `max_output_tokens`, `output_schema` | | Request parameters; `output_schema` is `Summary` or `ChunkNotes`. |
| `status` | `VARCHAR(16)` | `ok`, `rejected` (refused by our validation and retried), `incomplete`, `refused`, `api_error`. |
| `error` | `TEXT` *null* | Reason: validation message, `incomplete_details`, exception. |
| `response_id` | `VARCHAR(128)` *null* | OpenAI response id, to find the call in the provider's dashboard. |
| `input_tokens`, `cached_input_tokens`, `output_tokens`, `reasoning_tokens` | `INT` | Cached tokens are part of the input, reasoning tokens part of the output. |
| `cost_usd` | `DECIMAL(10,6)` *null* | Cached input at its own price; 0 for an API error (no answer, nothing billed); *null* only for a model with no known price. |
| `started_at`, `finished_at`, `duration_ms` | `DATETIME(6)`, `DATETIME(6)`, `INT` | |

Indexes: `ix_llm_calls_run_id_seq` (the calls of a run in order; also serves the FK), `ix_llm_calls_started_at`.

#### `llm_call_payloads`

| Column | Type | Description |
| --- | --- | --- |
| `call_id` | `BIGINT` PK, FK → `llm_calls.id`, `ON DELETE CASCADE` | 1:1 with the call. |
| `system_prompt`, `user_prompt` | `MEDIUMTEXT` | Exactly what was sent. `MEDIUMTEXT` (16 MB): the user prompt holds the transcript and `TEXT` stops at 64 KB. |
| `response_text` | `MEDIUMTEXT` *null* | Raw answer (the JSON of the structured output, also when rejected; the refusal text); *null* with `api_error`. |
| `created_at` | `DATETIME(6)` | Index `ix_llm_call_payloads_created_at`, for the retention. |

Rows are not written with `LLM_LOG_PAYLOADS=false`, and are deleted after `LLM_LOG_PAYLOAD_DAYS` (default 30) at web server start or with `python main.py logs purge`. With `LLM_LOG=false` none of the three tables is written. Next to the database, every analysis is also a Markdown file in `app/logs/` (`LOGS_DIR`, see [architecture.md, section 2.3](architecture.md#23-analysis-log-todo-item-1)); without MySQL those files are the whole log.

### `alembic_version`

Managed by Alembic: one row with the revision the schema is at (`7d4e2b9c1a6f`). Never edit it by hand.

### Referential actions

| Deleted row | Effect |
| --- | --- |
| a user | their sessions, history entries and jobs are deleted; reports stay (they are a shared cache); their analysis runs stay, with `user_id` *null* (the spending is still counted) |
| a video | its transcripts and reports are deleted, and with the reports the history entries that point to them; the jobs stay, with `report_id` set to *null* |
| a report | the history entries that point to it are deleted; the jobs that produced it keep their status, with `report_id` *null* |
| a history entry (`forget <id>`) | nothing else: the report stays in the cache for other users |
| a job or a report | the analysis runs that point to it stay, with `job_id` / `report_id` *null* |
| an analysis run | its LLM calls and their payloads are deleted |

### Who writes each table

| Table | Written by | When |
| --- | --- | --- |
| `users` | `UserRepository.create`, `update_password_hash` | `register`; login with old hash parameters |
| `sessions` | `UserRepository.create_session`, `delete_session` | `login` (all expired sessions deleted too), `logout` |
| `videos` | `_get_or_create_video`, `_update_video` | first transcript or report of a video; every report save |
| `transcripts` | `SqlTranscriptStore.save` | `FetchTranscript` node, only on a cache miss |
| `reports` | `SqlReportStore.save` | `SaveReport` node, after a new summary |
| `user_reports` | `SqlHistoryStore.add`, `HistoryRepository.remove` | `SaveReport` for new and cached reports of a logged-in user; a cached report asked from the web (`JobService.submit`); `forget` and `DELETE /api/history/{id}` |
| `analysis_jobs` | `JobRepository` | `POST /api/analyses` on a cache miss (`queued`); the worker (`running`, `done`, `error`); web server startup (`job_interrupted`) |
| `analysis_runs` | `SqlLlmLog.start_run`, `finish_run`, `record_call` (totals) | `analyze_async` (CLI and web worker) at the start and at the end; `JobService.submit` for a web report served from the cache |
| `llm_calls` | `SqlLlmLog.record_call`, `mark_rejected` | every request in `app/utils/call_llm.py`; a node whose validation refuses the answer |
| `llm_call_payloads` | `SqlLlmLog.record_call`, `purge_payloads` | with the call (if `LLM_LOG_PAYLOADS`); deleted at web server start and by `logs purge` |

## 5. Sample data

The development database `yve` is still empty: real runs are waiting for YouTube to unblock the IP. The rows below come from the test database `yve_test`, filled by [experiments/sample_db.py](../backend/experiments/sample_db.py):
- it rebuilds the schema with the Alembic migrations;
- it writes through the app's own repositories and account service, so the rows have the same shape as real ones;
- it calls neither YouTube nor the LLM;
- it never writes to `yve`, so the real cache is not polluted.

Transcripts and summaries are synthetic (`Synthetic transcript text…`, `[sample]`); titles and durations are those of the videos used in the earlier phases; tokens and costs are estimates based on the Phase 1 measurements. Users: `alice@example.com`, `bob@example.com`, `carla@example.com` (password `sample-password`).

The script simulates 9 requests, as the web API would handle them:
- `alice` and `bob` both ask for `aircAruvnKk` in Italian: the first request runs a job and creates report 1; the second takes it from the cache, with no job (history rows 1 and 3);
- `carla` asks for the same video in English: a new job and a new report (id 5) for the same video;
- `kCc8FmEb1nY` is asked in `it` by `alice` and in `en` by `bob`: two jobs, two reports of the same video.

Besides the 8 jobs that produced a report, there are two more: one ended in `youtube_blocked`, one still `queued`.

To regenerate it, and to see the first 5 rows of the real database:

```bash
cd backend
uv run python experiments/sample_db.py seed                           # rebuild and fill yve_test
uv run python experiments/sample_db.py snapshot                       # first 5 rows, Markdown
uv run python experiments/sample_db.py snapshot --url "$DATABASE_URL" # same, on the real yve
```

The MySQL tests reset `yve_test`: run `seed` again after `pytest`. The same 5 rows can be read in SQL with `SELECT * FROM <table> ORDER BY id LIMIT 5;` (`ORDER BY created_at` for `analysis_jobs`).

### 5.1 First 5 rows of every table

Long values are shortened in the tables: hashes to 24 characters, `segments` to its first element, `report` to a short description.

#### `users` (3 rows)

| id | email | password_hash | created_at |
| --- | --- | --- | --- |
| 1 | alice@example.com | $argon2id$v=19$m=65536,t… | 2026-12-15 20:08:48.059372 |
| 2 | bob@example.com | $argon2id$v=19$m=65536,t… | 2026-12-15 20:08:48.083466 |
| 3 | carla@example.com | $argon2id$v=19$m=65536,t… | 2026-12-15 20:08:48.105993 |

#### `sessions` (4 rows)

`alice` logged in twice (rows 1 and 3): one session per device, each with its own token.

| id | user_id | token_hash | created_at | expires_at |
| --- | --- | --- | --- | --- |
| 1 | 1 | d4d5ecb303978f9fc17df427… | 2026-12-15 20:08:48.131501 | 2027-01-14 20:08:48.129950 |
| 2 | 2 | cdceff949973deb98b8cbf47… | 2026-12-15 20:08:48.155678 | 2027-01-14 20:08:48.154820 |
| 3 | 1 | 98bc1583489a89cefb23c67b… | 2026-12-15 20:08:48.179444 | 2027-01-14 20:08:48.178539 |
| 4 | 3 | dbb10dd9bff4ad5ca16af791… | 2026-12-15 20:08:48.203668 | 2027-01-14 20:08:48.202834 |

#### `videos` (6 rows)

`description` and `published_at` are *null*: metadata from oEmbed. `fetched_at` does not follow `id`: the row is created with the transcript and updated when the report is saved.

| id | youtube_id | title | channel | description | duration_seconds | published_at | thumbnail_url | fetched_at |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | aircAruvnKk | But what is a neural network? \| Deep learning chapter 1 | 3Blue1Brown | NULL | 1120 | NULL | https://i.ytimg.com/vi/aircAruvnKk/hqdefault.jpg | 2026-12-15 20:08:48.276298 |
| 2 | IHZwWFHWa-w | Gradient descent, how neural networks learn \| DL2 | 3Blue1Brown | NULL | 1233 | NULL | https://i.ytimg.com/vi/IHZwWFHWa-w/hqdefault.jpg | 2026-12-15 20:08:48.301401 |
| 3 | kCc8FmEb1nY | Let's build GPT: from scratch, in code, spelled out. | Andrej Karpathy | NULL | 6980 | NULL | https://i.ytimg.com/vi/kCc8FmEb1nY/hqdefault.jpg | 2026-12-15 20:08:48.258027 |
| 4 | u4ZoJKF_VuA | Start with why -- how great leaders inspire action | TEDx Talks | NULL | 1084 | NULL | https://i.ytimg.com/vi/u4ZoJKF_VuA/hqdefault.jpg | 2026-12-15 20:08:48.292787 |
| 5 | dQw4w9WgXcQ | Rick Astley - Never Gonna Give You Up (Official Video) | Rick Astley | NULL | 213 | NULL | https://i.ytimg.com/vi/dQw4w9WgXcQ/hqdefault.jpg | 2026-12-15 20:08:48.267022 |

#### `transcripts` (6 rows)

| id | video_id | language_code | is_generated | segments | fetched_at |
| --- | --- | --- | --- | --- | --- |
| 1 | 1 | en | 0 | `[{"text": "Synthetic transcript text at second 0.", "start": 0.0, "duration": 5.0}, …]` (224 segments) | 2026-12-15 20:08:48.207910 |
| 2 | 2 | en | 0 | `[{"text": "Synthetic transcript text at second 0.", "start": 0.0, "duration": 5.0}, …]` (247 segments) | 2026-12-15 20:08:48.211315 |
| 3 | 3 | en | 1 | `[{"text": "Synthetic transcript text at second 0.", "start": 0.0, "duration": 5.0}, …]` (1396 segments) | 2026-12-15 20:08:48.215858 |
| 4 | 4 | en | 0 | `[{"text": "Synthetic transcript text at second 0.", "start": 0.0, "duration": 5.0}, …]` (217 segments) | 2026-12-15 20:08:48.225599 |
| 5 | 5 | en | 0 | `[{"text": "Synthetic transcript text at second 0.", "start": 0.0, "duration": 5.0}, …]` (43 segments) | 2026-12-15 20:08:48.229647 |

#### `reports` (8 rows)

Rows 2 and 3 are the same video in two languages; rows 1 and 5 too.

| id | video_id | language | prompt_version | model | report | input_tokens | output_tokens | cost_usd | created_at |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | 1 | it | v2 | gpt-5.4-mini | `{video, summary, meta}`: 3 sections, 5 key points, 1067 bytes | 3960 | 850 | 0.006795 | 2026-12-15 20:08:48.238991 |
| 2 | 3 | it | v2 | gpt-5.4-mini | `{video, summary, meta}`: 12 sections, 5 key points, 1820 bytes | 21540 | 2200 | 0.026055 | 2026-12-15 20:08:48.248060 |
| 3 | 3 | en | v2 | gpt-5.4-mini | `{video, summary, meta}`: 12 sections, 5 key points, 1736 bytes | 21540 | 2200 | 0.026055 | 2026-12-15 20:08:48.258812 |
| 4 | 5 | it | v2 | gpt-5.4-mini | `{video, summary, meta}`: 1 sections, 5 key points, 901 bytes | 1239 | 550 | 0.003404 | 2026-12-15 20:08:48.267835 |
| 5 | 1 | en | v2 | gpt-5.4-mini | `{video, summary, meta}`: 3 sections, 5 key points, 1037 bytes | 3960 | 850 | 0.006795 | 2026-12-15 20:08:48.277147 |

#### `user_reports` (9 rows)

Report 1 is in the history of users 1 and 2 (rows 1 and 3): one report, generated once, shared by two users.

| id | user_id | report_id | requested_at | is_favorite |
| --- | --- | --- | --- | --- |
| 1 | 1 | 1 | 2026-12-15 20:08:48.242799 | 0 |
| 2 | 1 | 2 | 2026-12-15 20:08:48.251616 | 0 |
| 3 | 2 | 1 | 2026-12-15 20:08:48.253609 | 0 |
| 4 | 2 | 3 | 2026-12-15 20:08:48.262367 | 0 |
| 5 | 1 | 4 | 2026-12-15 20:08:48.271555 | 0 |

#### `analysis_jobs` (10 rows)

Sorted by `created_at` (the key is a UUID). Each job that ran points to its report; `bob`'s request for report 1 came from the cache, so it has no job.

| id | user_id | youtube_id | language | status | error_code | report_id | created_at | updated_at |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 828ba79e-0f48-4091-8625-97b41f519cd8 | 1 | aircAruvnKk | it | done | NULL | 1 | 2026-12-15 20:08:48.233963 | 2026-12-15 20:08:48.240105 |
| 99d214e4-8c76-43f4-bda9-4a0f5153ac85 | 1 | kCc8FmEb1nY | it | done | NULL | 2 | 2026-12-15 20:08:48.244105 | 2026-12-15 20:08:48.249703 |
| d5cd2820-dda3-4e7e-8b69-bf5912060720 | 2 | kCc8FmEb1nY | en | done | NULL | 3 | 2026-12-15 20:08:48.254864 | 2026-12-15 20:08:48.260178 |
| 31e9c021-a211-4613-8c07-9d7ecbf6f324 | 1 | dQw4w9WgXcQ | it | done | NULL | 4 | 2026-12-15 20:08:48.263859 | 2026-12-15 20:08:48.269114 |
| b436b15b-d70e-420f-9949-aada86d95d92 | 3 | aircAruvnKk | en | done | NULL | 5 | 2026-12-15 20:08:48.273025 | 2026-12-15 20:08:48.278228 |

#### `alembic_version` (1 row)

| version_num |
| --- |
| 9eebcf9085e6 |

### 5.2 A full `report` value

`reports.report` of row 4 (`SELECT JSON_PRETTY(report) FROM reports WHERE id = 4;`). MySQL stores JSON in a binary format and returns the keys in its own order, not in the order they were written.

```json
{
  "meta": {
    "model": "gpt-5.4-mini",
    "cost_usd": 0.003404,
    "created_at": "2026-12-15T20:08:48+00:00",
    "low_speech": false,
    "input_tokens": 1239,
    "output_tokens": 550,
    "prompt_version": "v2",
    "metadata_source": "oembed",
    "transcript_language": "en",
    "transcript_auto_generated": false
  },
  "video": {
    "id": "dQw4w9WgXcQ",
    "url": "https://www.youtube.com/watch?v=dQw4w9WgXcQ",
    "title": "Rick Astley - Never Gonna Give You Up (Official Video)",
    "channel": "Rick Astley",
    "description": null,
    "published_at": null,
    "thumbnail_url": "https://i.ytimg.com/vi/dQw4w9WgXcQ/hqdefault.jpg",
    "duration_seconds": 213
  },
  "summary": {
    "tldr": "[sample] Contenuto di esempio.",
    "language": "it",
    "sections": [
      {
        "title": "Sezione 1",
        "content": "Contenuto di esempio.",
        "start_seconds": 0
      }
    ],
    "key_points": ["[sample] 1", "[sample] 2", "[sample] 3", "[sample] 4", "[sample] 5"],
    "conclusions": "[sample] Contenuto di esempio."
  }
}
```

## 6. Planned changes

- **YouTube Data API** (open point): it would fill `videos.description` and `videos.published_at`, and give the duration before the transcript is downloaded.
