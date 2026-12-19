"""CLI commands end to end, with fake YouTube and LLM and the `db` database.

The first test is the Phase 5 exit criterion: a user analyzes a video, finds it
in `history` and reopens it with `show` without new LLM calls.
"""

import io
import os
import stat

import pytest

from app.cli.main import SESSION_FILE, main
from app.config import Settings
from app.db.database import make_engine, make_session_factory
from app.db.stores import InMemoryReportStore, InMemoryTranscriptStore
from app.services.backend import Backend, sql_backend
from tests.conftest import VIDEO_ID

PASSWORD = "correct horse battery"
URL = f"https://youtu.be/{VIDEO_ID}"


@pytest.fixture
def cli(db, tmp_path, monkeypatch, capsys):
    """Runs `main.py <args>` and returns (exit code, stdout, stderr)."""
    monkeypatch.setattr("app.cli.main.OUTPUT_DIR", tmp_path / "output")
    settings = Settings(
        llm_model="gpt-5.4-mini",
        llm_reasoning_effort="low",
        youtube_api_key=None,
        max_video_seconds=3 * 3600,
        data_dir=tmp_path,
    )
    backend = sql_backend(db)

    def run(*args, stdin: str | None = None, backend: Backend = backend):
        if stdin is not None:
            monkeypatch.setattr("sys.stdin", io.StringIO(stdin))
        code = main(list(args), settings=settings, backend=backend)
        out, err = capsys.readouterr()
        return code, out, err

    run.settings = settings
    return run


def register_and_login(cli, email="ada@example.com"):
    assert cli("register", "--email", email, "--password-stdin", stdin=PASSWORD + "\n")[0] == 0
    assert cli("login", "--email", email, "--password-stdin", stdin=PASSWORD + "\n")[0] == 0


def test_analyze_history_show_without_new_llm_calls(cli, fake_youtube, fake_llm, tmp_path):
    yt = fake_youtube()
    llm = fake_llm()
    register_and_login(cli)

    code, out, _ = cli("analyze", "--url", URL)
    assert code == 0
    assert "Saved in the history of ada@example.com" in out

    code, out, _ = cli("history")
    assert code == 0
    assert "Test video (Test channel)" in out
    report_id = out.splitlines()[1].split()[0]

    code, out, _ = cli("show", report_id, "--format", "html", "--out", str(tmp_path / "r.html"))
    assert code == 0
    assert (tmp_path / "r.html").read_text().startswith("<!DOCTYPE html>")
    code, out, _ = cli("show", report_id, "--format", "pdf", "--out", str(tmp_path / "r.pdf"))
    assert code == 0
    assert (tmp_path / "r.pdf").read_bytes().startswith(b"%PDF-")
    assert (yt.metadata_calls, yt.transcript_calls, llm.calls) == (1, 1, 1)


def test_second_user_gets_the_cached_report_in_their_own_history(cli, fake_youtube, fake_llm):
    fake_youtube()
    llm = fake_llm()
    register_and_login(cli, "ada@example.com")
    cli("analyze", "--url", URL)

    register_and_login(cli, "bob@example.com")
    code, out, _ = cli("analyze", "--url", URL)

    assert code == 0 and "Report (cache)" in out
    assert "bob@example.com" in out
    assert llm.calls == 1
    assert "Test video" in cli("history")[1]


def test_anonymous_analyze_is_not_saved_in_a_history(cli, fake_youtube, fake_llm):
    fake_youtube()
    fake_llm()

    code, out, _ = cli("analyze", "--url", URL)

    assert code == 0
    assert "Not logged in" in out


def test_session_file_is_private_and_logout_removes_it(cli):
    register_and_login(cli)
    path = cli.settings.data_dir / SESSION_FILE
    assert stat.S_IMODE(os.stat(path).st_mode) == 0o600
    assert cli("whoami")[1].strip() == "ada@example.com"

    assert cli("logout")[0] == 0

    assert not path.exists()
    assert cli("whoami")[0] == 1


def test_commands_that_need_login(cli):
    for args in (["history"], ["show", "1"], ["forget", "1"]):
        code, _, err = cli(*args)
        assert code == 1
        assert "not logged in" in err


def test_wrong_password_and_mismatched_confirmation(cli, monkeypatch):
    register_and_login(cli)
    code, _, err = cli(
        "login", "--email", "ada@example.com", "--password-stdin", stdin="nope-nope\n"
    )
    assert (code, err.strip()) == (1, "Error: Wrong email or password.")

    answers = iter(["first password", "second password"])
    monkeypatch.setattr("getpass.getpass", lambda prompt="": next(answers))
    code, _, err = cli("register", "--email", "bob@example.com")
    assert code == 1 and "do not match" in err


def test_history_search_and_forget(cli, fake_youtube, fake_llm):
    fake_youtube()
    fake_llm()
    register_and_login(cli)
    cli("analyze", "--url", URL)
    report_id = cli("history")[1].splitlines()[1].split()[0]

    assert "No videos found" in cli("history", "--search", "cooking")[1]
    assert "Test video" in cli("history", "--search", "TEST")[1]

    assert cli("forget", report_id)[0] == 0
    assert "Your history is empty" in cli("history")[1]
    code, _, err = cli("show", report_id)
    assert code == 1 and "No report with id" in err


def test_accounts_without_database(cli):
    files = Backend(InMemoryReportStore(), InMemoryTranscriptStore())

    code, _, err = cli("login", "--email", "ada@example.com", backend=files)

    assert code == 1 and "need MySQL" in err


def test_database_down_fails_before_any_llm_call(cli, fake_youtube, fake_llm):
    llm = fake_llm()
    fake_youtube()
    # Nothing listens on port 1: the connection is refused at once.
    down = sql_backend(make_session_factory(make_engine("mysql+pymysql://u:p@127.0.0.1:1/x")))

    code, _, err = cli("analyze", "--url", URL, backend=down)

    assert code == 1 and "Cannot connect to the database" in err
    assert llm.calls == 0
