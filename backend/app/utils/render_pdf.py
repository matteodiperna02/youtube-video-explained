"""Render the canonical report as a PDF with the look of the report page (TODO item 3).

Pure Python (fpdf2) with the Geist fonts of the web app, embedded from `fonts/` (SIL OFL):
no browser and no system library, so it works the same on macOS, Linux and in Docker.
A4, selectable text, clickable timestamps (they open the video at that second), PDF
bookmarks for the sections, title and language in the document properties.

Geist covers Latin, Cyrillic and Greek. For other scripts (a Japanese title, for example) a
fallback font is used if one is found: `PDF_FALLBACK_FONT` in `.env`, else a few well-known
system paths. Characters that no font has (emoji, or CJK with no fallback) are left out,
instead of printing empty boxes.
"""

import os
import re
from datetime import datetime
from functools import lru_cache
from pathlib import Path

from fontTools.ttLib import TTFont
from fpdf import FPDF
from fpdf.enums import XPos, YPos

from app.core.schemas import Report
from app.utils.chunking import format_timestamp

FONTS_DIR = Path(__file__).parent / "fonts"
APP_NAME = "YouTube video explained"

# Light palette of the web app (frontend/src/styles/globals.css), converted from oklch.
BRAND = "#0f766e"
BRAND_SOFT = "#dcf9f5"
BRAND_WASH = "#f1fdfb"  # brand-soft at 40% on white: the summary box
FOREGROUND = "#0e181b"
BODY = "#273134"  # foreground at 90%, the section text
MUTED = "#5a6569"
BORDER = "#dbe3e3"
MUTED_BG = "#eff5f5"
WARNING = "#a45e00"
WARNING_SOFT = "#fff4d7"

LANGUAGE_NAMES = {"it": "Italiano", "en": "English"}

# Fonts with wide Unicode coverage, tried in order when a text has characters Geist lacks.
FALLBACK_FONTS = (
    "/System/Library/Fonts/Supplemental/Arial Unicode.ttf",  # macOS
    "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",  # Debian/Ubuntu fonts-noto-cjk
    "/usr/share/fonts/noto-cjk/NotoSansCJK-Regular.ttc",  # Fedora, Arch
    "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",  # Debian/Ubuntu fonts-dejavu
)

PT = 0.3528  # mm per point
MARGIN = 18.0


@lru_cache(maxsize=8)
def _charset(path: str) -> frozenset[int]:
    """Code points a font file can draw."""
    with TTFont(path, fontNumber=0, lazy=True) as font:
        return frozenset(font.getBestCmap())


@lru_cache(maxsize=1)
def _fallback_font() -> str | None:
    for path in (os.getenv("PDF_FALLBACK_FONT"), *FALLBACK_FONTS):
        if path and Path(path).is_file():
            return path
    return None


def _texts(report: Report) -> list[str]:
    s = report.summary
    return [
        report.video.title,
        report.video.channel or "",
        report.video.description or "",
        s.tldr,
        s.conclusions,
        *s.key_points,
        *(part for section in s.sections for part in (section.title, section.content)),
    ]


def _without(chars: set[str], text: str) -> str:
    """`text` without `chars`, with the spaces they leave behind tidied up."""
    if not text or not chars.intersection(text):
        return text
    text = "".join(c for c in text if c not in chars)
    return "\n".join(re.sub(r"[ \t]{2,}", " ", line).strip() for line in text.split("\n"))


def _prepare_fonts(report: Report) -> tuple[Report, str | None]:
    """The fallback font the report needs (if any), and the report without the characters
    that no available font can draw."""
    supported = _charset(str(FONTS_DIR / "Geist-Regular.ttf"))
    used = {c for text in _texts(report) for c in text}
    missing = {c for c in used if ord(c) not in supported and not c.isspace()}
    fallback = None
    if missing and (path := _fallback_font()):
        covered = {c for c in missing if ord(c) in _charset(path)}
        if covered:
            fallback, missing = path, missing - covered
    if not missing:
        return report, fallback
    data = report.model_dump()
    video, summary = data["video"], data["summary"]
    for key in ("title", "channel", "description"):
        video[key] = _without(missing, video[key]) if video[key] else video[key]
    for key in ("tldr", "conclusions"):
        summary[key] = _without(missing, summary[key])
    summary["key_points"] = [_without(missing, p) for p in summary["key_points"]]
    for section in summary["sections"]:
        section["title"] = _without(missing, section["title"])
        section["content"] = _without(missing, section["content"])
    return Report.model_validate(data), fallback


def _line(size: float, leading: float = 1.5) -> float:
    """Line height in mm for a font size in points."""
    return size * PT * leading


class _ReportPdf(FPDF):
    def __init__(self, report: Report, labels: dict[str, str], fallback: str | None):
        super().__init__(orientation="portrait", unit="mm", format="A4")
        self.report = report
        self.labels = labels
        if fallback:
            self.add_font("Fallback", "", fallback)
            self.set_fallback_fonts(["Fallback"], exact_match=False)
        self.add_font("Geist", "", FONTS_DIR / "Geist-Regular.ttf")
        self.add_font("Geist", "B", FONTS_DIR / "Geist-SemiBold.ttf")
        self.add_font("Geist", "I", FONTS_DIR / "Geist-Italic.ttf")
        self.add_font("GeistMedium", "", FONTS_DIR / "Geist-Medium.ttf")
        self.add_font("GeistMono", "", FONTS_DIR / "GeistMono-Medium.ttf")
        self.set_margins(MARGIN, MARGIN + 4, MARGIN)
        self.set_auto_page_break(True, margin=MARGIN + 4)
        self.alias_nb_pages()

    @property
    def content_width(self) -> float:
        return self.w - self.l_margin - self.r_margin

    def font(self, family: str, size: float, color: str, style: str = "") -> None:
        self.set_font(family, style, size)
        self.set_text_color(color)

    # Running header and footer -----------------------------------------------------

    def header(self) -> None:
        if self.page_no() == 1:
            return
        self.set_fill_color(BRAND)
        self.circle(MARGIN + 0.9, 12.4, 0.9, style="F")
        self.font("Geist", 8, MUTED)
        self.set_xy(MARGIN + 3.2, 10)
        self.cell(
            self.content_width - 3.2, 5, self.fit(self.report.video.title, self.content_width - 3.2)
        )
        self.set_draw_color(BORDER)
        self.set_line_width(0.2)
        self.line(MARGIN, 16, self.w - MARGIN, 16)
        self.set_y(self.t_margin)

    def footer(self) -> None:
        r = self.report
        self.set_y(-13)
        self.font("Geist", 7.5, MUTED)
        date = r.meta.created_at[:10]
        text = (
            f"{self.labels['generated']} {r.meta.model} · prompt {r.meta.prompt_version} · {date}"
        )
        self.cell(self.content_width * 0.8, 5, text)
        self.cell(self.content_width * 0.2, 5, f"{self.page_no()} / {{nb}}", align="R")

    def fit(self, text: str, width: float) -> str:
        """`text` cut with an ellipsis to fit on one line of `width` mm (current font)."""
        if self.get_string_width(text) <= width:
            return text
        while text and self.get_string_width(text + "…") > width:
            text = text[:-1]
        return text.rstrip() + "…"

    # Building blocks ---------------------------------------------------------------

    def ensure_space(self, height: float) -> None:
        """New page if `height` mm do not fit, so a heading never ends a page alone."""
        if self.get_y() + height > self.page_break_trigger:
            self.add_page()

    def paragraph(self, text: str, size: float = 10.5, color: str = BODY, width=None, x=None):
        self.font("Geist", size, color)
        if x is not None:
            self.set_x(x)
        self.multi_cell(
            width or self.content_width,
            _line(size, 1.55),
            text,
            align="L",
            new_x=XPos.LMARGIN,
            new_y=YPos.NEXT,
        )

    def text_height(self, text: str, size: float, width: float, family="Geist", style="") -> float:
        self.set_font(family, style, size)
        lines = self.multi_cell(width, _line(size, 1.55), text, dry_run=True, output="LINES")
        return len(lines) * _line(size, 1.55)

    def heading(self, text: str, space_after: float = 8.0) -> None:
        self.ensure_space(space_after + 18)
        if self.get_y() > self.t_margin + 1:  # no gap at the top of a page
            self.ln(7)
        self.start_section(text)
        self.font("Geist", 14.5, FOREGROUND, "B")
        self.cell(self.content_width, _line(14.5, 1.3), text, new_x=XPos.LMARGIN, new_y=YPos.NEXT)
        self.ln(3)

    def pill(
        self,
        x: float,
        y: float,
        text: str,
        family: str,
        size: float,
        fg: str,
        bg: str,
        link: str | None = None,
        pad: float = 1.8,
    ) -> float:
        """A rounded label; returns its width."""
        self.set_font(family, "", size)
        w = self.get_string_width(text) + 2 * pad
        h = _line(size, 1.75)
        self.set_fill_color(bg)
        self.rect(x, y, w, h, style="F", round_corners=True, corner_radius=1.4)
        self.set_text_color(fg)
        self.set_xy(x, y)
        self.cell(w, h, text, align="C", link=link or "")
        return w

    def check_badge(self, x: float, y: float) -> None:
        """Brand-soft circle with a check, as the key points of the page."""
        r = 2.3
        self.set_fill_color(BRAND_SOFT)
        self.circle(x + r, y + r, r, style="F")
        self.set_draw_color(BRAND)
        self.set_line_width(0.4)
        self.polyline(
            [(x + r - 1.1, y + r + 0.05), (x + r - 0.3, y + r + 0.85), (x + r + 1.15, y + r - 0.8)]
        )

    def notice(self, text: str) -> None:
        width = self.content_width - 14
        h = self.text_height(text, 9.5, width) + 6
        self.ensure_space(h)
        y = self.get_y()
        self.set_fill_color(WARNING_SOFT)
        self.set_draw_color("#f3dca6")
        self.set_line_width(0.25)
        self.rect(
            MARGIN, y, self.content_width, h, style="DF", round_corners=True, corner_radius=2.5
        )
        # Warning sign: a triangle with an exclamation mark.
        self.set_draw_color(WARNING)
        self.set_line_width(0.35)
        tx, ty = MARGIN + 4.2, y + 3.4
        self.polyline([(tx, ty + 3.4), (tx + 1.95, ty), (tx + 3.9, ty + 3.4)], polygon=True)
        self.line(tx + 1.95, ty + 1.2, tx + 1.95, ty + 2.2)
        self.line(tx + 1.95, ty + 2.75, tx + 1.95, ty + 2.85)
        self.set_xy(MARGIN + 10, y + 3)
        self.paragraph(text, 9.5, FOREGROUND, width=width, x=MARGIN + 10)
        self.set_y(y + h + 2.5)


def render_report_pdf(report: Report | dict, labels: dict[str, str]) -> bytes:
    if isinstance(report, dict):
        report = Report.model_validate(report)
    report, fallback = _prepare_fonts(report)
    video, summary, meta = report.video, report.summary, report.meta
    L = labels
    pdf = _ReportPdf(report, labels, fallback)
    pdf.set_title(video.title)
    pdf.set_author(video.channel or APP_NAME)
    pdf.set_subject(f"{L['tldr']}: {video.title}")
    pdf.set_creator(APP_NAME)
    pdf.set_lang(summary.language)
    try:
        pdf.set_creation_date(datetime.fromisoformat(meta.created_at))
    except ValueError:
        pass
    pdf.add_page()
    width = pdf.content_width

    # Brand line and app name, as the header of the app.
    pdf.set_fill_color(BRAND)
    pdf.rect(0, 0, pdf.w, 1.6, style="F")
    pdf.set_y(MARGIN - 4)
    pdf.font("GeistMedium", 8.5, BRAND)
    pdf.set_char_spacing(0.3)
    pdf.cell(width, 5, APP_NAME.upper(), new_x=XPos.LMARGIN, new_y=YPos.NEXT)
    pdf.set_char_spacing(0)
    pdf.ln(5)

    # Title and meta line.
    pdf.font("Geist", 22, FOREGROUND, "B")
    pdf.multi_cell(
        width, _line(22, 1.22), video.title, align="L", new_x=XPos.LMARGIN, new_y=YPos.NEXT
    )
    pdf.ln(3.5)
    y = pdf.get_y()
    x = MARGIN
    row_h = _line(9.5, 1.75)
    if video.channel:
        pdf.font("GeistMedium", 9.5, FOREGROUND)
        w = pdf.get_string_width(video.channel)
        pdf.set_xy(x, y)
        pdf.cell(w, row_h, video.channel)
        x += w + 4.5
    if video.duration_seconds:
        # Clock icon, then the length.
        pdf.set_draw_color(MUTED)
        pdf.set_line_width(0.3)
        cx, cy = x + 1.5, y + row_h / 2
        pdf.circle(cx, cy, 1.5)
        pdf.polyline([(cx, cy - 0.85), (cx, cy), (cx + 0.7, cy + 0.45)])
        pdf.font("Geist", 9.5, MUTED)
        text = format_timestamp(video.duration_seconds)
        w = pdf.get_string_width(text)
        pdf.set_xy(x + 4, y)
        pdf.cell(w, row_h, text)
        x += 4 + w + 4.5
    w = pdf.pill(
        x,
        y + (row_h - _line(8, 1.75)) / 2,
        LANGUAGE_NAMES[summary.language],
        "GeistMedium",
        8,
        FOREGROUND,
        MUTED_BG,
    )
    x += w + 4.5
    pdf.font("Geist", 9.5, BRAND)
    watch = f"{L['watch']} ↗"
    pdf.set_xy(x, y)
    pdf.cell(pdf.get_string_width(watch), row_h, watch, link=str(video.url))
    pdf.set_xy(MARGIN, y + row_h + 6)
    pdf.set_draw_color(BORDER)
    pdf.set_line_width(0.25)
    pdf.line(MARGIN, pdf.get_y(), MARGIN + width, pdf.get_y())
    pdf.ln(7)

    if meta.transcript_auto_generated:
        pdf.notice(L["auto_subs"])
    if meta.low_speech:
        pdf.notice(L["low_speech"])

    # Summary box; a summary longer than a page goes without the box.
    pad = 6.0
    label_h = _line(8, 1.4)
    text_h = pdf.text_height(summary.tldr, 12, width - 2 * pad)
    box_h = pad + label_h + 2.5 + text_h + pad - 1
    boxed = box_h <= pdf.page_break_trigger - pdf.t_margin
    pdf.ensure_space(box_h if boxed else label_h + 2.5 + _line(12, 1.55) * 3)
    pdf.start_section(L["tldr"])
    y = pdf.get_y()
    inset = pad if boxed else 0
    if boxed:
        pdf.set_fill_color(BRAND_WASH)
        pdf.set_draw_color(BORDER)
        pdf.set_line_width(0.25)
        pdf.rect(MARGIN, y, width, box_h, style="DF", round_corners=True, corner_radius=4)
    pdf.set_xy(MARGIN + inset, y + inset)
    pdf.font("Geist", 8, BRAND, "B")
    pdf.set_char_spacing(0.5)
    pdf.cell(width - 2 * inset, label_h, L["tldr"].upper())
    pdf.set_char_spacing(0)
    pdf.set_xy(MARGIN + inset, y + inset + label_h + 2.5)
    pdf.paragraph(summary.tldr, 12, FOREGROUND, width=width - 2 * inset, x=MARGIN + inset)
    if boxed:
        pdf.set_y(y + box_h)

    # Key points.
    if summary.key_points:
        pdf.heading(L["key_points"])
        for point in summary.key_points:
            pdf.ensure_space(_line(10.5, 1.55) * 2)
            y = pdf.get_y()
            pdf.check_badge(MARGIN, y + 0.2)
            pdf.paragraph(point, 10.5, FOREGROUND, width=width - 8, x=MARGIN + 8)
            pdf.ln(2.2)

    # Sections, each with its timestamp.
    if summary.sections:
        pdf.heading(L["sections"])
        for i, s in enumerate(summary.sections):
            if i:
                pdf.ln(5)
            stamp = format_timestamp(s.start_seconds)
            pdf.set_font("GeistMono", "", 8)
            pill_w = pdf.get_string_width(f"▶ {stamp}") + 3.6
            title_w = width - pill_w - 3
            title_h = pdf.text_height(s.title, 11, title_w, style="B")
            pdf.ensure_space(title_h + 3 + _line(10.5, 1.55) * 2)
            pdf.start_section(f"{stamp}  {s.title}", level=1)
            y = pdf.get_y()
            link = f"{video.url}&t={s.start_seconds}s"
            pdf.pill(MARGIN, y + 0.15, f"▶ {stamp}", "GeistMono", 8, BRAND, BRAND_SOFT, link)
            pdf.font("Geist", 11, FOREGROUND, "B")
            pdf.set_xy(MARGIN + pill_w + 3, y)
            pdf.multi_cell(
                title_w, _line(11, 1.55), s.title, align="L", new_x=XPos.LMARGIN, new_y=YPos.NEXT
            )
            pdf.ln(1.5)
            pdf.paragraph(s.content)

    # Conclusions.
    pdf.heading(L["conclusions"])
    pdf.paragraph(summary.conclusions, 10.5, FOREGROUND)

    # Video description, small, as the folded box at the end of the page.
    pdf.ln(9)
    description = video.description or L["no_description"]
    pdf.ensure_space(30)
    pdf.start_section(L["description"])
    pdf.set_draw_color(BORDER)
    pdf.set_line_width(0.25)
    pdf.line(MARGIN, pdf.get_y(), MARGIN + width, pdf.get_y())
    pdf.ln(4)
    pdf.font("GeistMedium", 9, FOREGROUND)
    pdf.cell(width, _line(9, 1.5), L["description"], new_x=XPos.LMARGIN, new_y=YPos.NEXT)
    pdf.ln(1.5)
    if video.description:
        pdf.paragraph(description, 8.5, MUTED)
    else:
        pdf.font("Geist", 8.5, MUTED, "I")
        pdf.multi_cell(
            width, _line(8.5, 1.55), description, align="L", new_x=XPos.LMARGIN, new_y=YPos.NEXT
        )

    return bytes(pdf.output())
