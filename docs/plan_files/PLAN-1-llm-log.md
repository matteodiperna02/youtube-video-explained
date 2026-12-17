# Plan: log of every analysis and every LLM call (TODO item 1)

> **Update after the implementation.** The JSON file log of section 3 ("Files (no MySQL)") was replaced, at the author's request, by **one Markdown file per analysis** in the backend's `logs/` folder (`app/logs/`, setting `LOGS_DIR`), written always, with or without MySQL. See `worklog.md`.

Goal: for every analysis and for every request sent to the model, keep model, time, video, system prompt, user prompt and full response, with tokens, cost and outcome. The requirements are in [TODO.md](TODO.md), item 1. This plan says how to build them.

## 1. Context: what exists today

| Where | What it does | What is missing for the log |
|---|---|---|
| `app/utils/call_llm.py` | `call_llm`, `call_llm_structured`, `acall_llm_structured`; computes input/output tokens and cost (`Usage`) | no timing, no response id, no cached or reasoning tokens; when the answer is `incomplete` or empty it raises and the usage is lost |
| `app/core/nodes.py` | 4 call sites: `SummarizeWhole`, `SummarizeChunks`, `SummarizeChunksParallel`, `CombineSummary` | `validate_summary` / `validate_notes` / `check_coverage` raise after a paid answer: the tokens of the rejected attempt are not added to `usage`, so `report.meta.cost_usd` is lower than the real cost |
| PocketFlow 0.0.3 | retries with `max_retries` / `wait` | `Node._exec` sets `cur_retry`, `AsyncNode._exec` does not; in the parallel Map step the chunks share the node, so the attempt number must be counted by the log |
| `app/services/analysis.py` | `analyze_async`: one flow run, used by the CLI and by the web worker | knows nothing about the job, the source or the timing |
| `app/services/jobs.py` | `submit` serves cached reports **without** calling `analyze`; `run` calls `analyze` in a worker thread | cache hits from the web leave no trace except the history entry |
| `app/db/models.py` | `analysis_jobs` has status and error code, only for the web | no table for runs or calls |
| `tests/conftest.py` | `FakeLLM` replaces `call_llm_structured` in `app.core.nodes` and accepts `**kwargs` | the new keyword arguments of the nodes pass through without changes |

## 2. Decisions

1. **Two levels, three tables.** `analysis_runs` (one row per request), `llm_calls` (metrics of one call), `llm_call_payloads` (system prompt, user prompt, response). Payloads are in their own table so that analytics queries (item 5) never read large rows, and so that retention deletes the text and keeps the numbers.
2. **Database, not files, when MySQL is on.** One place for the history, the jobs and the log; queries for item 5; deletion with one `DELETE`; tested on SQLite and MySQL like the other repositories. Without `DATABASE_URL` (Phase 3 file stores) the log goes to JSON files, same interface: one more implementation, like `FileReportStore`.
3. **Context without changing every signature.** A `contextvars.ContextVar` holds the current run. `analyze_async` sets it; `call_llm*` reads it. Async tasks of the Map step copy the context, and the worker thread runs its own `asyncio.run`, so every call finds its run. The step and the chunk come from the nodes as keyword arguments (`step="map", chunk_index=2`).
4. **The log is the real cost.** Every call is a row, also rejected, incomplete and failed ones. `report.meta.cost_usd` stays as it is (the cost of the report); the real spending of a run is the sum of its calls.
5. **Best effort.** Every write to the log is in a `try/except` that logs a warning: a broken log never breaks an analysis.
6. **Retention.** Metrics forever. Payloads deleted after `LLM_LOG_PAYLOAD_DAYS` (default 30): at web server start (next to `jobs.recover()`) and with a CLI command.
7. **Who reads it.** Only the author, from the CLI. No web page in this item (item 5 will show aggregates of the user's own data, never prompts).

## 3. Data model

### `analysis_runs`

| Column | Type | Notes |
|---|---|---|
| `id` | `CHAR(36)` PK | UUID4, also written in the Python log lines |
| `source` | `VARCHAR(8)` | `cli` \| `web` |
| `user_id` | FK `users.id`, nullable, `ON DELETE SET NULL` | spending stays counted if a user is deleted |
| `job_id` | FK `analysis_jobs.id`, nullable, `ON DELETE SET NULL` | web only |
| `youtube_id` | `CHAR(11)`, nullable | null when the URL was invalid |
| `video_title` | `VARCHAR(500)`, nullable | copy: the `videos` row may not exist (error before metadata) |
| `video_duration_seconds` | `INT`, nullable | |
| `language` | `CHAR(2)` | summary language |
| `prompt_version`, `model`, `reasoning_effort`, `app_version` | `VARCHAR` | from settings at the start of the run |
| `status` | `VARCHAR(16)` | `running` → `done` \| `cached` \| `error` |
| `error_code`, `error_detail` | `VARCHAR(32)`, `TEXT` | `AnalysisError.code` / `.detail`, or `internal_error` + `repr` |
| `path` | `VARCHAR(16)`, nullable | `single` \| `map_reduce` |
| `chunks` | `INT`, nullable | |
| `report_id` | FK `reports.id`, nullable, `ON DELETE SET NULL` | report produced or served |
| `calls`, `input_tokens`, `output_tokens`, `cost_usd` | `INT`, `INT`, `INT`, `NUMERIC(10,6)` | totals of the calls, written at the end of the run (denormalized for item 5) |
| `started_at`, `finished_at` | `DATETIME(6)` | `finished_at` null while running |
| `duration_ms` | `INT`, nullable | from `time.perf_counter()` |

Indexes: `(user_id, started_at)` for item 5, `(youtube_id, language)`, `(status, started_at)`.

### `llm_calls`

| Column | Type | Notes |
|---|---|---|
| `id` | `BIGINT` PK | |
| `run_id` | FK `analysis_runs.id`, nullable, `ON DELETE CASCADE` | null for a call outside a run (`python -m app.utils.call_llm`, experiments) |
| `seq` | `INT` | order in the run, 1, 2, 3… |
| `step` | `VARCHAR(32)` | `summarize_whole` \| `summarize_low_speech` \| `map` \| `combine` \| `manual` |
| `chunk_index` | `INT`, nullable | map only |
| `attempt` | `INT` | 1 for the first try, counted by the recorder per `(run, step, chunk_index)` |
| `model`, `response_model` | `VARCHAR(64)` | requested / returned by the API (dated snapshot) |
| `reasoning_effort` | `VARCHAR(16)`, nullable | |
| `max_output_tokens` | `INT` | |
| `output_schema` | `VARCHAR(64)`, nullable | `Summary`, `ChunkNotes`, null for text |
| `status` | `VARCHAR(16)` | `ok` \| `rejected` \| `incomplete` \| `refused` \| `api_error` |
| `error` | `TEXT`, nullable | reason: validation message, `incomplete_details`, exception `repr` |
| `response_id` | `VARCHAR(64)`, nullable | OpenAI id, to find the call in the provider's dashboard |
| `input_tokens`, `cached_input_tokens`, `output_tokens`, `reasoning_tokens` | `INT` | 0 when the API gave no usage |
| `cost_usd` | `NUMERIC(10,6)`, nullable | null for a model without a price |
| `started_at`, `finished_at` | `DATETIME(6)` | |
| `duration_ms` | `INT` | |

Indexes: `(run_id, seq)`, `(started_at)`.

### `llm_call_payloads`

| Column | Type | Notes |
|---|---|---|
| `call_id` | PK, FK `llm_calls.id`, `ON DELETE CASCADE` | 1:1 |
| `system_prompt` | `MEDIUMTEXT` | `Text().with_variant(mysql.MEDIUMTEXT, "mysql")` |
| `user_prompt` | `MEDIUMTEXT` | |
| `response_text` | `MEDIUMTEXT`, nullable | `response.output_text`: the raw JSON of the structured answer, also when rejected; null on `api_error` |
| `created_at` | `DATETIME(6)`, indexed | used by retention |

### Files (no MySQL)

`DATA_DIR/logs/YYYY-MM-DD/<run_id>.json`: `{"run": {...}, "calls": [{..., "payload": {...}}]}`, rewritten at every call (small files, one writer per run). Calls without a run go to `DATA_DIR/logs/YYYY-MM-DD/no-run.jsonl`. Retention deletes the payload keys from files older than N days.

## 4. Code changes

### Step 1. Settings and pricing

- `app/config.py`: `llm_log: bool = True`, `llm_log_payloads: bool = True`, `llm_log_payload_days: int = 30` (env `LLM_LOG`, `LLM_LOG_PAYLOADS`, `LLM_LOG_PAYLOAD_DAYS`).
- `.env.example`: the three variables, with a comment on privacy and size.
- `app/utils/call_llm.py`: price of cached input tokens next to input and output in `PRICES_PER_MTOK` (check the values on the OpenAI pricing page when implementing: do not guess). Cost = (input − cached) × input price + cached × cached price + output × output price. Reasoning tokens are already part of the output tokens: stored, not charged twice.

### Step 2. Models and migration

- `app/db/models.py`: `AnalysisRun`, `LlmCall`, `LlmCallPayload`; `LongText = Text().with_variant(mysql.MEDIUMTEXT, "mysql")`.
- Alembic migration `20261218_<rev>_llm_log.py` (create the three tables; downgrade drops them). Check `downgrade → upgrade` and `alembic check` on `yve_test`, as for the avatar migration.

### Step 3. The recorder: `app/services/llm_log.py`

```python
@dataclass
class CallRecord: ...          # every field of llm_calls + system_prompt, user_prompt, response_text

class LlmLog(Protocol):        # same idea as ReportStore: SQL, file and null implementations
    def start_run(self, run: RunStart) -> str: ...
    def finish_run(self, run_id: str, outcome: RunOutcome) -> None: ...
    def record_call(self, call: CallRecord) -> int | None: ...
    def mark_rejected(self, call_id: int, reason: str) -> None: ...
    def purge_payloads(self, older_than: datetime) -> int: ...

class SqlLlmLog: ...           # app/db/repositories.py style, one transaction per method
class FileLlmLog: ...          # DATA_DIR/logs
class NullLlmLog: ...          # LLM_LOG=false and default for tests

current_run: ContextVar[RunContext | None]   # run_id, log, seq counter, attempt counters, lock
```

- `RunContext.next_seq()` and `next_attempt(step, chunk_index)` use a `threading.Lock`: the Map tasks run concurrently.
- Every public method catches exceptions and logs `logger.warning("LLM log not written: %r", exc)`.
- `finish_run` computes the totals with one `SUM` over `llm_calls` of the run (it also counts late calls already written).
- `Backend` (`app/services/backend.py`) gets `llm_log: LlmLog`, built in `sql_backend` and `open_backend` from the settings.

### Step 4. Instrument `app/utils/call_llm.py`

- One private helper `_record(...)` called in a `try/finally` around the API call: it measures `perf_counter`, reads `response.id`, `response.model`, `response.usage.input_tokens_details.cached_tokens`, `response.usage.output_tokens_details.reasoning_tokens`, `response.output_text`, and maps the outcome:
  - exception from the SDK (`openai.APIError`, timeout) → `api_error`, then re-raise;
  - `status == "incomplete"` → `incomplete`, keep the partial text and the usage, then raise `LLMError`;
  - `output_parsed is None` → `refused` (keep the refusal text), then raise;
  - otherwise `ok`.
- New keyword arguments on all three functions: `step: str = "manual"`, `chunk_index: int | None = None`. The run comes from the context variable; without a run the call is still logged with `run_id = NULL` (if a log is configured).
- The return type does not change. The id of the call goes in a new field `Usage.call_id: int | None = Field(default=None, exclude=True)`, so it never reaches the report JSON.
- With `LLM_LOG_PAYLOADS=false` the call row is written, the payload row is not.

### Step 5. Rejected attempts in `app/core/nodes.py`

- Pass `step` and `chunk_index` at the 4 call sites (`summarize_low_speech` when `low_speech`).
- Wrap validation: on `ValueError` from `validate_summary`, `validate_notes`, `check_coverage`, call `llm_log.mark_rejected(usage.call_id, str(e))` (through a small helper that reads the context variable), then re-raise so PocketFlow retries as today.
- `ChunkTranscript.post` writes `path` and `chunks` into the run context; `FetchMetadata.post` / `FetchTranscript.post` write title and duration. These go into `finish_run`.

### Step 6. Runs in the services

- `app/services/analysis.py`: `analyze_async(..., source="cli", job_id=None)`. At the start: `start_run`, set the context variable (and reset it in `finally`). At the end: `finish_run` with `done` or `cached` (`shared["from_cache"]`), `report_id`, `path`, `chunks`. On `AnalysisError`: `error` with code and detail; on any other exception: `internal_error` + `repr`; then re-raise.
- `app/services/jobs.py`:
  - `run`: pass `source="web", job_id=job.id`.
  - `submit`, cached branch: record a run `cached` with 0 calls, `report_id`, `duration_ms` of the lookup. Invalid URLs and `daily_limit` are rejections of the request, not analyses: no run.
- `app/cli/main.py`: `cmd_analyze` passes `source="cli"` (default).
- Python log lines of a run start with the short run id (`run 1a2b3c4d: ...`) through a `logging.Filter` that reads the context variable: the terminal output and the database can be matched.

### Step 7. Retention

- `app/web/main.py` lifespan: after `jobs.recover()`, `llm_log.purge_payloads(utcnow() - timedelta(days=settings.llm_log_payload_days))` in the thread pool; log how many rows were deleted.
- CLI command (step 8) for manual purges.

### Step 8. CLI for the author

```
python main.py logs [--limit N] [--status done|cached|error] [--video ID]   # recent runs, one line each
python main.py logs show <RUN_ID> [--full]                                 # run + calls; --full prints prompts and responses
python main.py logs purge [--days N]                                       # delete payloads older than N days
```

No login needed (it is an operator command on the local database), but it needs `DATABASE_URL` or reads `DATA_DIR/logs`.

### Step 9. Tests (no network, no paid calls)

- `tests/test_llm_log.py`:
  - `call_llm_structured` with a fake OpenAI client (monkeypatch `_get_client` / `AsyncOpenAI`) returning objects with `id`, `model`, `status`, `usage` (with details), `output_text`, `output_parsed`: one row per status `ok`, `incomplete`, `refused`, `api_error`; cost with cached tokens.
  - a whole flow with `FakeLLM` that first returns an invalid summary, then a valid one: 2 calls, the first `rejected` with the reason, attempt 1 and 2, run `done`, run cost = sum of both.
  - Map-Reduce with `MAP_CONCURRENCY=4`: one call per chunk with the right `chunk_index`, distinct `seq`, attempt counted per chunk.
  - cached run from the CLI path and from `JobService.submit`: status `cached`, 0 calls, `report_id`.
  - error run: `AnalysisError` code saved; unexpected exception saved as `internal_error`.
  - a log that raises on every write: the analysis still succeeds.
  - `LLM_LOG_PAYLOADS=false`: no payload rows. `purge_payloads`: old payloads gone, metrics kept.
  - payload of 200 KB stored and read back (MySQL run checks `MEDIUMTEXT`).
  - `FileLlmLog`: file written, purge removes the payload keys.
  - CLI `logs`, `logs show`, `logs purge` output.
- The SQL tests use the existing `db` fixture, so they run on SQLite and, with `TEST_DATABASE_URL`, on MySQL with the migrations.
- `FakeLLM` keeps working as it is; the call-level tests patch the OpenAI client one level lower.
- `uv run pytest`, `uv run ruff check`, `uv run ruff format --check` green.

### Step 10. Documentation

- `docs/database.md`: the three tables in the ER and logical schema, "Tables in detail", referential actions, who writes each table; remove the item from "Planned changes" if listed.
- `docs/architecture.md`: the run and the recorder in the sequences 2.1 and 2.2.
- `docs/design.md`: one line in the utilities table for the new `call_llm*` arguments.
- `worklog.md`: a section for this item (what was done, decisions, checks, what is left to the author).
- `.env.example`: step 1.

## 5. Order of work and checkpoints

| # | Step | Done when |
|---|---|---|
| 1 | Settings, pricing | settings tests green |
| 2 | Models + migration | `alembic upgrade/downgrade/check` clean on `yve_test` |
| 3 | Recorder (SQL, file, null) | unit tests of the recorder green on SQLite and MySQL |
| 4 | `call_llm` instrumentation | fake-client tests for every status green |
| 5 | Nodes: step, chunk, rejected | flow tests with rejected attempts green |
| 6 | Services: runs for CLI, web jobs and web cache | job and CLI tests green |
| 7-8 | Retention, CLI | CLI tests green |
| 9 | Whole test suite, ruff | all green |
| 10 | Docs, worklog | updated |

## 6. Risks and how they are handled

| Risk | Handling |
|---|---|
| The log slows the analysis | 2 small inserts per call (+1 update for rejected) against calls of 5-60 s: negligible. If needed later, a queue thread. |
| The log fails and breaks an analysis | every method catches and warns; test with a log that always raises |
| Database growth | payloads ~10-60 KB per call, a few calls per analysis, deleted after 30 days; metrics are a few hundred bytes per row |
| Concurrent Map tasks mix up seq/attempt | counters in the run context behind a lock; test with `MAP_CONCURRENCY=4` |
| A Map task ends after the run failed | calls are written by `run_id`, not "into an open run"; `finish_run` sums what is there |
| Two server processes | not a problem for the log (UUID run ids, auto-increment call ids); the in-process job locks are a Phase 9 topic already noted |
| Cost of cached tokens wrong | price taken from the official page when implementing; unknown model → `cost_usd = NULL`, as today |

## 7. Out of scope (other TODO items)

- Analytics page and its queries (item 5): this item only provides the data and the indexes.
- Any web page that shows prompts or responses.
- Sending the log to an external service (Phase 9 monitoring).

## 8. Check left to the author

Paid calls are not run during the implementation (OpenAI budget). At the end the author runs:

1. `uv run alembic upgrade head` on the development database.
2. One short video and one long video (Map-Reduce) from the web, one from the CLI, the same video again (cache).
3. `python main.py logs` and `python main.py logs show <RUN_ID> --full`: model, times, video, system prompt, user prompt and full response present for every call; the run cost matches the OpenAI dashboard for the same response ids.
