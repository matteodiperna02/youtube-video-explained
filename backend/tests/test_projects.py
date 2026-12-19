"""Names of the videos and projects (TODO item 7): they belong to the user's history
entry, not to the shared cached report."""

# ruff: noqa: F811 (pytest fixtures imported from test_api are used as parameters)

from app.web.deps import CSRF_HEADER
from tests.test_api import (  # noqa: F401 (fixtures)
    OTHER_ID,
    analyze,
    client,
    make_client,
    register,
)


def report_id_of(client, url=None) -> int:
    job = (analyze(client, url) if url else analyze(client)).json()
    if job["job_id"] is None:  # from the cache
        return job["report_id"]
    return client.get(f"/api/analyses/{job['job_id']}").json()["report_id"]


def history(client, **params) -> list[dict]:
    return client.get("/api/history", params=params).json()["items"]


def new_project(client, name="Work") -> dict:
    r = client.post("/api/projects", json={"name": name})
    assert r.status_code == 201, r.text
    return r.json()


# --- Rename ---------------------------------------------------------------------


def test_rename_is_personal_and_reversible(client, make_client, fake_youtube, fake_llm):
    fake_youtube()
    fake_llm()
    register(client)
    report_id = report_id_of(client)

    r = client.patch(f"/api/history/{report_id}", json={"title": "  My notes on rockets  "})
    assert r.status_code == 200
    assert (r.json()["title"], r.json()["original_title"]) == ("My notes on rockets", "Test video")
    assert history(client)[0]["title"] == "My notes on rockets"
    assert client.get(f"/api/history/{report_id}/entry").json()["title"] == "My notes on rockets"
    # The search finds the new name; the shared report and its exports keep the title.
    assert [i["report_id"] for i in history(client, search="ROCKET")] == [report_id]
    assert history(client, search="Test video") == []
    assert client.get(f"/api/history/{report_id}").json()["video"]["title"] == "Test video"
    assert "# Test video" in client.get(f"/api/history/{report_id}?format=md").text

    # Another user with the same report sees the video title.
    other = make_client()
    register(other, "bob@example.com")
    assert report_id_of(other) == report_id
    assert history(other)[0]["title"] == "Test video"
    assert other.patch(f"/api/history/{report_id}", json={"title": "x"}).json()["title"] == "x"
    assert history(client)[0]["title"] == "My notes on rockets"

    # Empty name: back to the video title.
    assert client.patch(f"/api/history/{report_id}", json={"title": " "}).json()["title"] == (
        "Test video"
    )
    client.patch(f"/api/history/{report_id}", json={"title": "Again"})
    assert client.patch(f"/api/history/{report_id}", json={"title": None}).json()["title"] == (
        "Test video"
    )


def test_name_survives_a_new_request_but_not_a_removal(client, fake_youtube, fake_llm):
    fake_youtube()
    fake_llm()
    register(client)
    report_id = report_id_of(client)
    client.patch(f"/api/history/{report_id}", json={"title": "Mine"})
    report_id_of(client)  # asked again: from the cache, the entry moves to the top
    assert history(client)[0]["title"] == "Mine"
    assert client.delete(f"/api/history/{report_id}").status_code == 204
    report_id_of(client)
    assert history(client)[0]["title"] == "Test video"


def test_rename_errors(client, make_client, fake_youtube, fake_llm):
    fake_youtube()
    fake_llm()
    register(client)
    report_id = report_id_of(client)
    r = client.patch(
        f"/api/history/{report_id}",
        json={"title": "x" * 201},
        headers={"Accept-Language": "it"},
    )
    assert r.status_code == 422
    assert r.json()["error"] == {
        "code": "invalid_title",
        "message": "Il nome può avere al massimo 200 caratteri.",
        "field": "title",
    }
    assert client.patch("/api/history/999", json={"title": "x"}).status_code == 404
    other = make_client()
    register(other, "bob@example.com")
    assert other.patch(f"/api/history/{report_id}", json={"title": "x"}).status_code == 404
    assert other.get(f"/api/history/{report_id}/entry").status_code == 404
    del client.headers[CSRF_HEADER]
    assert client.patch(f"/api/history/{report_id}", json={"title": "x"}).status_code == 403


# --- Projects -------------------------------------------------------------------


def test_projects_group_reports(client, fake_youtube, fake_llm):
    fake_youtube()
    fake_llm()
    register(client)
    first = report_id_of(client)
    second = report_id_of(client, f"https://youtu.be/{OTHER_ID}")
    work = new_project(client, "  Work   stuff ")
    assert work["name"] == "Work stuff" and work["report_count"] == 0
    new_project(client, "Archive")

    r = client.patch(f"/api/history/{first}", json={"project_id": work["id"]})
    assert r.status_code == 200 and r.json()["project_id"] == work["id"]
    assert [i["report_id"] for i in history(client, project_id=work["id"])] == [first]
    assert {i["report_id"] for i in history(client)} == {first, second}  # still in the history
    projects = client.get("/api/projects").json()["items"]
    assert [(p["name"], p["report_count"]) for p in projects] == [("Archive", 0), ("Work stuff", 1)]
    assert client.get(f"/api/projects/{work['id']}").json()["report_count"] == 1

    # Renaming the video does not move it; moving it does not rename it.
    client.patch(f"/api/history/{first}", json={"title": "Renamed"})
    entry = client.get(f"/api/history/{first}/entry").json()
    assert (entry["title"], entry["project_id"]) == ("Renamed", work["id"])

    # Out of the project.
    assert (
        client.patch(f"/api/history/{first}", json={"project_id": None}).json()["project_id"]
        is None
    )
    assert history(client, project_id=work["id"]) == []


def test_rename_and_delete_a_project(client, fake_youtube, fake_llm):
    fake_youtube()
    fake_llm()
    register(client)
    report_id = report_id_of(client)
    work = new_project(client)
    client.patch(f"/api/history/{report_id}", json={"project_id": work["id"]})

    r = client.patch(f"/api/projects/{work['id']}", json={"name": "Study"})
    assert r.status_code == 200 and r.json()["name"] == "Study"
    # Same name with other letter case: allowed for the same project.
    assert client.patch(f"/api/projects/{work['id']}", json={"name": "STUDY"}).status_code == 200

    assert client.delete(f"/api/projects/{work['id']}").status_code == 204
    assert client.get("/api/projects").json()["items"] == []
    assert client.get(f"/api/projects/{work['id']}").status_code == 404
    # The report stays in the history, outside any project.
    assert history(client)[0]["project_id"] is None
    assert client.delete(f"/api/projects/{work['id']}").status_code == 404


def test_project_names_are_checked(client):
    register(client)
    new_project(client, "Work")
    it = {"Accept-Language": "it"}
    r = client.post("/api/projects", json={"name": "work"}, headers=it)
    assert r.status_code == 409
    assert r.json()["error"] == {
        "code": "project_name_taken",
        "message": "Hai già un progetto con questo nome.",
        "field": "name",
    }
    for name in ("", "   ", "x" * 61):
        r = client.post("/api/projects", json={"name": name})
        assert r.status_code == 422 and r.json()["error"]["code"] == "invalid_project_name"
    other = new_project(client, "Other")
    assert client.patch(f"/api/projects/{other['id']}", json={"name": "WORK"}).status_code == 409


def test_projects_are_private(client, make_client, fake_youtube, fake_llm):
    fake_youtube()
    fake_llm()
    register(client)
    report_id = report_id_of(client)
    work = new_project(client)

    other = make_client()
    register(other, "bob@example.com")
    assert other.get("/api/projects").json()["items"] == []
    assert other.get(f"/api/projects/{work['id']}").status_code == 404
    assert other.patch(f"/api/projects/{work['id']}", json={"name": "x"}).status_code == 404
    assert other.delete(f"/api/projects/{work['id']}").status_code == 404
    assert other.get("/api/history", params={"project_id": work["id"]}).json()["items"] == []
    new_project(other, "Work")  # the same name is fine for another user

    # Bob's report cannot go into Ada's project.
    assert report_id_of(other) == report_id
    r = other.patch(f"/api/history/{report_id}", json={"project_id": work["id"]})
    assert r.status_code == 404 and r.json()["error"]["code"] == "project_not_found"
    assert client.get("/api/projects").json()["items"][0]["report_count"] == 0


def test_projects_need_login(client):
    assert client.get("/api/projects").status_code == 401
    assert client.post("/api/projects", json={"name": "x"}).status_code == 401
