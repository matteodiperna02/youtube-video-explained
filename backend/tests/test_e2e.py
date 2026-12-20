"""End to end (Phase 8.4): a real browser on the real app, frontend and backend together.

The FastAPI app serves the built frontend (`frontend/dist`) on a real port, with a
SQLite file database; only YouTube and OpenAI are fakes (no network, no cost).
Playwright drives Chromium through the main path: sign up, analyze, read the report,
download the PDF, the same video again from the cache, history, log out.

Not part of the default run (marker `e2e`). To run it:

    cd frontend && npm run build
    cd backend && uv sync --group e2e && uv run playwright install chromium
    uv run pytest -m e2e
"""

import re
import socket
import threading
import time
from pathlib import Path

import pytest
import uvicorn
from sqlalchemy import create_engine

from app.config import Settings
from app.db.database import make_session_factory
from app.db.models import Base
from app.services.backend import sql_backend
from app.web.main import create_app
from tests.conftest import VIDEO_ID

pytestmark = pytest.mark.e2e

DIST = Path(__file__).resolve().parents[2] / "frontend" / "dist"
URL = f"https://www.youtube.com/watch?v={VIDEO_ID}"
PASSWORD = "correct horse battery"


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


@pytest.fixture
def app_url(tmp_path, fake_youtube, fake_llm):
    if not (DIST / "index.html").exists():
        pytest.skip("build the frontend first: cd frontend && npm run build")
    fake_youtube()
    fake_llm()
    engine = create_engine(
        f"sqlite:///{tmp_path / 'e2e.db'}",
        connect_args={"check_same_thread": False, "timeout": 30},
    )
    Base.metadata.create_all(engine)
    settings = Settings(
        llm_model="gpt-5.4-mini",
        llm_reasoning_effort="low",
        youtube_api_key=None,
        max_video_seconds=3 * 3600,
        data_dir=tmp_path,
        frontend_dist=DIST,
    )
    app = create_app(settings, sql_backend(make_session_factory(engine)))
    port = free_port()
    server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning"))
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    deadline = time.monotonic() + 15
    while not server.started:
        assert time.monotonic() < deadline, "the server did not start"
        time.sleep(0.05)
    yield f"http://127.0.0.1:{port}"
    server.should_exit = True
    thread.join(timeout=10)
    engine.dispose()


@pytest.fixture
def page(app_url):
    sync_api = pytest.importorskip("playwright.sync_api", reason="uv sync --group e2e")
    with sync_api.sync_playwright() as p:
        browser = p.chromium.launch()
        context = browser.new_context(viewport={"width": 1280, "height": 800}, locale="en-US")
        context.add_init_script("localStorage.setItem('yve.lang', 'en')")
        page = context.new_page()
        page.set_default_timeout(10_000)
        yield page
        browser.close()


def test_sign_up_analyze_read_download_and_log_out(app_url, page):
    from playwright.sync_api import expect

    # Landing page, then sign up
    page.goto(app_url + "/")
    expect(
        page.get_by_role("heading", name=re.compile("Understand a YouTube video"))
    ).to_be_visible()
    page.get_by_role("link", name="Sign up").first.click()
    page.get_by_label("Email").fill("e2e@example.com")
    page.get_by_label("Password", exact=True).fill(PASSWORD)
    page.get_by_label("Repeat the password").fill(PASSWORD)
    page.get_by_role("button", name="Create account").click()

    # Home: paste a link, choose Italian, analyze
    expect(page.get_by_role("heading", name="Analyze a video")).to_be_visible()
    page.locator("section[aria-labelledby=analyze-title] input").first.fill(URL)
    expect(page.get_by_text("YouTube video recognized")).to_be_visible()
    page.locator("label", has_text="Italiano").first.click()
    page.get_by_role("button", name="Analyze", exact=True).click()

    # The job runs in the background; the report opens by itself
    page.wait_for_url(re.compile(r"/reports/\d+$"))
    report_id = page.url.rsplit("/", 1)[1]
    expect(page.get_by_role("heading", name="Test video", level=1)).to_be_visible()
    expect(page.get_by_text("Il video spiega un argomento con esempi concreti.")).to_be_visible()
    # The section timestamps play the video (labels in the language of the report)
    expect(page.get_by_role("link", name="2:00: riproduci da qui")).to_be_visible()

    # Download menu, and the PDF it links to (with the session cookie of the browser)
    page.get_by_role("button", name="Download").click()
    pdf_link = page.get_by_role("menuitem", name="PDF")
    expect(pdf_link).to_be_visible()
    page.keyboard.press("Escape")
    pdf = page.request.get(f"{app_url}/api/history/{report_id}?format=pdf")
    assert pdf.ok and pdf.headers["content-type"] == "application/pdf"
    assert pdf.body().startswith(b"%PDF")

    # The same video again: straight from the cache, no job page
    page.goto(app_url + "/")
    page.locator("section[aria-labelledby=analyze-title] input").first.fill(URL)
    page.locator("label", has_text="Italiano").first.click()
    page.get_by_role("button", name="Analyze", exact=True).click()
    page.wait_for_url(re.compile(rf"/reports/{report_id}$"))

    # History and sidebar list the video once
    page.get_by_role("link", name="History").click()
    expect(page.get_by_role("heading", name="Your videos")).to_be_visible()
    expect(page.get_by_text("1 video.")).to_be_visible()

    # Log out: back to the landing page; private pages ask for the login
    page.get_by_role("button", name="Account menu").click()
    page.get_by_role("menuitem", name="Log out").click()
    expect(
        page.get_by_role("heading", name=re.compile("Understand a YouTube video"))
    ).to_be_visible()
    page.goto(app_url + "/history")
    page.wait_for_url(re.compile(r"/login"))
