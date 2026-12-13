"""Phase 0.3 exercise: a PocketFlow Flow with a conditional branch.

    ValidateURL --"valid"-->   ExtractInfo
                --"invalid"--> ReportError

Shows, without network or LLM:
- prep -> exec -> post: prep reads the shared store, exec does pure work,
  post writes results back and returns the *action* that picks the next node.
- `node - "action" >> other`: a transition other than "default".
- max_retries + exec_fallback: exec fails twice, the third attempt succeeds.

Run:  uv run python experiments/branching_flow.py "https://youtu.be/dQw4w9WgXcQ"
"""

import re
import sys

from pocketflow import Flow, Node

VIDEO_ID_RE = re.compile(r"(?:v=|youtu\.be/|shorts/)([0-9A-Za-z_-]{11})")


class ValidateURL(Node):
    def prep(self, shared):
        return shared["url"]  # read only what this node needs

    def exec(self, url):
        match = VIDEO_ID_RE.search(url)  # pure logic: no access to `shared` here
        return match.group(1) if match else None

    def post(self, shared, prep_res, exec_res):
        if exec_res is None:
            shared["error"] = f"Not a YouTube URL: {prep_res}"
            return "invalid"
        shared["video_id"] = exec_res
        return "valid"  # the action decides which successor runs


class ExtractInfo(Node):
    """Simulates a flaky network call to show retries."""

    def __init__(self, fail_times=2):
        super().__init__(max_retries=3, wait=0)
        self.fail_times = fail_times
        self.attempts = 0

    def prep(self, shared):
        return shared["video_id"]

    def exec(self, video_id):
        self.attempts += 1
        if self.attempts <= self.fail_times:
            raise ConnectionError(f"simulated failure #{self.attempts}")
        return {
            "video_id": video_id,
            "thumbnail_url": f"https://img.youtube.com/vi/{video_id}/hqdefault.jpg",
            "attempts": self.attempts,
        }

    def exec_fallback(self, prep_res, exc):
        # Called only when every retry failed: degrade instead of crashing.
        return {"video_id": prep_res, "thumbnail_url": None, "error": str(exc)}

    def post(self, shared, prep_res, exec_res):
        shared["info"] = exec_res
        # Returning None means "default": no successor is wired, so the flow ends.


class ReportError(Node):
    def prep(self, shared):
        return shared["error"]

    def post(self, shared, prep_res, exec_res):
        shared["result"] = f"ERROR: {prep_res}"


def create_flow(fail_times=2):
    validate = ValidateURL()
    extract = ExtractInfo(fail_times=fail_times)
    report_error = ReportError()

    validate - "valid" >> extract
    validate - "invalid" >> report_error

    return Flow(start=validate)


if __name__ == "__main__":
    url = sys.argv[1] if len(sys.argv) > 1 else "https://www.youtube.com/watch?v=dQw4w9WgXcQ"
    shared = {"url": url}
    create_flow().run(shared)
    print(shared)
