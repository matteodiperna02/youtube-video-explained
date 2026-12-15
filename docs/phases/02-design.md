# Phase 2: System design

**Status: done.** Git tag: `v0.2`.

## 1. Goal

Design the flow, nodes, data and architecture before writing application code, following PocketFlow's "Agentic Coding" method, so that Phases 3-7 are implementation only.

## 2. Checklist

- [x] 2.1 "Agentic Coding" style design doc: [docs/design.md](../design.md).
- [x] 2.2 Flow in Mermaid with the `cached`/`new` and `single`/`multi` branches: [design.md, section 2](../design.md#2-flow).
- [x] 2.3 Shared store: keys, types, who writes and who reads them: [design.md, section 4.1](../design.md#41-shared-store).
- [x] 2.4 Utilities with input, output and purpose: [design.md, section 3](../design.md#3-utilities).
- [x] 2.5 Every node with type, `prep`, `exec`, `post`, retries and fallback: [design.md, section 5](../design.md#5-nodes), plus the error strategy in [section 6](../design.md#6-errors-and-reliability).
- [x] 2.6 Data schema and JSON format of the report: [architecture.md, section 3](../architecture.md#3-data-schema-draft-phase-26) and [design.md, section 4](../design.md#4-data).
- [x] 2.7 Layered architecture: [architecture.md, sections 1-2](../architecture.md#1-layers).

Exit criterion: complete design doc; no application code written yet. In this phase only files in `docs/`, `README.md` and `worklog.md` were changed.

## 3. Decisions made

| Decision | Discarded alternatives | Reason |
| --- | --- | --- |
| Deterministic flow, not an agent | Agent that chooses the steps | The steps are fixed: a flow costs less, is predictable and testable. |
| `CheckCache` right after `ValidateURL` | Cache after the metadata | A cached report makes no requests to YouTube (RNF-11) and responds in under 1 s (RNF-2). |
| `single`/`multi` branch decided by `ChunkTranscript` | Always Map-Reduce | Up to about 28 minutes one call is enough; Map-Reduce is only needed for long videos. The `single` branch is also the "simple Summarize" of Phase 3. |
| Metadata from the YouTube Data API v3 | `yt-dlp`, oEmbed only | Official API with a key, not subject to the cloud IP block. Gives description, duration, live status and age restrictions **before** asking for the transcript. Without a key, reduced mode with oEmbed. |
| Structured LLM output with Pydantic (`responses.parse`) | YAML extracted by hand as in the tutorial | No fragile parsing; automatic validation; the same models produce the report JSON. |
| `[m:ss]` markers in the text sent to the LLM; times formatted by the code | Timestamps written freely by the model | In Phase 1 the model invented times off by 10 minutes and wrote `[102:00]`. |
| Definitive errors returned as a value from `exec`; temporary errors as exceptions | Exceptions everywhere | PocketFlow retries every exception in `exec`: with `IpBlocked` it would send more requests to YouTube, against RNF-11. |
| Stores passed to the nodes in the constructor | Database connection created inside the nodes | The same flow uses files (Phase 3), MySQL (Phase 5) and in-memory stores (tests). |
| `transcripts` and `analysis_jobs` tables in addition to the roadmap | Only the roadmap's 4 tables | Transcript downloaded only once (RNF-11); job status for Phase 6 and counting for the daily limit (RNF-7). |
| Report saved as JSON in MySQL | One table for sections and key points | It is always read whole and its format will change with the prompt versions; the columns used in queries stay columns. |
| Background jobs with FastAPI's `BackgroundTasks` | A Redis queue from the start | Enough for the MVP; the services do not change if a queue is adopted later. |
| Token estimate at 4.8 characters per token | `tiktoken` | Phase 1 measurement, no extra dependency; an estimate is enough to decide the chunks. |

## 4. Problems found

- **Retrying is not always safe.** PocketFlow's retry mechanism does not distinguish error types. The YouTube nodes need an explicit pattern: definitive errors leave `exec` as a value and `post` turns them into domain errors ([design.md, section 6.1](../design.md#61-definitive-and-temporary-errors)).
- **The roadmap justified Map-Reduce with context limits**, but Phase 1 showed that a 3-hour video fits in a single call. The design keeps both paths and Phase 4 will have to compare them on quality.
- **Two work sessions in parallel** wrote the same Phase 1 files and multiplied the requests to YouTube until the IP was blocked. From now on we work in one session at a time, and Phase 3 will use saved transcripts for development.

## 5. What I learned

_Draft to review and rewrite in your own words._

- The "Agentic Coding" method forces you to decide who writes each key of the shared store: the "written by / read by" table showed that `report` comes from two different nodes (`BuildReport` or `CheckCache`), so `RenderReport` must work in both cases.
- Flow branches are for business decisions (`cached`/`new`, `single`/`multi`); errors are better handled as exceptions, otherwise the diagram fills up with arrows to error nodes.
- Where a check happens matters as much as the check itself: checking duration, live status and restrictions with the metadata, before the transcript, avoids requests to YouTube.
- Separating construction (`BuildReport`) from presentation (`RenderReport`) makes it possible to save one format and generate the others.

## 6. How to verify

The result of this phase is documentation. The Mermaid diagrams render on GitHub or in the editor's Markdown preview:

- [docs/design.md](../design.md): requirements, flow, utilities, data, nodes, errors.
- [docs/architecture.md](../architecture.md): layers, CLI and web sequences, database schema.

The test for this phase is a question: does every row of the Phase 1 edge case table correspond to an error code and a node that detects it ([design.md, section 6.2](../design.md#62-domain-errors))?
