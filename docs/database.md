# Database

Reference for the MySQL database added in Phase 5: conceptual (ER) schema, logical schema, physical details and sample rows of every table. How it was built and why is in [phases/05-mysql-accounts.md](phases/05-mysql-accounts.md); how to open a shell and run queries is in the [README](../README.md#querying-the-database).

## 1. Overview

| | |
| --- | --- |
| DBMS | MySQL 8.4 LTS (8.4.13), Docker service `db` ([docker-compose.yml](../docker-compose.yml)) |
| Storage engine | InnoDB (transactions, foreign keys) |
| Character set | `utf8mb4`, collation `utf8mb4_0900_ai_ci` (emoji and any script in titles) |
| Databases | `yve` (development), `yve_test` (tests, reset by every MySQL test run) |
| Application user | `yve_app`: all rights on `yve` and `yve_test` only, never root |
| Schema source | SQLAlchemy models in [app/db/models.py](../app/db/models.py) |
| Migrations | Alembic, [app/db/migrations/versions/](../app/db/migrations/versions/); current revision `386a8b08dd4e` (initial schema) |
| Access from code | [app/db/repositories.py](../app/db/repositories.py), chosen by [app/services/backend.py](../app/services/backend.py) when `DATABASE_URL` is set |

The same models also run on in-memory SQLite in the fast tests. The only differences: `BIGINT` keys become `INTEGER` (SQLite auto-increments only `INTEGER PRIMARY KEY`) and `DATETIME(6)` becomes SQLite's text datetime.

All datetimes are UTC without a time zone, written by the application (`utcnow()`). `DATETIME(6)` keeps microseconds, so two history entries written in the same second still have an order.

## 2. Conceptual schema (ER)

Five entities and four relationships. The history is the many-to-many relationship *requests* between users and reports, with its own attributes.

```mermaid
flowchart LR
    U[USER]
    S[SESSION]
    V[VIDEO]
    T[TRANSCRIPT]
    R[REPORT]

    OPENS{opens}
    REQ{requests}
    HAS{has}
    SUM{summarized in}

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

### Relationships

| Relationship | Between | Cardinality | Notes |
| --- | --- | --- | --- |
| opens | USER – SESSION | 1 : N | Deleting a user deletes its sessions. |
| requests (history) | USER – REPORT | N : M | Attributes `requested_at`, `is_favorite`. Asking again for the same report updates `requested_at`, it does not add a second entry. |
| has | VIDEO – TRANSCRIPT | 1 : N | One track per (language, manual/auto-generated). Today the flow saves one track per video. |
| summarized in | VIDEO – REPORT | 1 : N | One report per (language, prompt version): `it` and `en`, and a new report when the prompt changes. |

Business rules that the schema alone does not enforce (checked by the code):
- `language` is `it` or `en` (Pydantic `Literal` in [app/core/schemas.py](../app/core/schemas.py));
- a user sees a report only through their own history (`HistoryRepository.get_report`);
- expired sessions are refused, and deleted at the next login of any user;
- a video longer than `MAX_VIDEO_SECONDS` never gets a report.

## 3. Logical schema

The N:M relationship becomes the table `user_reports`; the 1:N relationships become foreign keys on the N side. Every table has a surrogate key `id` (`BIGINT AUTO_INCREMENT`); the natural keys are `UNIQUE` constraints.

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
user_reports (id PK, user_id FK → users, report_id FK → reports, requested_at, is_favorite)
              UQ (user_id, report_id)
```

```mermaid
erDiagram
    users ||--o{ sessions : "user_id"
    users ||--o{ user_reports : "user_id"
    reports ||--o{ user_reports : "report_id"
    videos ||--o{ transcripts : "video_id"
    videos ||--o{ reports : "video_id"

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
    }
```

The schema is in third normal form, with one deliberate exception: the `report` JSON repeats the video metadata and the token counts. The JSON is the canonical report ([01-analysis.md, section 7](phases/01-analysis.md#7-report-format-15)), returned as it is by `show` and by the future web API. The repeated values are columns too, so they can be filtered and summed in SQL (costs per day, videos per channel). The reasons are in [architecture.md, section 3](architecture.md#3-data-schema-final-phase-5).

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
| `prompt_version` | `VARCHAR(16)` | `PROMPT_VERSION` in [app/core/prompts.py](../app/core/prompts.py) (now `v2`). A new version means new reports; the old ones stay. |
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

Unique `(user_id, report_id)`: one entry per user and report. Index `ix_user_reports_user_id_requested_at` serves the history query (`WHERE user_id = ? ORDER BY requested_at DESC`).

### `alembic_version`

Managed by Alembic: one row with the revision the schema is at (`386a8b08dd4e`). Never edit it by hand.

### Referential actions

| Deleted row | Effect |
| --- | --- |
| a user | their sessions and history entries are deleted; reports stay (they are a shared cache) |
| a video | its transcripts and reports are deleted, and with the reports the history entries that point to them |
| a report | the history entries that point to it are deleted |
| a history entry (`forget <id>`) | nothing else: the report stays in the cache for other users |

### Who writes each table

| Table | Written by | When |
| --- | --- | --- |
| `users` | `UserRepository.create`, `update_password_hash` | `register`; login with old hash parameters |
| `sessions` | `UserRepository.create_session`, `delete_session` | `login` (all expired sessions deleted too), `logout` |
| `videos` | `_get_or_create_video`, `_update_video` | first transcript or report of a video; every report save |
| `transcripts` | `SqlTranscriptStore.save` | `FetchTranscript` node, only on a cache miss |
| `reports` | `SqlReportStore.save` | `SaveReport` node, after a new summary |
| `user_reports` | `SqlHistoryStore.add`, `HistoryRepository.remove` | `SaveReport` for new and cached reports of a logged-in user; `forget` |

## 5. Sample data

The development database `yve` is still empty: real runs are waiting for YouTube to unblock the IP. The rows below come from the test database `yve_test`, filled by [experiments/sample_db.py](../experiments/sample_db.py):
- it rebuilds the schema with the Alembic migrations;
- it writes through the app's own repositories and account service, so the rows have the same shape as real ones;
- it calls neither YouTube nor the LLM;
- it never writes to `yve`, so the real cache is not polluted.

Transcripts and summaries are synthetic (`Synthetic transcript text…`, `[sample]`); titles and durations are those of the videos used in the earlier phases; tokens and costs are estimates based on the Phase 1 measurements. Users: `alice@example.com`, `bob@example.com`, `carla@example.com` (password `sample-password`).

The script simulates 9 requests:
- `alice` and `bob` both ask for `aircAruvnKk` in Italian: the second request reuses report 1 from the cache (history rows 1 and 3);
- `carla` asks for the same video in English: a new report (id 5) for the same video;
- `kCc8FmEb1nY` is asked in `it` by `alice` and in `en` by `bob`: two reports of the same video.

To regenerate it, and to see the first 5 rows of the real database:

```bash
uv run python experiments/sample_db.py seed                           # rebuild and fill yve_test
uv run python experiments/sample_db.py snapshot                       # first 5 rows, Markdown
uv run python experiments/sample_db.py snapshot --url "$DATABASE_URL" # same, on the real yve
```

The MySQL tests reset `yve_test`: run `seed` again after `pytest`. The same 5 rows can be read in SQL with `SELECT * FROM <table> ORDER BY id LIMIT 5;`.

### 5.1 First 5 rows of every table

Long values are shortened in the tables: hashes to 24 characters, `segments` to its first element, `report` to a short description.

#### `users` (3 rows)

| id | email | password_hash | created_at |
| --- | --- | --- | --- |
| 1 | alice@example.com | $argon2id$v=19$m=65536,t… | 2026-12-15 19:53:04.975021 |
| 2 | bob@example.com | $argon2id$v=19$m=65536,t… | 2026-12-15 19:53:04.998769 |
| 3 | carla@example.com | $argon2id$v=19$m=65536,t… | 2026-12-15 19:53:05.021406 |

#### `sessions` (4 rows)

`alice` logged in twice (rows 1 and 3): one session per device, each with its own token.

| id | user_id | token_hash | created_at | expires_at |
| --- | --- | --- | --- | --- |
| 1 | 1 | 74a4d19c0e3c266a0fd7b263… | 2026-12-15 19:53:05.046428 | 2027-01-14 19:53:05.045147 |
| 2 | 2 | 585f89b70e025aee795e3d31… | 2026-12-15 19:53:05.070449 | 2027-01-14 19:53:05.069526 |
| 3 | 1 | 01ffabca17c81c4d5a7ccaf4… | 2026-12-15 19:53:05.094196 | 2027-01-14 19:53:05.093354 |
| 4 | 3 | 5691792b5779ab7c8e1d3e14… | 2026-12-15 19:53:05.117946 | 2027-01-14 19:53:05.117104 |

#### `videos` (6 rows)

`description` and `published_at` are *null*: metadata from oEmbed. `fetched_at` does not follow `id`: the row is created with the transcript and updated when the report is saved.

| id | youtube_id | title | channel | description | duration_seconds | published_at | thumbnail_url | fetched_at |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | aircAruvnKk | But what is a neural network? \| Deep learning chapter 1 | 3Blue1Brown | NULL | 1120 | NULL | https://i.ytimg.com/vi/aircAruvnKk/hqdefault.jpg | 2026-12-15 19:53:05.173169 |
| 2 | IHZwWFHWa-w | Gradient descent, how neural networks learn \| DL2 | 3Blue1Brown | NULL | 1233 | NULL | https://i.ytimg.com/vi/IHZwWFHWa-w/hqdefault.jpg | 2026-12-15 19:53:05.186084 |
| 3 | kCc8FmEb1nY | Let's build GPT: from scratch, in code, spelled out. | Andrej Karpathy | NULL | 6980 | NULL | https://i.ytimg.com/vi/kCc8FmEb1nY/hqdefault.jpg | 2026-12-15 19:53:05.164795 |
| 4 | u4ZoJKF_VuA | Start with why -- how great leaders inspire action | TEDx Talks | NULL | 1084 | NULL | https://i.ytimg.com/vi/u4ZoJKF_VuA/hqdefault.jpg | 2026-12-15 19:53:05.182050 |
| 5 | dQw4w9WgXcQ | Rick Astley - Never Gonna Give You Up (Official Video) | Rick Astley | NULL | 213 | NULL | https://i.ytimg.com/vi/dQw4w9WgXcQ/hqdefault.jpg | 2026-12-15 19:53:05.169177 |

#### `transcripts` (6 rows)

| id | video_id | language_code | is_generated | segments | fetched_at |
| --- | --- | --- | --- | --- | --- |
| 1 | 1 | en | 0 | `[{"text": "Synthetic transcript text at second 0.", "start": 0.0, "duration": 5.0}, …]` (224 segments) | 2026-12-15 19:53:05.124624 |
| 2 | 2 | en | 0 | `[{"text": "Synthetic transcript text at second 0.", "start": 0.0, "duration": 5.0}, …]` (247 segments) | 2026-12-15 19:53:05.128463 |
| 3 | 3 | en | 1 | `[{"text": "Synthetic transcript text at second 0.", "start": 0.0, "duration": 5.0}, …]` (1396 segments) | 2026-12-15 19:53:05.133124 |
| 4 | 4 | en | 0 | `[{"text": "Synthetic transcript text at second 0.", "start": 0.0, "duration": 5.0}, …]` (217 segments) | 2026-12-15 19:53:05.143807 |
| 5 | 5 | en | 0 | `[{"text": "Synthetic transcript text at second 0.", "start": 0.0, "duration": 5.0}, …]` (43 segments) | 2026-12-15 19:53:05.147709 |

#### `reports` (8 rows)

Rows 2 and 3 are the same video in two languages; rows 1 and 5 too.

| id | video_id | language | prompt_version | model | report | input_tokens | output_tokens | cost_usd | created_at |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | 1 | it | v2 | gpt-5.4-mini | `{video, summary, meta}`: 3 sections, 5 key points, 1067 bytes | 3960 | 850 | 0.006795 | 2026-12-15 19:53:05.153656 |
| 2 | 3 | it | v2 | gpt-5.4-mini | `{video, summary, meta}`: 12 sections, 5 key points, 1820 bytes | 21540 | 2200 | 0.026055 | 2026-12-15 19:53:05.159210 |
| 3 | 3 | en | v2 | gpt-5.4-mini | `{video, summary, meta}`: 12 sections, 5 key points, 1736 bytes | 21540 | 2200 | 0.026055 | 2026-12-15 19:53:05.165673 |
| 4 | 5 | it | v2 | gpt-5.4-mini | `{video, summary, meta}`: 1 sections, 5 key points, 901 bytes | 1239 | 550 | 0.003404 | 2026-12-15 19:53:05.169949 |
| 5 | 1 | en | v2 | gpt-5.4-mini | `{video, summary, meta}`: 3 sections, 5 key points, 1037 bytes | 3960 | 850 | 0.006795 | 2026-12-15 19:53:05.173959 |

#### `user_reports` (9 rows)

Report 1 is in the history of users 1 and 2 (rows 1 and 3): one report, generated once, shared by two users.

| id | user_id | report_id | requested_at | is_favorite |
| --- | --- | --- | --- | --- |
| 1 | 1 | 1 | 2026-12-15 19:53:05.156377 | 0 |
| 2 | 1 | 2 | 2026-12-15 19:53:05.161112 | 0 |
| 3 | 2 | 1 | 2026-12-15 19:53:05.163109 | 0 |
| 4 | 2 | 3 | 2026-12-15 19:53:05.167464 | 0 |
| 5 | 1 | 4 | 2026-12-15 19:53:05.171537 | 0 |

#### `alembic_version` (1 row)

| version_num |
| --- |
| 386a8b08dd4e |

### 5.2 A full `report` value

`reports.report` of row 4 (`SELECT JSON_PRETTY(report) FROM reports WHERE id = 4;`). MySQL stores JSON in a binary format and returns the keys in its own order, not in the order they were written.

```json
{
  "meta": {
    "model": "gpt-5.4-mini",
    "cost_usd": 0.003404,
    "created_at": "2026-12-15T19:53:05+00:00",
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

- **Phase 6**: table `analysis_jobs` (web analyses in the background, with deduplication of the same video requested twice), in a new Alembic migration. Draft in [architecture.md, section 3](architecture.md#3-data-schema-final-phase-5).
- **YouTube Data API** (open point): it would fill `videos.description` and `videos.published_at`, and give the duration before the transcript is downloaded.
