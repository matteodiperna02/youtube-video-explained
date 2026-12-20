# Phase 8: Tests and CI

**Status: implemented and tested locally.** 346 backend tests and 1 browser test, 95 frontend tests, all green; coverage 97% on the backend and 91% (lines) on the frontend. The GitHub Actions workflow is checked with `actionlint`; its first run on GitHub happens with the push of this phase. No paid call: OpenAI and YouTube are always replaced by fakes or recorded answers.

## 1. Goal

Make every change safe to merge: the whole app is tested without network and without spending, the coverage is measured and has a floor, formatting and lint run before each commit, and GitHub checks every push and pull request on SQLite **and** MySQL.

Exit criterion of the [roadmap](complete-roadmap.md): green CI, core coverage above 70%. The floor is set at 90% (backend) because the code was already well above it.

## 2. Checklist

- [x] 8.1 Unit tests of the utilities and of the nodes, with simulated LLM and YouTube. Already wide since Phase 3; added [test_youtube.py](../../backend/tests/test_youtube.py) (23 tests): oEmbed metadata (success, defaults, 401/403 with minimal metadata, 404/400/429/503/network errors, unexpected status), transcript download with fake tracks, every transcript exception mapped to its code and "retryable" flag, file stores round trip.
- [x] 8.2 Integration tests with recorded LLM answers: [test_openai_integration.py](../../backend/tests/test_openai_integration.py) (20 tests). The **real** `openai` SDK client (sync and async) talks to an `httpx.MockTransport` that replays Responses API bodies; the summary is a real answer of the app saved in [tests/fixtures/openai/](../../backend/tests/fixtures/openai/). It checks the request sent (model, schema, effort, token limit), the parsing, timestamps snapped to the sections, tokens and cost in the report and in `llm_calls`, the Map-Reduce path through the async client, and every failure: HTTP 500 and 429, truncated answer, invalid JSON, refusal, empty text.
- [x] 8.3 Database tests on a test MySQL. They already ran on SQLite and, with `TEST_DATABASE_URL`, on MySQL `yve_test`. New: `REQUIRE_MYSQL=1` turns a missing or unreachable MySQL into a failure instead of a skip, so CI cannot pass by skipping them.
- [x] 8.4 API tests and an end-to-end browser test. The API tests (FastAPI client) were already there. New [test_e2e.py](../../backend/tests/test_e2e.py) (marker `e2e`, Playwright Chromium): the built frontend served by the real app (Uvicorn on a free port, SQLite file, fake YouTube and LLM). Sign-up → paste a link → Italian → Analyze → report with title, summary and a timestamp link → PDF download (`%PDF`) → same video again opens the same report (cache) → History → Log out → landing page, and `/history` sends to the login.
- [x] 8.5 Quality tools:
  - coverage measured with `pytest-cov` (floor 90%, `fail_under`) and `@vitest/coverage-v8` (floors: statements 85, branches 75, functions 80, lines 85); generated code and shadcn components are left out;
  - [.pre-commit-config.yaml](../../.pre-commit-config.yaml): merge conflicts, YAML/TOML, private keys, files over 1 MB, end of file and trailing spaces, Ruff (check with fixes, format) on `backend/`, Prettier and oxlint on `frontend/`;
  - [.github/workflows/ci.yml](../../.github/workflows/ci.yml): three jobs on every push to `main`, every pull request and by hand.

## 3. The CI workflow

| Job | Steps |
| --- | --- |
| `backend` | MySQL 8.4 service (`yve_test`, application user); `uv sync --locked`; `ruff check` and `ruff format --check`; `alembic upgrade head` and `alembic check` on MySQL; `pytest --cov` on SQLite and MySQL (`REQUIRE_MYSQL=1`); `coverage.xml` uploaded as an artifact |
| `frontend` | Node from `.nvmrc`; `npm ci`; typecheck, oxlint, Prettier check, Vitest with coverage floors, build |
| `e2e` | Frontend build; `uv sync --group e2e`; Playwright Chromium; `pytest -m e2e` |

A new push on the same branch cancels the run still going. The workflow only reads the repository (`permissions: contents: read`).

## 4. Coverage

| Part | Before | After |
| --- | --- | --- |
| Backend (`app/`) | not measured | **97.4%** (3535 statements, 91 missed) |
| Frontend (`src/`) | not measured | statements 90.9%, branches 81.0%, functions 88.9%, lines 91.8% |

Frontend tests added to pass the branch floor: unknown address ("Page not found") and a broken API answer ("Something went wrong") in `errors.test.tsx`; in `analytics.test.tsx` the months chart past 92 days, an error then "Try again", and the empty period.

## 5. Bugs found by the new tests

The first two are in [call_llm.py](../../backend/app/utils/call_llm.py) and concern the real cost of an analysis; the third showed up when the frontend tests ran slower with coverage.

1. **A truncated or invalid structured answer lost its tokens and cost.** The SDK's `responses.parse` validates the JSON before returning, so a cut answer (`max_output_tokens` reached) raised a pydantic error first: the call was logged as `api_error` with 0 tokens, although OpenAI billed it. Now the call goes through `with_raw_response`: if the parsing fails, the raw body is read, the call is logged as `incomplete` or `rejected` with its tokens and cost, and the node retries as before.
2. **An API error made the cost of the whole run unknown.** Calls with no answer were saved with `cost_usd = NULL`, and the sum of the run became `NULL`. A call that got no answer costs 0; `NULL` is now only for a model with no known price.
3. **Logout from a private page could land on `/login?next=…` instead of the landing page.** The navigation to `/` was done, but React had not drawn the new page yet when `me` became `null`, so the private page still on screen ran its guard and redirected to the login. It happened about once in two runs with coverage on. Now [useLogout](../../frontend/src/api/queries.ts) navigates with `flushSync` (the private page is gone at once) and only then ends the session; `RouterProvider` comes from `react-router/dom`, which provides `flushSync`. Eight runs in a row green.

## 6. How to run

```bash
cd backend
uv run pytest --cov                     # tests + coverage (floor 90%)
cd ../frontend && npm run build && cd ../backend
uv run --group e2e playwright install chromium   # once
uv run --group e2e pytest -m e2e        # browser test on frontend/dist

cd frontend
npm run test:coverage                   # Vitest + coverage floors; HTML report in coverage/

uvx pre-commit install                  # from the repo root: hooks before every commit
uvx pre-commit run --all-files
```

## 7. Decisions

- **The browser test is in pytest, not in a Node test runner.** It starts the real FastAPI app in the same process with the same fakes as the other tests, so it needs no running backend, no MySQL and no mock of the API: it tests the real contract between frontend and backend. It is excluded from the default run (`addopts = "-m 'not e2e'"`) because it needs `frontend/dist` and a browser.
- **Recorded answers instead of a live call.** The fixture is a real answer of the app; only the envelope around the text was rebuilt (see its README). The live check stays with the author, by choice (small API budget).
- **No coverage gate on Codecov or similar:** the floor lives in the repository, so it is the same locally and in CI.

## 8. Left to the author

- [ ] After the push: the three jobs green on GitHub (Actions tab).
- [ ] `uvx pre-commit install` in your clone, so the hooks run before each commit.
