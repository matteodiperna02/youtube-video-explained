"""Web pages (Phase 7) end to end, with fake YouTube and LLM and the `db` database.

The first test is the Phase 7 exit criterion: a new visitor signs up, analyzes a
video and finds it in the history, following only links and forms of the pages.
"""

import json
import re
from html.parser import HTMLParser

import pytest
from fastapi.testclient import TestClient

from app.core.errors import AnalysisError
from app.services.backend import sql_backend
from app.web.main import create_app
from tests.conftest import VIDEO_ID, make_transcript
from tests.test_api import make_settings

PASSWORD = "correct horse battery"
URL = f"https://youtu.be/{VIDEO_ID}"


@pytest.fixture
def make_site(db, tmp_path):
    """make_site(**settings) → a browser-like TestClient (cookies, no auto redirects)."""
    clients = []

    def make(**kw):
        app = create_app(make_settings(tmp_path, **kw), sql_backend(db))
        client = TestClient(app, follow_redirects=False)
        client.__enter__()
        clients.append(client)
        return client

    yield make
    for c in clients:
        c.__exit__(None, None, None)


@pytest.fixture
def site(make_site):
    return make_site()


def csrf(client) -> str:
    if "csrftoken" not in client.cookies:
        client.get("/login")  # any page gives the cookie
    return client.cookies["csrftoken"]


def post(client, path, **data):
    return client.post(path, data={"csrf_token": csrf(client), **data})


def sign_up(client, email="ada@example.com"):
    r = post(client, "/register", email=email, password=PASSWORD, password_confirm=PASSWORD)
    assert r.status_code == 303, r.text
    return r


def analyze(client, url=URL, language="it"):
    return post(client, "/analyze", url=url, language=language)


def follow(client, response):
    assert response.status_code == 303, response.text
    return client.get(response.headers["location"])


def links(html: str) -> set[str]:
    return set(re.findall(r'href="([^"]+)"', html))


# --- Exit criterion -------------------------------------------------------------


def test_new_user_signs_up_analyzes_and_finds_the_video(site, fake_youtube, fake_llm):
    yt = fake_youtube()
    llm = fake_llm()

    landing = site.get("/")
    assert landing.status_code == 200
    assert "/register" in links(landing.text)

    form = site.get("/register")
    assert 'action="/register"' in form.text
    home = follow(site, sign_up(site))
    assert "Your account is ready" in home.text
    assert 'action="/analyze"' in home.text

    job_page = analyze(site)
    assert job_page.status_code == 303
    assert job_page.headers["location"].startswith("/jobs/")
    report_redirect = site.get(job_page.headers["location"])  # the job already ran
    assert report_redirect.status_code == 303
    report_url = report_redirect.headers["location"]
    assert re.fullmatch(r"/reports/\d+", report_url)

    report = site.get(report_url)
    assert report.status_code == 200
    assert "<h1>Test video</h1>" in report.text
    assert "Il video spiega un argomento" in report.text  # tldr of the fake summary
    assert f"{VIDEO_ID}&amp;t=120s" in report.text  # clickable timestamp (RF-7), snapped
    assert 'data-start="120"' in report.text
    assert "data-play" in report.text  # thumbnail that loads the player

    history = site.get("/history")
    assert report_url in links(history.text)
    assert "Test video" in history.text
    assert (yt.transcript_calls, llm.calls) == (1, 1)


# --- Analysis and job progress ---------------------------------------------------


def test_job_page_polls_until_done(site, fake_youtube, fake_llm):
    fake_youtube()
    fake_llm()
    sign_up(site)
    ctx = site.app.state.ctx
    user_id = ctx.accounts.current_user(site.cookies["session"]).id
    job = ctx.jobs.submit(user_id, URL, "en").job  # created, not started yet

    page = site.get(f"/jobs/{job.id}")
    assert page.status_code == 200
    assert f'hx-get="/jobs/{job.id}/status?seen=queued"' in page.text
    assert 'hx-trigger="every 2s"' in page.text
    assert '<meta http-equiv="refresh"' in page.text  # fallback without JavaScript
    assert "Summary in English" in page.text

    htmx = {"HX-Request": "true"}
    unchanged = site.get(f"/jobs/{job.id}/status?seen=queued", headers=htmx)
    assert unchanged.status_code == 204  # nothing to swap

    ctx.jobs.run(job.id)
    done = site.get(f"/jobs/{job.id}/status?seen=queued", headers=htmx)
    assert done.status_code == 200
    assert re.fullmatch(r"/reports/\d+", done.headers["HX-Redirect"])
    plain = site.get(f"/jobs/{job.id}/status")
    assert plain.status_code == 303


def test_failed_job_shows_the_message_and_a_retry(site, fake_youtube, fake_llm):
    fake_youtube(transcript_error=AnalysisError("youtube_blocked"))
    fake_llm()
    sign_up(site)
    page = follow(site, analyze(site, language="it"))
    assert page.status_code == 200
    assert "Analysis failed" in page.text
    assert "YouTube non risponde in questo momento" in page.text
    assert "Try again" in page.text
    assert "hx-trigger" not in page.text  # polling stops
    assert "http-equiv" not in page.text


@pytest.mark.parametrize(
    ("url", "message"),
    [
        ("https://vimeo.com/123", "The link does not look like a YouTube video."),
        ("https://www.youtube.com/playlist?list=PL1", "Playlists and channels are not supported"),
        ("   ", "Paste the link of a YouTube video."),
    ],
)
def test_bad_links_stay_on_the_form_with_a_message(site, fake_youtube, url, message):
    yt = fake_youtube()
    sign_up(site)
    r = analyze(site, url=url)
    assert r.status_code == 422
    assert message in r.text
    assert 'aria-invalid="true"' in r.text
    assert 'role="alert"' in r.text
    if url.strip():
        assert f'value="{url}"' in r.text  # the user does not retype it
    assert yt.transcript_calls == 0


def test_cached_video_opens_the_report_at_once(site, make_site, fake_youtube, fake_llm):
    fake_youtube()
    llm = fake_llm()
    sign_up(site)
    report_url = site.get(analyze(site).headers["location"]).headers["location"]

    other = make_site()
    sign_up(other, "bob@example.com")
    r = analyze(other)
    assert r.headers["location"] == report_url  # no job page
    assert llm.calls == 1


def test_daily_limit_message(make_site, fake_youtube, fake_llm):
    site = make_site(daily_analysis_limit=1)
    yt = fake_youtube()
    fake_llm()
    sign_up(site)
    assert "1 of 1 new analyses left" in site.get("/").text
    analyze(site)
    assert "You used your 1 new analyses" in site.get("/").text
    yt.transcript = make_transcript(video_id="aircAruvnKk")
    r = analyze(site, url="https://youtu.be/aircAruvnKk", language="en")
    assert r.status_code == 429
    assert "You reached the limit of 1 new analyses in 24 hours" in r.text


# --- Report page ----------------------------------------------------------------


def test_report_page_details_and_actions(site, fake_youtube, fake_llm):
    fake_youtube(transcript=make_transcript(is_generated=True))
    fake_llm()
    sign_up(site)
    report_url = site.get(analyze(site, language="it").headers["location"]).headers["location"]
    page = site.get(report_url).text

    assert '<article class="report" lang="it">' in page
    assert "Punti chiave" in page and "Conclusioni" in page  # labels in the summary language
    assert "Sottotitoli generati automaticamente" in page
    assert "Descrizione non disponibile" in page  # oEmbed: no description
    assert "<details>" in page
    assert "Summary in English" in page  # the other language, one click away
    assert f"{report_url}/download?format=md" in page
    assert "data-copy" in page and 'id="report-md"' in page


def test_download_markdown_and_json(site, fake_youtube, fake_llm):
    fake_youtube()
    fake_llm()
    sign_up(site)
    report_url = site.get(analyze(site).headers["location"]).headers["location"]

    md = site.get(f"{report_url}/download?format=md")
    assert md.headers["content-type"].startswith("text/markdown")
    assert md.headers["content-disposition"] == f'attachment; filename="{VIDEO_ID}_it.md"'
    assert md.text.startswith("# Test video")
    data = site.get(f"{report_url}/download?format=json")
    assert json.loads(data.text)["video"]["id"] == VIDEO_ID


def test_reports_are_private_and_forget_works(site, make_site, fake_youtube, fake_llm):
    fake_youtube()
    fake_llm()
    sign_up(site)
    report_url = site.get(analyze(site).headers["location"]).headers["location"]

    other = make_site()
    sign_up(other, "bob@example.com")
    r = other.get(report_url)
    assert r.status_code == 404 and "text/html" in r.headers["content-type"]

    gone = post(site, f"{report_url}/forget")
    assert gone.headers["location"] == "/history?removed=1"
    page = site.get("/history?removed=1").text
    assert "Removed from your history." in page
    assert "You have not analyzed any video yet." in page
    assert site.get(report_url).status_code == 404


# --- History --------------------------------------------------------------------


def test_history_search_and_live_results(site, fake_youtube, fake_llm):
    fake_youtube()
    fake_llm()
    sign_up(site)
    empty = site.get("/history").text
    assert "Analyze your first video" in empty

    analyze(site)
    assert "1 video." in site.get("/history").text
    found = site.get("/history?q=test").text
    assert "Test video" in found and "matching “test”" in found
    none = site.get("/history?q=zebra").text
    assert "No videos match “zebra”" in none

    live = site.get("/history?q=test", headers={"HX-Request": "true", "HX-Target": "results"})
    assert "Test video" in live.text
    assert "<html" not in live.text  # only the list, swapped into the page


# --- Accounts -------------------------------------------------------------------


def test_pages_need_login_and_return_after_it(site):
    for path in ("/history", "/reports/1", "/jobs/x"):
        r = site.get(path)
        assert r.status_code == 303
        assert r.headers["location"].startswith("/login?next=")

    register = post(
        site, "/register", email="ada@example.com", password=PASSWORD, password_confirm=PASSWORD
    )
    assert register.status_code == 303
    post(site, "/logout")
    r = post(site, "/login", email="ada@example.com", password=PASSWORD, next="/history")
    assert r.headers["location"] == "/history"
    assert site.get("/login").headers["location"] == "/"  # already logged in


@pytest.mark.parametrize("target", ["https://evil.example/", "//evil.example", "/\\evil.example"])
def test_login_never_redirects_to_another_site(site, target):
    sign_up(site)
    post(site, "/logout")
    r = post(site, "/login", email="ada@example.com", password=PASSWORD, next=target)
    assert r.headers["location"] == "/"


def test_login_and_register_errors(site):
    sign_up(site)
    post(site, "/logout")
    r = post(site, "/login", email="ada@example.com", password="wrong-password")
    assert r.status_code == 401
    assert "Wrong email or password." in r.text
    assert 'value="ada@example.com"' in r.text

    cases = [
        ({"password": PASSWORD, "password_confirm": "other password"}, "do not match"),
        ({"password": "short", "password_confirm": "short"}, "at least 8 characters"),
        ({"password": PASSWORD, "password_confirm": PASSWORD}, "already exists"),
    ]
    for fields, text in cases:
        r = post(site, "/register", email="ada@example.com", **fields)
        assert r.status_code == 400
        assert text in r.text


def test_logout_ends_the_session(site):
    sign_up(site)
    token = site.cookies["session"]
    assert post(site, "/logout").headers["location"] == "/"
    assert site.app.state.ctx.accounts.current_user(token) is None
    assert site.get("/history").status_code == 303


def test_forms_without_csrf_token_are_refused(site):
    r = site.post("/register", data={"email": "ada@example.com", "password": PASSWORD})
    assert r.status_code == 403
    assert r.headers["content-type"].startswith("text/html")
    assert "The form has expired" in r.text


# --- Errors, static files, accessibility ----------------------------------------


def test_unknown_pages_are_html_and_api_stays_json(site):
    page = site.get("/no-such-page")
    assert page.status_code == 404 and "Page not found" in page.text
    api = site.get("/api/no-such-endpoint")
    assert api.status_code == 404 and api.json() == {"detail": "Not Found"}


def test_static_files(site):
    for path in ("/static/app.js", "/static/app.css", "/static/vendor/htmx.min.js",
                 "/static/vendor/pico.min.css"):  # fmt: skip
        assert site.get(path).status_code == 200, path


class FormAudit(HTMLParser):
    """Collects visible form fields and the labels that name them."""

    def __init__(self):
        super().__init__()
        self.fields, self.labelled, self.in_label = [], set(), 0

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == "label":
            self.in_label += 1
            if "for" in a:
                self.labelled.add(a["for"])
        if tag in ("input", "select", "textarea") and a.get("type") != "hidden":
            if "hidden" in a:
                return
            named = self.in_label or "aria-label" in a or a.get("id") in self.labelled
            self.fields.append((a.get("name"), a.get("id"), bool(named)))

    def handle_endtag(self, tag):
        if tag == "label":
            self.in_label -= 1


def test_every_field_has_a_label_and_pages_have_landmarks(site, fake_youtube, fake_llm):
    fake_youtube()
    fake_llm()
    pages = [site.get("/login").text, site.get("/register").text]
    sign_up(site)
    analyze(site)
    pages += [site.get("/").text, site.get("/history").text]
    for html in pages:
        assert '<html lang="en"' in html
        assert 'href="#main"' in html and 'id="main"' in html
        audit = FormAudit()
        audit.feed(html)
        unlabelled = [f for f in audit.fields if not f[2] and f[1] not in audit.labelled]
        assert not unlabelled, unlabelled


def test_ui_review_details(site, fake_youtube, fake_llm):
    """UI/UX review: limit on the landing, errors next to their field, report contents."""
    fake_youtube()
    fake_llm()
    assert "Up to 20 new videos a day" in site.get("/").text

    r = post(site, "/register", email="ada@example.com", password="short", password_confirm="short")
    password_field = r.text.index('id="password"')
    error = r.text.index('id="form-error"')
    assert password_field < error < r.text.index('id="password_confirm"')  # under its field
    assert r.text.count('id="form-error"') == 1
    assert "data-reveal" in r.text  # show/hide password button, added by app.js

    sign_up(site)
    page = follow(site, analyze(site))
    if page.status_code == 303:
        page = site.get(page.headers["location"])
    html = page.text
    assert "Indice" in html and 'href="#section-1"' in html and 'id="section-1"' in html
    assert 'class="toc"' in html and 'data-confirm="Remove this video' in html
