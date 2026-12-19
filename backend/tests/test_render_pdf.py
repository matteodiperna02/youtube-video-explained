"""PDF export of the report (TODO item 3): content, links, bookmarks, fonts. No network."""

import io

import pytest
from pypdf import PdfReader

from app.core.schemas import Report, ReportMeta, ReportSummary
from app.utils import render_pdf
from app.utils.render import LABELS, render_report
from tests.conftest import make_summary, make_video


def make_report(language="it", **video) -> Report:
    summary = make_summary()
    meta = ReportMeta(
        transcript_language="it",
        transcript_auto_generated=True,
        low_speech=False,
        metadata_source="oembed",
        model="gpt-test",
        prompt_version="v2",
        input_tokens=1000,
        output_tokens=200,
        cost_usd=0.0016,
        created_at="2026-12-19T10:00:00+00:00",
    )
    return Report(
        video=make_video(duration=754).model_copy(update=video),
        summary=ReportSummary(**summary.model_dump(), language=language),
        meta=meta,
    )


def read(pdf: bytes) -> tuple[PdfReader, str]:
    reader = PdfReader(io.BytesIO(pdf))
    return reader, "\n".join(page.extract_text() for page in reader.pages)


def links(reader: PdfReader) -> list[str]:
    return [
        a.get_object()["/A"]["/URI"]
        for page in reader.pages
        for a in page.get("/Annots") or []
        if "/A" in a.get_object()
    ]


@pytest.fixture(autouse=True)
def no_system_fonts(monkeypatch):
    """The tests do not depend on the fonts of the machine."""
    monkeypatch.setattr(render_pdf, "FALLBACK_FONTS", ())
    monkeypatch.delenv("PDF_FALLBACK_FONT", raising=False)
    render_pdf._fallback_font.cache_clear()
    yield
    render_pdf._fallback_font.cache_clear()


def test_pdf_has_the_whole_report_in_its_language():
    pdf = render_report(make_report(), "pdf")
    assert isinstance(pdf, bytes) and pdf.startswith(b"%PDF-")
    reader, text = read(pdf)
    labels = LABELS["it"]
    for part in (
        "Test video",
        "Test channel",
        "12:34",
        "Il video spiega un argomento",
        "Punto chiave 4",
        "Sezione 2",
        "Conclusione del video.",
        labels["key_points"],
        labels["auto_subs"],
        labels["no_description"],
        "gpt-test",
    ):
        assert part in text, part
    assert reader.metadata.title == "Test video"
    assert reader.metadata.author == "Test channel"


def test_timestamps_open_the_video_at_that_second():
    reader, _ = read(render_report(make_report(), "pdf"))
    urls = links(reader)
    url = make_video().url
    assert f"{url}&t=125s" in urls
    assert f"{url}&t=400s" in urls
    assert url in urls  # "Watch on YouTube"


def test_bookmarks_follow_the_report():
    reader, _ = read(render_report(make_report(language="en"), "pdf"))
    outline = reader.outline
    top = [item.title for item in outline if not isinstance(item, list)]
    assert top == ["Summary", "Key points", "Sections", "Conclusions", "Description"]
    nested = next(item for item in outline if isinstance(item, list))
    assert [item.title for item in nested] == [
        "0:00  Sezione 0",
        "2:05  Sezione 1",
        "6:40  Sezione 2",
    ]


def test_long_report_flows_over_pages_with_page_numbers():
    report = make_report()
    long = report.model_copy(
        update={
            "summary": report.summary.model_copy(
                update={"tldr": "Frase di prova. " * 600, "sections": report.summary.sections * 15}
            )
        }
    )
    reader, text = read(render_report(long, "pdf"))
    pages = len(reader.pages)
    assert pages > 3
    assert f"{pages} / {pages}" in text


def test_characters_without_a_font_are_left_out_cleanly():
    report = make_report(title="Tokyo 東京 🚀 guide", channel="Канал")
    reader, text = read(render_report(report, "pdf"))
    assert "Tokyo guide" in text  # no empty boxes, no double spaces
    assert "Канал" in text  # Cyrillic is in Geist
    assert reader.metadata.title == "Tokyo guide"


def test_a_fallback_font_draws_other_scripts(monkeypatch, tmp_path):
    font = tmp_path / "cjk.ttf"
    font.write_bytes(b"")
    monkeypatch.setenv("PDF_FALLBACK_FONT", str(font))
    geist = render_pdf._charset(str(render_pdf.FONTS_DIR / "Geist-Regular.ttf"))
    monkeypatch.setattr(
        render_pdf,
        "_charset",
        lambda path: frozenset(map(ord, "東京")) if path == str(font) else geist,
    )
    report, fallback = render_pdf._prepare_fonts(make_report(title="Tokyo 東京 🚀"))
    assert fallback == str(font)
    assert report.video.title == "Tokyo 東京"  # kept for the fallback; the emoji has no font
