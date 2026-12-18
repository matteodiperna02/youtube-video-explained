# Design doc: YouTube-video-explained

Structured according to PocketFlow's ["Agentic Coding"](https://the-pocket.github.io/PocketFlow/guide.html) guide: requirements, flow, utilities, data, nodes. Written in Phase 2, before the application code. The layered architecture and the database schema are in [architecture.md](architecture.md).

## 1. Requirements

Full detail in [phases/01-analysis.md](phases/01-analysis.md). In short:

- **Input**: the URL of a YouTube video (watch, youtu.be, shorts, live, embed, mobile included) and the summary language, `it` (default) or `en`.
- **Output**: a canonical JSON report with the video metadata (title, channel, duration, date, description, thumbnail) and the summary (overview, key points, sections with real timestamps, conclusions), rendered as Markdown or HTML.
- **Constraints**:
  - videos up to 3 hours;
  - at most $0.10 and 3 minutes for a 3-hour video, and at most 60 seconds for a 20-minute video;
  - a single transcript request to YouTube per video, after which the transcript is saved (RNF-11);
  - output entirely in the chosen language (RNF-12).
- **Cache**: a report is identified by `(video_id, language, prompt version)` and is not processed again.
- **Errors**: every edge case produces an understandable message, never a traceback.

**Why a flow and not an agent.** The steps are always the same and in a known order, so a deterministic flow is cheaper, more predictable and more testable than an agent that decides on its own. The LLM is only used to summarize.

## 2. Flow

### 2.1 Diagram

```mermaid
flowchart TD
    validate[ValidateURL] --> cache{CheckCache}
    cache -- cached --> save[SaveReport]
    cache -- new --> meta[FetchMetadata]
    meta --> transcript[FetchTranscript]
    transcript --> chunk{ChunkTranscript}
    chunk -- single --> whole[SummarizeWhole]
    chunk -- multi --> map

    subgraph map [Map-Reduce]
        chunks["SummarizeChunks<br/>(BatchNode, then AsyncParallelBatchNode)"] --> combine[CombineSummary]
    end

    whole --> build[BuildReport]
    combine --> build
    build --> save
    save --> render[RenderReport]
```

The actions returned by `post` decide the branches:

- `CheckCache` returns `cached` if the report already exists (no calls to YouTube or the LLM), otherwise `new`.
- `ChunkTranscript` returns `single` if the transcript fits in a single chunk (videos up to about 28 minutes with the default parameters), otherwise `multi`.

All other steps use the `default` action. Definitive errors are not flow branches but exceptions (section 6).

### 2.2 Differences from the roadmap

The roadmap (item 2.2) proposed `ValidateURL → FetchMetadata → FetchTranscript → ChunkTranscript → SummarizeChunks → CombineSummary → RenderReport` with a `cached` branch. The changes:

| Change | Reason |
| --- | --- |
| `CheckCache` right after `ValidateURL`, before the metadata | A cached report must cost neither requests to YouTube (RNF-11) nor time (RNF-2: ≤ 1 s). |
| `single` branch with `SummarizeWhole` | With `gpt-5.4-mini` a short video fits in a single call: Map-Reduce would add a useless second call. It is also the "simple Summarize" node of Phase 3.4: Phase 3 implements only this branch, Phase 4 adds `multi`. |
| `BuildReport` separate from `RenderReport` | The canonical JSON is built once and saved; Markdown and HTML are generated from the JSON, cached reports included. |
| `SaveReport` present from the design onward | In Phase 3 it saves to files, in Phase 5 to MySQL: the flow does not change, only the store passed to the node. |

### 2.3 What gets implemented in which phase

| Phase | Nodes and branches |
| --- | --- |
| 3 | `ValidateURL`, `CheckCache` and `SaveReport` with a JSON file store, `FetchMetadata`, `FetchTranscript`, `ChunkTranscript` (always returns `single`), `SummarizeWhole`, `BuildReport`, `RenderReport` |
| 4 | `multi` branch: full `ChunkTranscript`, `SummarizeChunks` (first `BatchNode`, then `AsyncParallelBatchNode`), `CombineSummary`; output validation and retries |
| 5 | MySQL store instead of the file store; `SaveReport` also records the user's history |
| 6 | The flow runs in a background job, started by the API |

## 3. Utilities

Functions outside the framework, each with one job and testable on its own. Nodes call them only from `exec`, except the stores, which are read in `prep` and written in `post`.

| Utility | File | Input → output | Why |
| --- | --- | --- | --- |
| `call_llm(prompt, system=None)` | `app/utils/call_llm.py` (exists) | text → text | Simple call, manual tests |
| `call_llm_structured(prompt, schema, system=None, step=..., chunk_index=None)` | `app/utils/call_llm.py` | text + Pydantic model → `(validated object, Usage)` | Structured output with `responses.parse(text_format=...)`: no YAML parsing. Returns tokens and cost for the report metadata (RNF-3). Every request, whatever its outcome, is written to the analysis log with `step` and `chunk_index`; `Usage.call_id` lets the node mark the call `rejected` (see [architecture.md, section 2.3](architecture.md#23-analysis-log-todo-item-1)) |
| `parse_video_url(url)` | `app/utils/youtube.py` | URL → `video_id` | Checks domain and ID (RF-1, RF-2, RF-3). Raises `InvalidURL` or `UnsupportedURL` |
| `get_video_metadata(video_id)` | `app/utils/youtube.py` | `video_id` → `VideoInfo` | YouTube Data API v3, `videos.list` with `snippet`, `contentDetails`, `status`. A single call gives description, duration, channel, date, live status and age restrictions: the checks happen **before** asking for the transcript |
| `fetch_transcript(video_id, preferred=("it", "en"))` | `app/utils/youtube.py` | `video_id` → `Transcript` (segments with `start`, `duration`, `text`) | `youtube-transcript-api` 1.x. The spoken language is the one of the auto-generated track: take the manual track in that language, otherwise the generated one; without a generated track, choose by preferred language (Phase 4: a manual `it` track may be a community translation) |
| `estimate_tokens(text)` | `app/utils/chunking.py` | text → int | Estimate with 4.8 characters per token (measured in Phase 1); no tokenizer dependency |
| `chunk_transcript(segments, max_tokens, overlap_seconds)` | `app/utils/chunking.py` | segments → `list[Chunk]` | Splits at segment boundaries, never mid-sentence; each chunk knows its start and end seconds |
| `format_for_llm(segments)` | `app/utils/chunking.py` | segments → text with `[m:ss]` markers | Inserts a marker about every 30 seconds: the model cites a marker instead of inventing a time |
| `format_timestamp(seconds)` | `app/utils/chunking.py` | int → `"m:ss"` or `"h:mm:ss"` | The model had written `[102:00]`: the code formats the times |
| `has_foreign_script(text)` | `app/utils/language.py` | text → bool | RNF-12 check: finds Cyrillic, Greek, CJK and similar characters in a text that should be in Italian or English |
| `render_report(report, fmt)` | `app/utils/render.py` | report + `md` or `html` → string | Jinja2 templates (`backend/app/utils/templates/`); the web app downloads these exports through the API |
| `TranscriptStore`, `ReportStore` | `app/db/stores.py` | `get`/`save` interfaces | Phase 3: JSON files in `data/`; Phase 5: MySQL. Nodes receive the store in the constructor, so tests can pass a fake store |

**Metadata: YouTube Data API v3 instead of `yt-dlp`.** A decision left open in Phase 1, taken here.

> **Open point (Phase 3).** The `YOUTUBE_API_KEY` key will be created later. Until then the app uses only the reduced mode: title, channel and thumbnail from oEmbed, duration from the transcript and no description. The duration check therefore happens after downloading the transcript, not before. When the key arrives, it will be enough to add the Data API to `get_video_metadata`: the flow does not change.


| Criterion | YouTube Data API v3 | `yt-dlp` |
| --- | --- | --- |
| Description, duration, channel, date | Yes | Yes |
| Live status, age restrictions | Yes (`liveBroadcastContent`, `contentRating.ytRating`) | Yes, but in less stable formats |
| Cloud IP blocking | No: it is an official API with a key | Yes: it scrapes like the transcript, so it carries the same Phase 9 risk |
| Cost | Free: 10,000 units per day, `videos.list` costs 1 unit | Free |
| Drawbacks | Needs a Google Cloud key (`YOUTUBE_API_KEY`) | Heavy dependency, updated often, slower |

The Data API is chosen. A private or nonexistent video does not appear in the response (`items` empty): the two cases cannot be told apart, so the message is the same. If the key is missing, `get_video_metadata` falls back to oEmbed (title, channel, thumbnail) and the duration is derived from the transcript: it is a reduced mode for development, without description.

## 4. Data

### 4.1 Shared store

The `shared` dictionary is the contract between nodes. Each key has exactly one node that writes it.

```python
shared = {
    # Input, from the CLI or the web service
    "request": {"url": str, "language": "it" | "en", "user_id": int | None,
                "format": "md" | "html" | "json"},
    # ValidateURL
    "video_id": str,
    # CheckCache
    "from_cache": bool,
    # FetchMetadata: id, url, title, channel, description, duration_seconds,
    # published_at, thumbnail_url
    "video": VideoInfo,
    # FetchTranscript: video_id, language_code, is_generated, segments=[{start, duration, text}]
    "transcript": Transcript,
    # ChunkTranscript: index, start_seconds, end_seconds, text, markers, tokens
    "chunks": list[Chunk],
    # SummarizeChunks (multi branch only)
    "chunk_notes": list[ChunkNotes],
    # SummarizeWhole or CombineSummary
    "summary": Summary,
    # summed by the LLM nodes: calls, input_tokens, output_tokens, cost_usd
    "usage": Usage,
    # BuildReport, or CheckCache if cached: canonical JSON
    "report": dict,
    # SaveReport
    "report_id": str,
    # RenderReport: Markdown, HTML or serialized JSON
    "output": str,
}
```

| Key | Written by | Read by |
| --- | --- | --- |
| `request` | caller | `ValidateURL`, `CheckCache`, `SummarizeWhole`, `SummarizeChunks`, `CombineSummary`, `BuildReport`, `SaveReport`, `RenderReport` |
| `video_id` | `ValidateURL` | `CheckCache`, `FetchMetadata`, `FetchTranscript` |
| `from_cache` | `CheckCache` | `SaveReport` |
| `video` | `FetchMetadata` | `FetchTranscript` (duration, if missing from the metadata), `SummarizeWhole`, `SummarizeChunks`, `CombineSummary` (title as context), `BuildReport` |
| `transcript` | `FetchTranscript` | `ChunkTranscript`, `BuildReport` (language, auto-generated subtitles) |
| `chunks` | `ChunkTranscript` | `SummarizeWhole`, `SummarizeChunks` |
| `chunk_notes` | `SummarizeChunks` | `CombineSummary` |
| `summary` | `SummarizeWhole`, `CombineSummary` | `BuildReport` |
| `usage` | LLM nodes (they add up) | `BuildReport` |
| `report` | `BuildReport`, `CheckCache` | `SaveReport`, `RenderReport` |
| `report_id` | `SaveReport` | caller (history, report URL) |
| `output` | `RenderReport` | caller |

The types (`VideoInfo`, `Transcript`, `Chunk`, `ChunkNotes`, `Summary`, `Usage`) are Pydantic models in `app/core/schemas.py`: the same models validate the LLM output and generate the report JSON.

### 4.2 LLM output

The LLM returns only the content; video data, formatted times and links are added by the code.

```python
class Section(BaseModel):
    title: str
    start_seconds: int  # one of the [m:ss] markers in the text it received
    content: str  # 2-5 sentences


class ChunkNotes(BaseModel):  # multi branch, one chunk
    sections: list[Section]  # 1-3 per chunk
    key_facts: list[str]  # numbers, names, results from the chunk


class Summary(BaseModel):  # SummarizeWhole and CombineSummary
    tldr: str  # 3-5 sentences
    key_points: list[str]  # 5-7 (up to 10 above one hour)
    sections: list[Section]  # about 1 every 5-10 minutes, at most 15
    conclusions: str  # 2-3 sentences
```

### 4.3 Report (canonical JSON)

Format fixed in [Phase 1](phases/01-analysis.md#7-report-format-15), unchanged:
- `video` holds the metadata;
- `summary` holds the language plus the `Summary` model;
- `meta` holds the transcript language and type, the model, `prompt_version`, the tokens, the cost and `created_at`.

### 4.4 Parameters (from `.env`, with defaults)

| Variable | Default | Use |
| --- | --- | --- |
| `LLM_MODEL` | `gpt-5.4-mini` | Model |
| `LLM_REASONING_EFFORT` | `low` | Reasoning effort |
| `YOUTUBE_API_KEY` | none | Data API; without a key, reduced mode |
| `MAX_VIDEO_SECONDS` | `10800` | Maximum duration, 3 hours (RNF-4) |
| `CHUNK_MAX_TOKENS` | `6000` | About 28 minutes of speech per chunk |
| `CHUNK_OVERLAP_SECONDS` | `30` | Overlap between chunks, so a topic is not cut |
| `MAP_CONCURRENCY` | `4` | Chunks summarized in parallel; `1` = sequential `BatchNode` |
| `DATA_DIR` | `data/` | Phase 3 file store and CLI session file (excluded from git) |
| `DATABASE_URL` | none | MySQL (Phase 5); without it, file stores and no accounts |
| `SESSION_DAYS` | `30` | Length of a login session |

**Estimate for a 3-hour video.** About 38,000 tokens, so 7 chunks:

- map: 7 calls, about 45,000 input tokens and about 4,000 output tokens;
- reduce: 1 call, about 6,000 input tokens and about 2,000 output tokens;
- total: about $0.07 at `gpt-5.4-mini` prices, under the $0.10 limit (RNF-3).

With the 7 calls in parallel, the time stays close to that of a single call plus the reduction, i.e. under a minute (RNF-1).

**Real measurement (Phase 4).** Synthetic 3-hour transcript (183,702 characters): 7 chunks, 52,486 input tokens and 9,423 output tokens, $0.082, 29.5 seconds with `MAP_CONCURRENCY=4`. The token estimate was correct; the cost is a bit higher because the notes output is longer than expected.

## 5. Nodes

| Node | Type | `prep` reads | `exec` does | `post` writes and returns | Retries | Fallback |
| --- | --- | --- | --- | --- | --- | --- |
| `ValidateURL` | Node | `request.url` | `parse_video_url` | `video_id` → `default` | none (`max_retries=1`): the error is definitive | `InvalidURL` or `UnsupportedURL` exception |
| `CheckCache` | Node | `video_id`, `request.language`, `PROMPT_VERSION` | `report_store.get(...)` | if found: `report`, `from_cache=True` → `cached`; otherwise `from_cache=False` → `new` | 2 attempts, `wait=1` | if the store does not respond: `new` (reprocess, do not block the user) |
| `FetchMetadata` | Node | `video_id` | `get_video_metadata`; definitive errors come back as a value (see 6.2) | `video` → `default`; raises `VideoNotFound`, `LiveInProgress`, `AgeRestricted`, `VideoTooLong` | 3 attempts, `wait=2` (network) | `YouTubeUnavailable` |
| `FetchTranscript` | Node | `video_id`; transcript already saved in `transcript_store` | if it is in the store, returns it without network; otherwise `fetch_transcript` | `transcript` (and saved to the store if new); checks the duration if the metadata lacked it → `default`; raises `NoTranscript`, `YouTubeBlocked`, `VideoTooLong` | 2 attempts, `wait=5`, **only** for network errors: `IpBlocked`/`RequestBlocked` come back as a value, without retries (RNF-11) | `YouTubeUnavailable` |
| `ChunkTranscript` | Node | `transcript.segments`, chunk parameters | `chunk_transcript` + `format_for_llm` | `chunks` → `single` if 1 chunk, `multi` if more | none (pure code) | none |
| `SummarizeWhole` | Node | `chunks[0]`, `video` (title, channel), `request.language` | `call_llm_structured(..., Summary)`, then validation: number of points and sections, `start_seconds` among the markers present (otherwise snapped to the nearest), `has_foreign_script` | `summary`, adds to `usage` → `default` | 3 attempts, `wait=5`: an invalid output raises an exception and is retried | `SummaryFailed`: no partial report |
| `SummarizeChunks` / `SummarizeChunksParallel` | BatchNode if `MAP_CONCURRENCY=1`, otherwise AsyncParallelBatchNode with a semaphore | one item per chunk: prompt with part, range, title; language | `call_llm_structured` / `acall_llm_structured(..., ChunkNotes)` + `validate_notes`: 1-6 sections, no empty fields, script, `start_seconds` snapped to the chunk's markers | `chunk_notes` in chunk order, adds to `usage` → `default` | 3 attempts per chunk, `wait=5` | `SummaryFailed` |
| `CombineSummary` | Node | `chunks`, `chunk_notes`, `video`, `request.language`, duration | `call_llm_structured(..., Summary)`: merges nearby sections on the same topic and writes overview, key points and conclusions; `validate_summary` with markers = starts of the note sections, then `check_coverage`: at least one section in every chunk | `summary`, adds to `usage` → `default` | 3 attempts, `wait=5` | `SummaryFailed` |
| `BuildReport` | Node | `video`, `transcript`, `summary`, `usage`, `request.language` | builds the canonical JSON and validates it with Pydantic | `report` → `default` | none | none |
| `SaveReport` | Node | `report`, `from_cache`, `request.user_id` | if new: `report_store.save`; then, if there is a user, a history entry (Phase 5) | `report_id` → `default` | 2 attempts, `wait=1` | logs the error and continues: the user still gets the report |
| `RenderReport` | Node | `report`, `request.format` | `render_report` | `output` → end of the flow | none | none |

**Prompts.** They live in `app/core/prompts.py` with a `PROMPT_VERSION` constant (`v1`, `v2`, ...). The constant is part of the cache key: improving a prompt creates new reports without deleting the old ones. The rules are those of [Phase 1](phases/01-analysis.md#7-report-format-15):
- sections by topic;
- concrete data;
- no promotional parts;
- faithfulness to the transcript;
- requested language, with technical terms in their original form.

The prompt texts (Phase 4.3): `SYSTEM`, `SUMMARIZE_WHOLE`, `SUMMARIZE_LOW_SPEECH`, `SUMMARIZE_CHUNK` and `COMBINE`, version `v2`.

## 6. Errors and reliability

### 6.1 Definitive and temporary errors

| Type | Examples | Strategy in PocketFlow |
| --- | --- | --- |
| **Temporary** | network timeout, 5xx error, incomplete or invalid LLM response | exception in `exec`: PocketFlow retries (`max_retries`, `wait`); after the last attempt `exec_fallback` raises a "try again later" domain error |
| **Definitive** | invalid URL, private video, live, too long, no subtitles, blocked IP | no retries: `exec` returns the problem as a value (`Failure(code)`) and `post` raises the domain error |

The tricky part: PocketFlow retries **any** exception raised in `exec`. If `FetchTranscript` raised `IpBlocked` inside `exec`, the node would send the request to YouTube again, which is exactly what RNF-11 forbids. That is why definitive errors leave `exec` as a value, not as an exception.

### 6.2 Domain errors

Hierarchy in `app/core/errors.py`: `AnalysisError(code, retryable)`, with an Italian and an English message for each code. The CLI and the API show the message in the request's language, without a traceback (RNF-6).

| Code | When | Detected by | Message (en) |
| --- | --- | --- | --- |
| `invalid_url` | non-YouTube domain, missing or malformed ID | `parse_video_url` | "The link does not look like a YouTube video." |
| `unsupported_url` | playlist, channel | `parse_video_url` | "Playlists and channels are not supported: paste the link of a single video." |
| `video_not_found` | Data API: `items` empty; transcript: `VideoUnavailable` | `FetchMetadata`, `FetchTranscript` | "Video not found: it may have been removed or be private." |
| `video_unplayable` | `liveBroadcastContent` = `live` or `upcoming` (Data API); transcript: `VideoUnplayable` | `FetchMetadata`, `FetchTranscript` | "The video cannot be played (for example a live stream in progress): try later." In Phase 3 the code was called `live_in_progress`: renamed because `VideoUnplayable` covers other cases besides live streams. |
| `age_restricted` | `contentRating.ytRating` = `ytAgeRestricted`; transcript: `AgeRestricted` | `FetchMetadata`, `FetchTranscript` | "The video is age-restricted and cannot be accessed." |
| `video_too_long` | duration > `MAX_VIDEO_SECONDS` | `FetchMetadata` (or `FetchTranscript` in reduced mode) | "The video is longer than 3 hours, the current limit." |
| `no_transcript` | `TranscriptsDisabled`, no transcript in any language | `FetchTranscript` | "The video has no subtitles, so it cannot be summarized." |
| `youtube_blocked` | `IpBlocked`, `RequestBlocked` | `FetchTranscript` | "YouTube is not responding right now, try again in a few minutes." |
| `youtube_unavailable` | network errors after the retries | `exec_fallback` of the YouTube nodes | "YouTube cannot be reached, try again later." |
| `summary_failed` | invalid LLM output or API errors after the retries | `exec_fallback` of the LLM nodes | "The summary failed, please try again." |

The other edge cases of [Phase 1](phases/01-analysis.md#6-edge-cases-14) are not errors:

| Case | Handling |
| --- | --- |
| Subtitles only in another language | `fetch_transcript` uses the first available transcript; the summary stays in the requested language. |
| Only auto-generated subtitles | Accepted; `BuildReport` sets `transcript_auto_generated: true` and the report shows a notice. |
| Little speech (fewer than 150 words) | `SummarizeWhole` asks only for the overview; the report shows a notice. |
| Words in another language in the summary | `has_foreign_script` fails validation in `exec`: the node retries; after the last attempt it ends in `summary_failed`. |
| Same video requested twice at the same time | Outside the flow: before creating a job, the web service looks for a `queued` or `running` job with the same `(youtube_id, language)` and returns that one ([architecture.md, section 2.2](architecture.md#22-web-analysis-phase-6)). Implemented differently in Phase 6, see [section 10](#10-differences-between-design-and-implementation-phase-6). |

### 6.3 Tests without network

Every external utility (`call_llm_structured`, `get_video_metadata`, `fetch_transcript`) has a fake substitute in the tests. Test transcripts are saved JSON files, so tests and development make no requests to YouTube (RNF-10, RNF-11). Stores are passed to the nodes in the constructor (`create_flow(report_store=..., transcript_store=...)`), so tests use in-memory stores.

## 7. Differences between design and implementation (Phase 3)

| Point | Design | Implementation | Reason |
| --- | --- | --- | --- |
| Metadata | YouTube Data API v3 | oEmbed only (reduced mode) | Key not created yet: open point |
| Error code for unplayable videos | `live_in_progress` | `video_unplayable` | `VideoUnplayable` is not only about live streams |
| Location of schemas and errors | `app/core` | `app/core/schemas.py` and `app/core/errors.py`, imported by the utilities too | They are data models without PocketFlow: keeping them in one place avoids duplicates. The rule "utilities do not import PocketFlow" still holds |
| Models for the LLM output | constraints on the number of items in the schema | no constraints in the schema; checks in `validate_summary` | OpenAI's structured schema does not accept all Pydantic constraints; a check in the code produces a readable error and a retry |
| Timestamp functions | `format_for_llm` returns the text | returns the text **and** the marker seconds; plus `snap_to_marker` | Needed to validate and fix `start_seconds` |

## 8. Differences between design and implementation (Phase 4)

| Point | Design | Implementation | Reason |
| --- | --- | --- | --- |
| Flow type | `Flow` | `AsyncFlow`; the service has `analyze_async`, and `analyze` wraps it with `asyncio.run` | `AsyncParallelBatchNode` only runs inside an `AsyncFlow`. Sync nodes stay the same: `AsyncFlow` runs them as they are. FastAPI (Phase 6) will call `analyze_async` directly |
| Map | first `BatchNode`, then `AsyncParallelBatchNode` | both, chosen by `MAP_CONCURRENCY` | The sequential node is still useful for comparison and for low rate limits. With 6 chunks the Map goes from about 53 to about 12 seconds |
| Concurrency | no limit | `asyncio.Semaphore(MAP_CONCURRENCY)` created in `prep_async` | `asyncio.gather` would launch all calls together; the semaphore belongs to the running loop, so it is created on every run |
| Number of sections requested | up to 15 | the prompt asks for at most 12, the validator accepts up to 15 | When asked for "15" the model wrote 17: with a margin no retry is needed |
| Notes per chunk | 1-4 sections | the prompt asks for 1-4, the validator accepts 1-6 | Notes are an intermediate step: a retry for 5 sections costs money without improving the report |
| Video coverage | not planned | `check_coverage`: every chunk must contain the start of at least one section | In a real run the last section started at 1:47:45 of a 2:30:00 video: the last part had disappeared from the report |
| Transcript choice | prefers manual tracks | spoken language = language of the generated track | An English video with community `it` subtitles was being summarized from the translation |
| Overlap | fixed 30 seconds | about 30 seconds, at most a quarter of the token limit | The number of chunks accounts for the overlap, so chunks are balanced and no tiny tail is left |

## 9. Differences between design and implementation (Phase 5)

| Point | Design | Implementation | Reason |
| --- | --- | --- | --- |
| `ReportStore.get` | returns the report | returns `StoredReport(id, report)`; `CheckCache` also writes `report_id` | A cached report goes to the history of the user who asked for it, so its id is needed |
| `SaveReport` | saves, then records the history | receives a `HistoryStore`; writes `report_id` and `in_history`. If the history write fails, the report is returned anyway | Same as the design, plus a flag the CLI uses to tell the user |
| Sessions | cookie sessions (roadmap 6.2) | `sessions` table already in Phase 5, shared by CLI and web | The CLI needs a login that survives between commands |
| `analysis_jobs` | in the Phase 2 schema | postponed to a Phase 6 migration | Only the API uses it |
| Database check | not planned | `analyze` checks the connection before running the flow | `CheckCache` falls back to "process anyway": with the database down, the LLM call would be paid and the report lost |
| Persistence choice | MySQL | MySQL if `DATABASE_URL` is set, otherwise the Phase 3 files (`app/services/backend.py`) | `analyze` keeps working without Docker |

## 10. Differences between design and implementation (Phase 6)

| Point | Design | Implementation | Reason |
| --- | --- | --- | --- |
| Endpoint paths | `POST /analyses`, `GET /analyses/{id}`, `GET /history` | under `/api/`: `/api/analyses`, `/api/history`, `/api/auth/...` | Phase 7 adds HTML pages such as `/history`: a prefix keeps the JSON API and the pages apart |
| Same video requested at the same time | the second request gets the job already running | the same user gets their active job back; another user gets their own job, which waits (lock per video and language) and then takes the report from the cache | A job belongs to one user (its status and report are private) and must add the report to that user's history. The video is still processed once |
| Worker | `BackgroundTasks` | `BackgroundTasks` with a sync function, so it runs in a worker thread; `analyze` (with its own event loop), not `analyze_async` | The flow's sync nodes and the database calls block: inside the server's event loop they would freeze every other request during the analysis |
| Concurrency | not planned | `MAX_CONCURRENT_JOBS` (default 2) | Limits parallel LLM spending and the requests to YouTube (RNF-11) |
| Interrupted jobs | not planned | at startup, `queued`/`running` jobs become `error` / `job_interrupted` | After a restart nobody would finish them, and the browser would poll forever |
| CSRF | "CSRF protection" | double-submit cookie: `csrftoken` cookie + `X-CSRF-Token` header on every POST and DELETE | No server-side state; the web app's API client sends the header (`frontend/src/api/client.ts`). The session cookie is also `HttpOnly` and `SameSite=Lax` |
| New error codes | 10 codes | plus `daily_limit` (HTTP 429), `job_interrupted`, `internal_error` | Same message mechanism in `it` and `en` |
| `analysis_jobs.report_id` | FK | FK `ON DELETE SET NULL` | Deleting a report must not delete the record of the job that produced it |

## 11. Differences between design and implementation (Phase 7)

| Point | Design | Implementation | Reason |
| --- | --- | --- | --- |
| How pages get data | "web" layer calling the services (architecture, section 1) | as designed: `routes/pages.py` calls `JobService`, `HistoryRepository`, `AccountService`; it does not call the JSON API | One process, no extra HTTP hop, same checks as the API |
| HTMX polling (architecture, section 2.2) | `GET /analyses/{job_id}` every 2 seconds | `GET /jobs/{job_id}/status?seen=<status>`: an HTML fragment, `204` while the status is unchanged, `HX-Redirect` when done | HTMX swaps HTML, not JSON; `204` avoids redrawing and repeating the status to screen readers |
| Embedded player | iframe in the report | thumbnail first, iframe created on click or on a timestamp | No YouTube request or cookie until the user wants the video |
| Interface language | not decided | English interface; report labels in the summary language; errors in the language of the analysis | See [07-web-frontend.md, decisions](phases/07-web-frontend.md#3-decisions-made) |
| `/` | redirect to `/docs` (Phase 6) | landing page (anonymous) or home with the URL field (logged in) | The site has pages now; `/docs` is linked in the footer |

## 12. Frontend and backend split (TODO item 2)

The Phase 7 pages (Jinja2, Pico.css, HTMX, `routes/pages.py`) were replaced by a React + TypeScript single-page app in `frontend/`, and the Python code moved to `backend/`. Plan: [PLAN-2-frontend-backend-split.md](plan_files/PLAN-2-frontend-backend-split.md); how the two parts work together: [architecture.md, section 1.1](architecture.md#11-frontend-and-backend).

| Point | Phase 7 | Now | Reason |
| --- | --- | --- | --- |
| How pages get data | `routes/pages.py` calls the services | the web app calls the JSON API; the API calls the services | The frontend is a separate client, like the CLI; one contract (OpenAPI) for both sides |
| Job progress | HTML fragment, `204` while unchanged, `HX-Redirect` | `GET /api/analyses/{job_id}` every 2 seconds (TanStack Query), as first designed | JSON is what the API already gives; the page redraws only what changed |
| Error messages | errors in the language of the analysis | the API answers in the `Accept-Language` language (the interface language), with `code` and `field` | Messages match the interface around them; `field` puts the error under its input |
| `/` | landing or home page | the web app; with no built frontend, `/` gives JSON with a link to `/docs` | The API alone has no pages |
| New endpoints | — | `GET /api/limits` (public), `GET /api/analyses/quota`, `/api/account/*` (password, avatar), `?download=true` on the export | The pages called the services directly for these; the web app needs them through the API |
| Without JavaScript | the pages worked | the web app needs JavaScript | Accepted with the choice of a single-page app |
