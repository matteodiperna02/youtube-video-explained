# Phase 3: Core backend from the command line

**Status: implemented, the check on a real video is still missing.** The exit criterion requires a complete report for a 10-20 minute video. The check is a single command to run as soon as YouTube unblocks the IP (section 6). Git tag: `v0.3`, after that check.

## 1. Goal

A first complete command-line flow: URL → report in Markdown, JSON or HTML, with a summary in a single LLM call (`single` branch of the [design](../design.md#21-diagram)), report cache, saved transcripts and clear error messages.

## 2. Checklist

- [x] 3.1 `call_llm` configurable from `.env`, plus `call_llm_structured`: output validated with Pydantic, tokens and cost ([app/utils/call_llm.py](../../app/utils/call_llm.py)).
- [x] 3.2 YouTube utilities ([app/utils/youtube.py](../../app/utils/youtube.py)):
  - `parse_video_url`, with a domain check;
  - metadata from oEmbed (the YouTube Data API is an open point);
  - `fetch_transcript`, which prefers manual it/en subtitles and maps every exception to an error code.
- [x] 3.3 Base nodes `ValidateURL`, `FetchMetadata`, `FetchTranscript`, plus `CheckCache` and `ChunkTranscript` ([app/core/nodes.py](../../app/core/nodes.py)).
- [x] 3.4 `SummarizeWhole`: a single prompt, output validation and retries.
- [x] 3.5 `BuildReport`, `SaveReport` and `RenderReport`: canonical JSON, Markdown and HTML with an embedded player and clickable timestamps ([app/utils/templates/](../../app/utils/templates/)).
- [x] 3.6 [app/core/flow.py](../../app/core/flow.py), [app/services/analysis.py](../../app/services/analysis.py), [app/cli/main.py](../../app/cli/main.py) and [main.py](../../main.py): `python main.py analyze --url <URL> --format md|json|html --lang it|en`.
- [x] 3.7 Logging (`-v`) and 10 error codes with messages in Italian and English ([app/core/errors.py](../../app/core/errors.py)).

Exit criterion: `python main.py analyze --url ...` produces a complete report for a 10-20 minute video. **To be verified** (section 6).

## 3. Decisions made

| Decision | Discarded alternatives | Reason |
| --- | --- | --- |
| Metadata from oEmbed only, duration from the transcript | YouTube Data API right away | The Google key remains an open point. Consequence: the 3-hour limit is checked after downloading the transcript, and there is no description. |
| JSON file store in `data/` (transcripts and reports) | No cache until Phase 5 | RNF-11: after the Phase 1 block, not downloading transcripts again is needed right away. The stores have the same interface MySQL will have. |
| `responses.parse` with Pydantic models | YAML as in the tutorial | Output already typed; a format error becomes an exception, hence a retry. |
| Constraints (number of points and sections, language) checked in the code | Constraints in the JSON schema | Clear error messages in the log; OpenAI's schema does not accept all constraints. |
| `[m:ss]` markers every 30 seconds and `snap_to_marker` | Free timestamps from the model | The model can be off by a few seconds: it is always moved onto a real marker. |
| Prompts in English, output in the chosen language | Prompts in Italian | One prompt for two languages; the output language is a parameter (`SYSTEM`). |
| Dedicated prompt for videos with little speech (fewer than 150 words) | Same prompt for all | In Phase 0 the tutorial had invented 5 topics for a song. |
| Different `exec_fallback` per node: error for YouTube and LLM, continue for cache and saving | Error everywhere | If the cache does not respond, reprocess; if saving fails, the user still gets the report. |
| Retries: YouTube 2-3 attempts, LLM 3, with configurable `wait` (0 in tests) | Same values everywhere | Tests run in 0.2 seconds; in real use it waits 5 seconds between attempts. |

## 4. Problems found

- **YouTube still blocks the IP** at 18:47, 24 minutes after the first block. The only real run had the outcome the design predicted: a single request, no retries, the message "YouTube is not responding right now…" and exit code 1. That is why the full chain was tested with a saved transcript (section 6) and the exit criterion is still to be verified.
- **`ruff format` also reformats Python code blocks inside Markdown files** and had mangled the comments of the `shared` block in `docs/design.md`. Block rewritten; `*.md` files are excluded from Ruff in `pyproject.toml`.
- **`VideoUnplayable` does not only mean "live stream"**: the design's `live_in_progress` code became `video_unplayable`, with a more general message.
- **The SDK's HTTP logger is called `httpx2`**, not `httpx`, and it flooded the `-v` output: added to the list of silenced loggers.

## 5. What I learned

_Draft to review and rewrite in your own words._

- The "definitive errors as values" pattern really works: the test `test_youtube_block_is_not_retried` shows that with `IpBlocked` the node makes a single request, even with `max_retries=2`. The real run confirmed it.
- Passing the stores to the nodes in the constructor makes tests simple: the same flow runs with files, with in-memory dictionaries and, in Phase 5, with MySQL.
- Validation in `exec` turns an "almost right" model output (a word in Cyrillic, too few points) into an automatic retry, with no dedicated handling code.
- Tests with fake YouTube and LLM (45 tests in 0.2 seconds) make it possible to work even when YouTube blocks requests.

## 6. How to try it

```bash
uv run pytest                      # 45 tests, no network requests
uv run ruff check .

# Real check (exit criterion): a 10-20 minute video
uv run python main.py -v analyze --url "https://www.youtube.com/watch?v=aircAruvnKk" --lang it
uv run python main.py analyze --url "https://www.youtube.com/watch?v=aircAruvnKk" --lang it --format html
# the second command must say "Report (cache)"; the files go to output/
```

**Runs already done**

| Run | Result |
| --- | --- |
| Automated tests | 45 passed in 0.2 s: URLs, timestamps, markers, language, transcript error mapping, full flow (new, cache, other language, retry, fallback, block without retry, video too long, invalid URL, little speech, auto-generated subtitles) |
| Real `call_llm_structured` with a synthetic 6-minute transcript | Summary in Italian; sections at 0:00, 2:00, 3:20, matching the markers; subscribe request ignored; 595+540 tokens, $0.0029 |
| Full CLI with real OpenAI and a synthetic transcript already saved (temporary folder) | HTML report in 5 s, $0.0039, 4 sections with clickable timestamps; the second run in Markdown comes from the cache |
| Real CLI on `aircAruvnKk` (19 min) | `youtube_blocked` after a single request: IP still blocked by YouTube |
