# Phase 7: Web frontend and UX

**Status: implemented and tested.** The exit criterion passes end to end with fake YouTube and LLM, on SQLite and on the MySQL of Docker Compose, and the real server was walked through with `curl` on the sample data (sign-up, analysis from the cache, history). A visual check in a browser and a new real video are left to the author (section 6). Git tag: `v0.7`.

## 1. Goal

Give the app a face: a new user signs up, analyzes a video and finds it in the history without instructions. The pages are rendered on the server with Jinja2 and Pico.css. They call the same services as the API and the CLI, so no logic is duplicated, and they work without JavaScript. HTMX only adds the live parts: the job status and the history search.

## 2. Checklist

- [x] 7.1 Wireframes of the pages (section 2.1): landing, login/sign-up, home with the URL field, job progress, report, history.
- [x] 7.2 Responsive base layout ([templates/base.html](../../app/web/templates/base.html)):
  - Pico.css 2.1.1 and HTMX 2.0.11 vendored in [app/web/static/vendor/](../../app/web/static/vendor/) (no CDN at runtime, pinned versions and checksums);
  - navigation that changes with the login, a skip link, a footer that reminds the user that summaries are written by an AI model;
  - light and dark theme from the system setting (`color-scheme`, Pico variables);
  - small additions in [app.css](../../app/web/static/app.css); lists and player adapt to small screens.
- [x] 7.3 Report page ([report.html](../../app/web/templates/report.html)):
  - title, channel, duration, link to YouTube;
  - thumbnail with a play button: YouTube's player (and its cookies) loads only when the user clicks it;
  - notices for auto-generated subtitles and little speech; description in a `<details>` element (*not available* in oEmbed mode);
  - overview, key points, sections with timestamps, conclusions, with the labels in the summary language and `lang` set on the article;
  - every timestamp is a link to that second on YouTube (RF-7); with JavaScript it starts the embedded player there.
- [x] 7.4 Progress and errors ([job.html](../../app/web/templates/job.html), [_job_status.html](../../app/web/templates/_job_status.html)):
  - after "Analyze", a cached video opens its report at once; a new one goes to a job page;
  - HTMX polls the status every 2 seconds. The server answers `204` while nothing changes, a new fragment when the status changes, and `HX-Redirect` to the report when it is done;
  - without JavaScript the page reloads itself every 3 seconds (`<noscript>` meta refresh);
  - a failed job shows the message in the language of the analysis and a "Try again" button; form errors (wrong link, daily limit) stay on the form, with the text kept and the field marked.
- [x] 7.5 History ([history.html](../../app/web/templates/history.html)):
  - list with thumbnail, title, channel, duration, language and date (shown in the visitor's time zone);
  - search by title: a normal GET form, updated while typing with HTMX (300 ms delay, address bar updated);
  - opening a saved report costs nothing; removal from the report page, with a confirmation.
- [x] 7.6 UX polish:
  - empty states (no videos yet, no search results), welcome message after sign-up, counter of new analyses left today;
  - loading: busy buttons that cannot be clicked twice, progress bar on the job page;
  - accessibility: a label for every field (checked by a test), `aria-invalid` and `role="alert"` on errors, `aria-live` on the job status and the search results, skip link, keyboard-reachable controls only (links, buttons, `<details>`), visible focus, Pico's contrast in both themes, reduced motion respected;
  - copy the summary as Markdown (button shown only when the clipboard is available), download `.md` and JSON;
  - "Summary in English" / "Riassunto in italiano" on the report: the other language in one click.

### 2.1 Wireframes

Desktop layout; on a phone the columns stack and thumbnails shrink.

**Landing (not logged in)**

```text
+--------------------------------------------------------------+
| ▶ YouTube video explained                  Log in  [Sign up] |
+--------------------------------------------------------------+
|           Understand a YouTube video in a minute             |
|   Paste a link and get a clear report: overview, key points, |
|          sections with timestamps and conclusions.           |
|       [Create a free account]   [Log in]                     |
|                                                              |
|  (1) Paste a link   (2) Wait a few seconds   (3) Read, keep  |
+--------------------------------------------------------------+
```

**Sign up / Log in**

```text
+--------------------------------------------------------------+
| ▶ YouTube video explained                  Log in  [Sign up] |
+--------------------------------------------------------------+
|              +------------------------------+                |
|              | Create your account          |                |
|              | ! error message (if any)     |                |
|              | Email     [_______________]  |                |
|              | Password  [_______________]  |                |
|              |   At least 8 characters.     |                |
|              | Repeat    [_______________]  |                |
|              | [ Create account ]           |                |
|              | Already have an account?     |                |
|              +------------------------------+                |
+--------------------------------------------------------------+
```

**Home (logged in)**

```text
+--------------------------------------------------------------+
| ▶ YouTube video explained       Analyze  History  [Log out] |
+--------------------------------------------------------------+
| Analyze a video                                              |
| YouTube link [https://www.youtube.com/watch?v=…___________]  |
|   ! The link does not look like a YouTube video. (if any)    |
| Summary language  (•) Italiano  ( ) English                  |
| [ Analyze ]   18 of 20 new analyses left in the next 24 h.   |
|                                                              |
| Recent videos                                                |
| [thumb] Title of the video                                   |
|         Channel · 18:40 · IT · 15 Dec 2026, 21:08            |
| [thumb] ...                                                  |
| All your videos →                                            |
+--------------------------------------------------------------+
```

**Job progress**

```text
+--------------------------------------------------------------+
| Analyzing your video                                         |
| [thumb] youtube.com/watch?v=…   Summary in Italiano          |
| [=========>                    ] (indeterminate)             |
| Reading the transcript and writing the summary…              |
| Usually 10-60 s. You can leave: it will be in your history.  |
|   → when done: the report page opens by itself               |
|   → on error: message + [Try again] [Analyze another video]  |
+--------------------------------------------------------------+
```

**Report**

```text
+--------------------------------------------------------------+
| Title of the video                                           |
| Channel · 18:40 · Watch on YouTube                           |
| +----------------------------------------------------------+ |
| |                 thumbnail   [ ▶ ]                        | |
| +----------------------------------------------------------+ |
| ! Auto-generated subtitles: there may be inaccuracies.       |
| ▸ Description                                                |
| Overview      3-5 sentences                                  |
| Key points    • … • …                                        |
| Sections      0:00 First topic …                             |
|               4:30 Second topic …   (timestamps → player)    |
| Conclusions   …                                              |
| Generated with gpt-5.4-mini · prompt v2 · 2026-12-15         |
| [Copy summary] [Download .md] [JSON] [Summary in English]    |
| [Remove from history]                                        |
+--------------------------------------------------------------+
```

**History**

```text
+--------------------------------------------------------------+
| Your videos                                                  |
| [Search by title______________________] [Search]             |
| 3 videos.                                                    |
| [thumb] Title · Channel · 18:40 · IT · date                  |
| [thumb] ...                                                  |
|   (empty: "You have not analyzed any video yet."             |
|    [Analyze your first video])                               |
+--------------------------------------------------------------+
```

## 3. Decisions made

| Decision | Alternatives discarded | Why |
| --- | --- | --- |
| Pages rendered on the server, calling the services directly ([routes/pages.py](../../app/web/routes/pages.py)) | pages calling the JSON API from JavaScript; a JavaScript framework | Same services as the API, no build step, works without JavaScript. The JSON API stays for other clients (`/docs`) |
| Forms as POST + redirect (303) | HTMX for every form | Back button, reload and bookmarks behave as expected, and the pages work without JavaScript. HTMX is used only where it adds something: polling and live search |
| Job polling: `204` while the status does not change, `HX-Redirect` when done | HTMX swapping the same fragment every 2 seconds | Nothing to redraw, and screen readers do not hear the same status at every poll |
| CSRF token in a hidden form field, same double-submit cookie as the API | a separate mechanism for the pages | One mechanism, one check; HTMX sends the token in the header from a `<meta>` tag |
| Pico.css and HTMX vendored in `app/web/static/vendor` | CDN links | No third party at runtime (privacy, availability, future CSP), pinned versions with checksums |
| Thumbnail first, player on click | `<iframe>` loaded with the page | A YouTube iframe loads megabytes and third-party cookies before the user wants the video. Timestamps still start the player at the right second |
| English interface; the report keeps the labels of its language; error messages in the language of the analysis | a full Italian/English interface | The repo and the API are in English; a translated interface doubles every string. The summary itself is in the language the user chose. Can be added later with the same `LABELS` approach |
| Dates rendered in UTC by the server, converted to local time by JavaScript (`<time datetime>`) | the server guessing the time zone | The server does not know the visitor's time zone; without JavaScript the UTC date is still correct and labelled |
| Report actions: copy and download Markdown, download JSON, other language, remove | only "export" | Markdown is the format people paste into notes; the canonical JSON is useful to developers. The other-language button turns RF-4 into one click, and it is free if the report is in the cache |
| `next` after login only to paths of this site | redirect to any `next` | Otherwise a link like `/login?next=https://evil.example` would send users to another site after a real login (open redirect) |
| Counter of new analyses left on the home page | showing the limit only when reached | The user knows the rule before hitting it; cached videos are explicitly free |
| `/` is now the landing or the home page; the API docs move to the footer link `/docs` | keeping `/` → `/docs` | The site has pages now |

## 4. Problems found

- **zsh and URLs with `?`.** In the manual `curl` check, unquoted URLs with `?` were expanded by the shell (`no matches found`). Not a bug of the app: the commands were repeated with quotes.
- **No browser for a visual check.** Chrome is not installed and Playwright would download about 150 MB of Chromium. The pages were checked through their HTML (tests and `curl`); the visual check is left to the author.
- **Timestamps in the test.** The first version of the exit-criterion test expected a section at 2:05; the flow snaps timestamps to the nearest 30-second marker (Phase 3), so it is 2:00. The test was wrong, not the page.
- **A `sed` with `#` as delimiter** cut a `# comment` in a test file. Fixed by hand.

## 5. What I learned

_Draft to review and rewrite in your own words._

- Server-rendered pages over the same services cost little: the page routes are thin, like the API routes. The service layer has now been reused three times (CLI, API, pages).
- Progressive enhancement keeps decisions honest: if a page must work without JavaScript, forms, redirects and links must be right first. HTMX then adds the live parts with a few attributes.
- Polling has an accessibility side: redrawing the same status every 2 seconds is noise for a screen reader. Answering `204` when nothing changes fixes it and saves work too.
- Small details decide whether a page needs instructions: a welcome message after sign-up, the text kept after an error, a counter of the analyses left, an empty state with the next step.
- Third parties in a page (a YouTube iframe, a CDN) have a cost in privacy and speed; a thumbnail facade and vendored files avoid it.

## 6. How to try it

```bash
docker compose up -d db
uv run alembic upgrade head
uv run pytest                      # 232 tests; 44 runs for the pages, on SQLite and MySQL
uv run uvicorn app.web.main:create_app --factory --reload
# open http://127.0.0.1:8000/ : sign up, paste a link, wait, open History
```

Without network or budget, on the sample data (everything from the cache):

```bash
uv run python experiments/sample_db.py seed
set -a; . ./.env; set +a
DATABASE_URL="$TEST_DATABASE_URL" uv run uvicorn app.web.main:create_app --factory --port 8765
# http://127.0.0.1:8765/ : sign up with a new email, analyze https://youtu.be/aircAruvnKk (Italian)
# or log in as alice@example.com / sample-password to see a full history
```

**Checks already done**

| Check | Result |
| --- | --- |
| `pytest`, 232 tests (44 new: 18 test functions, some with several cases, on SQLite and MySQL) | All green in about 9 s, thread warnings as errors |
| Exit criterion in a test: landing → sign up → analyze → job → report → history, following only links and redirects | Passes; 1 transcript request and 1 LLM call (fakes) |
| Labels: every visible field on login, sign-up, home and history has a label | Checked by a test with an HTML parser |
| Real server (uvicorn) on `yve_test`, with `curl` | Landing; sign-up of a new user → welcome and "20 of 20 new analyses left"; analysis of a cached video → report at once (303); report with 3 sections and Italian labels; history and live search fragment; download `.md` with file name; Vimeo link → 422 with message; POST without CSRF token → 403; unknown page → HTML 404; static files 200; logout → history redirects to login; job left by a stopped server → "Analysis failed" with the Italian message and "Try again" |
| Calls to YouTube or OpenAI | None in this phase |

**Still to do (author)**

- Visual check in the browser (desktop and phone width, light and dark theme), with the keyboard only (Tab, Enter, Space) and, if possible, a screen reader (VoiceOver: Cmd+F5).
- With YouTube unblocked: the exit criterion with a real video, as a new user, without reading these instructions.
