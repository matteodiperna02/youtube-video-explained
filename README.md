# YouTube-video-explained

Turn any YouTube video into a clear, structured report: preview, title, description and full summary. Built step by step with PocketFlow (LLM workflows), Python, MySQL and FastAPI on the backend, and React + TypeScript on the frontend. Users keep a history of analyzed videos. The repo documents every phase, from analysis to deploy.

> Status: **Phase 7 implemented, frontend and backend split**: a React + TypeScript single-page app ([`frontend/`](frontend/): Vite, Tailwind, shadcn/ui, TanStack Query, types generated from the OpenAPI schema) on top of the FastAPI JSON API ([`backend/`](backend/)): sign up, analyze with live progress, report with clickable timestamps and an embedded player, history with search, Markdown export, light/dark theme, English and Italian. Underneath: MySQL 8, accounts and per-user history (Phase 5). 260 backend and 70 frontend tests. Long videos use Map-Reduce: a 3-hour transcript is summarized in 30 s for $0.08. Real-video checks (Phases 3-7) are pending while YouTube blocks the IP. Next: Phase 8, tests and CI.

## Phases

Each phase has a page in [`docs/phases/`](docs/phases/) and a git tag. The full plan is in [`docs/phases/complete-roadmap.md`](docs/phases/complete-roadmap.md).

| # | Phase | Status | Docs |
| --- | --- | --- | --- |
| 0 | Setup and PocketFlow study | Done | [00-setup](docs/phases/00-setup.md) |
| 1 | Requirements analysis | Done | [01-analysis](docs/phases/01-analysis.md) |
| 2 | System design | Done | [02-design](docs/phases/02-design.md) |
| 3 | Core backend (CLI) | Implemented, real-video check pending | [03-backend-cli](docs/phases/03-backend-cli.md) |
| 4 | Summary quality and Map-Reduce | Implemented, 5-video comparison pending | [04-quality-map-reduce](docs/phases/04-quality-map-reduce.md) |
| 5 | MySQL, accounts and history | Implemented, real-video check pending | [05-mysql-accounts](docs/phases/05-mysql-accounts.md) |
| 6 | Web API (FastAPI) | Implemented, real-video check pending | [06-web-api](docs/phases/06-web-api.md) |
| 7 | Web frontend | Implemented, browser and real-video check pending | [07-web-frontend](docs/phases/07-web-frontend.md) |
| 7b | UI/UX review | Implemented, browser check pending | [07b-ui-ux-review](docs/phases/07b-ui-ux-review.md) |
| 8 | Tests and CI | To do | |
| 9 | Deploy | To do | |
| 10 | Final docs and release | To do | |

## Quick start

Requires [uv](https://docs.astral.sh/uv/) (it installs Python 3.12 for you), [Node.js](https://nodejs.org/) 22 or newer, and Docker Desktop for MySQL.

To see the site in the browser with one command:

```bash
scripts/start.sh             # uv sync, npm ci, MySQL, migrations, API + Vite, opens http://127.0.0.1:5173/
scripts/start.sh --prod      # builds the frontend once; the API serves it on http://127.0.0.1:8000/
scripts/stop.sh              # stops the servers and MySQL (data kept; --wipe deletes them)
```

`start.sh` also takes `--port <n>` (API port) and `--no-browser`. Ctrl+C stops the servers; MySQL keeps running. In development the site is the Vite server on port 5173, which forwards `/api` and `/docs` to the API on port 8000: same origin, so cookies work as in production.

### Backend (`backend/`)

```bash
cp .env.example .env         # at the repo root: set OPENAI_API_KEY and the MySQL passwords
docker compose up -d db      # MySQL 8 (optional: without DATABASE_URL, files and no accounts)
cd backend
uv sync                      # create .venv and install dependencies
uv run alembic upgrade head  # create the database schema
uv run pytest                # run the tests
uv run python -m app.utils.call_llm                       # test LLM call
uv run python main.py register --email you@example.com    # then: login --email ...
uv run python main.py analyze --url <youtube-url> --lang it --format md   # report in output/
uv run python main.py history                             # your videos; reopen with: show <id>
uv run uvicorn app.web.main:create_app --factory --reload # API: http://127.0.0.1:8000/docs
uv run python -m app.web.openapi > ../frontend/openapi.json   # export the API schema
uv run python experiments/branching_flow.py <youtube-url>  # PocketFlow exercise
```

### Frontend (`frontend/`)

```bash
cd frontend
npm ci                       # install dependencies
npm run dev                  # http://127.0.0.1:5173/ (needs the API on :8000)
npm test                     # Vitest + Testing Library + MSW
npm run typecheck            # tsc
npm run lint                 # oxlint
npm run format               # Prettier
npm run gen:api              # export the API schema and regenerate src/api/schema.d.ts
npm run build                # dist/, served by the API when FRONTEND_DIST points to it
```

After changing the API, run `npm run gen:api`: a backend test fails while `frontend/openapi.json` is out of date, and `tsc` then shows every frontend line that no longer matches.

## Querying the database

MySQL runs in the `db` container. The database is `yve` and the test database is `yve_test`. The full documentation (ER schema, logical schema, columns, sample rows) is in [`docs/database.md`](docs/database.md) and the models are in [`backend/app/db/models.py`](backend/app/db/models.py).

Open a MySQL shell inside the container. The credentials are read from the container environment, so there is no password to type:

```bash
docker compose exec db sh -c 'mysql -u"$MYSQL_USER" -p"$MYSQL_PASSWORD" "$MYSQL_DATABASE"'
```

Useful queries:

```sql
SHOW TABLES;                       -- users, sessions, videos, transcripts, reports, user_reports, analysis_jobs, alembic_version
DESCRIBE reports;                  -- columns of a table
SHOW CREATE TABLE user_reports\G   -- full definition: indexes, foreign keys, ON DELETE CASCADE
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

To run a single query without opening the shell:

```bash
docker compose exec db sh -c 'mysql -u"$MYSQL_USER" -p"$MYSQL_PASSWORD" "$MYSQL_DATABASE" -e "SHOW TABLES;"'
```

To use a graphical client (DBeaver, MySQL Workbench or a VS Code MySQL extension), connect to host `127.0.0.1`, port `3306` (`MYSQL_PORT`), database `yve`, user `yve_app` with the `MYSQL_PASSWORD` from `.env`. DBeaver and Workbench can also draw the ER diagram.

## Repository layout

```
backend/            Python, managed with uv (pyproject.toml, alembic.ini, main.py = CLI)
  app/
    core/           PocketFlow nodes and flows
    utils/          call_llm, YouTube, chunking, rendering
    db/             SQLAlchemy models, repositories, Alembic migrations
    services/       use cases shared by CLI and web: analysis, accounts, avatars, jobs
    cli/            analyze, register, login, history, show, logs
    web/            FastAPI JSON API (auth, account, analyses as background jobs, history),
                    OpenAPI export, serving of the built frontend
  tests/
  experiments/      small learning exercises
frontend/           React 19 + TypeScript single-page app, built with Vite
  src/
    api/            generated schema types, typed client (CSRF, language), TanStack Query hooks
    components/     app shell, sidebar, menus, forms; ui/ = shadcn/ui components
    pages/          one file per page, with its tests
    i18n/           Italian texts (English is the key), report labels
    lib/            preferences, YouTube links, formatting
  openapi.json      API schema the types are generated from
scripts/            start.sh and stop.sh
docs/               roadmap, architecture, design doc, database reference, one page per phase
docker-compose.yml  MySQL for development and tests
```

More in [`docs/architecture.md`](docs/architecture.md).

## License

[MIT](LICENSE)
