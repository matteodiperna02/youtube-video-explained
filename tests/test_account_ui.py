"""App shell after Phase 7: interface language, theme and sidebar preferences, settings
(password change, profile picture), with fake YouTube and LLM."""

# ruff: noqa: F811 (pytest fixtures imported from test_pages are used as parameters)

import io

from PIL import Image

from tests.test_pages import (  # noqa: F401 (fixtures)
    PASSWORD,
    FormAudit,
    analyze,
    follow,
    make_site,
    post,
    sign_up,
    site,
)


def png(width=600, height=300) -> bytes:
    out = io.BytesIO()
    Image.new("RGB", (width, height), (15, 118, 110)).save(out, "PNG")
    return out.getvalue()


def upload(client, data: bytes, filename="me.png", content_type="image/png"):
    from tests.test_pages import csrf

    return client.post(
        "/settings/avatar",
        data={"csrf_token": csrf(client)},
        files={"avatar": (filename, data, content_type)},
    )


# --- Language and display preferences --------------------------------------------


def test_interface_language_from_the_browser_and_from_the_choice(site):
    page = site.get("/", headers={"Accept-Language": "it-IT,it;q=0.9,en;q=0.8"}).text
    assert '<html lang="it"' in page and "Capisci un video YouTube in un minuto" in page

    r = post(site, "/preferences", lang="it", next="/login")
    assert r.status_code == 303 and r.headers["location"] == "/login"
    assert site.cookies["lang"] == "it"
    login = site.get("/login").text
    assert "Accedi" in login and "Bentornato" in login

    # Messages written by the services are translated too
    r = post(site, "/login", email="nobody@example.com", password="wrong-password")
    assert "Email o password errate." in r.text

    post(site, "/preferences", lang="en")
    assert "Welcome back" in site.get("/login").text


def test_theme_and_sidebar_are_remembered(site, fake_youtube, fake_llm):
    assert "data-theme" not in site.get("/").text.split("<head>")[0]  # system theme
    post(site, "/preferences", theme="dark")
    assert '<html lang="en" class="no-js" data-theme="dark">' in site.get("/").text
    post(site, "/preferences", theme="system")
    assert "theme" not in site.cookies

    sign_up(site)
    assert 'class="with-sidebar"' in site.get("/").text
    post(site, "/preferences", sidebar="collapsed")
    assert 'class="with-sidebar sidebar-collapsed"' in site.get("/").text

    # app.js sends the same form in the background: no redirect, only the cookie
    r = site.post(
        "/preferences",
        data={"csrf_token": site.cookies["csrftoken"], "sidebar": "expanded"},
        headers={"X-Requested-With": "fetch"},
    )
    assert r.status_code == 204
    assert 'class="with-sidebar"' in site.get("/").text


def test_preferences_never_redirect_to_another_site(site):
    r = post(site, "/preferences", lang="it", next="https://evil.example/")
    assert r.headers["location"] == "/"
    r = site.post("/preferences", data={"lang": "it"})  # no CSRF token
    assert r.status_code == 403


def test_sidebar_has_history_and_recent_videos(site, fake_youtube, fake_llm):
    fake_youtube()
    fake_llm()
    sign_up(site)
    report = follow(site, analyze(site))
    if report.status_code == 303:
        report = site.get(report.headers["location"])
    report_path = report.url.path
    html = report.text
    assert 'id="sidebar"' in html and 'href="/history"' in html
    assert (
        f'href="{report_path}" class="recent-link" title="Test video" aria-current="page"' in html
    )
    assert "YouTube video <b>explained</b>" in html
    assert "#d0021b" not in html  # no YouTube logo in the header any more


def test_account_menu(site):
    sign_up(site)
    html = site.get("/").text
    assert 'aria-label="Account menu"' in html
    assert "ada@example.com" in html and 'href="/settings"' in html
    assert 'role="switch"' in html  # dark mode
    assert 'name="lang" value="it"' in html and 'action="/logout"' in html


# --- Settings ------------------------------------------------------------------------


def test_settings_page_needs_login_and_labels_every_field(site):
    assert site.get("/settings").headers["location"].startswith("/login")
    sign_up(site)
    html = site.get("/settings").text
    audit = FormAudit()
    audit.feed(html)
    assert not [f for f in audit.fields if not f[2] and f[1] not in audit.labelled]


def test_change_password(site, make_site):
    sign_up(site)
    other_device = make_site()
    post(other_device, "/login", email="ada@example.com", password=PASSWORD)
    assert other_device.get("/settings").status_code == 200

    def change(current, new, confirm=None):
        return post(
            site,
            "/settings/password",
            current_password=current,
            new_password=new,
            new_password_confirm=new if confirm is None else confirm,
        )

    r = change("wrong password", "a new password")
    assert r.status_code == 400 and "The current password is wrong." in r.text
    assert 'id="current_password-error"' in r.text and 'aria-invalid="true"' in r.text
    assert "do not match" in change(PASSWORD, "a new password", "another one").text
    assert "at least 8 characters" in change(PASSWORD, "short").text
    assert "must be different" in change(PASSWORD, PASSWORD).text

    r = change(PASSWORD, "a new password")
    assert r.headers["location"] == "/settings?saved=password"
    assert "Other devices have been logged out." in site.get(r.headers["location"]).text
    assert site.get("/settings").status_code == 200  # this session stays
    assert other_device.get("/settings").status_code == 303  # the other one is closed

    post(site, "/logout")
    assert post(site, "/login", email="ada@example.com", password=PASSWORD).status_code == 401
    assert (
        post(site, "/login", email="ada@example.com", password="a new password").status_code == 303
    )


def test_profile_picture(site, make_site, tmp_path):
    sign_up(site)
    assert upload(site, b"").status_code == 400
    r = upload(site, b"%PDF-1.4 not a picture", "doc.pdf", "application/pdf")
    assert r.status_code == 400 and "not a picture that can be read" in r.text

    r = upload(site, png())
    assert r.headers["location"] == "/settings?saved=avatar"
    user = site.app.state.ctx.accounts.current_user(site.cookies["session"])
    name = user.avatar_file
    assert name and name.endswith(".webp")
    assert f'src="/avatars/{name}"' in site.get("/").text  # header avatar

    picture = site.get(f"/avatars/{name}")
    assert picture.status_code == 200 and picture.headers["content-type"] == "image/webp"
    assert "immutable" in picture.headers["cache-control"]
    with Image.open(io.BytesIO(picture.content)) as img:
        assert img.size == (256, 256)  # cropped to a square and resized

    stranger = make_site()
    sign_up(stranger, "bob@example.com")
    assert stranger.get(f"/avatars/{name}").status_code == 404  # only the owner
    assert site.get("/avatars/..%2F..%2Fetc%2Fpasswd").status_code == 404

    # A new picture replaces the old file
    upload(site, png(300, 600))
    new = site.app.state.ctx.accounts.current_user(site.cookies["session"]).avatar_file
    assert new != name and not (tmp_path / "avatars" / name).exists()

    r = post(site, "/settings/avatar/remove")
    assert r.headers["location"] == "/settings?saved=avatar_removed"
    assert not (tmp_path / "avatars" / new).exists()
    assert site.get(f"/avatars/{new}").status_code == 404
