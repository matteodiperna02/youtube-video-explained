"""API added for the React frontend (TODO item 2): quota, report download, password,
profile picture, error codes with `field`, messages in the language of Accept-Language."""

# ruff: noqa: F811 (pytest fixtures imported from test_api are used as parameters)

import io
from pathlib import Path

from PIL import Image

from app.web.messages import IT
from tests.conftest import VIDEO_ID
from tests.test_api import (  # noqa: F401 (fixtures)
    PASSWORD,
    analyze,
    client,
    make_client,
    register,
)

IT_HEADERS = {"Accept-Language": "it-IT,it;q=0.9,en;q=0.8"}


def png(width=600, height=300) -> bytes:
    out = io.BytesIO()
    Image.new("RGB", (width, height), (15, 118, 110)).save(out, "PNG")
    return out.getvalue()


def upload(client, data: bytes, filename="me.png", content_type="image/png"):
    return client.put("/api/account/avatar", files={"avatar": (filename, data, content_type)})


def report_id_of(client) -> int:
    job = analyze(client).json()
    return client.get(f"/api/analyses/{job['job_id']}").json()["report_id"]


# --- Quota ----------------------------------------------------------------------


def test_quota_counts_new_analyses(make_client, fake_youtube, fake_llm):
    client = make_client(daily_analysis_limit=3)
    fake_youtube()
    fake_llm()
    register(client)
    assert client.get("/api/analyses/quota").json() == {
        "daily_limit": 3,
        "remaining_today": 3,
        "max_video_seconds": 3 * 3600,
    }
    analyze(client)
    assert client.get("/api/analyses/quota").json()["remaining_today"] == 2


def test_quota_needs_login(client):
    assert client.get("/api/analyses/quota").status_code == 401


# --- Report download ------------------------------------------------------------


def test_report_download_as_a_file(client, fake_youtube, fake_llm):
    fake_youtube()
    fake_llm()
    register(client)
    report_id = report_id_of(client)

    inline = client.get(f"/api/history/{report_id}?format=md")
    assert "content-disposition" not in inline.headers

    for fmt, media in (
        ("md", "text/markdown"),
        ("json", "application/json"),
        ("pdf", "application/pdf"),
    ):
        r = client.get(f"/api/history/{report_id}?format={fmt}&download=true")
        assert r.status_code == 200
        assert r.headers["content-type"].startswith(media)
        assert r.headers["content-disposition"] == f'attachment; filename="{VIDEO_ID}_it.{fmt}"'
    assert client.get(f"/api/history/{report_id}?format=json&download=true").json()["video"]
    assert client.get(f"/api/history/{report_id}?format=pdf").content.startswith(b"%PDF-")


# --- Current user and errors ----------------------------------------------------


def test_user_has_no_avatar_at_first(client):
    user = register(client)
    assert user["avatar_url"] is None
    assert client.get("/api/auth/me").json() == {
        "id": user["id"],
        "email": "ada@example.com",
        "avatar_url": None,
    }


def test_messages_follow_accept_language(client, fake_youtube):
    fake_youtube()
    r = client.get("/api/auth/me", headers=IT_HEADERS)
    assert r.json()["error"]["message"] == "Non hai effettuato l'accesso."

    r = client.post(
        "/api/auth/login",
        json={"email": "nobody@example.com", "password": "wrong-password"},
        headers=IT_HEADERS,
    )
    assert r.status_code == 401
    assert r.json()["error"] == {
        "code": "invalid_credentials",
        "message": "Email o password errate.",
        "field": None,
    }

    register(client)
    r = client.post(
        "/api/auth/register",
        json={"email": "ada@example.com", "password": PASSWORD},
        headers=IT_HEADERS,
    )
    assert r.json()["error"]["message"] == "Esiste già un account con questa email."

    # Analysis errors: the interface language wins over the summary language...
    r = client.post(
        "/api/analyses", json={"url": "https://vimeo.com/1", "language": "en"}, headers=IT_HEADERS
    )
    assert r.json()["error"]["code"] == "invalid_url"
    it_message = r.json()["error"]["message"]
    # ...and without Accept-Language the summary language is used, as before.
    r = client.post("/api/analyses", json={"url": "https://vimeo.com/1", "language": "en"})
    assert r.json()["error"]["message"] != it_message


def test_every_account_and_avatar_message_has_an_italian_translation():
    import re

    from app.services import accounts, avatars

    for module in (accounts, avatars):
        source = Path(module.__file__).read_text(encoding="utf-8")
        source = source.replace("{MIN_PASSWORD}", str(accounts.MIN_PASSWORD))
        source = source.replace("{MAX_PASSWORD}", str(accounts.MAX_PASSWORD))
        messages = re.findall(r'(?:Error|FieldError|AccountError)\(\s*f?"([^"]+)"', source)
        assert messages, module.__name__
        missing = [m for m in messages if m not in IT]
        assert missing == [], f"{module.__name__}: add to app/web/messages.py IT"


# --- Password -------------------------------------------------------------------


def change(client, current, new, **kw):
    body = {"current_password": current, "new_password": new}
    return client.post("/api/account/password", json=body, **kw)


def test_change_password_errors_name_the_field(client):
    register(client)
    cases = [
        ("not-my-password", "another long password", "wrong_password", "current_password"),
        (PASSWORD, "short", "password_too_short", "new_password"),
        (PASSWORD, PASSWORD, "same_password", "new_password"),
    ]
    for current, new, code, field in cases:
        r = change(client, current, new)
        assert r.status_code == 400
        assert (r.json()["error"]["code"], r.json()["error"]["field"]) == (code, field)
    r = change(client, "not-my-password", "another long password", headers=IT_HEADERS)
    assert r.json()["error"]["message"] == "La password attuale è errata."


def test_change_password_keeps_this_session_and_ends_the_others(client, make_client):
    register(client)
    other = make_client()
    other.post("/api/auth/login", json={"email": "ada@example.com", "password": PASSWORD})
    assert other.get("/api/auth/me").status_code == 200

    assert change(client, PASSWORD, "a brand new password").status_code == 204
    assert client.get("/api/auth/me").status_code == 200
    assert other.get("/api/auth/me").status_code == 401

    fresh = make_client()
    body = {"email": "ada@example.com", "password": "a brand new password"}
    assert fresh.post("/api/auth/login", json=body).status_code == 200


def test_account_endpoints_need_login_and_csrf(client, make_client):
    assert change(client, PASSWORD, "whatever-long").status_code == 401
    assert client.delete("/api/account/avatar").status_code == 401
    register(client)
    del client.headers["X-CSRF-Token"]
    r = change(client, PASSWORD, "another long password")
    assert r.status_code == 403 and r.json()["error"]["code"] == "csrf_failed"
    assert upload(client, png()).status_code == 403


# --- Profile picture ------------------------------------------------------------


def test_avatar_upload_download_and_removal(client, make_client, tmp_path):
    register(client)
    r = upload(client, png())
    assert r.status_code == 200, r.text
    url = r.json()["avatar_url"]
    assert url.startswith("/api/account/avatar/") and url.endswith(".webp")
    assert client.get("/api/auth/me").json()["avatar_url"] == url

    picture = client.get(url)
    assert picture.status_code == 200
    assert picture.headers["content-type"] == "image/webp"
    assert "immutable" in picture.headers["cache-control"]
    assert Image.open(io.BytesIO(picture.content)).size == (256, 256)

    # Only the owner gets it.
    other = make_client()
    register(other, "bob@example.com")
    r = other.get(url)
    assert r.status_code == 404 and r.json()["error"]["code"] == "avatar_not_found"

    # A new picture replaces the old file.
    old_file = tmp_path / "avatars" / url.rsplit("/", 1)[1]
    assert old_file.exists()
    new_url = upload(client, png(100, 100)).json()["avatar_url"]
    assert new_url != url and not old_file.exists()
    assert client.get(url).status_code == 404

    r = client.delete("/api/account/avatar")
    assert r.status_code == 200 and r.json()["avatar_url"] is None
    assert client.get("/api/auth/me").json()["avatar_url"] is None
    assert list((tmp_path / "avatars").iterdir()) == []


def test_avatar_errors(client):
    register(client)
    r = upload(client, b"not a picture", "notes.txt", "text/plain")
    assert r.status_code == 400
    assert r.json()["error"] == {
        "code": "invalid_avatar",
        "message": "This file is not a picture that can be read.",
        "field": "avatar",
    }
    big = b"\0" * (5 * 1024 * 1024 + 10)
    r = upload(client, big)
    assert r.status_code == 400 and "5 MB" in r.json()["error"]["message"]
    r = client.put(
        "/api/account/avatar",
        files={"avatar": ("x.bmp", b"BM", "image/bmp")},
        headers=IT_HEADERS,
    )
    assert r.json()["error"]["message"] == "Questo file non è un'immagine leggibile."
    assert client.get("/api/auth/me").json()["avatar_url"] is None
    assert client.get("/api/account/avatar/../../etc/passwd").status_code == 404
