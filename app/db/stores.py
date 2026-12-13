"""Stores for transcripts and reports.

Nodes receive a store in their constructor, so the same flow works with files
(Phase 3), MySQL (Phase 5) or memory (tests). Report cache key:
(video_id, language, prompt_version), requirement RF-12.
"""

import json
from pathlib import Path
from typing import Protocol

from app.core.schemas import Transcript


class TranscriptStore(Protocol):
    def get(self, video_id: str) -> Transcript | None: ...
    def save(self, transcript: Transcript) -> None: ...


class ReportStore(Protocol):
    def get(self, video_id: str, language: str, prompt_version: str) -> dict | None: ...
    def save(self, report: dict, prompt_version: str) -> str: ...


def report_key(video_id: str, language: str, prompt_version: str) -> str:
    return f"{video_id}_{language}_{prompt_version}"


class FileTranscriptStore:
    def __init__(self, root: Path):
        self.dir = Path(root) / "transcripts"

    def _path(self, video_id: str) -> Path:
        return self.dir / f"{video_id}.json"

    def get(self, video_id: str) -> Transcript | None:
        path = self._path(video_id)
        if not path.exists():
            return None
        return Transcript.model_validate_json(path.read_text(encoding="utf-8"))

    def save(self, transcript: Transcript) -> None:
        self.dir.mkdir(parents=True, exist_ok=True)
        self._path(transcript.video_id).write_text(
            transcript.model_dump_json(indent=1), encoding="utf-8"
        )


class FileReportStore:
    def __init__(self, root: Path):
        self.dir = Path(root) / "reports"

    def get(self, video_id: str, language: str, prompt_version: str) -> dict | None:
        path = self.dir / f"{report_key(video_id, language, prompt_version)}.json"
        if not path.exists():
            return None
        return json.loads(path.read_text(encoding="utf-8"))

    def save(self, report: dict, prompt_version: str) -> str:
        key = report_key(report["video"]["id"], report["summary"]["language"], prompt_version)
        self.dir.mkdir(parents=True, exist_ok=True)
        (self.dir / f"{key}.json").write_text(
            json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        return key


class InMemoryTranscriptStore:
    def __init__(self, transcripts: list[Transcript] | None = None):
        self.items = {t.video_id: t for t in transcripts or []}

    def get(self, video_id: str) -> Transcript | None:
        return self.items.get(video_id)

    def save(self, transcript: Transcript) -> None:
        self.items[transcript.video_id] = transcript


class InMemoryReportStore:
    def __init__(self):
        self.items: dict[str, dict] = {}

    def get(self, video_id: str, language: str, prompt_version: str) -> dict | None:
        return self.items.get(report_key(video_id, language, prompt_version))

    def save(self, report: dict, prompt_version: str) -> str:
        key = report_key(report["video"]["id"], report["summary"]["language"], prompt_version)
        self.items[key] = report
        return key
