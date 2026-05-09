"""Generate forensic-style PDF reports with structured bordered sections."""

import math
import re
from io import BytesIO
from datetime import datetime
from xml.sax.saxutils import escape
from reportlab.lib.pagesizes import A4
from reportlab.lib.units import cm, mm
from reportlab.lib.colors import HexColor
from reportlab.platypus import (
    SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle, HRFlowable,
)
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.enums import TA_CENTER, TA_LEFT, TA_RIGHT, TA_JUSTIFY

# ── Report Color Palette ─────────────────────────────────────────────
DARK_MAROON = HexColor("#4A151D")
WHITE = HexColor("#FFFFFF")
MUTED_BORDER = HexColor("#9CA3AF")
DARK_TEXT = HexColor("#1F2937")
MEDIUM_TEXT = HexColor("#4B5563")
LIGHT_TEXT = HexColor("#6B7280")
PAGE_FRAME = HexColor("#4B5563")
BAR_EMPTY = HexColor("#E5E7EB")
SECTION_DIVIDER = HexColor("#D1D5DB")
BAR_COLORS = [
    HexColor("#881337"),
    HexColor("#92400E"),
    HexColor("#4D7C0F"),
    HexColor("#5B21B6"),
]
PAGE_WIDTH, PAGE_HEIGHT = A4
MARGIN = 2.5 * cm
CONTENT_WIDTH = PAGE_WIDTH - 2 * MARGIN
SEC_PAD = 0.25 * cm


def _section_title_bar(title, styles, section_number=None):
    """Build a dark maroon title bar spanning the full content width.

    The title bar is a single-row table with dark background, bold white
    text, and a thin bottom border. Content flows freely below it.
    """
    prefix = f"{section_number}. " if section_number else ""
    title_para = Paragraph(f"<b>{prefix}{title}</b>", styles["SectionTitle"])
    t = Table([[title_para]], colWidths=[CONTENT_WIDTH])
    t.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (0, 0), DARK_MAROON),
        ("LEFTPADDING", (0, 0), (0, 0), SEC_PAD),
        ("RIGHTPADDING", (0, 0), (0, 0), SEC_PAD),
        ("TOPPADDING", (0, 0), (0, 0), 0.15 * cm),
        ("BOTTOMPADDING", (0, 0), (0, 0), 0.15 * cm),
        ("LINEBELOW", (0, 0), (0, 0), 0.5, MUTED_BORDER),
    ]))
    return t


def _bordered_content(content_elements):
    """Wrap content flowables stacked vertically in a thin bordered box.

    Each element gets its own row. Borders are outer perimeter only
    (no internal grid lines). Use for short content that fits one page.
    """
    inner = content_elements if isinstance(content_elements, list) else [content_elements]
    data = [[el] for el in inner]
    n = len(data)
    t = Table(data, colWidths=[CONTENT_WIDTH])
    style_cmds = [
        ("LINEABOVE", (0, 0), (-1, 0), 0.3, SECTION_DIVIDER),
        ("LINEBELOW", (0, n - 1), (-1, n - 1), 0.3, SECTION_DIVIDER),
        ("LINEBEFORE", (0, 0), (-1, n - 1), 0.3, SECTION_DIVIDER),
        ("LINEAFTER", (0, 0), (-1, n - 1), 0.3, SECTION_DIVIDER),
        ("LEFTPADDING", (0, 0), (-1, -1), SEC_PAD),
        ("RIGHTPADDING", (0, 0), (-1, -1), SEC_PAD),
        ("TOPPADDING", (0, 0), (-1, -1), 0.2 * cm),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 0.2 * cm),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
    ]
    t.setStyle(TableStyle(style_cmds))
    return t


def _compute_analytics(text: str) -> dict:
    """Compute heuristic rewrite analytics from output text.

    These are approximate metrics for report purposes only —
    not validated against human judgments.
    """
    sentences = [s.strip() for s in re.split(r'[.!?]+', text) if s.strip()]
    words = text.split()
    total_words = len(words)
    total_sentences = len(sentences)

    if total_words == 0 or total_sentences == 0:
        return {
            "human_tone_score": 50,
            "sentence_variation": 50,
            "readability": 50,
            "academic_tone": 50,
        }

    unique_words = len(set(w.lower().strip(".,;:!?\"'()") for w in words))
    lexical_diversity = unique_words / total_words if total_words > 0 else 0

    sent_lengths = [len(s.split()) for s in sentences]
    avg_sent_len = sum(sent_lengths) / len(sent_lengths)
    if len(sent_lengths) > 1:
        sent_variance = sum((l - avg_sent_len) ** 2 for l in sent_lengths) / len(sent_lengths)
        sent_std = math.sqrt(sent_variance)
    else:
        sent_std = 0

    avg_word_len = sum(len(w.strip(".,;:!?\"'()")) for w in words) / total_words

    # ── Human Tone Score ──────────────────────────────────────────────
    diversity_score = min(100, lexical_diversity * 200)
    cv = sent_std / max(1, avg_sent_len)
    variation_score = min(100, cv * 150)
    human_tone = min(100, int(diversity_score * 0.6 + variation_score * 0.4))

    # ── Sentence Variation ────────────────────────────────────────────
    sentence_variation = min(100, int(cv * 100))

    # ── Readability (approximate Flesch Reading Ease) ─────────────────
    def _count_syllables(word: str) -> int:
        w = word.lower().strip(".,;:!?\"'()")
        if not w:
            return 1
        vowel_groups = len(re.findall(r'[aeiouy]+', w))
        return max(1, vowel_groups)

    total_syllables = sum(_count_syllables(w) for w in words)
    syllables_per_word = total_syllables / total_words if total_words > 0 else 0
    readability_raw = 206.835 - 1.015 * avg_sent_len - 84.6 * syllables_per_word
    readability = max(0, min(100, int(readability_raw)))

    # ── Academic Tone Level ───────────────────────────────────────────
    academic_words = {
        "thus", "therefore", "furthermore", "consequently", "significant",
        "analysis", "methodology", "hypothesis", "empirical", "theoretical",
        "moreover", "notably", "accordingly", "subsequently", "implementation",
        "demonstrate", "correlation", "implication", "proposition", "substantiate",
        "nevertheless", "nonetheless", "conversely", "alternatively", "heretofore",
    }
    academic_count = sum(1 for w in words if w.lower().strip(".,;:!?\"'()") in academic_words)
    academic_ratio = academic_count / total_words if total_words > 0 else 0
    academic_tone = min(100, int(academic_ratio * 500 + avg_word_len * 8))

    return {
        "human_tone_score": human_tone,
        "sentence_variation": sentence_variation,
        "readability": readability,
        "academic_tone": academic_tone,
    }


def _progress_bar(score: int, max_score: int = 100, bar_width: float = 8.8 * cm, bar_height: float = 0.3 * cm, color=HexColor("#881337")):
    """Build a thin progress bar for report use (nested Table)."""
    pct = min(1.0, max(0.0, score / max_score))
    colored = max(0.5 * mm, pct * bar_width)
    empty = max(0.5 * mm, (1 - pct) * bar_width)
    data = [["", ""]]
    bar = Table(data, colWidths=[colored, empty], rowHeights=[bar_height])
    bar.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (0, 0), color),
        ("BACKGROUND", (1, 0), (1, 0), BAR_EMPTY),
        ("LEFTPADDING", (0, 0), (-1, -1), 0),
        ("RIGHTPADDING", (0, 0), (-1, -1), 0),
        ("TOPPADDING", (0, 0), (-1, -1), 0),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 0),
    ]))
    return bar


def _build_report_info(meta: dict, styles):
    rows = [
        [
            Paragraph("<b>PROPERTY</b>", styles["TableHeader"]),
            Paragraph("<b>VALUE</b>", styles["TableHeader"]),
        ]
    ]

    if meta.get("generated"):
        rows.append(["Generated", meta["generated"]])

    if meta.get("model_used"):
        rows.append(["Model", meta["model_used"]])

    if meta.get("tone"):
        rows.append(["Tone", meta["tone"].capitalize()])

    if meta.get("strength"):
        rows.append(["Strength", meta["strength"].capitalize()])

    if meta.get("passes"):
        rows.append(["Passes", str(meta["passes"])])

    if meta.get("char_count"):
        rows.append(["Characters", f"{int(meta['char_count']):,}"])

    table = Table(
        rows,
        colWidths=[5 * cm, CONTENT_WIDTH - (5 * cm)],
        repeatRows=1,
    )

    table.setStyle(TableStyle([

        ("BACKGROUND", (0, 0), (-1, 0), HexColor("#E5E7EB")),
        ("TEXTCOLOR", (0, 0), (-1, 0), DARK_TEXT),

        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [
            WHITE,
            HexColor("#F9FAFB")
        ]),

        ("BOX", (0, 0), (-1, -1), 0.8, PAGE_FRAME),

        ("INNERGRID", (0, 0), (-1, -1), 0.35, SECTION_DIVIDER),

        ("TOPPADDING", (0, 0), (-1, -1), 9),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 9),

        ("LEFTPADDING", (0, 0), (-1, -1), 10),
        ("RIGHTPADDING", (0, 0), (-1, -1), 10),

        ("FONTNAME", (0, 1), (0, -1), "Helvetica-Bold"),
        ("FONTNAME", (1, 1), (1, -1), "Helvetica"),

        ("TEXTCOLOR", (0, 1), (-1, -1), DARK_TEXT),

        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
    ]))

    return table


def _build_analytics_content(analytics: dict, styles):

    metrics = [
        ("Human Tone Score", analytics.get("human_tone_score", 0)),
        ("Sentence Variation", analytics.get("sentence_variation", 0)),
        ("Readability", analytics.get("readability", 0)),
        ("Academic Tone Level", analytics.get("academic_tone", 0)),
    ]

    rows = [
        [
            Paragraph("<b>METRIC</b>", styles["TableHeader"]),
            Paragraph("<b>SCORE</b>", styles["TableHeader"]),
        ]
    ]

    for label, score in metrics:
        rows.append([
            label,
            f"{score}/100"
        ])

    table = Table(
        rows,
        colWidths=[CONTENT_WIDTH - (3 * cm), 3 * cm],
        repeatRows=1,
    )

    table.setStyle(TableStyle([

        ("BACKGROUND", (0, 0), (-1, 0), HexColor("#E5E7EB")),
        ("TEXTCOLOR", (0, 0), (-1, 0), DARK_TEXT),

        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [
            WHITE,
            HexColor("#F9FAFB")
        ]),

        ("BOX", (0, 0), (-1, -1), 0.8, PAGE_FRAME),

        ("INNERGRID", (0, 0), (-1, -1), 0.35, SECTION_DIVIDER),

        ("TOPPADDING", (0, 0), (-1, -1), 10),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 10),

        ("LEFTPADDING", (0, 0), (-1, -1), 10),
        ("RIGHTPADDING", (0, 0), (-1, -1), 10),

        ("FONTNAME", (0, 1), (0, -1), "Helvetica-Bold"),
        ("FONTNAME", (1, 1), (1, -1), "Helvetica-Bold"),

        ("ALIGN", (1, 1), (1, -1), "RIGHT"),

        ("TEXTCOLOR", (0, 1), (-1, -1), DARK_TEXT),

        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
    ]))

    disclaimer_table = Table(
        [[
            Paragraph(
                "<i>Heuristic scores for report reference only.</i>",
                styles["Disclaimer"]
            )
        ]],
        colWidths=[CONTENT_WIDTH]
    )

    disclaimer_table.setStyle(TableStyle([
        ("BOX", (0, 0), (-1, -1), 0.35, SECTION_DIVIDER),

        ("TOPPADDING", (0, 0), (-1, -1), 8),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 8),

        ("LEFTPADDING", (0, 0), (-1, -1), 8),
        ("RIGHTPADDING", (0, 0), (-1, -1), 8),

        ("BACKGROUND", (0, 0), (-1, -1), HexColor("#FAFAFA")),
    ]))

    return [
        table,
        Spacer(1, 0.15 * cm),
        disclaimer_table
    ]


def _build_humanized_content(text: str, styles) -> list:
    """Build HUMANIZED OUTPUT paragraphs as free-flowing flowables."""
    result = []
    for paragraph in text.split("\n"):
        stripped = paragraph.strip()
        if stripped:
            result.append(Paragraph(escape(stripped), styles["Body"]))
        else:
            result.append(Spacer(1, 0.15 * cm))
    return result


def _build_disclaimer(styles) -> list:
    """Build AI DISCLAIMER content."""
    return [Paragraph(
        "This report was generated by VijayaMuchata, a local AI rewriting engine. "
        "All processing occurred on-device. No text data was transmitted externally. "
        "Rewrite analytics are heuristic approximations for reference only and should not "
        "be considered authoritative measurements of text quality or authenticity.",
        styles["Disclaimer"],
    )]


def _draw_page(canvas, doc):
    """Draw page frame, footer, and page number on every page."""
    canvas.saveState()

    inset = 0.5 * cm
    canvas.setStrokeColor(PAGE_FRAME)
    canvas.setLineWidth(0.4)
    canvas.rect(
        MARGIN - inset,
        MARGIN - inset,
        PAGE_WIDTH - 2 * MARGIN + 2 * inset,
        PAGE_HEIGHT - 2 * MARGIN + 2 * inset,
    )

    footer_y = 1.6 * cm
    canvas.setStrokeColor(MUTED_BORDER)
    canvas.setLineWidth(0.4)
    canvas.line(MARGIN, footer_y, PAGE_WIDTH - MARGIN, footer_y)

    canvas.setFont("Helvetica", 7)
    canvas.setFillColor(LIGHT_TEXT)
    canvas.drawString(
        MARGIN,
        1.1 * cm,
        "Developed by Pavanreddy Kasara",
    )

    canvas.setFont("Helvetica", 6.5)
    canvas.drawString(
        MARGIN,
        0.55 * cm,
        "\u00a9 2026 VijayaMuchata.tech",
    )

    canvas.drawRightString(
        PAGE_WIDTH - MARGIN,
        0.55 * cm,
        f"Page {canvas.getPageNumber()}",
    )

    canvas.restoreState()


def generate_pdf(text: str, meta: dict | None = None) -> BytesIO:
    """Build a forensic-style PDF report with structured numbered sections.

    Parameters
    ----------
    text : str
        The humanized text content.
    meta : dict or None
        Optional metadata dict with keys: title, generated, model_used, tone,
        strength, passes, latency_ms, chunks_total, char_count.

    Returns
    -------
    BytesIO
        In-memory PDF file buffer.
    """
    buf = BytesIO()
    meta = meta or {}

    doc = SimpleDocTemplate(
        buf,
        pagesize=A4,
        leftMargin=MARGIN,
        rightMargin=MARGIN,
        topMargin=2.5 * cm,
        bottomMargin=2.5 * cm,
    )

    # ── Styles ────────────────────────────────────────────────────────
    base_styles = getSampleStyleSheet()

    s_brand_title = ParagraphStyle(
        "BrandTitle",
        parent=base_styles["Heading1"],
        alignment=TA_CENTER,
        spaceBefore=0,
        spaceAfter=0,
        fontSize=20,
        leading=26,
        textColor=DARK_MAROON,
        fontName="Helvetica-Bold",
    )

    s_tagline = ParagraphStyle(
        "Tagline",
        parent=base_styles["Normal"],
        alignment=TA_CENTER,
        spaceBefore=0,
        spaceAfter=0,
        fontSize=9.5,
        leading=13,
        textColor=MEDIUM_TEXT,
    )

    s_section_title = ParagraphStyle(
        "SectionTitle",
        parent=base_styles["Heading2"],
        alignment=TA_LEFT,
        spaceBefore=0,
        spaceAfter=0,
        fontSize=10,
        leading=13,
        textColor=WHITE,
        fontName="Helvetica-Bold",
    )

    s_meta_label = ParagraphStyle(
        "MetaLabel",
        parent=base_styles["Normal"],
        fontSize=8.5,
        leading=11,
        textColor=MEDIUM_TEXT,
        fontName="Helvetica-Bold",
    )

    s_meta_value = ParagraphStyle(
        "MetaValue",
        parent=base_styles["Normal"],
        fontSize=8.5,
        leading=11,
        textColor=DARK_TEXT,
    )

    s_analytics_label = ParagraphStyle(
        "AnalyticsLabel",
        parent=base_styles["Normal"],
        fontSize=9,
        leading=12,
        textColor=DARK_TEXT,
        fontName="Helvetica-Bold",
    )

    s_analytics_score = ParagraphStyle(
        "AnalyticsScore",
        parent=base_styles["Normal"],
        alignment=TA_RIGHT,
        fontSize=9,
        leading=12,
        textColor=DARK_TEXT,
        fontName="Helvetica-Bold",
    )

    s_body = ParagraphStyle(
        "VijayaBody",
        parent=base_styles["Normal"],
        alignment=TA_JUSTIFY,
        fontSize=10,
        leading=16,
        spaceAfter=5,
        textColor=DARK_TEXT,
        fontName="Times-Roman",
    )

    s_disclaimer = ParagraphStyle(
        "Disclaimer",
        parent=base_styles["Normal"],
        alignment=TA_CENTER,
        fontSize=7.5,
        leading=10,
        textColor=LIGHT_TEXT,
    )

    s_table_header = ParagraphStyle(
        "TableHeader",
        parent=base_styles["Normal"],
        alignment=TA_LEFT,
        fontSize=8.5,
        leading=10,
        textColor=DARK_TEXT,
        fontName="Helvetica-Bold",
    )

    styles = {
        "BrandTitle": s_brand_title,
        "Tagline": s_tagline,
        "SectionTitle": s_section_title,
        "MetaLabel": s_meta_label,
        "MetaValue": s_meta_value,
        "AnalyticsLabel": s_analytics_label,
        "AnalyticsScore": s_analytics_score,
        "Body": s_body,
        "Disclaimer": s_disclaimer,
        "TableHeader": s_table_header,
    }

    # ── Build Content ─────────────────────────────────────────────────
    elements = []

    # ── Brand Header ─────────────────────────────────────────────────
    elements.append(Paragraph("VijayaMuchata", styles["BrandTitle"]))
    elements.append(Spacer(1, 0.1 * cm))
    elements.append(Paragraph(
        "<i>Making AI Writing Feel Human Again</i>",
        styles["Tagline"],
    ))
    elements.append(Spacer(1, 0.25 * cm))
    elements.append(HRFlowable(
        width="100%", thickness=0.6, color=MUTED_BORDER,
        spaceBefore=0, spaceAfter=0,
    ))
    elements.append(Spacer(1, 0.4 * cm))

    # ── Section 1: REPORT INFORMATION ────────────────────────────────
    has_meta = any(k in meta for k in ("model_used", "tone", "strength", "passes", "latency_ms"))
    if has_meta:
        elements.append(_section_title_bar(
            "REPORT INFORMATION", styles, section_number=1,
        ))
        elements.append(_build_report_info(meta, styles))
        elements.append(Spacer(1, 0.4 * cm))

    # ── Section 2: REWRITE ANALYTICS ─────────────────────────────────
    analytics = _compute_analytics(text)
    elements.append(_section_title_bar(
        "REWRITE ANALYTICS", styles, section_number=2,
    ))
    elements.extend(_build_analytics_content(analytics, styles))
    elements.append(Spacer(1, 0.4 * cm))

    # ── Section 3: HUMANIZED OUTPUT ──────────────────────────────────
    elements.append(_section_title_bar(
        "HUMANIZED OUTPUT", styles, section_number=3,
    ))
    for para in _build_humanized_content(text, styles):
        elements.append(para)
    elements.append(Spacer(1, 0.4 * cm))

    # ── Section 4: AI DISCLAIMER ─────────────────────────────────────
    elements.append(_section_title_bar(
        "AI DISCLAIMER", styles, section_number=4,
    ))
    elements.append(_bordered_content(_build_disclaimer(styles)))

    doc.build(elements, onFirstPage=_draw_page, onLaterPages=_draw_page)
    buf.seek(0)
    return buf
