# Roadmap: YouTube Video Analyzer with PocketFlow

_Last updated: December 13, 2026_

## Context: the reference repo

The tutorial [PocketFlow-Tutorial-Youtube-Made-Simple](https://github.com/The-Pocket/PocketFlow-Tutorial-Youtube-Made-Simple) is a Python CLI that takes a YouTube URL and produces an `output.html` file with topics, questions and answers "explained like you're 5". It has no database, accounts or web interface: it is the starting point, not the final product.

**How it works (4 nodes in sequence, in `flow.py`):**

1. `ProcessYouTubeURL` (Node): extracts video\_id, title, transcript and thumbnail.
2. `ExtractTopicsAndQuestions` (Node): one LLM call that returns up to 5 topics with 3 questions each, in YAML.
3. `ProcessContent` (BatchNode): for each topic, rephrases title and questions and generates simple answers.
4. `GenerateHTML` (Node): builds the final HTML with `utils/html_generator.py`.

**What it teaches about [PocketFlow](https://github.com/The-Pocket/PocketFlow)** (a framework of about 100 lines, version 0.0.3 on PyPI):

- The `prep → exec → post` cycle of every Node, with automatic retries (`max_retries`, `wait`).
- The **shared store**: a dictionary that acts as the data contract between nodes.
- `Flow` and the `>>` operator to connect nodes; the actions returned by `post` to create branches.
- `BatchNode` to process lists of items (Map-Reduce pattern).
- The "Agentic Coding" method from the [official guide](https://the-pocket.github.io/PocketFlow/guide.html): requirements, flow, utilities, data, nodes, implementation, optimization, reliability, with a `docs/design.md` written before the code.

**Limits to fix in your project:**

- `youtube_processor.py` uses `YouTubeTranscriptApi.get_transcript()`, removed in version 1.0 of the library (now at 1.2.6): it must be rewritten with the new `fetch()` API.
- The title is scraped from the `<title>` tag; there is no video description, which you need.
- The whole transcript goes into a single prompt: on long videos it exceeds context limits. Chunking (Map-Reduce) is needed.
- The output is an "ELI5" Q&A summary; you want a complete, clear summary, so the prompts must be redesigned.
- `call_llm.py` is tied to Anthropic on Vertex: it must be made configurable through environment variables.

## Project goals

The goal is an application that, given a YouTube URL, generates a complete report (preview, title, description, summary) and keeps it in the user's history, built with PocketFlow and documented phase by phase.

**Functional goals (MVP)**

1. Given a YouTube URL, the system returns a report with: video preview (thumbnail and embedded player), title, original description, complete and clear summary.
2. The summary is structured: short overview (3-5 lines), key points, sections by topic with timestamps where available, conclusions.
3. The user has an account (sign-up and login) and finds every video they analyzed in their history, with the option to reopen a report without processing it again.
4. A video that has already been processed is not processed again: the report is retrieved from the database (cache).
5. The app works first from the command line, then from a simple web interface with a single feature.

**Learning goals**

- Master PocketFlow's abstractions: Node, BatchNode, Flow, shared store, actions and retries.
- Apply the "Agentic Coding" method: design doc before code, then implementation.
- Handle long texts with the Map-Reduce pattern.
- Design a MySQL relational database and integrate it with a Python app.
- Build a small web API, authentication, automated tests, Docker and CI.

**CV goals**

- A readable public repo that shows the journey: every phase has a git tag, a documentation page and a completed checklist.
- An online demo reachable from a link, with screenshots or a GIF in the README.
- Green automated tests and CI, badges in the README.

**Out of scope (for now)**

- Chat with the video, free-form questions about the content (RAG).
- Whole playlists or channels, videos without subtitles (audio transcription with Whisper).
- Public sharing of reports, payments, admin roles.
- Mobile app.

## Proposed tech stack

Everything in Python, to stay close to the tutorial and focus the effort on PocketFlow. Stack confirmed in Phase 1 ([01-analysis.md](01-analysis.md)): MySQL 8, summaries in Italian or English as chosen by the user, videos up to 3 hours.

| Layer | Proposed choice | Why |
| --- | --- | --- |
| Language | Python 3.12 | Same as the tutorial and PocketFlow |
| LLM orchestration | PocketFlow 0.0.3 | It is the learning goal |
| LLM | OpenAI (Responses API, default `gpt-5.4-mini`) through a configurable `call_llm()` | Chosen in Phase 0; model and effort can be changed from `.env` without touching the nodes |
| Transcript | `youtube-transcript-api` 1.x | Free, no API key |
| Metadata (title, description, duration) | YouTube Data API v3 (or `yt-dlp` as an alternative) | Official data, including the description |
| CLI | `argparse` or Typer | Simple, already in the tutorial |
| Database | MySQL 8 in Docker | Your request; very common in job postings |
| DB access | SQLAlchemy 2 + Alembic for migrations | Standard ORM, versioned schema |
| Web API | FastAPI | Typed, automatic OpenAPI docs |
| Frontend | Jinja2 templates + HTMX + Pico.css | No JS build, in line with "very simple" |
| Authentication | Cookie session, passwords with Argon2 | Enough for an MVP |
| Tests | pytest, with simulated (mocked) LLM and YouTube | Fast tests at no cost |
| Quality | Ruff, pre-commit | Consistent style |
| Infrastructure | Docker Compose, GitHub Actions | One-command start, CI on every push |

Known risk: YouTube often blocks transcript requests coming from cloud provider IPs. It works locally; for deployment a proxy or a fallback must be planned (Phase 9).

## Roadmap

The roadmap has 11 sequential phases: the command-line backend is complete and tested (Phases 3-5) before starting the API and frontend (Phases 6-7). Each phase closes with an exit criterion, a file in `docs/phases/` and a git tag (`v0.N`).

### Phase 0: Setup and PocketFlow study

- [x] 0.1 Read the PocketFlow code (`pocketflow/__init__.py`, about 100 lines) and the [documentation](https://the-pocket.github.io/PocketFlow/): Node, Flow, shared store, Batch, Async.
- [x] 0.2 Clone the tutorial, update `youtube_processor.py` to the new `youtube-transcript-api` API and run it on 2-3 videos.
- [x] 0.3 Write a mini-exercise: a Flow with 2 nodes and a conditional branch (an action other than `default`).
- [x] 0.4 Prepare the repo: initial `README.md`, MIT license, `.gitignore`, `.env.example`, folder structure, virtual environment.
- [x] 0.5 Choose the LLM provider and check `call_llm()` with a test call.

Exit criterion: the original tutorial runs locally and you can explain the `prep → exec → post` cycle.

### Phase 1: Requirements analysis

- [x] 1.1 Write the problem from the user's point of view and 3-5 user stories (e.g. "as a user I want to find a summary I already made").
- [x] 1.2 Functional requirements: input (URLs in the various formats: watch, youtu.be, shorts), report output, history, accounts.
- [x] 1.3 Non-functional requirements: maximum processing time, cost per video, supported languages, maximum video length.
- [x] 1.4 Edge cases: videos without subtitles, private, age-restricted, live, very long (over 3 hours), invalid URLs.
- [x] 1.5 Summarize 2 videos by hand (one short, one long) to understand what makes a summary "good" and fix the report format.
- [x] 1.6 Confirm the stack and decide: MySQL or an alternative, summary language (Italian, the video's language or the user's choice).

Exit criterion: `docs/phases/01-analysis.md` with approved requirements, edge cases and report format.

### Phase 2: System design

- [x] 2.1 Write `docs/design.md` following PocketFlow's "Agentic Coding" guide.
- [x] 2.2 Draw the flow in Mermaid: `ValidateURL → FetchMetadata → FetchTranscript → ChunkTranscript → SummarizeChunks (BatchNode) → CombineSummary → RenderReport`, with the `cached` branch that skips processing.
- [x] 2.3 Define the shared store (keys, types, who writes and who reads them).
- [x] 2.4 List the utilities with input, output and purpose: `call_llm`, `get_video_metadata`, `get_transcript`, `chunk_text`, `render_report`.
- [x] 2.5 Design each node: type, `prep`, `exec`, `post`, retries and fallback.
- [x] 2.6 Draft the data schema (users, videos, reports, requests) and the JSON format of the report.
- [x] 2.7 Draw the layered architecture: core (PocketFlow), persistence, CLI, API, web.

Exit criterion: complete design doc; no application code written yet.

Result: [design.md](../design.md), [architecture.md](../architecture.md), [02-design.md](02-design.md). The final flow differs from the one in item 2.2 (cache before metadata, `single`/`multi` branches, `BuildReport` and `SaveReport`): reasons in [design.md, section 2.2](../design.md#22-differences-from-the-roadmap).

### Phase 3: Core backend from the command line

- [x] 3.1 Utility: `call_llm` configurable from `.env`, with a manual test in the `__main__` block.
- [x] 3.2 YouTube utilities: video\_id extraction, metadata (title, description, channel, duration, thumbnail), transcript with preferred language and fallback.
- [x] 3.3 Base nodes: `ValidateURL`, `FetchMetadata`, `FetchTranscript`.
- [x] 3.4 Simple version of the `Summarize` node (a single prompt), to get an end-to-end flow right away.
- [x] 3.5 `RenderReport` node: output in Markdown and JSON (and static HTML as in the tutorial).
- [x] 3.6 `flow.py` and `main.py`: command `analyze --url <URL> --format md|json|html --lang it`.
- [x] 3.7 Logging and clear error messages for the Phase 1 edge cases.

Exit criterion: `python main.py analyze --url ...` produces a complete report for a 10-20 minute video.

Status: implemented and tested ([03-backend-cli.md](03-backend-cli.md)); the check on a real video is still missing, postponed while YouTube blocks the IP. Open point: YouTube Data API key (metadata comes from oEmbed for now, without description).

### Phase 4: Summary quality and flow reliability

- [x] 4.1 Transcript chunking by token count, with overlap between chunks.
- [x] 4.2 Map-Reduce: `SummarizeChunks` as a BatchNode (then `AsyncParallelBatchNode` for speed) and `CombineSummary` for the final summary.
- [x] 4.3 Prompt engineering: fixed structure (short overview, key points, sections, conclusions), validated YAML or JSON output.
- [x] 4.4 Output validation in `exec` and retry if the format is invalid; `exec_fallback` for definitive errors.
- [x] 4.5 Timestamps per section, derived from the transcript offsets.
- [ ] 4.6 Comparison on 5 reference videos (short, long, different languages), noting times and costs.

Exit criterion: a 2-3 hour video is summarized without context errors; the 5 reference videos get a summary judged good.

Status: 4.1-4.5 implemented and tested ([04-quality-map-reduce.md](04-quality-map-reduce.md)). A 3-hour transcript is summarized without context errors (7 chunks, 29.5 s, $0.082). Item 4.6, the comparison on the 5 reference videos, is waiting for YouTube to unblock the IP.

### Phase 5: MySQL database, accounts and history (still from the CLI)

- [x] 5.1 MySQL 8 in Docker Compose with a persistent volume and a dedicated application user.
- [x] 5.2 Final schema: `users`, `videos` (YouTube data, unique per video\_id), `reports` (summary, model, language, prompt version), `user_reports` (per-user history, date, favorites).
- [x] 5.3 SQLAlchemy models and first Alembic migration.
- [x] 5.4 Repository layer: functions to save and read users, videos, reports and history.
- [x] 5.5 Persistence nodes in the flow: `CheckCache` at the start (action `cached` or `new`) and `SaveReport` at the end.
- [x] 5.6 CLI commands: `register`, `login`, `history`, `show <id>`, `analyze` tied to the user.
- [x] 5.7 Passwords with Argon2, configuration only from environment variables.

Exit criterion: from the CLI a user analyzes a video, finds it in `history` and reopens it without new LLM calls.

Status: implemented and tested ([05-mysql-accounts.md](05-mysql-accounts.md)). The exit criterion passes with fake YouTube and LLM on SQLite and MySQL; the run on a real video waits for YouTube to unblock the IP. Extra commands: `logout`, `whoami`, `forget <id>`, `history --search`. Extra table: `sessions`.

### Phase 6: Web API (backend for the frontend)

- [x] 6.1 FastAPI application that reuses the core and the repository layer without duplicating logic.
- [x] 6.2 Authentication: sign-up, login, logout with a session cookie; CSRF protection.
- [x] 6.3 Endpoints: `POST /analyses`, `GET /analyses/{id}` (status and report), `GET /history`.
- [x] 6.4 Background processing: an analysis takes minutes, so a job with a status is created (queued, running, done, error) and the client polls it.
- [x] 6.5 Limits: number of analyses per user per day, maximum video duration.
- [x] 6.6 OpenAPI documentation generated and checked.

Exit criterion: the whole flow works through the API, tested with FastAPI's `/docs` page.

Status: implemented and tested ([06-web-api.md](06-web-api.md)). The whole flow passes through the API with fake YouTube and LLM, on SQLite and MySQL; the real server was checked with `/docs` and `curl` on sample data from the cache. A new real video waits, like the previous phases, for YouTube to unblock the IP. Endpoints are under `/api/`; extra: `DELETE /api/history/{id}`, `GET /api/history/{id}?format=md|html`, `GET /api/health`. New table `analysis_jobs` ([database.md](../database.md)).

### Phase 7: Web frontend and UX

- [x] 7.1 Wireframes of 4 pages: login/sign-up, home with the URL field, report, history.
- [x] 7.2 Responsive base layout with Jinja2 and Pico.css.
- [x] 7.3 Report page: embedded player or thumbnail, title, expandable description, summary with sections and clickable timestamps.
- [x] 7.4 Progress status during processing (polling with HTMX), understandable error messages.
- [x] 7.5 History: list with thumbnail, title, date, search by title, opening the saved report.
- [x] 7.6 UX polish: empty states, loading, basic accessibility (contrast, labels, keyboard navigation), copy and export of the summary in Markdown.

Exit criterion: a new user signs up, analyzes a video and finds it in the history without instructions.

Status: implemented and tested ([07-web-frontend.md](07-web-frontend.md)). The exit criterion passes in a test that follows only links and redirects (fake YouTube and LLM) and on the real server with `curl` on cached sample data. Left to the author: a visual check in the browser and the same path with a new real video. Extra pages: landing and job progress, besides the four in item 7.1.

### Phase 8: Tests and quality

- [ ] 8.1 Unit tests of the utilities (URL parsing, chunking) and of the nodes, with simulated LLM and YouTube.
- [ ] 8.2 Integration tests of the complete flow with recorded LLM responses.
- [ ] 8.3 Database tests with a test MySQL in Docker.
- [ ] 8.4 API tests (FastAPI client) and an end-to-end frontend test (Playwright, optional).
- [ ] 8.5 Ruff, pre-commit, measured coverage, GitHub Actions on every push and pull request.

Exit criterion: green CI, core coverage above 70%.

### Phase 9: Deploy

- [ ] 9.1 App Dockerfile and complete `docker-compose.yml` (app + MySQL).
- [ ] 9.2 Choice of hosting (e.g. Render, Railway or a VPS) and of a managed MySQL.
- [ ] 9.3 Production secrets and configuration; HTTPS.
- [ ] 9.4 Handling YouTube's block on cloud IPs: a proxy for the transcript or a documented fallback.
- [ ] 9.5 Minimal monitoring: logs, healthcheck, spending limit on the LLM provider.

Exit criterion: public demo reachable from a link in the README.

### Phase 10: Final documentation and presentation

- [ ] 10.1 Final README: what it does, demo GIF, architecture, how to run it locally, links to the phases.
- [ ] 10.2 Complete `docs/phases/` with decisions made, problems found and what you learned.
- [ ] 10.3 `v1.0` release on GitHub with a changelog.
- [ ] 10.4 Project description for CV and LinkedIn (3 lines with stack and measurable results).
- [ ] 10.5 List of possible future developments (see Out of scope).

## Repo structure as a guide to the phases

The repo tells the story: the README links to one page per phase, and each phase has a git tag and a GitHub milestone with its issues (one per sub-phase).

```
youtube-video-analyzer/
├── README.md               # what it does, demo, quick start, phase table with links
├── docs/
│   ├── design.md           # PocketFlow-style design doc (Phase 2)
│   ├── architecture.md     # layers and Mermaid diagrams
│   └── phases/
│       ├── 00-setup.md
│       ├── 01-analysis.md
│       ├── ...
│       └── 10-release.md
├── app/
│   ├── core/               # nodes.py, flow.py (PocketFlow)
│   ├── utils/              # call_llm, youtube, chunking, render
│   ├── db/                 # models, repositories, Alembic migrations
│   ├── cli/                # analyze, history, show, register, login commands
│   └── web/                # FastAPI, Jinja2 templates, static
├── tests/
├── docker-compose.yml
├── Dockerfile
├── .env.example
└── pyproject.toml
```

Every `docs/phases/NN-*.md` file follows the same outline:

1. Goal of the phase.
2. Checklist of the sub-phases (copied from this roadmap).
3. Decisions made and alternatives discarded.
4. Problems found and how they were solved.
5. What I learned (especially about PocketFlow).
6. How to try the result (commands) and the reference git tag.

## GitHub repo description

GitHub's "About" field accepts at most 350 characters. English version, recommended for a CV project:

> Turn any YouTube video into a clear, structured report: preview, title, description and full summary. Built step by step with PocketFlow (LLM workflows), Python, MySQL and FastAPI. Users keep a history of analyzed videos. The repo documents every phase, from analysis to deploy.

Italian version:

> Trasforma un video YouTube in un report chiaro: anteprima, titolo, descrizione e riassunto completo. Costruito passo dopo passo con PocketFlow, Python, MySQL e FastAPI, con storico dei video per ogni utente. La repo documenta ogni fase, dall'analisi al deploy.

Suggested topics: `pocketflow`, `llm`, `youtube`, `summarization`, `python`, `fastapi`, `mysql`, `portfolio-project`.
