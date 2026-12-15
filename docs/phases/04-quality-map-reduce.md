# Phase 4: Summary quality and flow reliability

**Status: implemented; the comparison on the 5 reference videos (4.6) is still missing.** A 3-hour transcript is summarized without context errors. The comparison on real videos is waiting for YouTube to unblock the IP (section 6). Git tag: `v0.4`, after that run.

## 1. Goal

Summarize long videos too, up to the 3-hour limit (RNF-4), without exceeding the model's context and without losing parts of the video. The `multi` branch of the [design](../design.md#21-diagram):

```
ChunkTranscript - "multi" >> SummarizeChunks(Parallel) >> CombineSummary >> BuildReport
```

It is a Map-Reduce. The transcript is split into chunks; each chunk produces notes (Map); a final call merges the notes into the summary (Reduce).

## 2. Checklist

- [x] 4.1 `chunk_transcript` ([app/utils/chunking.py](../../app/utils/chunking.py)):
  - balanced chunks of at most `CHUNK_MAX_TOKENS` (6000);
  - about 30 seconds of overlap;
  - no tiny tail at the end.
- [x] 4.2 Map-Reduce ([app/core/nodes.py](../../app/core/nodes.py), [app/core/flow.py](../../app/core/flow.py)):
  - `SummarizeChunks` (`BatchNode`, sequential);
  - `SummarizeChunksParallel` (`AsyncParallelBatchNode` with a semaphore);
  - `CombineSummary`;
  - the flow is an `AsyncFlow`.
- [x] 4.3 `SUMMARIZE_CHUNK` and `COMBINE` prompts ([app/core/prompts.py](../../app/core/prompts.py)), JSON output validated with Pydantic (`ChunkNotes`, `Summary`), `PROMPT_VERSION = "v2"`.
- [x] 4.4 Validation in `exec` with retries:
  - `validate_notes` for each chunk;
  - `validate_summary` and `check_coverage` for the final summary;
  - `exec_fallback` → `summary_failed`.
- [x] 4.5 Timestamps:
  - those of the notes are snapped to the markers of their own chunk;
  - those of the summary to the starts of the note sections.
- [ ] 4.6 Comparison on 5 reference videos: **to do** when YouTube responds.

Exit criterion:
- a 2-3 hour video is summarized without context errors: **verified** with a synthetic 3-hour transcript;
- the 5 reference videos get a summary judged good: **to be verified**.

## 3. Decisions made

| Decision | Discarded alternatives | Reason |
| --- | --- | --- |
| Number of chunks computed first, then chunks of equal size | Filling each chunk up to the limit | With filling, the last chunk could have just a few sentences, or exceed the limit (6841 tokens in one run). Now a 25-minute video gives 2 chunks of about 4000 tokens |
| About 30 seconds of overlap, counted in the number of chunks | No overlap | A topic cut in half stays readable in both chunks; the combine prompt knows the parts overlap |
| Notes per chunk (`ChunkNotes`: sections + facts), not a full summary | A `Summary` per chunk | The combine step needs material, not an overview and conclusions repeated 7 times. The concrete facts feed the key points |
| Two Map nodes, chosen by `MAP_CONCURRENCY` | Only the parallel node | The sequential node is useful for comparing times and for accounts with low rate limits |
| `asyncio.Semaphore` created in `prep_async` | Semaphore in the constructor | A semaphore belongs to the loop it is used in; each `asyncio.run` creates a new loop |
| `AsyncFlow` for the whole flow, sync `analyze` as a wrapper | A sync flow with an async sub-flow | PocketFlow runs sync nodes inside an `AsyncFlow` without changes. The CLI calls `analyze`, FastAPI will call `analyze_async` |
| Combine markers = starts of the note sections | All the video's markers | The notes already have verified timestamps; the combine step chooses among them |
| `check_coverage`: at least one section in every chunk | Trusting the prompt | In one run the last half hour had disappeared from the report (section 4) |
| Target with a margin: the prompt asks for ≤12 sections (the validator accepts 15) and 1-4 sections per note (the validator 6) | Asking for exactly the maximum accepted | The model often slightly exceeds the requested number: without a margin, every overshoot is a paid retry |
| Reason logged before every retry | Only "attempt 2" | Without the reason it was unclear why the combine was repeated (section 4) |

## 4. Problems found

- **Last chunk too large and tiny tail.** The first version of the chunking filled chunks up to the limit: the last one reached 6841 tokens, or a chunk of a few sentences was left over. Solved by computing the number of chunks first, overlap included, and merging the tail only if it stays under the limit.
- **Translated subtitles chosen as the original (Phase 3 bug).** An English video with manual `it` subtitles added by the community was summarized from the translation. Now the spoken language is the one of YouTube's auto-generated track, with 3 tests.
- **Combine repeated twice with no visible reason.** The sequential run made 2 combine retries, but the log only said "Combine attempt 2". Added a warning with the reason. The next run showed it: "17 sections (expected 1-15)", because for 2.5 hours the prompt asked for exactly 15 sections. The target is now at most 12.
- **Final part of the video lost.** After the fix, a 2:30:00 summary had its last section at 1:47:45: the sixth part did not appear. Added a rule in the combine prompt and `check_coverage`. In the 3-hour run there are 13 sections, the last at 2:34:10, and all 7 parts are covered.
- **YouTube still blocks the IP.** At 18:55 `list()` worked but `fetch()` returned `IpBlocked`. That is why the real runs use a public-domain text as the transcript and make no requests to YouTube.

## 5. What I learned

_Draft to review and rewrite in your own words._

- Map-Reduce is not just "split and merge": the hard part is the Reduce. The model tends to focus on the first parts, and a check in the code (`check_coverage`) is needed to notice.
- Parallelism with `AsyncParallelBatchNode` is almost free. Same cost, and the Map goes from about 53 to about 12 seconds with 6 chunks. A semaphore avoids launching too many calls at once.
- The limits requested in the prompt must be tighter than those checked by the validator, otherwise every small overshoot costs a retry.
- A retry without a reason in the log is a hidden cost: always record why the output was rejected.
- A flow can be tested on a long video without a video: a public-domain book split into 5-second segments is a realistic transcript.

## 6. How to try it

```bash
uv run pytest                      # 60 tests, no network requests
uv run ruff check .

# Synthetic 3-hour transcript, real LLM, no requests to YouTube (~$0.08)
curl -sL https://www.gutenberg.org/cache/epub/5827/pg5827.txt -o /tmp/book.txt
uv run python experiments/long_transcript_run.py /tmp/book.txt --minutes 180 --concurrency 4
uv run python experiments/long_transcript_run.py /tmp/book.txt --minutes 150 --concurrency 1   # sequential

# 4.6, when YouTube responds: 5 reference videos (short, long, different languages)
uv run python main.py -v analyze --url "<url>" --lang it --format html
```

**Runs already done** (transcript from *The Problems of Philosophy*, Project Gutenberg #5827, about 1000 characters per minute, `gpt-5.4-mini`, output in Italian)

| Run | Chunks | Time | Tokens (in + out) | Cost | Outcome |
| --- | --- | --- | --- | --- | --- |
| 150 min, sequential (`MAP_CONCURRENCY=1`) | 6 | 116.6 s (Map about 53 s) | 44,062 + 8,614 | $0.0718 | 1 retry on a chunk, 2 combine retries (reason not logged: hence the new log) |
| 150 min, parallel (4) | 6 | 48.5 s (Map about 12 s) | 43,605 + 8,245 | $0.0698 | 1 combine retry: 17 sections |
| 150 min, parallel, target ≤12 sections | 6 | 28.6 s | 43,842 + 8,325 | $0.0703 | no retries, but last section at 1:47:45: sixth part lost |
| 150 min, parallel, with `check_coverage` | 6 | 36.6 s | 44,052 + 9,026 | $0.0737 | all parts covered (14 sections); 1 retry of a chunk with 5 sections, then up to 6 accepted |
| **180 min, parallel** (exit criterion) | 7 | **29.5 s** | 52,486 + 9,423 | **$0.0818** | no retries, 13 sections, last at 2:34:10, 10 key points |
| Automated tests | | 0.3 s | | | 60 passed: sequential and parallel `multi` branch, maximum concurrency respected, note retries, a failing chunk → `summary_failed` with no report saved, missing part → combine retry, chunking on 25-180 minutes |

The cost for a 3-hour video stays under the $0.10 limit (RNF-3) and the time under a minute (RNF-1).
