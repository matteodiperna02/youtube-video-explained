# Worklog

## Phase 0 - Setup and PocketFlow study (done)

**Initial analysis**

- Read the roadmap in `docs/phases/complete-roadmap.md` and checked the state of the repo: only `README.md`, `docs/` and an empty `worklog.md`.
- Checked the environment: system Python 3.9.6, `uv` available, no LLM key in the environment.

**0.1 - PocketFlow study**

- Cloned into `reference/`, a folder excluded from git: the `PocketFlow-Tutorial-Youtube-Made-Simple` tutorial and the `PocketFlow` source.
- Read `pocketflow/__init__.py` (99 lines) and the tutorial files: `flow.py`, `main.py`, `utils/youtube_processor.py`, `utils/call_llm.py`, `requirements.txt`.
- Wrote the notes in `docs/phases/00-setup.md` (section 5): `prep → exec → post` cycle, retries and `exec_fallback`, actions and branches, node copying in the Flow, shared store and params, Batch, Async, structure of the tutorial.

**0.4 - Repo setup**

- Created `pyproject.toml` (Python >=3.12) with the dependencies `pocketflow==0.0.3`, `youtube-transcript-api` 1.x, `python-dotenv` and `pyyaml`; in the groups `dev` (`pytest`, `ruff`) and `tutorial` (`requests`, `beautifulsoup4`); Ruff and pytest configuration.
- Installed Python 3.12 with `uv python install 3.12`, created `.python-version`, ran `uv sync`: `.venv` environment and `uv.lock` created.
- Created the folder structure: `app/core`, `app/utils`, `app/db`, `app/cli`, `app/web`, `tests/`, `experiments/`, `docs/phases/`.
- Created `.gitignore` (with `.env`, `.env.*`, `reference/`, `output.html`, `*.log`), `.env.example` and `LICENSE` (MIT).
- Updated `README.md`: project status, table of the 11 phases, quick start with `uv`, repo structure, license.

**0.2 - Tutorial updated and tried**

- Checked the installed versions (`pocketflow` 0.0.3, `youtube-transcript-api` 1.2.6) and examined the new API (`YouTubeTranscriptApi().fetch()`, `list()`, exceptions).
- Rewrote `reference/tutorial/utils/youtube_processor.py`:
  - `fetch()` instead of `get_transcript()`, removed in 1.0;
  - preferred language `en`/`it`, then any available language;
  - title from oEmbed instead of scraping the `<title>` tag;
  - URL can be passed from the command line.
- Tried the utility on 5 videos, all successful: Lex Fridman #459 (320,843 transcript characters), Karpathy "Let's build GPT" (110,755), 3Blue1Brown "But what is a neural network?" (18,430), Simon Sinek TED (16,778), Rick Astley (2,089).
- Replaced `reference/tutorial/utils/call_llm.py` (it was AnthropicVertex) with a pointer to the project's `call_llm`.
- Ran the full tutorial flow (`main.py`) on 3 videos: Rick Astley (26 s), 3Blue1Brown (24 s), Simon Sinek (28 s). Each report has 5 topics and 15 questions; HTML saved in `reference/outputs/` and checked.
- Saved the changes to the tutorial in `experiments/tutorial-phase0.patch`, which can be reapplied with `git apply`.

**0.3 - Exercise with a conditional branch**

- Wrote `experiments/branching_flow.py`: a `ValidateURL` Flow with a `valid` branch to `ExtractInfo` (retries and `exec_fallback`) and an `invalid` branch to `ReportError`.
- Wrote 5 tests in `tests/test_branching_flow.py`: 3 valid URL formats, invalid URL, fallback after exhausted retries. All green; Ruff clean.

**0.5 - LLM provider**

- First version of `app/utils/call_llm.py` written for Claude (`anthropic` SDK); the key was not there yet.
- Switched provider to OpenAI by the author's choice:
  - removed `anthropic`, added `openai` (3.68.0) with `uv remove` / `uv add`;
  - listed the models available with the key (94);
  - chose `gpt-5.4-mini` as the default.
- Rewrote `app/utils/call_llm.py` with OpenAI's Responses API:
  - model (`LLM_MODEL`) and reasoning effort (`LLM_REASONING_EFFORT`) read from `.env`;
  - `system` passed as `instructions`; `max_output_tokens=16000`;
  - `LLMError` if the response is incomplete or empty, so PocketFlow's retries kick in.
- Updated `.env.example`: `OPENAI_API_KEY`, `LLM_MODEL=gpt-5.4-mini`, `LLM_REASONING_EFFORT=low`.
- Fixed `.env`: the OpenAI key was under `ANTHROPIC_API_KEY`, renamed to `OPENAI_API_KEY` (value unchanged); updated model and effort; permissions `600`; confirmed excluded from git.
- Test call `uv run python -m app.utils.call_llm` succeeded with `gpt-5.4-mini`.

**Documentation and wrap-up**

- Updated `docs/phases/complete-roadmap.md`: LLM row of the stack (OpenAI, `gpt-5.4-mini`) and Phase 0 checklist ticked.
- Updated `README.md`: Phase 0 done, `OPENAI_API_KEY` in the quick start.
- Rewrote `docs/phases/00-setup.md`:
  - complete checklist and decisions made (including the switch to OpenAI);
  - problems found and a draft of "What I learned";
  - commands to try and tables with the results on the videos.
- Final check: 5 green tests, `ruff check` and `ruff format` clean.

**Left to the author**

- Review and rewrite "What I learned" in `docs/phases/00-setup.md` in your own words.
- Commit and git tag `v0.0`.

## Phase 1 - Requirements analysis (done)

**Author's decisions (1.6)**

- Asked and recorded 3 decisions:
  - summary in Italian or English, chosen by the user;
  - MySQL 8 database;
  - maximum video duration of 3 hours.

**1.4 - Edge cases tried**

- Wrote `experiments/probe_edge_cases.py` (network only, no LLM): tries 9 URL formats and 4 sample videos.
- Results on the URLs:
  - recognized `watch`, `youtu.be` with `?si=`, `shorts`, `embed`, `live`, `m.youtube.com` with `&t=`;
  - no ID extracted from playlists, `vimeo.com` and IDs without a URL;
  - found that the tutorial's regex would accept non-YouTube domains: domain validation is needed.
- Results on the videos:
  - nonexistent ID → oEmbed `400` and `VideoUnavailable`;
  - 24/7 live → `VideoUnplayable`;
  - normal video with subtitles in many languages → list available;
  - duration derivable from the last transcript snippet (116 min for Karpathy).
- Narrowed the caught exception to `YouTubeTranscriptApiException` as suggested by Ruff (BLE001).

**1.3 - Times and costs measured**

- Retrieved the price of `gpt-5.4-mini` from the official OpenAI documentation: $0.75 / 1M input tokens, $4.50 / 1M output; limit of 272k input tokens and 128k output.
- Wrote `experiments/measure_summary_cost.py`: downloads the transcript with timestamps, calls the model with a summary prompt and prints time, tokens and cost; output in `experiments/output/`, added to `.gitignore`.
- Measured:
  - 3Blue1Brown (18 min): 3,977 input tokens, 2,141 output, 12.8 s, $0.013;
  - Karpathy (1 h 56 min): 24,016 input, 1,549 output, 10.9 s, $0.025;
  - estimate for 3 h: about $0.04 and about 15 s.
- Conclusion: a 3-hour video fits in a single call. The Phase 4 Map-Reduce is not needed for context, but it should be evaluated for quality.
- Fixed a `load_dotenv()` problem when the script comes from stdin: explicit `.env` path.

**1.5 - Hand-written summaries and report format**

- Downloaded the transcripts with timestamps of 3Blue1Brown (grouped by minute) and Karpathy (every 2 minutes) and read them in full.
- Wrote the two summaries by hand in `docs/phases/01-manual-summaries.md`: overview, key points, 7 and 9 sections by topic with timestamps aligned to the transcript, conclusions.
- Compared them with the `gpt-5.4-mini` summary. Problems found:
  - one section per minute instead of per topic;
  - `[102:00]` timestamps;
  - concrete numbers lost;
  - promotional parts included;
  - random bold text.
- Set 5 rules for a good summary and the canonical JSON structure of the report (`video`, `summary`, `meta`), with Markdown and HTML generated from the JSON.

**Documentation**

- Wrote `docs/phases/01-analysis.md`:
  - problem and 6 user stories;
  - 14 functional requirements (input, report, history, cache, accounts);
  - 10 non-functional requirements with measurements;
  - 14 edge cases with verification, behavior and message;
  - report format, decisions, problems, draft of "What I learned", commands to try.
- Updated `docs/phases/complete-roadmap.md`: Phase 1 checklist ticked, stack marked as confirmed.
- Updated `README.md`: Phase 1 done, link to the document.
- Final check: 5 green tests, `ruff check` and `ruff format` clean.

**Additions after the YouTube block**

- A parallel session reported that at 18:23 YouTube returned `IpBlocked` to the home IP after about 25 transcript requests in about an hour; requests to YouTube suspended.
- Verified offline that the tutorial's regex extracts an "ID" even from `https://example.com/abcdefghijk`.
- Updated `docs/phases/01-analysis.md`:
  - "Request blocked" edge case marked as verified locally too;
  - added the examples "Me at the zoo" (19 s, 212 characters) and Lex Fridman #459 (306 min, over the limit);
  - added the case "summary with words in another language" (a Russian word in an Italian summary);
  - new requirements RNF-11 (transcript downloaded once and saved, no immediate retries on a block, tests on saved transcripts) and RNF-12 (output language check);
  - new decision: save transcripts per `video_id`;
  - two new problems and a new point in "What I learned".
- Added to `experiments/probe_edge_cases.py` a warning to run it sparingly.

**Left to the author**

- Do not run scripts that download transcripts for a while (`probe_edge_cases.py`, `measure_summary_cost.py`, tutorial).
- Review and approve requirements, edge cases and report format (exit criterion).
- Review "What I learned" in `docs/phases/01-analysis.md`.
- Commit and git tag `v0.1`.

## Phase 2 - System design (done)

**Preparation**

- Checked that no other session was working on the repo, to avoid overwrites like in Phase 1.
- Re-read the tutorial's design doc template (`reference/tutorial/docs/design.md`) and the Phase 1 requirements (RNF-1…12, edge cases, report format).
- Verified two technical assumptions offline:
  - the `openai` SDK has `responses.parse(text_format=...)` for structured output, and `pydantic` 2.14 is already installed;
  - `youtube-transcript-api` segments have `start` and `duration`, so timestamps can be computed in code.

**2.1-2.5 - `docs/design.md`** ("Agentic Coding" structure: requirements, flow, utilities, data, nodes)

- Requirements in short and the reason for a deterministic flow instead of an agent.
- Flow in Mermaid with 11 nodes and two branches:
  - `CheckCache` → `cached`/`new`, right after `ValidateURL`;
  - `ChunkTranscript` → `single` (`SummarizeWhole`) or `multi` (`SummarizeChunks` + `CombineSummary`).
- Table of differences from the roadmap flow and of the nodes to implement in each phase (3, 4, 5, 6).
- 12 utilities with file, input/output and reason.
- Reasoned choice of the YouTube Data API v3 over `yt-dlp` for metadata, with an oEmbed reduced mode if the key is missing.
- Shared store: keys and types, "written by / read by" table, Pydantic models for the LLM output (`Section`, `ChunkNotes`, `Summary`), parameters from `.env` with defaults.
- Cost and time estimate for a 3-hour video with Map-Reduce: about $0.07.
- Node table: type, `prep`, `exec`, `post` and action, retries, fallback.
- Error strategy: temporary errors as exceptions (PocketFlow retries), definitive errors returned as a value from `exec`, so `IpBlocked` is not retried (RNF-11).
- 10 domain error codes with the node that detects them and the message; handling of the edge cases that are not errors.
- Test strategy without network: replaceable utilities, saved transcripts, in-memory store.

**2.6-2.7 - `docs/architecture.md`**

- Layer diagram (interfaces, services, core, utilities, persistence, external services), dependency rules and planned folder structure.
- Sequence diagrams: analysis from the CLI and analysis via web with a background job and polling.
- Database schema in Mermaid: `users`, `videos`, `transcripts`, `reports`, `user_reports`, `analysis_jobs`, with constraints, indexes and the reason for saving the report as JSON.

**Checks and documentation**

- Compared the 15 Phase 1 edge cases with the design. One was missing, the simultaneous request of the same video; added job deduplication to `design.md` and `architecture.md` (with an index on `analysis_jobs`).
- Wrote `docs/phases/02-design.md`: checklist, 12 decisions with discarded alternatives, problems, draft of "What I learned", how to verify.
- Updated `docs/phases/complete-roadmap.md`: Phase 2 checklist ticked and a note with links to the documents and the flow differences.
- Updated `README.md`: Phase 2 done and links to the documents.
- Checked all relative links and anchors of the documents with a Python script: no errors.
- No code files changed (exit criterion of the phase).

**Left to the author**

- Review and approve `docs/design.md` and `docs/architecture.md`, especially the choice of the YouTube Data API.
- Create a YouTube Data API v3 key on Google Cloud before Phase 3. It is free (10,000 units per day) and goes into `.env` as `YOUTUBE_API_KEY`.
- Review "What I learned" in `docs/phases/02-design.md`.
- Commit and git tag `v0.2`.

## Phase 3 - Core backend from the command line (implemented, real-video check missing)

**Premises**

- Author's decision: the YouTube Data API key remains an open point. Metadata comes from oEmbed (title, channel, thumbnail), duration from the transcript, and the description is not available.
- Constraint: YouTube was blocking the IP. Development and tests were done without network, with synthetic transcripts, fake YouTube and LLM and in-memory stores. A single real run, at the end.

**Dependencies and configuration**

- Added `jinja2`, `requests` (moved from the `tutorial` group) and `pydantic` as main dependencies.
- `app/config.py`: `Settings` read from `.env` (model, effort, optional `YOUTUBE_API_KEY`, `MAX_VIDEO_SECONDS`, `DATA_DIR`).
- `.env.example`: added `YOUTUBE_API_KEY` (commented out, open point), `MAX_VIDEO_SECONDS` and `DATA_DIR`.
- `.gitignore`: added `output/` and `data/`.
- `pyproject.toml`: `*.md` files excluded from Ruff.

**Core** (`app/core/`)

- `errors.py`: `AnalysisError(code, retryable)` with 10 codes and messages in Italian and English.
- `schemas.py`: Pydantic models `VideoInfo`, `Segment`, `Transcript`, `Chunk`, `Section`, `Summary`, `Usage`, `Report` (canonical JSON).
- `prompts.py`: `PROMPT_VERSION = "v1"`, system prompt with the Phase 1 rules, prompts for the summary and for videos with little speech, number of sections and points based on duration.
- `nodes.py`:
  - 9 nodes: `ValidateURL`, `CheckCache`, `FetchMetadata`, `FetchTranscript`, `ChunkTranscript`, `SummarizeWhole`, `BuildReport`, `SaveReport`, `RenderReport`;
  - `Failure` pattern: definitive errors are returned by `exec` and raised in `post`, so they are not retried;
  - `validate_summary`: checks the number of points and sections and words in non-Latin scripts, and snaps timestamps to the nearest marker.
- `flow.py`: `create_flow(...)` with the `cached`/`new` and `single` branches, with the stores passed in the constructor.

**Utilities, stores, service and CLI**

- `app/utils/call_llm.py`: added `call_llm_structured` (`responses.parse` with Pydantic), with token and cost calculation from a price table.
- `app/utils/youtube.py`:
  - `parse_video_url`, with a domain check, rejection of playlists and channels and acceptance of the bare ID;
  - `get_video_metadata` via oEmbed;
  - `fetch_transcript`, which prefers manual it/en subtitles and maps every exception to an error code.
- `app/utils/chunking.py`: token estimate, `format_timestamp`, `[m:ss]` markers every 30 seconds, single chunk, `snap_to_marker`.
- `app/utils/language.py`: detects words in non-Latin scripts (RNF-12).
- `app/utils/render.py` and Jinja2 templates `report.md.j2` / `report.html.j2`: Markdown and HTML reports with an embedded player, expandable description and clickable timestamps.
- `app/db/stores.py`: store interfaces, file stores (`data/transcripts`, `data/reports`) and in-memory stores.
- `app/services/analysis.py`: `analyze(url, language, fmt)`, shared with the future web API.
- `app/cli/main.py` and `main.py`: `analyze --url --lang it|en --format md|json|html --out` command, `-v` option for logs and error messages in the chosen language.

**Tests and checks**

- `tests/conftest.py`: synthetic transcripts and videos, `FakeYouTube`, `FakeLLM`, fixtures with in-memory stores.
- `tests/test_utils.py`: 11 valid and 7 rejected URLs, transcript error mapping, timestamps, markers, single chunk, script detection.
- `tests/test_flow.py`: 12 flow scenarios:
  - new report, cache, other language with reused transcript;
  - retry on invalid output, LLM failure without a partial report;
  - YouTube block without retries, network error retried;
  - video too long from the transcript and from the metadata, invalid URL;
  - little speech, auto-generated subtitles.
- Total: 45 green tests in 0.2 s; `ruff check` and `ruff format` clean.
- Real run of `call_llm_structured` on a synthetic transcript: summary in Italian, sections on the markers, $0.0029.
- Full CLI run with real OpenAI and a synthetic transcript saved in a temporary folder (then deleted): HTML in 5 s, $0.0039; the second run comes from the cache.
- Real run on `aircAruvnKk` at 18:47: `youtube_blocked` after a single request, without retries, with a clear message. This is the expected behavior, but the exit criterion is still to be verified.

**Fixes during the work**

- `ruff format` had reformatted the Python blocks inside `docs/design.md`: `shared` block rewritten and Markdown excluded from Ruff.
- Error code `live_in_progress` renamed to `video_unplayable`.
- Silenced the `httpx2` logger in the `-v` output.
- The timestamp count in the HTML included the JavaScript selector: fixed the figure in the document (4 sections, not 5).

**Documentation**

- `docs/design.md`: open point on the YouTube Data API, error code updated, new section 7 "Differences between design and implementation".
- Wrote `docs/phases/03-backend-cli.md`: checklist, 9 decisions, problems, draft of "What I learned", commands and a table of the runs done.
- `docs/phases/complete-roadmap.md`: sub-phases 3.1-3.7 ticked and a note on the status and the open point.
- `README.md`: Phase 3 status, link to the phase page, `analyze` command in the quick start.

**Left to the author**

- When YouTube unblocks the IP (usually after a few hours), run the exit criterion check: `uv run python main.py -v analyze --url "https://www.youtube.com/watch?v=aircAruvnKk" --lang it`, then the same command with `--format html`, which must answer from the cache.
- Future open point: create `YOUTUBE_API_KEY` to get the description and the duration check before the transcript.
- Review "What I learned" in `docs/phases/03-backend-cli.md`.
- Commit and, after the real run, git tag `v0.3`.

## Phase 4 - Summary quality and flow reliability (implemented, comparison on 5 real videos missing)

**Premises**

- YouTube still blocks the IP. At 18:55 a second run of the Phase 3 criterion gave `youtube_blocked`: `list()` worked, `fetch()` did not. All real runs in this phase use a synthetic transcript and make no requests to YouTube.
- Test text: *The Problems of Philosophy* (Project Gutenberg #5827), split into 5-second segments at about 1000 characters per minute. It gives a realistic 2.5-3 hour transcript.

**Phase 3 fix: transcript choice**

- `app/utils/youtube.py`, `_pick`: the spoken language is the one of the track generated by YouTube. Take the manual track in that language, otherwise the generated one; without a generated track, choose by preferred language.
- Reason: an English video with community `it` subtitles was being summarized from the translation.
- Added 3 tests.

**Chunking (4.1)**

- `app/config.py`: new parameters `CHUNK_MAX_TOKENS` (6000), `CHUNK_OVERLAP_SECONDS` (30) and `MAP_CONCURRENCY` (4); also added to `.env.example`.
- `app/utils/chunking.py`, `chunk_transcript`:
  - a single chunk if the text fits within the limit;
  - otherwise it first computes the number of chunks, overlap included, then creates chunks of equal size;
  - overlap of about 30 seconds;
  - the tail is merged into the previous chunk only if it stays under the limit.
- Checks: 25 min → 2 chunks, 150 min → 6, 180 min → 7, all under 6000 tokens and balanced.

**Map-Reduce (4.2) and prompts (4.3)**

- `app/core/schemas.py`: new `ChunkNotes` model (sections and concrete facts of a chunk).
- `app/core/prompts.py`:
  - new prompts `SUMMARIZE_CHUNK` and `COMBINE` (merging topics across parts, covering all parts);
  - `PROMPT_VERSION = "v2"`;
  - `section_target` capped at 12 sections.
- `app/utils/call_llm.py`: new `acall_llm_structured` with `AsyncOpenAI`, tried live ($0.0008).
- `app/core/nodes.py`:
  - `ChunkTranscript` uses `chunk_transcript` and returns `single` or `multi`;
  - `SummarizeChunks` (sequential `BatchNode`);
  - `SummarizeChunksParallel` (`AsyncParallelBatchNode`, semaphore created in `prep_async`);
  - `CombineSummary`, with the notes formatted by part.
- `app/core/flow.py`: became an `AsyncFlow`, with the branch `chunk - "multi" >> map >> combine >> build`. The Map node is chosen from `MAP_CONCURRENCY`.
- `app/services/analysis.py`: new `analyze_async` (for FastAPI); `analyze` wraps it with `asyncio.run`, so the CLI does not change.

**Validation, retries and timestamps (4.4, 4.5)**

- `validate_notes`:
  - accepts 1-6 sections without empty fields, checks the script;
  - snaps timestamps to the markers of its own chunk.
- `CombineSummary`:
  - `validate_summary` with markers = starts of the note sections;
  - `check_coverage`: at least one section in every chunk, otherwise retry.
- Warning in the log with the reason before every retry, for both notes and summary.
- `exec_fallback` of all LLM nodes → `summary_failed`, without a partial report.

**Tests**

- `tests/conftest.py`:
  - `FakeLLM` answers according to the schema (notes or summary);
  - it has an async version with a delay that measures the maximum concurrency;
  - new `make_notes`.
- `tests/test_flow.py`: 7 new tests:
  - sequential and parallel `multi` branch (6 Map calls + 1 combine, concurrency ≤ limit and > 1 if parallel);
  - short video without Map-Reduce;
  - retry of an invalid note;
  - chunk always failing → `summary_failed` with no report saved (sequential and parallel);
  - missing part → new combine.
- `tests/test_utils.py`: chunking on 25, 60, 150 and 180 minutes (limit, overlap without gaps, coverage, balance, markers inside the chunk) and a short transcript in one chunk.
- Total: 60 green tests in 0.3 s; `ruff check` and `ruff format` clean.

**Real runs (real LLM, synthetic transcript)**

- 150 min, sequential: 116.6 s, $0.0718. There were 3 retries with no reason in the log, hence the new warning.
- 150 min, parallel: 48.5 s, $0.0698. The Map goes from about 53 to about 12 s. The combine wrote 17 sections out of the 15 requested, hence the ≤12 target.
- 150 min, parallel, fixed target: 28.6 s, but the last section was at 1:47:45 and the sixth part was lost, hence `check_coverage`.
- 150 min with `check_coverage`: all parts covered. One retry for a note with 5 sections, hence the note limit raised to 6.
- **180 min (exit criterion):** 7 chunks, 29.5 s, 52,486 + 9,423 tokens, $0.0818, no retries, 13 sections, the last at 2:34:10.
- The script is saved in `experiments/long_transcript_run.py` (parameters `--minutes` and `--concurrency`); the temporary files were deleted.

**Documentation**

- Wrote `docs/phases/04-quality-map-reduce.md`: checklist, 10 decisions, problems, draft of "What I learned", commands and a table of the runs.
- `docs/design.md`:
  - transcript choice rule;
  - `SummarizeChunks` and `CombineSummary` rows;
  - `v2` prompts;
  - `MAP_CONCURRENCY`;
  - real measurement for 3 hours;
  - new section 8 "Differences between design and implementation (Phase 4)".
- `docs/phases/complete-roadmap.md`: 4.1-4.5 ticked, note on the status.
- `README.md`: Phase 4 status and link to the page.

**Left to the author**

- When YouTube unblocks the IP:
  - run of the Phase 3 criterion (`aircAruvnKk`, then the same in HTML from the cache);
  - 4.6, comparison on 5 reference videos (short, long, different languages), noting times and costs.
- Review "What I learned" in `docs/phases/04-quality-map-reduce.md`.
- Commit and tags `v0.3`/`v0.4` after the real runs.

## Translation of the documentation

- Translated into English every Markdown document that was in Italian: `worklog.md`, `docs/phases/complete-roadmap.md`, `docs/design.md`, `docs/architecture.md` and the 6 pages in `docs/phases/`. `README.md` was already in English.
- Updated the section anchors in the links (e.g. `design.md#22-differences-from-the-roadmap`, `01-analysis.md#7-report-format-15`).
- Renamed the phase pages with Italian names (`git mv`): `01-analisi.md` → `01-analysis.md`, `01-riassunti-manuali.md` → `01-manual-summaries.md`, `04-qualita-map-reduce.md` → `04-quality-map-reduce.md`; updated the references in the docs, `README.md`, the worklog and the comments in `app/core/prompts.py` and `app/core/schemas.py`.
- Kept unchanged: requirement IDs (`RF-*`, `RNF-*`, used in the code) and the Italian version of the GitHub description in the roadmap.
- The error table in `docs/design.md` now shows the English messages from `app/core/errors.py`.

## Phase 5 - MySQL database, accounts and history (implemented, real-video check pending)

**Premises**

- Checked the state of the repo: Phases 0-4 implemented, real-video checks still waiting for YouTube to unblock the IP.
- No paid runs and no requests to YouTube in this phase: every check uses fake YouTube and LLM, SQLite and the local MySQL.
- A parallel session was translating the docs into English: the Phase 5 docs were written after it finished, and in English.

**Dependencies, configuration and MySQL (5.1)**

- Added `sqlalchemy` 2.1, `alembic`, `pymysql`, `cryptography` (MySQL 8 authentication) and `argon2-cffi`.
- `app/config.py`: new `DATABASE_URL` (without it, Phase 3 file stores and no accounts) and `SESSION_DAYS` (30).
- `docker-compose.yml`: MySQL 8.4 LTS, `utf8mb4`, `mysql_data` volume, port only on `127.0.0.1`, healthcheck.
- `docker/mysql/init/01-test-database.sh`: creates `yve_test` and gives the application user rights on it.
- `.env.example`: MySQL variables, `DATABASE_URL`, `TEST_DATABASE_URL`, `SESSION_DAYS`.
- `.env`: added the same variables with random passwords generated locally (`openssl rand -hex 20`); OpenAI key untouched; permissions `600`.
- Started Docker Desktop and `docker compose up -d db`; checked the grants of `yve_app` (only `yve` and `yve_test`).

**Schema and migration (5.2, 5.3)**

- `app/db/models.py`: `User`, `Session`, `Video`, `TranscriptRow`, `ReportRow`, `UserReport`:
  - constraint naming convention for Alembic;
  - `BIGINT` keys (`INTEGER` on SQLite, for auto-increment);
  - `DATETIME(6)` on MySQL, so history entries in the same second keep their order;
  - `ON DELETE CASCADE` from users to sessions and history.
- New `sessions` table (SHA-256 of the token); `analysis_jobs` postponed to Phase 6.
- `app/db/database.py`: engine (`pool_pre_ping` on MySQL, `StaticPool` and foreign keys on SQLite) and `transaction()`.
- Alembic: `alembic.ini`, `app/db/migrations/env.py` (URL from `DATABASE_URL`, `compare_type`, logging configurable for tests).
- Generated `20261215_386a8b08dd4e_initial_schema.py` with `--autogenerate` on the empty MySQL and reviewed it.
- Bug in the generated `downgrade`: MySQL refused to drop an index used by a foreign key (error 1553) and, with non-transactional DDL, left the schema half-dropped. Rewritten to drop only the tables, in reverse order. Reset the empty development schema and checked `upgrade → downgrade → upgrade` and `alembic check`: clean.

**Repository layer and flow (5.4, 5.5)**

- `app/db/stores.py`: `StoredReport(id, report)` returned by `ReportStore.get`; new `HistoryStore` interface and `InMemoryHistoryStore`.
- `app/db/repositories.py`:
  - `SqlTranscriptStore` (creates the video row if missing), `SqlReportStore` (updates the video metadata, retries on a concurrent insert), `SqlHistoryStore` (one entry per user-report, a new request updates the date);
  - `HistoryRepository`: list (most recent first, title search with literal `%` and `_`), `get_report` only from the user's own history, `remove` without deleting the cached report;
  - `UserRepository`: users, sessions (expired ones deleted at login).
- `app/core/nodes.py`: `CheckCache` also writes `report_id`; `SaveReport` takes a `HistoryStore`, adds the entry for new and cached reports, writes `in_history`; if the history fails, the report is returned anyway.
- `app/core/flow.py`: `create_flow(history_store=...)`.
- `app/services/backend.py`: MySQL if `DATABASE_URL` is set, otherwise file stores; one engine per URL.
- `app/services/analysis.py`: `user_id`, `backend` and `history_store` parameters; `AnalysisResult.in_history`.

**Accounts and CLI (5.6, 5.7)**

- `app/services/accounts.py`: `register`, `login`, `current_user`, `logout`:
  - email normalized and validated, password 8-128 characters;
  - Argon2id, rehash at login if the parameters are old;
  - same error and same time for unknown email and wrong password;
  - random token, only its SHA-256 in the database.
- `app/cli/main.py`: new commands `register`, `login`, `logout`, `whoami`, `history [--search] [--limit]`, `show <id>`, `forget <id>`:
  - password with `getpass` (with confirmation on `register`) or `--password-stdin`;
  - token in `data/cli_session.json`, created with permissions `600`;
  - `analyze` tied to the logged-in user; checks the database before the flow, so a database that is down costs no LLM call;
  - clear messages when MySQL is not configured or not reachable;
  - output file names always `<video>_<lang>_<prompt>`, also with database ids.

**Tests**

- `tests/conftest.py`: `db` fixture on in-memory SQLite and, if `TEST_DATABASE_URL` is set and reachable, on MySQL with the schema from the Alembic migration (refuses databases not ending in `_test`); loads `.env`.
- `tests/test_db.py`: 13 tests (transcripts, cache key, report update, statistics columns, history order, search, permissions, removal, cascade, unique email, sessions).
- `tests/test_accounts.py`: 17 tests (normalization, invalid emails and passwords, duplicates, hash in the database, identical login errors, logout, expiry, rehash).
- `tests/test_cli.py`: 9 tests, the first one is the exit criterion (`analyze` → `history` → `show` with no new YouTube or LLM calls); second user from the cache, anonymous analysis, session file `600`, commands without login, wrong password, search and `forget`, no database, database down without LLM calls.
- `tests/test_flow.py`: 3 history tests on the flow.
- Fixed two of my test mistakes: `%` search expectation, MySQL tests skipped because `.env` was not loaded.
- Total: 141 tests green in about 2.3 s (MySQL included); `ruff check` and `ruff format` clean.
- Manual CLI run on the development MySQL (`register`, `login`, `whoami`, `history`, `show`, `logout`): expected messages, no sessions left; test user deleted.

**Documentation**

- New `docs/phases/05-mysql-accounts.md`: checklist, 13 decisions, problems, draft of "What I learned", commands and checks.
- `docs/architecture.md`: final schema with `sessions`, notes on transcripts and dates, updated folder structure.
- `docs/design.md`: `DATABASE_URL` and `SESSION_DAYS` parameters, new section 9 "Differences between design and implementation (Phase 5)".
- `docs/phases/complete-roadmap.md`: 5.1-5.7 checked, status note.
- `README.md`: Phase 5 status, quick start with Docker and Alembic, repository layout.
- `README.md`: new section "Querying the database":
  - MySQL shell in the container, with the credentials taken from the container environment;
  - sample queries (tables, columns, videos, reports, history per user);
  - connection settings for graphical clients.
- Ran the sample queries on the development MySQL: no errors, no rows because the tables are empty.

**Database documentation (before Phase 6)**

- New `docs/database.md`:
  - overview: MySQL 8.4.13, InnoDB, `utf8mb4`, the `yve` and `yve_test` databases, Alembic revision;
  - conceptual ER schema in Chen notation (Mermaid) with (min,max) cardinalities, plus entity and relationship tables and the business rules enforced by the code;
  - logical schema in relational notation and in a Mermaid diagram with the real MySQL types;
  - column details for every table, indexes, referential actions, and which code writes each table;
  - the first 5 rows of every table and a full `report` JSON value;
  - planned changes (`analysis_jobs`, YouTube Data API).
- New `experiments/sample_db.py`:
  - `seed` rebuilds `yve_test` with Alembic and fills it with sample data through the app's repositories and account service. It makes no YouTube or LLM calls, never writes to `yve`, and refuses any database that does not end in `_test`. Sample data: 3 users, 4 sessions, 6 videos, 6 transcripts, 8 reports, 9 history entries;
  - `snapshot` prints the first 5 rows of every table as Markdown (read only, `--url` for the real database).
- Took the actual DDL from `SHOW CREATE TABLE`. Found that `docs/architecture.md` listed `published_at` as `datetime`; it is `varchar(32)`, now fixed. Added a link to `database.md` there and in `README.md`.
- Checks: 141 green tests, Ruff clean, all relative links and anchors valid. Reseeded `yve_test` after the tests, because the MySQL test fixture resets it.

**Left to the author**

- When YouTube unblocks the IP: `analyze` of a real video while logged in, then `history` and `show <id>` (exit criterion with a real video), together with the checks of Phases 3 and 4.
- Review "What I learned" in `docs/phases/05-mysql-accounts.md`.
- Commit and tag `v0.5`.
- MySQL keeps running in Docker (`docker compose stop db` to stop it; data stay in the volume).

## Roadmap moved to `docs/phases/`

- The author moved `docs/complete-roadmap.md` to `docs/phases/complete-roadmap.md`. Updated the references:
  - `README.md` (link to the full plan);
  - `docs/phases/01-analysis.md` (link to the tech stack section);
  - the 8 mentions in this worklog.
- Fixed the relative links inside the roadmap, which broke with the move (`phases/…` → same folder, `design.md` and `architecture.md` → `../`).
- Found and fixed an older broken anchor: `docs/phases/02-design.md` pointed to `architecture.md#3-data-schema-draft-phase-26`, a section renamed in Phase 5.
- Link check over all 13 Markdown files: no errors.

## Phase 6 - Web API with FastAPI (implemented, real-video check pending)

**Premises**

- YouTube still blocks the IP and the OpenAI budget is limited: no calls to YouTube or OpenAI in this phase. Tests use fake YouTube and LLM; the real server was checked only on reports from the cache.

**Dependencies, configuration and database**

- Added `fastapi` (0.168), `uvicorn[standard]`, and `httpx` in the `dev` group (FastAPI's test client).
- `app/config.py` and `.env.example`: `DAILY_ANALYSIS_LIMIT` (20, RNF-7), `MAX_CONCURRENT_JOBS` (2), `COOKIE_SECURE` (false; true in production).
- `app/db/models.py`: `AnalysisJob` model. UUID key; `user_id` FK with cascade; `youtube_id` and `language` as values; status; error code; `report_id` FK `ON DELETE SET NULL`; indexes `(user_id, created_at)` and `(youtube_id, language, status)`.
- Second Alembic migration `9eebcf9085e6`, autogenerated on the development MySQL. Its `downgrade` dropped indexes needed by foreign keys (MySQL error 1553, as in Phase 5), so it was rewritten to drop only the table. Checked `upgrade → downgrade → upgrade` and `alembic check`.
- `app/db/repositories.py`: `JobRepository`, with these operations:
  - create;
  - get, optionally only the user's own;
  - active job for the same video and language;
  - count over 24 hours;
  - status changes;
  - `fail_unfinished`, for the startup recovery.
- `app/services/backend.py`: `Backend.jobs`.
- `app/core/errors.py`: new codes `daily_limit`, `job_interrupted` and `internal_error`, in Italian and English.

**Job service** (`app/services/jobs.py`, no FastAPI inside)

- `submit`:
  - link check without network;
  - a cache hit goes to the history and is returned at once, without a job;
  - the same user's active job is returned again;
  - daily limit check;
  - otherwise a new `queued` job.
- `run`: in a worker thread, with a semaphore (`MAX_CONCURRENT_JOBS`) and a lock per (video, language). It calls the same `analyze` as the CLI and records `done` with `report_id`, or `error` with the code (`internal_error` for unexpected exceptions).
- `recover`: at startup, `queued`/`running` jobs become `error` / `job_interrupted`.

**Web layer** (`app/web/`)

- `main.py`, `create_app()`:
  - lifespan with the job recovery;
  - middleware that gives every client the CSRF cookie;
  - error handlers, routers, `/` → `/docs`;
  - refuses to start without `DATABASE_URL`.
- `deps.py`:
  - `session` cookie (HttpOnly, SameSite=Lax, Secure configurable);
  - current user from the `sessions` table;
  - CSRF double-submit check (`csrftoken` cookie = `X-CSRF-Token` header) on every POST and DELETE;
  - `Annotated` aliases `CurrentUser`, `Ctx`, `SessionToken`.
- `errors.py`: `ApiError` and the uniform body `{"error": {"code", "message"}}`; `AccountError` → 400; database down → 503.
- `schemas.py`: Pydantic models for requests and responses; datetimes returned in UTC.
- `routes/`:
  - `auth` (`csrf`, `register` with automatic login, `login`, `logout`, `me`);
  - `analyses` (`POST` → 200 from the cache or 202 with a job; `GET /{job_id}` with the report or the error in the job's language);
  - `history` (list with search, report as `json`/`md`/`html`, `DELETE`);
  - `system` (`health`).
- OpenAPI: tags, descriptions, examples, every response code, security schemes `sessionCookie` and `csrfToken` (Authorize button in `/docs`).

**Tests**

- `tests/test_api.py`, 23 tests (47 runs: SQLite and MySQL, two link cases):
  - exit criterion through the API;
  - CSRF;
  - cookie attributes;
  - no login, login and logout, session deleted in the database, registration errors;
  - invalid and unsupported links with no job created;
  - failed job with the message in Italian;
  - video too long, with the limit in the message;
  - unexpected error;
  - privacy of jobs and reports;
  - a second user served from the cache;
  - daily limit (429 with `Retry-After`; cache still allowed);
  - `forget` keeps the cached report;
  - search and parameter validation;
  - deduplication, a single job at a time per video, cap on concurrent jobs, startup recovery;
  - OpenAPI, `health`, start without MySQL.
- Problem fixed: the two thread tests failed on SQLite (`InterfaceError`) because the in-memory test database shares one connection across threads. They now use a file SQLite with a normal pool, plus MySQL.
- Fixed two mistakes in my own tests: UTC is serialized as `Z`, and the case of an expected text.
- Ruff flagged `Depends()` as a parameter default (B008): moved to `Annotated` aliases.
- Total: 188 green tests in about 6 s, MySQL included, 3 runs with thread warnings as errors; `ruff check` and `ruff format` clean.

**Check on the real server**

- `uvicorn` on `yve_test` filled with the sample data, checked with `curl`:
  - `health` and `/docs` answer;
  - login without a CSRF token → 403, login → 200 with cookies;
  - history;
  - analysis of a cached video → 200 with the report, added to the history;
  - Vimeo link → 422 with the message in Italian;
  - report as HTML;
  - another user's report → 404;
  - logout → 204, then `me` → 401.
- Server stopped at the end; no calls to YouTube or OpenAI.

**Documentation**

- `experiments/sample_db.py`: seeds `analysis_jobs` too (8 `done`, 1 `youtube_blocked` error, 1 `queued`); the snapshot sorts jobs by date.
- `docs/database.md`: `analysis_jobs` in the ER schema (entity ANALYSIS JOB, relationships *starts* and *produces*), the logical schema, the table details, the referential actions, "who writes", and the sample rows (regenerated); new business rules; current revision `9eebcf9085e6`.
- `docs/architecture.md`: sequence diagram of the web analysis as implemented, notes on threads, locks and recovery, folder structure of `app/web` and `app/services/jobs.py`.
- `docs/design.md`: new section 10 "Differences between design and implementation (Phase 6)"; link to it from the edge case of simultaneous requests.
- New `docs/phases/06-web-api.md`: checklist with the endpoint table, 13 decisions, problems, draft of "What I learned", how to try it, checks done.
- `docs/phases/complete-roadmap.md`: 6.1-6.6 checked, status note. `README.md`: Phase 6 status and link, `uvicorn` command in the quick start, layout, table list.
- Link check over all 14 Markdown files: no errors. `yve_test` filled again with the sample data after the tests.

**Left to the author**

- When YouTube unblocks the IP: from `/docs`, register, `POST /api/analyses` with a real video, poll until `done`, `history`, report as HTML, the same request again from the cache (exit criterion with a real video), together with the checks of Phases 3-5.
- Review "What I learned" in `docs/phases/06-web-api.md`.
- Commit and tag `v0.6`.

## Phase 7 - Web frontend and UX (implemented, browser and real-video check pending)

**Premises**

- No calls to YouTube or OpenAI: tests with fake YouTube and LLM, manual check on the cached sample data of `yve_test`.
- Chrome is not installed and Playwright would download about 150 MB of Chromium, so the pages were checked through their HTML (tests and `curl`). The visual check is left to the author.

**Dependencies and static files**

- Added `python-multipart` (HTML forms in FastAPI).
- Vendored Pico.css 2.1.1 (MIT) and HTMX 2.0.11 (0BSD) in `app/web/static/vendor/`, downloaded from jsDelivr; versions, sources and SHA-256 in `app/web/static/vendor/README.md`.
- `app/web/static/app.css`: small additions to Pico (skip link, lists with thumbnails, player 16:9, notices, actions), Pico variables only, so both themes keep their contrast.
- `app/web/static/app.js`, progressive enhancement only:
  - CSRF header on HTMX requests;
  - confirmation for removal, busy buttons that cannot be clicked twice;
  - dates in the visitor's time zone;
  - thumbnail → YouTube player on click; timestamps start the player at that second;
  - copy the summary as Markdown (button shown only with the clipboard API).

**Pages** (`app/web/routes/pages.py`, `app/web/templating.py`, `app/web/templates/`)

- `GET /`: landing for visitors, home for logged-in users (URL field, language, analyses left today, recent videos, welcome message after sign-up).
- `POST /analyze`: cached video → report at once; new video → job page; wrong link or daily limit → back to the form with the message, the text kept and the field marked.
- `GET /jobs/{id}`: progress page. `GET /jobs/{id}/status?seen=` is the fragment polled by HTMX every 2 s: `204` while unchanged, a new fragment when the status changes, `HX-Redirect` when done. Without JavaScript the page reloads every 3 s. Errors show the message in the language of the analysis and "Try again".
- `GET /reports/{id}`: the report with the thumbnail facade, notices, description in `<details>`, timestamps, actions (copy, download `.md` and JSON, summary in the other language, remove from history). `GET /reports/{id}/download`, `POST /reports/{id}/forget`.
- `GET /history`: list with thumbnails, search by title (normal GET, live with HTMX: only the list is returned when `HX-Target` is `results`), empty states.
- `GET/POST /login`, `GET/POST /register` (automatic login, welcome), `POST /logout`. `next` after login only to paths of this site.
- CSRF: hidden `csrf_token` field checked against the same cookie as the API.
- `app/web/errors.py`: HTML error pages (404, 403, 503) outside `/api`; the API keeps its JSON errors.
- `app/web/main.py`: pages router, `/static`, version 0.7.0; `/` is no longer a redirect to `/docs`.
- `app/services/jobs.py`: new `remaining_today` and `error_message`, now shared by the API and the pages.

**Tests**

- `tests/test_pages.py`, 18 functions (44 runs on SQLite and MySQL):
  - exit criterion: landing → sign up → analyze → job → report → history, following only links and redirects;
  - job polling (`204`, `HX-Redirect`, meta refresh fallback), failed job with message and retry;
  - wrong links on the form, cached video without job, daily limit and counter;
  - report details (Italian labels, `lang`, notices, actions), downloads, privacy and removal;
  - history search and live fragment, empty states;
  - login required with return to the page, no open redirect, form errors, logout, forms without CSRF token;
  - HTML 404 versus JSON 404 under `/api`, static files, a label for every visible field and landmarks on every page.
- `tests/test_api.py`: `/` now returns the landing page.
- Fixed two mistakes in my tests: the expected timestamp (the flow snaps 125 s to the 120 s marker), and a `sed` with `#` as delimiter that cut a comment.
- Total: 232 green tests in about 10 s, thread warnings as errors; `ruff check` and `ruff format` clean.

**Check on the real server**

- `uvicorn` on `yve_test` with the sample data, checked with `curl`:
  - landing;
  - sign-up of a new user → welcome and "20 of 20 new analyses left";
  - analysis of a cached video → report at once; report with 3 sections and Italian labels;
  - history and live search fragment; Markdown download with the file name;
  - Vimeo link → 422 with the message; POST without CSRF token → 403; unknown page → HTML 404; static files;
  - logout → the history redirects to login;
  - a job left by the previous server → "Analysis failed" with the Italian message and "Try again".
- The first run failed on some lines because zsh expanded unquoted URLs with `?`; repeated with quotes.
- Server stopped; `yve_test` filled again with the sample data.

**Documentation**

- New `docs/phases/07-web-frontend.md`: checklist, ASCII wireframes of 6 pages (7.1), 12 decisions, problems, draft of "What I learned", how to try it, checks done, what is left.
- `docs/design.md`: new section 11 "Differences between design and implementation (Phase 7)".
- `docs/architecture.md`: folder structure of `app/web` (templates, static, pages).
- `docs/phases/complete-roadmap.md`: 7.1-7.6 checked, status note. `README.md`: Phase 7 status and link, quick start, layout.
- Link check over all 16 Markdown files: no errors.

**Left to the author**

- Visual check in the browser: desktop and phone width, light and dark theme, keyboard only, VoiceOver if possible.
- When YouTube unblocks the IP: the exit criterion with a real video, as a new user, together with the checks of Phases 3-6.
- Review "What I learned" in `docs/phases/07-web-frontend.md`.
- Commit and tag `v0.7`.

## Start and stop scripts

- `scripts/start.sh`: `uv sync`, checks `.env` (created from `.env.example` if missing, warning if `OPENAI_API_KEY` is empty), starts Docker Desktop if needed, `docker compose up -d db`, waits for the MySQL healthcheck, `alembic upgrade head`, starts uvicorn with `--reload` and opens the browser when the site answers. Options `--port <n>` and `--no-browser`; fails if the port is busy.
- `scripts/stop.sh`: stops the web server on the port (`PORT`, default 8000) and MySQL with `docker compose down`; `--wipe` also deletes the volume, after a confirmation.
- Checked: start on port 8765 → `GET /` 200, migrations applied; stop → server down, container removed. No calls to OpenAI or YouTube.
- README: quick start with the two scripts.

## Phase 7b - UI/UX review with the ui-ux-pro-max skill

**Setup**

- Skill `ui-ux-pro-max` downloaded from GitHub and read before installing: Python scripts that search local CSV files, with no network calls and no system commands. Installed in `.claude/skills/ui-ux-pro-max/`, without its own tests.
- `.claude/` added to `.gitignore`.

**Design system** (from `search.py --design-system`, adapted)

- Minimal "Swiss" style, teal accent (`#0f766e` in the light theme, `#2dd4bf` in the dark one). Red only for the logo.
- System font: Google Fonts not used, so nothing loads from a CDN.
- Inline SVG icons after Lucide; no GSAP.
- Tokens in `app.css`: Pico variables plus `--yve-*` ones, for both themes.

**Pages** (details in `docs/phases/07b-ui-ux-review.md`)

- New `_icons.html` (`icon` and `logo` macros), `main_class` block in `base.html`, narrow pages for home, history and job.
- Landing: two columns with a static preview of a report; three steps with icons; the daily limit passed by the route.
- Home: link and button on one line; language as pills; thumbnail preview of the recognised link; analyses left shown as a meter.
- Lists: duration over the thumbnail, title on two lines, arrow. History: button "Analyze a video", empty states with icons.
- Job: three-step indicator with `aria-current="step"`, elapsed-time timer (hidden from screen readers), error with an icon.
- Report: sticky player and contents list (≥1024 px), with the part being read marked; summary highlighted; timestamp pills; actions at the top with a Download menu; removal set apart at the bottom.
- New label `contents` ("Indice" / "Contents") in `LABELS`.
- Login and sign-up: show/hide password; sign-up errors under their field.
- Exported HTML report: same palette, light and dark.
- `app.js`: password button, link preview, timer, contents list marking, player that scrolls only when it is out of sight, Download menu closed after a choice, copy message that disappears. `ASSET_VERSION` 7 → 8.

**Checks**

- 234 green tests (new `test_ui_review_details`); `ruff` clean; `node --check` OK.
- WebKit snapshots (`qlmanage`) of 6 pages in the dark theme and 2 in the light one. They showed three problems, all fixed: the brand coloured like a link, the button wrapping onto its own line, the toolbar stretched by `role="group"`.
- No calls to OpenAI or YouTube.

**Left to the author**

- Check in a real browser with JavaScript, at 375 px and keyboard only.

## Phase 7c - App shell, account menu, settings, Italian interface

Requests of the author after Phase 7b: shorter header, history in a collapsible left sidebar, no YouTube logo, "Sign up" centred, an account menu with email, settings (password, profile picture), light/dark switch, EN/IT switch, logout. Recorded only here, as asked.

**Fixes**

- Header: 56 px (`--yve-header`), sticky, translucent. Pico's nav padding was the cause of the height, so the header is now a plain flex row.
- New brand mark: a teal page of notes with a play triangle, drawn with CSS colours so it follows the theme. The favicon matches. The red YouTube logo is gone.
- "Sign up": an explicit box (`height`, `inline-flex`, `line-height: 1`), because Pico's nav and button rules pushed the label off-centre.
- Pico makes every `button[type=submit]` full width. This is now reset in one place, with full width only on `.block`, menu items and sidebar links. It was the cause of a stretched dark mode switch.

**Sidebar** (logged-in pages)

- "New analysis", History, and the 8 most recent videos by title, with the page being read marked.
- An arrow at the bottom collapses it to a 68 px rail of icons, and the arrow turns.
- The state is saved in the `sidebar` cookie, so the server renders it at once with no flash. It works without JS (a form and a redirect); with JS the change is immediate and the cookie is saved in the background.
- Below 768 px it becomes a drawer with a menu button in the header, a dark backdrop and Escape to close. Without JS it sits above the page.
- The report's two-column layout now uses a container query (≥ 56 rem of real space) instead of the window width, because the sidebar takes space.

**Account menu** (avatar on the right of the header)

- Picture or initial; email; Settings; dark mode switch (`role="switch"`); EN | IT; Log out.
- Closes on a click outside and on Escape.
- Visitors who are not logged in have a theme button and a language button next to Log in / Sign up.

**Preferences** (`POST /preferences`, CSRF, `next` only to paths of this site)

- Cookies `lang` (en|it), `theme` (light|dark, absent = system) and `sidebar`, kept for 1 year and not HttpOnly.
- The server reads them in the middleware, so `<html lang>` and `data-theme` are right in the first HTML.
- With no saved choice, the language comes from `Accept-Language`. With no saved theme, JS shows the switch in the system's real state.

**Italian interface** (`app/web/i18n.py`)

- The English text is the key; `IT` has 154 translations, grouped by page. `render()` passes `_`, `lang`, `theme` and the sidebar data to every template.
- All templates now go through `_()`. The messages of the services (accounts, pictures, error pages, CSRF) are translated when shown. `app.js` texts arrive as JSON in the page.
- Errors on the home form now follow the language of the interface, not the summary language. Two test expectations changed accordingly.
- The summary language on the home form defaults to the interface language.
- New report label `play_from_here` in `LABELS`.
- Date formats follow the page language.

**Settings** (`/settings`)

- Cards: profile, password, preferences (system/light/dark theme, interface language, saved on change with JS).
- Password change:
  - asks for the current password; per-field errors;
  - the new password must be different;
  - other sessions are closed, the current one stays (`AccountService.change_password`, `UserRepository.delete_other_sessions`).
- Profile picture:
  - `users.avatar_file` (Alembic migration `5c1f0e2a7b3d`, nullable `VARCHAR(64)`);
  - files in `DATA_DIR/avatars/` (already ignored by git through `data/`);
  - `app/services/avatars.py` (Pillow 13, new dependency):
    - PNG/JPEG/WebP/GIF only, 5 MB and 40 MP limits;
    - EXIF rotation, square crop, 256×256 WebP;
    - EXIF metadata removed (GPS);
    - random file name;
  - `GET /avatars/{name}` serves the picture only to its owner, with a long private cache. Replacing or removing a picture deletes the old file.
  - The file field stays focusable and its label looks like a button; with JS the upload starts as soon as a file is chosen.

**Checks**

- 250 green tests (SQLite and MySQL). New `tests/test_account_ui.py`, 8 functions:
  - language from the browser and from the choice, translated service messages;
  - theme and sidebar cookies, background save (`204`), no open redirect, CSRF;
  - sidebar with history and the current report, no YouTube logo;
  - account menu;
  - labels on the settings page;
  - password change (errors, other device logged out, new password works);
  - profile picture (wrong files, 256×256 WebP, only the owner, path tricks, replace and remove delete the files).
- Every `_()` key in the templates and in `JS_TEXTS` has an Italian translation (checked with a script).
- Migration: `downgrade → upgrade` and `alembic check` clean on `yve_test`. Applied to the development `yve` with `alembic upgrade head`, because the server with `--reload` was already running the new code.
- `ruff` clean; `node --check` OK. `ASSET_VERSION` 8 → 9; app version 0.7.1.
- WebKit snapshots (light, dark, Italian, menu open, sidebar collapsed, 390 px). They found and helped fix:
  - no space above the content;
  - "Log in" / "Sign up" wrapping;
  - the stretched switch;
  - a wrapped file button;
  - "Collapse" centred;
  - the drawer button visible on desktop;
  - the quota text too narrow on phones.

**Left to the author**

- Check in a browser with JavaScript:
  - dark mode switch and EN/IT;
  - collapsing the sidebar, and the drawer on a phone;
  - closing the account menu on a click outside;
  - uploading a real phone photo;
  - changing the password with a second browser logged in.

**Follow-up (author's feedback on the sidebar)**

- Home: only the "Analyze a video" panel; the "Recent videos" list at the bottom is gone. The history is in the sidebar, and the route no longer queries it for the home page.
- Sidebar: "New analysis" is now the first item of the same menu list as History, with the same style (normal, hover, current page, collapsed rail). The bordered button style `.sidebar-cta` is removed.
- Fixed the current item's highlight sticking out to the left in the collapsed rail: Pico gives lists inside `<nav>` negative margins and padded items; reset with `.sidebar .side-list`.
- `ASSET_VERSION` 9 → 10. 250 green tests, `ruff` clean, dark theme snapshots checked with the sidebar expanded and collapsed.

## TODO item 1 - Log of every analysis and every LLM call (implemented, real-video check pending)

Plan: `docs/plan_files/PLAN-1-llm-log.md`. Requirements: `TODO.md`, item 1 (rewritten in detail before the work).

**What was missing before**

- The tokens of a rejected answer (failed `validate_summary`, `validate_notes`, `check_coverage`) and of an `incomplete` answer were paid but never counted: `report.meta.cost_usd` was lower than the real spending.
- Web reports served from the cache (`JobService.submit`) never reach `analyze`, so they left no trace.
- `call_llm` did not read the response id, the answering snapshot, cached and reasoning tokens, or the time.

**Data** (Alembic migration `7d4e2b9c1a6f`)

- `analysis_runs`: one row per request (CLI or web, new, `cached` or `error`): source, user, job, video (id, title, duration), language, model, reasoning effort, prompt version, app version, outcome with error code and detail, path (`single` / `map_reduce`) and chunks, report, totals of the calls, start, end, duration.
- `llm_calls`: one row per request to OpenAI: run, order, step, chunk, attempt, requested and answering model, parameters, outcome (`ok`, `rejected`, `incomplete`, `refused`, `api_error`) with reason, response id, input / cached / output / reasoning tokens, cost, start, end, duration.
- `llm_call_payloads`: system prompt, user prompt, full response (`MEDIUMTEXT`: the prompt holds the transcript and `TEXT` stops at 64 KB). Separate table, so analytics never read it and the retention can delete it while the numbers stay.
- Foreign keys to users, jobs and reports are `SET NULL`: deleting them never deletes the record of a spending.

**Code**

- `app/services/llm_log.py`: records, `LlmLog` protocol, run in a `ContextVar` (the parallel Map tasks copy it; the worker thread runs its own `asyncio.run`), sequence and attempt counters under a lock, `FileLlmLog` (JSON files in `DATA_DIR/logs/` without MySQL), `RunIdFilter`. Every helper catches the log's errors and only warns.
- `SqlLlmLog` in `app/db/repositories.py`. Run totals are updated in SQL at every call (`calls = calls + 1`…), not summed at the end: calls that end after the run failed (parallel Map) are counted too.
- `app/utils/call_llm.py`: every request timed and logged, whatever the outcome; new `step` and `chunk_index` arguments; `Usage.call_id` (excluded from the report JSON). Price of cached input added (10% of the input price for all four models, from the OpenAI model pages); reasoning tokens are part of the output and not billed twice.
- Nodes: `step` / `chunk_index` at the 4 call sites; `_accepted()` marks the call `rejected` with the validation message before PocketFlow retries.
- `analyze_async(..., source, job_id, log)`: opens the run, closes it with `done` / `cached` / `error` (`internal_error` + exception for bugs and cancellations), video data, path and report.
- `JobService`: web jobs pass `source="web"` and `job_id`; a web cache hit writes a `cached` run with no calls.
- Settings: `LLM_LOG`, `LLM_LOG_PAYLOADS`, `LLM_LOG_PAYLOAD_DAYS` (default 30). Payloads older than that are deleted at web server start.
- CLI for the author: `logs` (recent runs), `logs show <RUN> [--full]` (calls; with `--full` prompts and responses), `logs purge [--days N]`. Run ids accept their first 8 characters. With `-v` the log lines of an analysis carry `[run 1a2b3c4d]`.
- `APP_VERSION = "0.7.2"` in `app/__init__.py`, used by the API docs and written in every run.

**Differences from the plan**

- No `NullLlmLog`: `None` means "no log" (`LLM_LOG=false`).
- Run totals updated at every call instead of a `SUM` at the end (see above).
- File log retention removes the payloads by the call's start time, not by day folder.

**Checks**

- 282 green tests (SQLite and MySQL), 32 new in `tests/test_llm_log.py`. The OpenAI client is faked one level below `call_llm_structured` (sync and async), so the real logging code runs:
  - every field of a successful call, payload included; `call_id` never in the report;
  - `incomplete`, `refused`, `api_error`; cost with cached tokens; unknown model;
  - a rejected answer then a good one: 2 calls, run cost = both;
  - Map-Reduce sequential and with 4 parallel tasks: chunk, distinct sequence, attempt per chunk;
  - cache hits from the CLI and from `JobService.submit`; web runs with `job_id` and user;
  - errors: `summary_failed`, `invalid_url`, `internal_error`;
  - a log that always fails: the analysis still succeeds; `LLM_LOG=false` writes nothing; payloads off;
  - a 225 KB prompt stored whole (MySQL `MEDIUMTEXT`); purge keeps the numbers;
  - file log; CLI `logs`, `show`, `--full`, `purge`, wrong id.
- Migration: `upgrade → check → downgrade → upgrade → check` clean on `yve_test`. Applied to the development `yve` with `alembic upgrade head`.
- No paid call. Smoke test on the development database: `analyze` of a video already in the cache (no YouTube, no OpenAI), then `logs` and `logs show`: a `cached` run with title, length, model and `[run …]` in the log lines.
- `ruff check` and `ruff format --check` clean.
- Docs: `docs/database.md` (section 4.1, logical schema, referential actions, who writes each table, current revision), `docs/architecture.md` (section 2.3, folders), `docs/design.md` (utilities), `.env.example`.

**Left to the author**

1. One short video and one long video (Map-Reduce) from the web, one from the CLI, then the same video again (cache).
2. `python main.py logs` and `python main.py logs show <RUN> --full`: model, times, video, system prompt, user prompt and full response for every call; compare the cost with the OpenAI dashboard using the response ids.

**Follow-up: Markdown file for every analysis (author's request)**

- Every analysis now writes one Markdown file in the backend's `logs/` folder: `app/logs/YYYY-MM-DD/HH-MM-SS_<video>_<run>.md` (times in UTC). New setting `LOGS_DIR` (default `app/logs`, relative to the project root), folder ignored by git: the files hold whole transcripts.
- Content: a table of the run (id, source, user, job, video with link, length, language, model and effort, prompt and app version, start, end, duration, outcome, path, report, number of calls, tokens, total cost), a table of the calls, then one section per call with model and snapshot, time, response id, tokens, cost, reason of a rejection, and the system prompt, user prompt and response in code blocks (the fence is longer than any backticks in the text). Cache hits get a file too.
- `MarkdownLlmLog` rewrites the file at every event (start, call, rejected answer, end), so the file can be read while the analysis runs; it keeps the last 50 runs in memory for that. `CompositeLlmLog` writes database and Markdown together, each best effort on its own (a database error does not stop the file). `logs purge` and the server start delete Markdown files older than `LLM_LOG_PAYLOAD_DAYS`.
- The JSON file log (`FileLlmLog`, `DATA_DIR/logs`) is gone: without MySQL the Markdown files are the whole log, and `main.py logs` says where they are.
- `analyze_async` reads the video id from the link at the start of the run (no network), to name the file; an invalid link gives `no-video`.
- The log files are written only when the settings come from `.env` (`Settings.from_env`): the tests build their own settings and backends, so they never write into `app/logs/`.
- `uvicorn --reload` watches only `.py` files, so the new files do not restart the server.
- 288 green tests (SQLite and MySQL): the JSON file test was replaced by 6 Markdown tests (content of a new and a cached analysis, Map-Reduce with 4 parallel tasks, invalid link, payloads off, fences, purge, failing database with the file still written, default folder and `LLM_LOG=false`). `ruff` clean.
- Free smoke test: an analysis served from the cache wrote `app/logs/2026-12-17/21-15-14_uyadgbs4AQY_53e27f6f.md`.

**Follow-up: file names and day folders (author's request)**

- File name `HH-MM_<Video-title>.md`: local time (hours and minutes) and the video title without spaces (`file_slug`: letters and digits, accents kept, every other run of characters becomes `-`, at most 80 characters). `-` instead of `:` in the time: `:` is not allowed on Windows and the Finder shows it as `/` (author's choice). The same video in the same minute gets `_2`, `_3`.
- The title comes from the metadata (`note_video` in `FetchMetadata.post`); until then the file is named after the video id, then renamed. Cache hits take the title at the end. An invalid link gives `HH-MM_no-video.md`.
- Day folders `<countdown>_YYYY-MM-DD`: the countdown is the number of days left until 2100-01-01 (`26678_2026-12-17`, `26677_2026-12-18`, ...), so every file manager that sorts by name (VS Code, Finder) shows the newest day first (author's choice, instead of changing the VS Code sort order of the whole workspace).
- Times inside the files stay UTC, as in the database.
- The test log already in `app/logs/` was moved to the new layout. 290 green tests (2 new: names and folder order, rename when the title arrives); `ruff` clean. Free smoke test: a cached analysis wrote `app/logs/26678_2026-12-17/22-22_Teoria-patente-B-Lezione-1-La-classificazione-dei-veicoli-Mario-Racconta.md`.

## TODO item 2 - Frontend and backend split (implemented, browser check of the job page and real-video check pending)

Plan: `docs/plan_files/PLAN-2-frontend-backend-split.md`. Author's choices (2026-12-18): React + TypeScript single-page app built with Vite; Tailwind + shadcn/ui.

**Layout**

- Python moved with `git mv` to `backend/`: `app/`, `tests/`, `experiments/`, `main.py`, `alembic.ini`, `pyproject.toml`, `uv.lock`, `.python-version`. The local, untracked `data/` folder and the analysis logs (`app/logs/`) moved too, to `backend/data/` and `backend/app/logs/`. The old root `.venv` and caches were deleted; `uv sync` now runs in `backend/`.
- `.env` stays at the repo root (shared by Docker Compose and the backend). `app/config.py`: `BACKEND_ROOT` and `REPO_ROOT`; relative paths (`DATA_DIR`, `LOGS_DIR`, `FRONTEND_DIST`) start from `backend/` whatever the current folder.
- New `frontend/`: React 19, TypeScript 5.9 (strict), Vite 8, Tailwind v4, shadcn/ui, React Router (library mode, one lazy chunk per page), TanStack Query, `openapi-fetch` + `openapi-typescript`, i18next, react-hook-form + zod, sonner, lucide-react; Vitest + Testing Library + MSW; Prettier, oxlint.

**Backend: the API covers everything the pages did**

- New endpoints: `GET /api/limits` (public: daily limit, max video length, for the landing page), `GET /api/analyses/quota`, `POST /api/account/password`, `PUT`/`DELETE /api/account/avatar`, `GET /api/account/avatar/{name}` (owner only, immutable cache), `?download=true` on the history export (`Content-Disposition`). `UserOut` has `avatar_url`.
- Errors: `{"error": {"code", "message", "field"}}`. `field` names the input the error belongs to (`email`, `password`, `current_password`, `new_password`, `avatar`) and the account errors have their own codes (`invalid_email`, `password_too_short`, `password_too_long`, `email_taken`, `invalid_credentials`, `wrong_password`, `same_password`, `invalid_avatar`). The message follows `Accept-Language` (`app/web/messages.py`, Italian or English); a test checks that every message raised by the account and avatar services has an Italian translation.
- `app/web/openapi.py` exports the schema without a database; `frontend/openapi.json` is that export and a test fails when it is out of date.
- `app/web/frontend.py`: with `FRONTEND_DIST` set, FastAPI serves the built app on the same port (`/assets` cached for a year, every other non-API path gets `index.html` with `no-cache`, API paths keep their JSON 404, nothing outside `dist` is served, a clear error at start if `dist` has not been built). Without it, `/` answers JSON with a link to `/docs`.
- Removed after the new pages were working: `routes/pages.py`, `templating.py`, `templates/`, `static/` (Pico.css, HTMX, `app.js`), `i18n.py` (the Italian texts moved to `frontend/src/i18n/it.json`), and their tests (`test_pages.py`, `test_account_ui.py`). The middleware now only sets the CSRF cookie.

**Frontend**

- Same origin in development: Vite on `127.0.0.1:5173` forwards `/api`, `/docs`, `/openapi.json` to the API on `:8000`, so cookies and CSRF work as in production, with no CORS.
- `src/api/client.ts`: typed client; the middleware adds `Accept-Language` and, on every write, the `X-CSRF-Token` header (asks `/api/auth/csrf` first if the cookie is missing); errors become `ApiError` with `status`, `code`, `message`, `field`. `queries.ts`: one hook per endpoint; a 401 clears `me`; the job is polled every 2 s only while queued or running.
- App shell: skip link, sticky header, collapsible sidebar with the recent videos (a drawer on phones), account menu, theme (light, dark, system) and language (English, Italian) toggles, focus moved to the page on navigation, scroll restored. Preferences in `localStorage`; an inline script in `index.html` applies the theme before the bundle (no flash).
- Pages: landing (with the real limits), home (quota left today, preview of the recognized video while typing, summary language, recent videos), job (steps, indeterminate bar, elapsed time, error with "Try again"), report (player that loads YouTube only on click or on a timestamp, table of contents that follows the reading, copy and download, other language, remove from history with a confirmation, then a toast), history (search with 300 ms debounce kept in `?q`, empty states), settings (profile picture with type and size checks before the upload, password change, preferences), login and sign-up (errors under their field, `next` limited to this site, welcome message after signing up), 404 and error pages.
- Teal brand theme in oklch, light and dark, Geist font, `prefers-reduced-motion` respected.

**Differences from the plan**

- oxlint instead of ESLint: it is what the current Vite template ships, faster, and covers the React hooks rules; generated shadcn files are excluded from one rule.
- TypeScript pinned to 5.9: the Vite template now installs TypeScript 7, which `openapi-typescript` does not support yet.
- New public `GET /api/limits`, not in the plan: the landing page shows the real limits instead of hard-coded numbers.
- "Removed from history" is a toast, not the `?removed=1` banner of the Jinja page.
- The error message of a failed job now follows the interface language (`Accept-Language`) instead of the language of the analysis.
- The Vite dev server is bound to `127.0.0.1` (it listened only on `::1`, which `curl` and the scripts did not reach).
- Vendor code split in three chunks (`react`, `ui`, `data`): the first bundle was 658 KB in one file.
- Bug found and fixed while checking in the browser: after login, the app shell put the page in a different place in the React tree, so React remounted it, the login callback was lost and the user went to `/` instead of `next`. The shell's tree is now the same with and without a user; the guest-only pages decide once, when they open, whether to send a logged-in user on.

**Scripts and settings**

- `scripts/start.sh`: also checks Node 22+, runs `npm ci` only when `node_modules` is missing or older than `package-lock.json`, then starts the API (with reload) and Vite together and opens `http://127.0.0.1:5173/`; Ctrl+C, or one server stopping, stops both. `--prod` builds the frontend and lets the API serve it on one port. Written for the bash 3.2 of macOS (no `wait -n`).
- `scripts/stop.sh`: also stops whatever listens on port 5173.
- `.env.example`: `FRONTEND_DIST` (empty), commands with `cd backend`.

**Checks**

- Backend: 260 green tests on SQLite and MySQL (30 new in `test_api_account.py`, `test_openapi.py`, `test_frontend_serving.py`; the 2 Jinja page test files removed). `ruff check` and `ruff format --check` clean. `alembic check`: no changes; the dev database is at head.
- Frontend: 70 green tests in 7 files (library, i18n keys, API client with CSRF and errors, login and sign-up, analysis and job, report, settings), with MSW and no network. `tsc` strict, oxlint and Prettier clean. Build: largest chunks `react` 318 KB, `ui` 185 KB, `schemas` (zod, loaded with the forms) 117 KB, `data` 98 KB, app 61 KB; one chunk per page (2-14 KB).
- Live, no paid calls: through the Vite proxy (health, sign-up with an Italian error under the password field, sign-up, quota, deep link `/reports/1`, `/docs`); `start.sh` in development (both servers, Ctrl+C frees both ports) and with `--prod` (`/`, `/history`, `/reports/1` give the app, `/api/nope` a JSON 404, `/docs`); `stop.sh`.
- Headless Chromium screenshots of landing, login, home, report (light, dark, Italian, phone), history, settings, account menu, collapsed sidebar and phone drawer, using a report already in the cache. The only console errors are the expected 401 of `/api/auth/me` for visitors.
- Docs: `README.md` (status, quick start, backend and frontend commands, layout), `docs/architecture.md` (web app in the layers, folders, section 1.1 frontend and backend, sequence 2.2 through the web app), `docs/design.md` (section 12), `docs/database.md` (paths), `frontend/README.md` (replaces the Vite template text).

**Left to the author**

1. `scripts/start.sh`, then a real analysis from the web app: the job page with a real job (steps, elapsed time, then the report) was not seen in the browser, because it needs a paid call.
2. A failed analysis (for example a video without a transcript) to see the error and "Try again".
3. `scripts/start.sh --prod` once, from a fresh clone if possible (Node and `npm ci` included).
4. Two test users were created in the development database by the browser checks (`smoke…@example.com`, `shots…@example.com`): delete them if not wanted.

**Follow-up: complete README (author's request)**

- `README.md` rewritten as the complete entry point: features, how it works (diagram), tech stack, quick start and script options, every `.env` setting with its default, a guide to the web app, CLI commands, the API endpoints with authentication and error codes, development (backend, frontend, API contract, texts, production build), database, analysis log, layout, a map of the documentation, phases (7c, the analysis log and the split included) and troubleshooting. Facts checked against the code (CLI help, OpenAPI paths, settings, limits); every relative link checked.

## TODO item 3 - PDF download of the report (implemented, browser check pending)

**Choice**

- The PDF is built on the server in pure Python with **fpdf2** (`backend/app/utils/render_pdf.py`), drawn block by block with the light palette and the Geist fonts of the web app. Discarded: WeasyPrint (needs Pango and Cairo installed on the system), headless Chromium (about 150 MB in the future Docker image, and slow to start), `window.print()` in the browser (a print dialog, not a download, and the result depends on the browser).
- Fonts: Geist Regular, Medium, SemiBold, Italic and Geist Mono Medium, copied as TTF from the `geist` npm package into `backend/app/utils/fonts/` with their license (`OFL.txt`, which allows redistribution). They are embedded as subsets: a PDF of two pages is about 50 KB and is built in about 0.2 s.

**What the PDF has**

- A4. On page 1: a brand line, the app name, the title, a line with the channel, length (clock icon), a language label and "Watch on YouTube". Then the notices (automatic subtitles, little speech) in the warning style, the summary in a tinted box, the key points with check marks, the sections with a timestamp label in Geist Mono, the conclusions, and the video description in small text at the end.
- The timestamps are links to the video at that second (`&t=125s`). The PDF has bookmarks (summary, key points, every section with its time, conclusions, description) and its title, author (the channel), language and date in the document properties.
- From page 2 on, a header with the video title (cut with "…" when long). On every page a footer with model, prompt version, date and "n / N".
- Headings never end a page alone. A summary longer than a page is printed without its box instead of overflowing the page.
- Other scripts: Geist covers Latin, Cyrillic and Greek. For the rest (a Japanese title, for example) a fallback font is used only when the report needs it: `PDF_FALLBACK_FONT` (new optional setting), otherwise macOS Arial Unicode or Linux Noto CJK / DejaVu if present. Characters that no font can draw (emoji, or CJK without a fallback) are removed with their extra spaces, instead of printing empty boxes.

**Where it is available**

- API: `GET /api/history/{id}?format=pdf` (`application/pdf`; with `download=true`, `<video>_<lang>.pdf`). OpenAPI schema and frontend types regenerated.
- Report page: "Download" menu with icons, PDF first, then Markdown and JSON.
- CLI: `--format pdf` on `analyze` and `show` (`render_report` returns bytes for `pdf`, and the CLI writes them as bytes).

**Checks**

- Backend: 266 green tests on SQLite and MySQL. New: `test_render_pdf.py` (6 tests, read back with `pypdf`, a new dev dependency: text and labels in the report's language, document properties, timestamp links, bookmarks, a long report over several pages with page numbers, characters without a font removed, fallback font chosen). The download test covers `pdf`, the CLI test covers `show --format pdf`. `ruff` clean.
- Frontend: 70 green tests (the download menu test checks the three entries and their links). `tsc`, oxlint, Prettier and build clean.
- PDF of the report saved in the development database, plus test cases (Japanese and Cyrillic title, emoji, a 3-line title, a very long summary, 18 sections, a long description, no channel and no length), rendered to images and checked by eye.

**Left to the author**

- From the report page, Download → PDF: open the file and check the look, the timestamp links and the bookmarks in your PDF viewer.

## TODO item 4 - Better loading screen during the analysis (implemented, check with a real analysis pending)

**Backend: the real stages of the flow**

- New `app/core/progress.py`: a `Progress` object for one analysis. The nodes report the stage they start (`metadata`, `transcript`, then `summarize`, or `map` and `combine` for a long video, then `save`), the video details once known (title, channel, length; the length from the transcript when oEmbed has none) and, in the Map step, every chunk accepted by the validation (a rejected and retried chunk counts once). A retried node does not add the stage twice. Every update is best effort (a progress error is logged, never stops the analysis) and thread safe (the worker writes, the API threads read).
- `analyze_async(..., progress=None)` puts it in `shared`; the CLI passes none. `JobService.run` creates one per job and keeps the last 200 in memory: after a restart the job fails anyway (`recover`), so nothing needs a table or a migration. A failed job keeps the stage where it stopped.
- `GET /api/analyses/{job_id}` has a new `progress` field: `stage`, `steps` (stage and start time, UTC), `chunks_total`, `chunks_done`, `video`. Null while queued. OpenAPI schema and frontend types regenerated.

**Frontend: job page redesigned**

- Header: the thumbnail with a soft pulsing frame while it runs, an "Analyzing your video" label with a live dot, the **real title**, channel, length and summary language as soon as YouTube answered (before that, the link of the video).
- A card with the current stage in a sentence (read by screen readers; the timers are not) and the total time, then a **vertical timeline**: queue, video details, transcript, summary (or "summary of the parts" and "joining the parts" for a long video), saving. Done steps have a check and their real duration (from the start times of the server), the current one a spinner, its explanation and its running time, the pending ones a dot.
- Long videos: under "summary of the parts", one segment per part, filled as the parts are accepted, with "3 of 8 parts" (`role=progressbar` with the real values). It is the only count on the page, and it is real; no percentages. The tab title shows "3/8 · Analyzing a video".
- Errors: the step where it stopped is red with how long it ran, the next steps stay pending, then the message, "Try again" and "Analyze another video".
- Footer of the card: the usual time and "you can leave this page", with the link to the history.
- Loading skeleton with the same layout. Animations only with `motion-safe` (reduced motion respected). Italian texts added, the ones no longer used removed.

**Checks**

- Backend: 277 green tests on SQLite and MySQL. New `test_progress.py` (11 tests): stages of the single path, of the Map-Reduce path (sequential and parallel) with the chunk count, a rejected chunk counted once, the stage left by a failure, a cached report, a broken progress object that does not stop the analysis, `progress` in the API for a done and a failed job.
- Frontend: 72 green tests. The job page tests now check the real title, the timeline with the state of each step and a real duration, no progress bar for one call, the parts of a long video (values of the bar, sentence, tab title), the queue, the failed step.
- Screenshots in headless Chromium with the API mocked (no paid call): queued, one summary call, long video with 3 of 8 parts, failed at the transcript; light, dark, phone.

## TODO item 8 - Favicon from the header logo (implemented, check in the browsers pending)

- The favicon was already the SVG of the header logo, but SVG favicons are not used everywhere (Safari for one), and phones had no icon. From that same SVG, rendered in headless Chromium: `favicon.ico` (16, 32, 48 px), `apple-touch-icon.png` (180 px) and `icon-192.png` / `icon-512.png` (full-bleed squares with the mark at 80%: iOS and Android round the corners themselves), and `site.webmanifest` (name, icons, teal theme color).
- `index.html` links the ICO, the SVG, the Apple icon and the manifest, plus `theme-color`. Files are in `frontend/public/`, so Vite serves them in development and FastAPI from `dist/` in production.

## TODO items 6 and 7 - Sidebar divider; rename, delete and projects (implemented, browser check pending)

**Database** (migration `3b8f6d2e9a41`, tried down and up on MySQL; `alembic check` clean)

- New table `projects` (`id`, `user_id` → users `ON DELETE CASCADE`, `name` up to 60 characters, `created_at`; unique `(user_id, name)`).
- `user_reports`: new `custom_title` (`VARCHAR(200)`, null = the title of the video) and `project_id` (→ projects, `ON DELETE SET NULL`, indexed). The name and the project belong to the user's history entry, not to the shared cached report: another user with the same report sees the YouTube title, and the exports (PDF, Markdown, HTML, JSON) keep it too. Asking for the video again keeps the name and the project; removing it from the history forgets them.

**Backend**

- `HistoryRepository`: the entry has `title` (the name given, else the video title), `original_title` and `project_id`; the search matches the name shown (`COALESCE(custom_title, title)`); `list(project_id=…)`, `get`, `update(title=…, project_id=…)` (only the arguments given change; a project of another user is refused).
- New `ProjectRepository`: list by name with the number of videos, create, rename, delete (the entries go out of the project; done explicitly too, as SQLite does not enforce `SET NULL` by default). Names are unique per user ignoring letter case; double spaces are tidied up.
- API: `PATCH /api/history/{id}` (`title`, `project_id`; only the fields sent), `GET /api/history/{id}/entry`, `GET /api/history?project_id=`, and `GET/POST /api/projects`, `GET/PATCH/DELETE /api/projects/{id}`. New error codes `invalid_title`, `project_not_found`, `project_name_taken` (409), `invalid_project_name`, with Italian messages. OpenAPI schema and frontend types regenerated.

**Frontend**

- Sidebar (item 6): a line between the menu and the projects, and one above "Recent".
- Sidebar, "Projects" section: the user's projects with a folder icon and the number of videos, **+** to create one (then it opens); with no projects, a "Group your videos in a project" button.
- Sidebar, "Recent": pointing at a video (or tabbing to it) shows three icons, always visible on touch screens; the title makes room for them. **Pencil**: the name becomes a field in place, selected; Enter or leaving the field saves, Escape cancels, empty brings back the YouTube title. **Folder**: a menu with the projects (the current one checked), "New project…" (creates it and moves the video into it) and "Remove from the project". **Trash**: a confirmation ("it leaves your history, with the name you gave it and its project; you can analyze it again at no cost"), then a toast; if that report was open, the page goes to the history.
- New project page `/projects/:id`: folder header, name with a pencil to rename it in place, number of videos, "Delete the project" with a confirmation (its videos stay in the history); its videos as cards with the same three actions (the pencil opens a dialog there); an empty state that says how to add videos.
- Report page: the name the user gave as title, "On YouTube: …" under it when renamed, and a link to its project above it.
- Shared pieces in `components/VideoActions.tsx` (inline rename, name dialog, delete confirmation, folder menu), `hooks/use-rename-video.ts`, `lib/limits.ts`. Italian texts added.

**Checks**

- Backend: 293 green tests on SQLite and MySQL. New `test_projects.py` (8 tests): rename personal and reversible (search by the new name, exports with the YouTube title, another user unaffected), name kept on a new request and forgotten after a removal, rename errors (Italian message, 404, CSRF), projects group reports (filter, counts, rename does not move), rename and delete a project (videos stay), name checks (case-insensitive duplicates 409, empty or too long 422), privacy between users, login required.
- Frontend: 82 green tests. New `library.test.tsx` (10 tests): the two lines in the sidebar, rename in place with Enter, Escape cancels, delete with confirmation from the open report, move to a project, create a project with a taken name and then a free one, the project page (videos, rename, delete), empty and unknown project, the report page with the given name and the project. `tsc`, oxlint, Prettier and build clean.
- Screenshots in headless Chromium with the API mocked: sidebar with projects and the icons on a hovered video, the folder menu, the rename field, the project page; light and dark.

## TODO item 5 - Analytics page (implemented, browser check pending)

**Backend**

- New `app/services/analytics.py`: `user_analytics(factory, user_id, days, tz)` reads the finished runs (`done`, `cached`, `error`) of one user from `analysis_runs` (item 1), with the cost of the report of the cached ones, and adds them up in Python (few rows per user; the days in the user's time zone need no MySQL time zone tables). Totals: new, cached, failed, distinct reports (video + language) and their length, real spending (every call), saved by the cache, input and output tokens, average time and cost of a new analysis; a row for every day of the period; failures by error code; summary languages. `running` rows are left out.
- New `GET /api/analytics?period=7|30|90|all&tz=<IANA>` (`app/web/routes/analytics.py`, schema `AnalyticsOut`): only the logged-in user's runs, numbers only; an unknown time zone falls back to UTC; `log_enabled` says whether `LLM_LOG` is on. OpenAPI schema and frontend types regenerated.

**Frontend**

- Sidebar: "Analytics" item (chart icon) under "History"; lazy page `/analytics`.
- `pages/AnalyticsPage.tsx`: period switch (7 / 30 / 90 days / All, in the URL as `?period=`); four tiles (videos analyzed, spending, video summarized, saved by the cache) and a row with average time, tokens read and written; stacked columns per day (per month past 92 days) for new / from the cache / failed, with legend, y grid, a tooltip per column on hover and keyboard focus, and a "Show as a table" view; ranked bars for failures by reason (short labels for the error codes) and summary languages; empty state for a new account, notice when the log is off, a note on where the numbers come from.
- Chart colors as theme tokens (`--series-new`, `--series-cached`, `--series-failed`), chosen with the dataviz palette validator in light and dark (colorblind separation, lightness band); the teal of the brand was too grey to be a series color.
- Italian texts added.

**TODO.md**

- Items 9-11 added for a later refactoring, without plan files: roles (normal user / admin), analytics of a normal user limited to their own (already true), admin analytics of all users and an observability area for the AI API costs, with the context the agent needs to write their plans.

**Checks**

- Backend: 303 green tests on SQLite and MySQL. New `test_analytics.py` (5 tests): new, cached and failed analyses counted through the API (days, failures, languages, saved cost), privacy between users, period validation and login, log off, days in a time zone (an analysis at 23:30 UTC falls on the next day in Rome), "All" since the first analysis. ruff clean.
- Frontend: 87 green tests. New `analytics.test.tsx` (5 tests): sidebar link, totals / days / failures / languages / table view, the period in the URL and in the request with the time zone, empty state, log off. `tsc`, oxlint, Prettier and build clean.
- Screenshots in headless Chromium with the API mocked: light with a tooltip, dark, phone.


**README, after item 5:** status line brought up to date (TODO items 1-8, 303 + 87 tests), and the Phases table now lists every step of the roadmap in order: phases 0-7c, TODO items 1-8 (implemented, manual checks pending), Phase 8, TODO items 9-11 (roles, own analytics, admin and AI cost observability), Phases 9 and 10. Repository layout and table list mention projects and analytics.

## TODO item 12 - Logout lands on the right home page (fixed, browser check pending)

**Problem:** after "Log out" on the home page (`/`) the header showed "Log in" and "Sign up", but the page kept the analysis form of a logged-in user.

**Causes and fix** (`frontend/src/api/queries.ts`, `useLogout`):

- `client.clear()` removed every query, `me` included, and the `setQueryData(me, null)` after it made a new query: `HomeRoute` was still watching the removed one and never learned about the logout. Now `me` is set to `null` and only the other queries are removed (as login already did), so every page watching `me` re-renders.
- The navigation to `/` was in the `mutate()` callback of `UserMenu`, which unmounts as soon as the user is `null`; TanStack Query drops the callbacks of an unmounted component. The navigation now lives in the hook's own `onSettled`, before the session state is cleared and in the same tick (no flash of the login page), also when the call fails. `UserMenu` just calls `logout.mutate()`.

**Checks**

- Frontend: 90 green tests. New `logout` tests in `auth.test.tsx` (3 tests): logout from `/history` and from `/` lands on `/` with the landing page; logout lands on `/` also when the call fails. The `/` test fails on the old code. `tsc`, oxlint, Prettier and build clean.

## TODO item 13 - Demo of the app in the documentation (implemented)

- New `docs/demo.md`: a complete tour of the app in 19 steps, each with a screenshot, what to do and what to look at; a note says which data are real (the full report, made by the app) and which are sample data (other videos, analysis in progress, Analytics numbers).
- `README.md`: new "Demo" section after the introduction (six screenshots with captions, link to the tour), contents renumbered, `docs/demo.md` in the documentation table, row "TODO 13" in the Phases table; "Export as PDF, Markdown, …" fixed (PDF was missing).
- Screenshots: 20 PNG in `docs/images/demo/` (1280 × 800, Analytics 1280 × 1040, Settings 1280 × 1110, phone 390 × 844; about 3.4 MB). Headless Chromium on the Vite dev server, API answered by a script (no backend, no paid call); the PDF page rendered with PyMuPDF from the real report.
- Interface fixes found while taking them: Download menu wide enough for "Markdown (.md)" on one line (`ReportPage.tsx`); the "Move to a project" menu keeps 8 px from the screen edge (`VideoActions.tsx`); the phone drawer puts the focus on itself when it opens, so the "New project" tooltip no longer pops up (`AppShell.tsx`).

## TODO.md tidied up (2026-12-20)

- Two items were numbered 12: the logout fix stays 12, the demo becomes 13 (README Phases table and this worklog updated).
- The short note on questions with sources became item 14, "Questions on a report, with the sources of the video (RAG)": what the user gets (questions answered only from the video, with clickable timestamps; a "Sources" section with the description links and the works named in the speech, each with its moment), five open questions for the author (web search for missing links, when to extract the sources, language of the answers, limits, old reports) and the context for its plan (data already saved, whole transcript in the prompt vs classic RAG with embeddings, new tables and API, costs in the log, tests, docs). To do after items 9-11; plan file still to write.


## Phase 8 - Tests and CI (implemented, first CI run on GitHub pending)

Phase page: [docs/phases/08-tests-ci.md](docs/phases/08-tests-ci.md).

**What was done**

- Backend coverage with `pytest-cov` (floor 90%, `[tool.coverage]` in `pyproject.toml`): 97.4%.
- Frontend coverage with `@vitest/coverage-v8` (`npm run test:coverage`, floors 85/75/80/85): statements 90.9%, branches 81.0%, functions 88.9%, lines 91.8%. Five new tests (unknown page, broken API answer, months chart, retry after an error, empty period).
- `tests/test_openai_integration.py` (20 tests): the real `openai` client, sync and async, on an `httpx.MockTransport` that replays Responses API bodies; the summary fixture is a real answer of report 1 (`tests/fixtures/openai/`, with a README on how it was built).
- `tests/test_youtube.py` (23 tests): oEmbed and transcript adapters with every error mapped, file stores.
- `tests/test_e2e.py` (marker `e2e`, Playwright): the built frontend on the real app with fakes; sign-up, analysis, report, PDF, cache, history, logout. Excluded from the default run.
- `REQUIRE_MYSQL=1`: MySQL tests fail instead of being skipped when the database is missing (used in CI).
- `.pre-commit-config.yaml` (file checks, Ruff, Prettier, oxlint) and `.github/workflows/ci.yml` (jobs backend with MySQL 8.4 and `alembic check`, frontend, e2e); the workflow passes `actionlint`.
- `coverage.xml` added to `.gitignore`.

**Bugs found and fixed** (`app/utils/call_llm.py`)

- A truncated or invalid structured answer was logged as `api_error` with 0 tokens and no cost, because the SDK validates the JSON before returning. Now the call uses `with_raw_response`; on a parsing error the raw body is read and the call is logged as `incomplete` or `rejected` with its tokens and cost.
- A call with no answer had `cost_usd = NULL`, which made the run total `NULL`. Now it costs 0; `NULL` only for a model with no known price (`docs/database.md` updated).
- Frontend: logout from a private page sometimes landed on `/login?next=…` (the TODO 12 test failed about once in two runs with coverage). The router was already at `/` but React had not redrawn yet, so the private page saw `me = null` and its guard redirected. `useLogout` now awaits `navigate('/', { flushSync: true })` before ending the session; `RouterProvider` imported from `react-router/dom` (`main.tsx`, test `render.tsx`). 8 runs in a row green.

**Checks**

- Backend: 346 passed (also with `TZ=UTC` and `TZ=America/Los_Angeles`), `ruff` clean, coverage 97.43%. E2E: 1 passed after `npm run build`.
- Frontend: 95 tests (also `TZ=UTC`, `Pacific/Auckland`), coverage floors passed; typecheck, oxlint, Prettier and build clean.

**Left**

- `pre-commit run --all-files` and the push: git on this machine needs the Xcode license accepted first (`sudo xcodebuild -license`).
- After the push: the three CI jobs green on GitHub.
