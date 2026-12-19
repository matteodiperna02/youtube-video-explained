"""Render the canonical report (JSON) as Markdown, HTML, JSON text or PDF bytes."""

from pathlib import Path

from jinja2 import Environment, FileSystemLoader, select_autoescape

from app.core.schemas import Report
from app.utils.chunking import format_timestamp

TEMPLATES_DIR = Path(__file__).parent / "templates"

LABELS = {
    "it": {
        "channel": "Canale",
        "duration": "Durata",
        "watch": "Guarda su YouTube",
        "description": "Descrizione",
        "no_description": "Descrizione non disponibile (richiede la YouTube Data API).",
        "tldr": "Sintesi",
        "key_points": "Punti chiave",
        "sections": "Sezioni",
        "conclusions": "Conclusioni",
        "auto_subs": "Sottotitoli generati automaticamente: possibili imprecisioni.",
        "low_speech": "Il video contiene poco parlato: il riassunto è breve.",
        "generated": "Generato con",
        "contents": "Indice",
        "play_from_here": "riproduci da qui",
    },
    "en": {
        "channel": "Channel",
        "duration": "Duration",
        "watch": "Watch on YouTube",
        "description": "Description",
        "no_description": "Description not available (requires the YouTube Data API).",
        "tldr": "Summary",
        "key_points": "Key points",
        "sections": "Sections",
        "conclusions": "Conclusions",
        "auto_subs": "Auto-generated subtitles: there may be inaccuracies.",
        "low_speech": "The video contains little speech: the summary is short.",
        "generated": "Generated with",
        "contents": "Contents",
        "play_from_here": "play from here",
    },
}

_env = Environment(
    loader=FileSystemLoader(TEMPLATES_DIR),
    autoescape=select_autoescape(["html.j2"]),
    trim_blocks=True,
    lstrip_blocks=True,
    keep_trailing_newline=True,
)
_env.filters["timestamp"] = format_timestamp


FORMATS = ("md", "json", "html", "pdf")


def render_report(report: Report | dict, fmt: str) -> str | bytes:
    """Text for md, json and html; bytes for pdf."""
    if isinstance(report, dict):
        report = Report.model_validate(report)
    if fmt == "pdf":
        from app.utils.render_pdf import render_report_pdf  # fpdf2 only when asked

        return render_report_pdf(report, LABELS[report.summary.language])
    if fmt == "json":
        return report.model_dump_json(indent=2)
    if fmt not in ("md", "html"):
        raise ValueError(f"Unknown format: {fmt}")
    template = _env.get_template(f"report.{fmt}.j2")
    return template.render(r=report, t=LABELS[report.summary.language])
