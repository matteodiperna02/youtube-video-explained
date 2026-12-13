# YouTube-video-explained

Turn any YouTube video into a clear, structured report: preview, title, description and full summary. Built step by step with PocketFlow (LLM workflows), Python, MySQL and FastAPI. Users keep a history of analyzed videos. The repo documents every phase, from analysis to deploy.

> Status: **Phase 2 done** (system design: [design doc](docs/design.md), [architecture](docs/architecture.md)). Next: Phase 3, core backend (CLI).

## Phases

Each phase has a page in [`docs/phases/`](docs/phases/) and a git tag. The full plan is in [`docs/complete-roadmap.md`](docs/complete-roadmap.md).

| # | Phase | Status | Docs |
| --- | --- | --- | --- |
| 0 | Setup and PocketFlow study | Done | [00-setup](docs/phases/00-setup.md) |
| 1 | Requirements analysis | Done | [01-analisi](docs/phases/01-analisi.md) |
| 2 | System design | Done | [02-design](docs/phases/02-design.md) |
| 3 | Core backend (CLI) | To do | |
| 4 | Summary quality and Map-Reduce | To do | |
| 5 | MySQL, accounts and history | To do | |
| 6 | Web API (FastAPI) | To do | |
| 7 | Web frontend | To do | |
| 8 | Tests and CI | To do | |
| 9 | Deploy | To do | |
| 10 | Final docs and release | To do | |

## Quick start

Requires [uv](https://docs.astral.sh/uv/) (it installs Python 3.12 for you).

```bash
uv sync                      # create .venv and install dependencies
cp .env.example .env         # then set OPENAI_API_KEY
uv run pytest                # run the tests
uv run python -m app.utils.call_llm                       # test LLM call
uv run python experiments/branching_flow.py <youtube-url>  # PocketFlow exercise
```

## Repository layout

```
app/
  core/         PocketFlow nodes and flows
  utils/        call_llm, YouTube, chunking, rendering
  db/ cli/ web/ (later phases)
experiments/    small learning exercises
tests/
docs/           roadmap, design doc, one page per phase
```

## License

[MIT](LICENSE)
