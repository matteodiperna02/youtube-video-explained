import pytest

from experiments.branching_flow import create_flow


@pytest.mark.parametrize(
    "url",
    [
        "https://www.youtube.com/watch?v=dQw4w9WgXcQ",
        "https://youtu.be/dQw4w9WgXcQ",
        "https://www.youtube.com/shorts/dQw4w9WgXcQ",
    ],
)
def test_valid_url_takes_valid_branch_after_retries(url):
    shared = {"url": url}
    create_flow(fail_times=2).run(shared)

    assert shared["video_id"] == "dQw4w9WgXcQ"
    assert shared["info"]["attempts"] == 3  # 2 failures + 1 success
    assert "error" not in shared


def test_invalid_url_takes_invalid_branch():
    shared = {"url": "https://example.com/not-youtube"}
    create_flow().run(shared)

    assert shared["result"].startswith("ERROR:")
    assert "info" not in shared


def test_fallback_when_all_retries_fail():
    shared = {"url": "https://youtu.be/dQw4w9WgXcQ"}
    create_flow(fail_times=5).run(shared)

    assert shared["info"]["thumbnail_url"] is None
    assert "simulated failure #3" in shared["info"]["error"]
