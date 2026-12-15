# Phase 0: Setup and PocketFlow study

**Status: done.** Git tag: `v0.0`.

## 1. Goal

Run the original tutorial locally, understand PocketFlow's abstractions and prepare the repo for the next phases.

## 2. Checklist

- [x] 0.1 Read the PocketFlow code (`pocketflow/__init__.py`, 99 lines) and the [documentation](https://the-pocket.github.io/PocketFlow/): Node, Flow, shared store, Batch, Async. Notes in section 5.
- [x] 0.2 Clone the tutorial, update `youtube_processor.py` to the new `youtube-transcript-api` API and run it on 2-3 videos. Utility tried on 5 videos, full flow on 3 (section 6).
- [x] 0.3 Mini-exercise: [`experiments/branching_flow.py`](../../experiments/branching_flow.py), with tests in [`tests/test_branching_flow.py`](../../tests/test_branching_flow.py).
- [x] 0.4 Repo: README, MIT license, `.gitignore`, `.env.example`, folder structure, virtual environment (`uv`, Python 3.12).
- [x] 0.5 LLM provider: OpenAI, model `gpt-5.4-mini`; test call succeeded with [`app/utils/call_llm.py`](../../app/utils/call_llm.py).

Exit criterion: the original tutorial runs locally and you can explain the `prep → exec → post` cycle.

## 3. Decisions made

| Decision | Discarded alternative | Reason |
| --- | --- | --- |
| `uv` for Python 3.12, environment and dependencies (`pyproject.toml` + `uv.lock`) | `venv` + `pip` + `requirements.txt` | System Python is 3.9; `uv` installs 3.12 and pins versions in a lockfile |
| Tutorial and PocketFlow source in `reference/`, outside git; changes to the tutorial saved in [`experiments/tutorial-phase0.patch`](../../experiments/tutorial-phase0.patch) | Fork of the tutorial inside the repo | Study material, not project code; the repo stays clean but the changes are reproducible |
| Title from oEmbed (`youtube.com/oembed`) | Scraping the `<title>` tag | Public endpoint, stable JSON, no BeautifulSoup. There is no description: it will come with the YouTube Data API or `yt-dlp` (Phase 3) |
| Transcript: `en`/`it` first, then any available language | English only | Italian videos no longer fail |
| LLM: OpenAI with the Responses API (`openai` SDK) | Claude (`anthropic` SDK), Anthropic on Vertex as in the tutorial | Author's choice: an OpenAI key was already available; an API key is enough, no Google Cloud project |
| Default model `gpt-5.4-mini`, reasoning effort `low` | `gpt-5.5` or other larger models | Cheap and fast, enough for summaries; can be changed from `.env` (`LLM_MODEL`, `LLM_REASONING_EFFORT`) without touching the nodes |
| `call_llm` raises `LLMError` if the response is incomplete or empty | Returning partial text | This way PocketFlow's retries (`max_retries`) actually kick in |

## 4. Problems found

- **`YouTubeTranscriptApi.get_transcript()` no longer exists** (removed in 1.0; 1.2.6 is installed). Now you create an instance and call `fetch(video_id, languages=...)`, which returns an iterable `FetchedTranscript` of snippets with `.text`, `.start`, `.duration`. For videos without the requested language: `api.list(video_id)` and then `transcript.fetch()`.
- **Very long transcripts**: the Lex Fridman podcast (#459) produces about 320,000 characters, about 80,000 tokens. In the tutorial the whole transcript goes into every call (1 + 5 for the topics): it is expensive and makes the summary less precise. Phase 4 chunking is needed.
- **`max_tokens=1024` in the tutorial**: with models that reason before answering, the reasoning uses up part of the limit and the output is easily truncated. In `call_llm` the default is `max_output_tokens=16000`.
- **Key in the wrong place**: the OpenAI key had been put in `ANTHROPIC_API_KEY` (from the old `.env.example`). Renamed to `OPENAI_API_KEY`, the variable read by `OpenAI()`.

## 5. Notes on PocketFlow (0.1)

The whole framework is in [`pocketflow/__init__.py`](https://github.com/The-Pocket/PocketFlow/blob/main/pocketflow/__init__.py). The main ideas:

**A node's cycle.** `BaseNode._run(shared)` does exactly:

```python
p = self.prep(shared)  # reads from the shared store
e = self._exec(p)  # "pure" work: LLM, network, computation
return self.post(shared, p, e)  # writes to the shared store and returns the action
```

- `prep` and `post` are the only ones that touch `shared`; `exec` only receives what `prep` passes to it. This makes `exec` easy to test and to retry.
- The value returned by `post` is the **action**. `None` means `"default"`.

**Retries.** `Node(max_retries=3, wait=10)`: `_exec` calls `exec` again until it succeeds; after the last failed attempt it calls `exec_fallback(prep_res, exc)`, which re-raises the exception by default. The current attempt number is in `self.cur_retry`. Only `exec` is retried, not `prep` or `post`.

**Connecting nodes.**

- `a >> b` is the same as `a.next(b, "default")`.
- `a - "action" >> b` connects `b` only when `a.post` returns `"action"`.
- Successors live in a `{action: node}` dictionary: if the returned action is not there, the flow ends (with a warning if the node had other successors).

**Flow.** A `Flow` is itself a node: its `_orch` starts from `start_node`, runs the node, reads the action and moves to the successor, as long as there is one. Each node is **copied** (`copy.copy`) before running, so attributes set on `self` during execution do not survive from one run to the next. Since a Flow is a node, flows can be nested inside flows.

**Shared store and params.** `shared` is a dictionary shared by all nodes: it is the system's data contract (in Phase 2 it must be documented key by key). `params` are per-node parameters passed by the parent Flow; they are mostly useful for `BatchFlow`.

**Batch.**

- `BatchNode`: `prep` returns a list; `exec` is called once per item (each with its own retries); `post` receives the list of results. It is the "Map" part of the Map-Reduce we will use for the transcript chunks.
- `BatchFlow`: `prep` returns a list of `params` dictionaries; the whole sub-flow runs once for each.

**Async.** `AsyncNode` uses `prep_async`/`exec_async`/`post_async` and must run inside an `AsyncFlow`. `AsyncParallelBatchNode` launches the `exec_async` of all items with `asyncio.gather`: it is what we will need to summarize chunks in parallel (Phase 4.2).

**The tutorial in one line.** `ProcessYouTubeURL >> ExtractTopicsAndQuestions >> ProcessContent (BatchNode, one item per topic) >> GenerateHTML`, all with `max_retries=2, wait=10`; the LLM's YAML output is extracted from the ```` ```yaml ```` block and loaded with `yaml.safe_load`.

### What I learned

_Draft to review and rewrite in your own words._

- A PocketFlow node separates reading (`prep`), work (`exec`) and writing (`post`). Keeping `exec` without access to the shared store makes it testable on its own and safe to retry.
- Flow control does not live in the Flow but in the nodes: `post` chooses the branch by returning an action. An unexpected branch ends the flow without errors, so it is worth covering all actions with tests.
- Retries only apply to `exec`. For them to work, the functions called by `exec` must raise an exception when they fail, not return an "error" value: that is why `call_llm` raises `LLMError`.
- The tutorial sends the whole transcript in every LLM call. That is fine for 15-20 minute videos (about 25 seconds and 6 calls per video), not for a 3-hour podcast: Map-Reduce with `BatchNode` is needed.
- Libraries that use external services change fast (`youtube-transcript-api` 1.0 broke the tutorial): versions pinned in the lockfile and an isolated utility limit the damage.

## 6. How to try it

```bash
uv sync
cp .env.example .env                                       # then set OPENAI_API_KEY
uv run pytest                                              # 5 tests of exercise 0.3
uv run python experiments/branching_flow.py "https://youtu.be/dQw4w9WgXcQ"
uv run python experiments/branching_flow.py "not-a-url"    # "invalid" branch
uv run python -m app.utils.call_llm                        # 0.5: test call

# 0.2: tutorial with the Phase 0 changes
git clone https://github.com/The-Pocket/PocketFlow-Tutorial-Youtube-Made-Simple reference/tutorial
git -C reference/tutorial apply ../../experiments/tutorial-phase0.patch
cd reference/tutorial
uv run --project ../.. python utils/youtube_processor.py "https://www.youtube.com/watch?v=kCc8FmEb1nY"
uv run --project ../.. python main.py --url "https://www.youtube.com/watch?v=aircAruvnKk"   # creates output.html
```

YouTube utility (0.2), metadata and transcript only:

| Video | Language | Transcript characters |
| --- | --- | --- |
| Lex Fridman Podcast #459 (DeepSeek, China, OpenAI...) | en | 320,843 |
| Andrej Karpathy, "Let's build GPT: from scratch" | en | 110,755 |
| 3Blue1Brown, "But what is a neural network?" | en | 18,430 |
| Simon Sinek, "How Great Leaders Inspire Action" (TED) | en | 16,778 |
| Rick Astley, "Never Gonna Give You Up" | en | 2,089 |

Full tutorial flow with `gpt-5.4-mini` (5 topics and 15 questions per video, HTML generated without errors):

| Video | Total time |
| --- | --- |
| Rick Astley, "Never Gonna Give You Up" | 26 s |
| 3Blue1Brown, "But what is a neural network?" | 24 s |
| Simon Sinek, "How Great Leaders Inspire Action" | 28 s |
