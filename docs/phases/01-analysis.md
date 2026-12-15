# Phase 1: Requirements analysis

**Status: done.** Git tag: `v0.1`.

## 1. Goal

Define what the application must do, within which limits, how it must react to problem cases and what a good report looks like, before designing the system (Phase 2).

## 2. Checklist

- [x] 1.1 Problem from the user's point of view and user stories (section 3).
- [x] 1.2 Functional requirements: input, report output, history, accounts (section 4).
- [x] 1.3 Non-functional requirements, with measured times and costs (section 5).
- [x] 1.4 Edge cases, tried where possible (section 6).
- [x] 1.5 Two videos summarized by hand and report format fixed (section 7 and [01-manual-summaries.md](01-manual-summaries.md)).
- [x] 1.6 Stack confirmed; database, summary language and maximum duration decided (section 8).

Exit criterion: `docs/phases/01-analysis.md` with approved requirements, edge cases and report format.

## 3. Problem and user stories (1.1)

**Problem.** Many useful YouTube videos (lectures, talks, podcasts) last from 20 minutes to 3 hours. To decide whether a video is worth the time, or to remember its content after watching it, you need a reliable, structured summary. The video description is usually not enough, and summaries made on the fly with a chatbot get lost.

**Typical user.** A student or professional who uses YouTube to learn: they paste a link, want to understand in a minute what the video is about and where, and find the summaries again later.

| ID | User story | Priority |
| --- | --- | --- |
| US-1 | As a user I want to paste a video link and get a clear summary, to decide whether to watch it. | MVP |
| US-2 | As a user I want sections with timestamps, to jump straight to the part I care about. | MVP |
| US-3 | As a user I want to choose whether the summary is in Italian or English, regardless of the video's language. | MVP |
| US-4 | As a user I want to find the videos I already analyzed in my history and reopen them without waiting. | MVP |
| US-5 | As a user I want a clear message when a video cannot be summarized (private, no subtitles, too long), so I know what to do. | MVP |
| US-6 | As a user I want to copy or export the summary as Markdown, to paste it into my notes. | After the MVP (Phase 7.6) |

## 4. Functional requirements (1.2)

### Input

| ID | Requirement |
| --- | --- |
| RF-1 | The system accepts a YouTube URL in the formats `youtube.com/watch?v=`, `youtu.be/`, `youtube.com/shorts/`, `youtube.com/embed/`, `youtube.com/live/` (live video already ended), also from `m.youtube.com` and with extra parameters (`&t=`, `?si=`). |
| RF-2 | The domain must belong to YouTube (`youtube.com`, `m.youtube.com`, `youtu.be`, `www.youtube-nocookie.com`). A regular expression on `v=` alone would also let `vimeo.com/watch?v=...` through: validation checks the domain. |
| RF-3 | From the CLI the bare 11-character ID is also accepted. Playlists (`playlist?list=`) are rejected with a dedicated message. |
| RF-4 | The user chooses the summary language, `it` or `en`; default `it`. |

### Output: the report

| ID | Requirement |
| --- | --- |
| RF-5 | The report contains: preview (thumbnail and embedded player), title, channel, duration, publication date, original video description and summary. |
| RF-6 | The summary has 4 parts: overview (3-5 sentences), key points (5-7), sections by topic with timestamps, conclusions (format in section 7). |
| RF-7 | Every timestamp is a link to that point in the video (`&t=<seconds>s`). |
| RF-8 | The report is available as JSON (canonical format, saved in the database) and rendered as Markdown and HTML. |
| RF-9 | The report states the language of the transcript used and whether the subtitles were auto-generated. |

### History, cache and accounts

| ID | Requirement |
| --- | --- |
| RF-10 | Sign-up and login with email and password; logout. |
| RF-11 | Every analysis a user requests ends up in their history (date, title, thumbnail, language); from there the report can be reopened without new LLM calls. |
| RF-12 | Cache: a report is identified by `(video_id, summary language, prompt version)`. If it already exists, it is returned without reprocessing, even if another user requested it. |
| RF-13 | In the history you can search by title and delete entries (the history entry is deleted, not the cached report). |
| RF-14 | Development order: first everything from the CLI (`analyze`, `history`, `show`, `register`, `login`), then via web with the same functions. |

## 5. Non-functional requirements (1.3)

### Baseline measurements

Summary in a single call to `gpt-5.4-mini` (effort `low`) of the transcript with timestamps; script [`experiments/measure_summary_cost.py`](../../experiments/measure_summary_cost.py). Standard `gpt-5.4-mini` prices: $0.75 per 1M input tokens, $4.50 per 1M output tokens ([model page](https://developers.openai.com/api/docs/models/gpt-5.4-mini), December 2026).

| Video | Duration | Input tokens | Output tokens | LLM time | Cost |
| --- | --- | --- | --- | --- | --- |
| 3Blue1Brown, "But what is a neural network?" | 18 min | 3,977 | 2,141 | 12.8 s | $0.013 |
| Karpathy, "Let's build GPT" | 1 h 56 min | 24,016 | 1,549 | 10.9 s | $0.025 |
| Estimate for a 3-hour video | 3 h | about 37,000 | about 2,500 | about 15 s | about $0.04 |

Observations:

- The cost is low and depends little on duration: with short videos the output weighs most, with long videos the input.
- The LLM call time stays under 15 s; the total time also includes transcript and metadata, about 1-3 s.
- The input limit of `gpt-5.4-mini` is 272,000 tokens: a 3-hour video (about 37k tokens) fits entirely. Even the Lex Fridman podcast #459, about 5 hours and 80k tokens, would fit. So the Phase 4 Map-Reduce is **not needed for context limits** with this model; it remains useful for quality and timestamps on long videos, for parallelism and to avoid depending on a large-context model. It should be re-evaluated in Phase 4 by comparing the two strategies.

### Requirements

| ID | Requirement | Value |
| --- | --- | --- |
| RNF-1 | Processing time (new video, queues excluded) | ≤ 60 s for videos up to 20 min; ≤ 3 min up to 3 h |
| RNF-2 | Time for a cached report | ≤ 1 s, no LLM calls |
| RNF-3 | LLM cost per video | ≤ $0.10 for a 3-hour video; average target ≤ $0.03. Cost and tokens saved in the report metadata |
| RNF-4 | Maximum video duration | 3 hours; beyond that, rejection before any LLM call |
| RNF-5 | Languages | Transcript in any available language; summary in Italian or English |
| RNF-6 | Reliability | Automatic retries (PocketFlow `max_retries`) on network and LLM errors; a definitive error produces an understandable message, never a traceback to the user |
| RNF-7 | Usage limits | Maximum number of new analyses per user per day (default 20, configurable); cached reports do not count |
| RNF-8 | Security | Keys and secrets only in environment variables; passwords with Argon2; no personal data beyond email and history |
| RNF-9 | Configurability | Model, effort and limits can be changed from `.env` without modifying the code |
| RNF-10 | Testability | Utilities and nodes testable without network or LLM (mocks); core coverage ≥ 70% (Phase 8) |
| RNF-11 | Requests to YouTube | A video's transcript is downloaded only once and saved (reused for other languages and prompt versions); a single transcript request per analysis; no immediate retries on `IpBlocked`/`RequestBlocked`; tests and development use saved transcripts, not YouTube |
| RNF-12 | Output language | The summary is entirely in the requested language: the check is automatic (e.g. no characters from non-Latin scripts) and, if it fails, there is a retry |

## 6. Edge cases (1.4)

Tried with [`experiments/probe_edge_cases.py`](../../experiments/probe_edge_cases.py) where a sample video exists; for the others, the behavior expected from the exceptions of `youtube-transcript-api` 1.2.6.

| Case | How it is detected | Verified | System behavior | Message to the user (indicative) |
| --- | --- | --- | --- | --- |
| Non-YouTube or malformed URL | Domain and ID validation | Yes (`vimeo.com`, missing ID; the tutorial's regex extracts an "ID" even from `https://example.com/abcdefghijk`) | Immediate rejection, no network calls | "The link does not look like a YouTube video." |
| Playlist or channel | `list=` without `v=`, `/@channel` paths | Yes (playlist → no ID) | Immediate rejection | "Playlists and channels are not supported: paste the link of a single video." |
| Nonexistent or removed video | oEmbed `400`, `VideoUnavailable` | Yes (`aaaaaaaaaaa`) | Definitive error, no retries | "Video not found: it may have been removed." |
| Private video | oEmbed `401`/`403`, `VideoUnavailable` | No (no sample video) | Definitive error | "The video is private." |
| Age restriction | `AgeRestricted` | No | Definitive error; it cannot be bypassed without a YouTube login | "The video is age-restricted and cannot be accessed." |
| Live in progress or premiere | `VideoUnplayable` | Yes (`jfKfPfyJRdk`, 24/7 live) | Definitive error | "The video is a live stream in progress: try again when it has ended." |
| Subtitles disabled | `TranscriptsDisabled` | No | Definitive error; audio transcription (Whisper) is out of scope | "The video has no subtitles, so it cannot be summarized." |
| Subtitles only in another language | `list()` without `en`/`it` | Partly: the fallback is written (Phase 0) but not tried on a video without `en`/`it` | The first available transcript is used; the summary stays in it/en | None; the transcript language appears in the report |
| Only auto-generated subtitles | `is_generated == True` | Yes (common) | Accepted; flagged in the report (RF-9) | Note: "Auto-generated subtitles, possible inaccuracies." |
| Video over 3 hours | Duration from the metadata; as a fallback, end of the last transcript snippet | Yes (duration derived from the transcript: 116 min for Karpathy; the Lex Fridman podcast #459 lasts 306 min and would be rejected) | Rejection before the LLM call | "The video is longer than 3 hours, the current limit." |
| Little speech (music, very short videos) | Transcript below a threshold, e.g. 150 words | Yes (Rick Astley: 2,089 characters, only the song lyrics; "Me at the zoo" `jNQXAC9IVRw`: 19 s, 212 characters) | Reduced report (overview only) with a notice | "The video contains little speech: the summary is short." |
| Request blocked by YouTube (too many requests or cloud IP) | `RequestBlocked`, `IpBlocked` | Yes, locally too: `IpBlocked` at 18:23 on 12/13 after about 25 transcript requests in about an hour (two work sessions in parallel) | No immediate retry: long wait, then a temporary error. Prevention with RNF-11; proxy in production (Phase 9) | "YouTube is not responding right now, try again in a few minutes." |
| LLM error or incomplete response | `LLMError`, OpenAI SDK exceptions | Yes (handled in `call_llm`) | Retry; then a temporary error | "The summary failed, please try again." |
| Summary with words in another language | Output language check (RNF-12) | Yes: in an Italian summary of `kCc8FmEb1nY` the model wrote the Russian word "обратно" | Validation in `exec`; if it fails, retry | None |
| Same video requested twice at the same time | Job already running for the same cache key | No (concerns Phase 6) | The second waits for the first, no double processing | None |

## 7. Report format (1.5)

Decided after summarizing a short and a long video by hand and comparing them with the model: [01-manual-summaries.md](01-manual-summaries.md).

**What makes a summary good** (rules that become part of the prompt in Phase 4):

1. Sections **by topic**, not by minute: about 3-5 for videos up to 20 minutes, up to about 10 for 3 hours.
2. Concrete numbers, names and results; no generic phrases ("much lower values").
3. Content only: no sponsors, greetings, subscribe requests or Patreon.
4. Faithfulness to the transcript: no outside information.
5. The model returns structured data; timestamps and formatting are handled by the code (`m:ss` or `h:mm:ss` format).

**Report structure (canonical JSON):**

```json
{
  "video": {
    "id": "kCc8FmEb1nY",
    "url": "https://www.youtube.com/watch?v=kCc8FmEb1nY",
    "title": "Let's build GPT: from scratch, in code, spelled out.",
    "channel": "Andrej Karpathy",
    "description": "original description text",
    "duration_seconds": 6960,
    "published_at": "2023-01-17",
    "thumbnail_url": "https://img.youtube.com/vi/kCc8FmEb1nY/maxresdefault.jpg"
  },
  "summary": {
    "language": "it",
    "tldr": "3-5 sentences",
    "key_points": ["5-7 points"],
    "sections": [
      {"title": "Self-attention", "start_seconds": 3480, "content": "2-5 sentences"}
    ],
    "conclusions": "2-3 sentences"
  },
  "meta": {
    "transcript_language": "en",
    "transcript_auto_generated": false,
    "model": "gpt-5.4-mini",
    "prompt_version": "v1",
    "input_tokens": 24016,
    "output_tokens": 1549,
    "cost_usd": 0.025,
    "created_at": "2026-12-13T18:30:00Z"
  }
}
```

**Markdown/HTML rendering:** title, preview and video data; the description (expandable on the web); then Overview, Key points, Sections (`[1:22:00] Title` with a link to that point of the video) and Conclusions. The examples in [01-manual-summaries.md](01-manual-summaries.md) show the expected result.

## 8. Confirmed stack and decisions (1.6)

The [roadmap](../complete-roadmap.md#proposed-tech-stack) stack is confirmed. Decisions made in this phase:

| Decision | Discarded alternatives | Reason |
| --- | --- | --- |
| MySQL 8 database in Docker | PostgreSQL, SQLite | Author's choice: very common in job postings; SQLAlchemy still makes it possible to switch |
| Summary in Italian or English, chosen by the user (default Italian) | Always Italian; the video's language | Author's choice. Consequence: the language is part of the cache key (RF-12) |
| Maximum duration 3 hours | 1 hour; no limit | Author's choice: covers talks and podcasts; estimated cost about $0.04 per video |
| JSON as canonical format; Markdown and HTML generated from the JSON | Saving Markdown or HTML directly | A single format to validate and save; rendering can change without reprocessing the videos |
| Timestamps computed by the code from seconds | Timestamps formatted by the model | The model wrote `[102:00]`; seconds also make it possible to generate links to the video |
| Metadata (description, channel, duration, date) from the YouTube Data API v3, with `yt-dlp` as an alternative | oEmbed only | oEmbed provides neither description nor duration (RF-5). The final choice between the two is made in Phase 2 |
| Cache key `(video_id, language, prompt version)` | `video_id` only | With two languages and prompts that will improve, separate reports are needed |
| Also save the transcript, once per `video_id` | Download it again for every analysis | YouTube blocked the local IP after about 25 requests in an hour (RNF-11); the transcript is needed for other languages and prompt versions. Consequence for the data schema (Phases 2 and 5) |

## 9. Problems found

- **The tutorial's regex accepts non-YouTube domains**: `(?:v=|\/)([0-9A-Za-z_-]{11})` recognizes an ID even in `vimeo.com/watch?v=...` or in arbitrary paths. Hence RF-2: validate the domain.
- **YouTube blocks the home IP too**: after about 25 transcript requests in about an hour, `IpBlocked` at 18:23. Transcript tests must be paused for a while and in future run on saved transcripts. Hence RNF-11 and saving transcripts.
- **The model can switch language**: the Russian word "обратно" appeared in an Italian summary. Hence RNF-12.
- **Not all edge cases have a stable sample video** (private, age-restricted, no subtitles): they are documented based on the library's exceptions and will be covered with simulated tests (Phase 8).
- **Format of the model's response**: with a simple prompt the sections follow the per-minute grouping of the transcript and timestamps past one hour become `[102:00]`. Hence the rules in section 7.
- **`load_dotenv()` fails if the script comes from stdin** (`python - <<EOF`): `find_dotenv` looks for the file starting from the calling frame. Scripts pass the explicit path.

## 10. What I learned

_Draft to review and rewrite in your own words._

- Measure before deciding: Map-Reduce seemed mandatory because of context limits, but with `gpt-5.4-mini` (272k input tokens) a 3-hour video fits in a single call. The reason to do it becomes quality, to be checked in Phase 4.
- Writing a summary by hand reveals rules I would not have written in advance: sections by topic, concrete numbers, no promotional parts.
- A requirement like the choice of language has consequences for the data model: the language becomes part of the cache key.
- The closest limit is not the LLM cost but YouTube: a few dozen requests in an hour are enough for a block. Saving external data only once is a requirement, not an optimization.
- For edge cases it pays to distinguish definitive errors (private video: no retries) from temporary errors (network, LLM: retry). It is the same distinction that will be needed between `exec` and `exec_fallback` in PocketFlow.

## 11. How to try it

```bash
uv run python experiments/probe_edge_cases.py                              # 1.4: URLs and edge cases (network only)
uv run python experiments/measure_summary_cost.py aircAruvnKk kCc8FmEb1nY  # 1.3: times and costs (about $0.04)
```

The generated summaries go to `experiments/output/`, excluded from git.
