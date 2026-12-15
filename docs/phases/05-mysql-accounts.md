# Phase 5: MySQL database, accounts and history (from the CLI)

**Status: implemented and tested.** The exit criterion passes end to end with fake YouTube and LLM, on SQLite and on the MySQL of Docker Compose. The same check with a real video waits, like Phases 3 and 4, for YouTube to unblock the IP (section 6). Git tag: `v0.5`.

## 1. Goal

Give the CLI users and a memory. A user registers, logs in, analyzes videos and finds them in `history`; `show` reopens a saved report without calling YouTube or the LLM. The report cache moves from JSON files to MySQL 8, and the flow does not change: the nodes still receive their stores in the constructor ([architecture.md, rule 3](../architecture.md#1-layers)).

## 2. Checklist

- [x] 5.1 MySQL 8.4 (LTS) in [docker-compose.yml](../../docker-compose.yml):
  - persistent volume `mysql_data`, port open only on `127.0.0.1`, healthcheck;
  - dedicated application user `yve_app` with rights only on `yve` and `yve_test` (created by [docker/mysql/init/01-test-database.sh](../../docker/mysql/init/01-test-database.sh)), never root;
  - `utf8mb4` everywhere; passwords only in `.env`.
- [x] 5.2 Final schema: `users`, `sessions`, `videos`, `transcripts`, `reports`, `user_reports` ([architecture.md, section 3](../architecture.md#3-data-schema-final-phase-5)). `analysis_jobs` comes with its own migration in Phase 6.
- [x] 5.3 SQLAlchemy 2 models ([app/db/models.py](../../app/db/models.py)) and first Alembic migration ([app/db/migrations/versions/](../../app/db/migrations/versions/)), generated with `--autogenerate` on the empty database and reviewed.
- [x] 5.4 Repository layer ([app/db/repositories.py](../../app/db/repositories.py)):
  - `SqlTranscriptStore`, `SqlReportStore`, `SqlHistoryStore`: same interface as the file stores, used by the nodes;
  - `HistoryRepository`: list (most recent first, search by title), open a report, remove an entry;
  - `UserRepository`: users and login sessions.
- [x] 5.5 Persistence nodes:
  - `CheckCache` also returns the id of the cached report;
  - `SaveReport` saves a new report and adds the entry to the user's history, for new and cached reports alike.
- [x] 5.6 CLI commands ([app/cli/main.py](../../app/cli/main.py)): `register`, `login`, `logout`, `whoami`, `history [--search]`, `show <id>`, `forget <id>`; `analyze` tied to the logged-in user.
- [x] 5.7 Accounts ([app/services/accounts.py](../../app/services/accounts.py)):
  - passwords with Argon2id, rehashed at login if the parameters get stronger;
  - session tokens stored only as SHA-256;
  - configuration only from environment variables (`DATABASE_URL`, `SESSION_DAYS`).

Exit criterion: from the CLI a user analyzes a video, finds it in `history` and reopens it without new LLM calls. **Verified** by `tests/test_cli.py::test_analyze_history_show_without_new_llm_calls`, on SQLite and on MySQL. With a real video: **to verify** when YouTube responds.

## 3. Decisions made

| Decision | Alternatives discarded | Reason |
| --- | --- | --- |
| Without `DATABASE_URL` the app keeps the Phase 3 file stores, without accounts | MySQL always required | `analyze` keeps working without Docker; the account commands explain how to start MySQL |
| `sessions` table with the SHA-256 of a random token; the CLI keeps the token in `data/cli_session.json` (600) | Saving email and password in a file; JWT | The same table will back the web cookies in Phase 6. A stolen database copy gives no valid tokens; `logout` really ends the session |
| `ReportStore.get` returns `StoredReport(id, report)` | A separate `find_id` call | A cached report still goes to the history of the user who asked for it, so its id is needed |
| History written by `SaveReport`, via a `HistoryStore` passed to the node | Writing the history in the service after the flow | The design already gave this job to `SaveReport`; the node stays testable with an in-memory store |
| A failed history write does not fail the analysis | Raising an error | The report is already paid for and saved: the user gets it, the log keeps the error |
| `analyze` checks the database before running the flow | Letting `CheckCache` fail | `CheckCache` has a fallback "process anyway": with the database down, the user would pay for an LLM call whose report cannot be saved |
| `show` opens only reports in the user's own history | Any report by id | Ids are sequential: anyone could read other users' reports by counting |
| Anonymous `analyze` still allowed (no history) | Login required | The CLI is also a development tool; the web app (Phase 6) will require login |
| Tests on in-memory SQLite always, and on MySQL when `TEST_DATABASE_URL` is set | MySQL only; SQLite only | SQLite keeps the suite fast and needs nothing; MySQL catches what SQLite allows (see section 4). On MySQL the schema comes from the Alembic migration, so the migration is tested too |
| `DATETIME(6)` on MySQL | `DATETIME` | MySQL keeps whole seconds by default: two requests in the same second would have no order in the history |
| PyMySQL driver | mysqlclient | Pure Python, no C library to install; speed does not matter here |
| `analysis_jobs` postponed to Phase 6 | Creating it now | It is only used by the API; a second migration also shows how the schema evolves |
| `--password-stdin` option | Password as an argument | A password in the arguments ends up in the shell history and in `ps`; stdin works for scripts and tests |

## 4. Problems found

- **Half-done downgrade on MySQL.** The autogenerated `downgrade` dropped the indexes before the tables. MySQL refused to drop `ix_user_reports_report_id` because the foreign key needs it (error 1553), and MySQL DDL is not transactional, so the schema stayed half-dropped and the second attempt failed with error 1091. Fixed: the downgrade only drops tables, in reverse order. Checked with `upgrade → downgrade → upgrade` and `alembic check` on MySQL.
- **MySQL tests silently skipped.** `TEST_DATABASE_URL` is in `.env`, but `conftest.py` did not load it. It now imports `app.config`, which calls `load_dotenv`.
- **Wrong expectation in a test, not a bug.** The test said a search for `%` should find nothing; it correctly found "100% free". The test now checks that `%` and `_` are literal characters.
- **Parallel work on the docs.** During this phase another session translated all the documentation into English and renamed some pages. The Phase 5 docs were written after it finished, to avoid overwriting each other.

## 5. What I learned

_Draft to review and rewrite in your own words._

- Passing the stores to the nodes (Phase 2 decision) paid off: moving from files to MySQL did not touch the flow, only the store objects and two nodes that needed one more piece of data.
- Autogenerated migrations are a draft: they must be read and tried in both directions on the real database.
- MySQL and SQLite differ in small ways that matter: DDL inside transactions, datetime precision, auto-increment on `BIGINT`. Running the same tests on both shows them.
- A fallback that is right in one context (cache down → process anyway) becomes a cost in another (database down → pay and lose the result). The fix is a check before the flow, not a change to the node.
- Never store what you can verify instead: Argon2 hashes for passwords, SHA-256 for session tokens.

## 6. How to try it

```bash
docker compose up -d db              # MySQL 8.4; first start takes ~20 s
uv run alembic upgrade head          # create the schema
uv run alembic check                 # models and database agree

uv run pytest                        # 141 tests; the DB tests run on SQLite and MySQL
uv run ruff check .

uv run python main.py register --email you@example.com
uv run python main.py login --email you@example.com
uv run python main.py whoami
uv run python main.py history

# When YouTube responds (real LLM, ~$0.01):
uv run python main.py -v analyze --url "https://www.youtube.com/watch?v=aircAruvnKk" --lang it
uv run python main.py history                       # the video is there, with its id
uv run python main.py show <id> --format html       # no LLM call: same cost shown as before
```

**Checks already done**

| Check | Result |
| --- | --- |
| `pytest`, 141 tests (81 new) | All green in about 2.3 s, MySQL included |
| `alembic upgrade head`, `downgrade base`, `upgrade head`, `check` on MySQL | Clean, no differences between models and database |
| Manual CLI on MySQL: `register`, `login` with uppercase email, `whoami`, `history`, `show` of an id not in the history, `logout` | Expected messages; session file with permissions 600, removed by `logout`; no sessions left in the database; test user deleted afterwards |
| Grants of `yve_app` | `ALL` only on `yve` and `yve_test` |
