"""Data models shared by utilities, nodes and the report (docs/design.md, section 4)."""

from typing import Literal

from pydantic import BaseModel, Field

Language = Literal["it", "en"]


class VideoInfo(BaseModel):
    id: str
    url: str
    title: str
    channel: str | None = None
    description: str | None = None  # needs the YouTube Data API (open point)
    duration_seconds: int | None = None
    published_at: str | None = None
    thumbnail_url: str


class Segment(BaseModel):
    start: float
    duration: float
    text: str


class Transcript(BaseModel):
    video_id: str
    language_code: str
    is_generated: bool
    segments: list[Segment]

    @property
    def end_seconds(self) -> int:
        if not self.segments:
            return 0
        last = self.segments[-1]
        return int(last.start + last.duration)

    @property
    def word_count(self) -> int:
        return sum(len(s.text.split()) for s in self.segments)


class Chunk(BaseModel):
    index: int
    start_seconds: int
    end_seconds: int
    text: str  # transcript with [m:ss] markers
    markers: list[int]  # seconds of every marker present in `text`
    tokens: int


# --- LLM output (no length constraints here: they are checked in code, see nodes.py) ---


class Section(BaseModel):
    title: str
    start_seconds: int = Field(description="Seconds of one of the [m:ss] markers in the text")
    content: str


class ChunkNotes(BaseModel):
    """Map step: notes on one chunk of a long transcript."""

    sections: list[Section]
    key_facts: list[str]


class Summary(BaseModel):
    tldr: str
    key_points: list[str]
    sections: list[Section]
    conclusions: str


class Usage(BaseModel):
    calls: int = 0
    input_tokens: int = 0
    output_tokens: int = 0
    cost_usd: float | None = 0.0
    # Id of the call in the analysis log (app/services/llm_log.py); never in the report.
    call_id: int | str | None = Field(default=None, exclude=True)

    def add(self, other: "Usage") -> "Usage":
        cost = None
        if self.cost_usd is not None and other.cost_usd is not None:
            cost = round(self.cost_usd + other.cost_usd, 6)
        return Usage(
            calls=self.calls + other.calls,
            input_tokens=self.input_tokens + other.input_tokens,
            output_tokens=self.output_tokens + other.output_tokens,
            cost_usd=cost,
        )


# --- Canonical report (docs/phases/01-analysis.md, section 7) ---


class ReportSummary(Summary):
    language: Language


class ReportMeta(BaseModel):
    transcript_language: str
    transcript_auto_generated: bool
    low_speech: bool
    metadata_source: Literal["youtube_data_api", "oembed"]
    model: str
    prompt_version: str
    input_tokens: int
    output_tokens: int
    cost_usd: float | None
    created_at: str


class Report(BaseModel):
    video: VideoInfo
    summary: ReportSummary
    meta: ReportMeta
