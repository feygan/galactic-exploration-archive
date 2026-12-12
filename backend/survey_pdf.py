"""Typeset the Survey Directorate's dark field report."""

from io import BytesIO
from pathlib import Path
import re
from typing import NamedTuple
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.utils import ImageReader
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import (
    BaseDocTemplate, CondPageBreak, Frame, Image, NextPageTemplate, PageBreak, PageTemplate, Paragraph, Spacer,
)


BACKGROUND = colors.HexColor("#0C202D")
TEXT = colors.HexColor("#F0F5F4")
MINT = colors.HexColor("#8BE4D2")
MUTED = colors.HexColor("#ABC5CC")
RULE = colors.HexColor("#42858B")
MARGIN = 54
HEADER = 74
FOOTER = 55
FONTS = Path(__file__).with_name("report_assets") / "fonts"
ART_CAPTIONS = {
    "planet": "Interpretive planetary plate",
    "archaeology": "Interpretive archaeology plate",
    "construct": "Interpretive xenotechnology plate",
    "custom": "Reference artwork",
}
ARCHAEOLOGY_HEADINGS = {
    "Site Survey", "Government and Daily Life",
    "Technology and Wider Reach", "Decline and Disappearance",
}


class Palette(NamedTuple):
    background: colors.Color
    text: colors.Color
    muted: colors.Color
    rule: colors.Color
    accent: colors.Color


PALETTES = {
    "scientific-journal": ("#F6F7F8", "#172331", "#43536A", "#95A6B8", "#27486D"),
    "expedition-field-notes": ("#F4EAD5", "#2C2114", "#5F4D37", "#A9926C", "#704620"),
    "command-briefing": ("#142229", "#F2F6F6", "#BBCED0", "#66838B", "#DAE89A"),
    "reference-atlas": ("#EAF6F5", "#193135", "#3B5C5B", "#83ACA7", "#16616F"),
    "archival-folio": ("#F5EEE3", "#2A2220", "#654F4F", "#B8988E", "#713747"),
    "technical-bulletin": ("#08243F", "#F0F7FF", "#B1CCE0", "#467CA7", "#67E3ED"),
    "public-exhibit": ("#252039", "#FFF3E6", "#D6C4E1", "#956B9C", "#FFB687"),
    "frontier-field-circular": ("#20281E", "#EEF0DD", "#C0CCB0", "#839466", "#EBCC8C"),
    "minimal-print": ("#FFFFFF", "#141414", "#444444", "#777777", "#252525"),
}
DEFAULT_PALETTE = Palette(BACKGROUND, TEXT, MUTED, RULE, MINT)
TITLE_SIZES = {"command-briefing": 30, "public-exhibit": 40, "minimal-print": 27, "technical-bulletin": 31}


def survey_palette(document):
    if document.get("mode") in ("initial", "resurvey") and (preset := PALETTES.get(document.get("reportStyle"))):
        return Palette(*(colors.HexColor(value) for value in preset))
    return DEFAULT_PALETTE


def branding_accent(document, palette):
    value = (document.get("branding") or {}).get("accentColor")
    if not isinstance(value, str) or re.fullmatch(r"#[0-9a-fA-F]{6}", value) is None:
        return palette.accent
    accent = colors.HexColor(value)
    if palette is not DEFAULT_PALETTE:
        if document["reportStyle"] == "minimal-print":
            return palette.accent
        accent = colors.linearlyInterpolatedColor(palette.accent, accent, 0, 1, 0.25)
    while contrast(accent, palette.background) < 4.5:
        accent = colors.linearlyInterpolatedColor(accent, palette.text, 0, 1, 0.25)
    return accent


def contrast(foreground, background):
    def luminance(colour):
        linear = [v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4 for v in colour.rgb()]
        return sum(weight * value for weight, value in zip((0.2126, 0.7152, 0.0722), linear))

    lighter, darker = sorted((luminance(foreground), luminance(background)), reverse=True)
    return (lighter + 0.05) / (darker + 0.05)


def type_styles(document=None):
    for font, filename in (("Survey-Regular", "Barlow-Regular.ttf"), ("Survey-Heading", "Barlow-SemiBold.ttf")):
        if font not in pdfmetrics.getRegisteredFontNames():
            pdfmetrics.registerFont(TTFont(font, str(FONTS / filename)))
    document = document or {}
    palette = survey_palette(document)
    accent = branding_accent(document, palette)
    title_size = 35 if palette is DEFAULT_PALETTE else TITLE_SIZES.get(document["reportStyle"], 35)
    return {
        "eyebrow": ParagraphStyle(
            "eyebrow", fontName="Courier", fontSize=9, leading=14, textColor=accent, spaceAfter=7,
        ),
        "title": ParagraphStyle(
            "title", fontName="Survey-Heading", fontSize=title_size, leading=title_size + 4,
            textColor=palette.text, spaceAfter=11,
        ),
        "subtitle": ParagraphStyle(
            "subtitle", fontName="Survey-Regular", fontSize=13, leading=17, textColor=palette.muted,
        ),
        "section": ParagraphStyle(
            "section", fontName="Survey-Heading", fontSize=17, leading=21, spaceBefore=15, spaceAfter=7,
            textColor=accent, keepWithNext=True,
        ),
        "body": ParagraphStyle(
            "body", fontName="Survey-Regular", fontSize=11.5, leading=16.2, spaceAfter=8, textColor=palette.text,
        ),
        "fragment": ParagraphStyle(
            "fragment", fontName="Survey-Regular", fontSize=11, leading=15.5,
            leftIndent=15, rightIndent=13, borderPadding=8, borderWidth=0.65,
            borderColor=palette.rule, textColor=palette.text, spaceBefore=10, spaceAfter=15,
        ),
        "reading": ParagraphStyle(
            "reading", fontName="Survey-Regular", fontSize=10.6, leading=14.4, spaceAfter=4, textColor=palette.text,
        ),
        "subheading": ParagraphStyle(
            "subheading", fontName="Survey-Heading", fontSize=11.8, leading=15.2, spaceBefore=7, spaceAfter=4,
            textColor=accent, keepWithNext=True,
        ),
        "caption": ParagraphStyle(
            "caption", fontName="Survey-Regular", fontSize=10.4, leading=14, spaceBefore=9, textColor=palette.muted,
        ),
    }


def para(value, style):
    return Paragraph(escape(str(value)).replace("\n", "<br/>"), style)


def title_branding(document, styles):
    profile = document.get("branding") or {}
    text = [profile.get("letterhead")]
    organisation = profile.get("organisation")
    if organisation != document["directorate"]:
        text.append(organisation)
    text.append(profile.get("motto"))
    reference = "   /   ".join(value for value in (document.get("classification"), document.get("reportIdentifier")) if value)
    return ([para(value, styles["subtitle"]) for value in dict.fromkeys(text) if value]
            + ([para(reference, styles["eyebrow"])] if reference else []))


def fit_text(value, width, font, size):
    if pdfmetrics.stringWidth(value, font, size) <= width:
        return value
    while value and pdfmetrics.stringWidth(value + "…", font, size) > width:
        value = value[:-1]
    return value.rstrip() + "…"


def page_template(name, pagesize, document, emblem=None):
    width, height = pagesize
    palette = survey_palette(document)
    accent = branding_accent(document, palette)
    picture = ImageReader(BytesIO(emblem)) if emblem else None
    heading_width = width - 2 * MARGIN - (41 if picture else 0)

    def draw_header(canvas, layout):
        canvas.saveState()
        canvas.setFillColor(palette.background)
        canvas.rect(0, 0, width, height, stroke=0, fill=1)
        canvas.setLineWidth(0.55)
        canvas.setStrokeColor(palette.rule)
        canvas.line(MARGIN, height - 58, width - MARGIN, height - 58)
        canvas.line(MARGIN, 40, width - MARGIN, 40)
        canvas.setFillColor(accent)
        canvas.setFont("Survey-Heading", 10)
        issuer = fit_text(document["issuer"], heading_width, "Survey-Heading", 10)
        canvas.drawString(MARGIN, height - 31, issuer)
        canvas.setFillColor(palette.muted)
        canvas.setFont("Courier", 8.2)
        department = fit_text(document["directorate"].upper(), heading_width, "Courier", 8.2)
        canvas.drawString(MARGIN, height - 45, department)
        if picture:
            canvas.drawImage(picture, width - MARGIN - 28, height - 49, width=28, height=28,
                             preserveAspectRatio=True, anchor="c", mask="auto")
        locator = fit_text(document["subtitle"], width - 2 * MARGIN - 55, "Survey-Regular", 8.6)
        canvas.setFont("Survey-Regular", 8.6)
        canvas.drawString(MARGIN, 25, locator)
        canvas.setFont("Courier", 8.2)
        canvas.drawRightString(width - MARGIN, 25, f"{layout.page:02}")
        canvas.restoreState()

    frame = Frame(
        MARGIN, FOOTER, width - 2 * MARGIN, height - HEADER - FOOTER,
        leftPadding=0, rightPadding=0, topPadding=0, bottomPadding=0,
    )
    return PageTemplate(id=name, frames=[frame], pagesize=pagesize, onPage=draw_header)


def classify_plate(asset):
    kind = asset.get("kind", asset.get("type", "planet"))
    return {
        "natural": "planet", "planetary": "planet", "planet": "planet",
        "ruins": "archaeology", "archaeology": "archaeology",
        "xenotechnology": "construct", "construct": "construct",
    }.get(kind, "custom")


def append_plate(elements, style, asset, *, following_template="report"):
    data = asset.get("bytes", asset.get("image_bytes"))
    if isinstance(data, bytes):
        source = BytesIO(data)
    else:
        source = str(asset["path"])
    source_width, source_height = ImageReader(source).getSize()
    if isinstance(source, BytesIO):
        source.seek(0)
    is_wide = source_width / source_height >= 1.12
    width, height = landscape(A4) if is_wide else A4
    kind = classify_plate(asset)
    title = str(asset.get("title") or ART_CAPTIONS[kind])
    caption = asset.get("caption")
    default_caption = ART_CAPTIONS[kind] + "."
    if kind != "custom":
        default_caption += " Depicted features are a visual interpretation of the survey."
    elif not caption:
        default_caption += " The image is supplied for context."
    caption = default_caption + (" " + str(caption) if caption else "")
    title_block = para(title, style["section"])
    caption_block = para(caption, style["caption"])
    frame_width = width - 2 * MARGIN
    title_height = title_block.wrap(frame_width, height)[1]
    caption_height = caption_block.wrap(frame_width, height)[1]
    frame_height = height - HEADER - FOOTER - title_height - caption_height - 41
    if frame_height < 50:
        raise ValueError("The selected plate caption is too long.")
    scale = min(frame_width / source_width, frame_height / source_height)
    elements.extend([
        NextPageTemplate("plate-landscape" if is_wide else "plate-portrait"),
        PageBreak(), title_block,
        Image(source, width=source_width * scale, height=source_height * scale),
        caption_block, NextPageTemplate(following_template),
    ])


def render(document, artwork=None, *, emblem=None):
    style = type_styles(document)
    buffer = BytesIO()
    pdf = BaseDocTemplate(
        buffer, pagesize=A4, title=document["title"], author=document["issuer"],
        subject=document["subtitle"], allowSplitting=True,
    )
    pdf.addPageTemplates([
        page_template("report", A4, document, emblem),
        page_template("plate-portrait", A4, document, emblem),
        page_template("plate-landscape", landscape(A4), document, emblem),
    ])
    body_name = document["evidence"]["bodyName"]
    report_type = document["reportType"]
    elements = [
        Spacer(1, 13), para(report_type.upper(), style["eyebrow"]),
        para(body_name, style["title"]), para(document["subtitle"], style["subtitle"]),
        *title_branding(document, style), Spacer(1, 7),
    ]
    if survey_palette(document) is not DEFAULT_PALETTE and (style_label := document.get("reportStyleLabel")):
        elements.append(para(style_label, style["eyebrow"]))
    if document.get("ai"):
        elements.append(para("AI-assisted field narrative", style["caption"]))
    sections = document["sections"]
    plates = list(artwork) if isinstance(artwork, (list, tuple)) else ([artwork] if artwork else [])
    handled = set()
    plate_is_last = False

    def plates_for(kind, item_id=None):
        nonlocal plate_is_last
        for index, plate in enumerate(plates):
            if index in handled or classify_plate(plate) != kind:
                continue
            if kind == "construct" and plate.get("constructId") != item_id:
                continue
            append_plate(elements, style, plate)
            handled.add(index)
            plate_is_last = True

    for index, item in enumerate(sections):
        kind = item["kind"]
        if kind in ("archaeology", "construct"):
            plates_for("planet")
        if plate_is_last:
            elements.append(PageBreak())
            plate_is_last = False
        subheadings = item.get("subheadings", [])
        if subheadings:
            elements.append(CondPageBreak(235))
        if kind == "fiction":
            eyebrow = para("FICTIONAL SCENE", style["eyebrow"])
            eyebrow.keepWithNext = True
            elements.append(eyebrow)
        elements.append(para(item["title"], style["section"]))
        if kind in ("interpretation", "creative"):
            eyebrow = para("SURVEY INTERPRETATION", style["eyebrow"])
            eyebrow.keepWithNext = True
            elements.append(eyebrow)
        for text in item["paragraphs"]:
            if text.startswith("Recovered fragment"):
                level = "fragment"
            elif text in subheadings or text in ARCHAEOLOGY_HEADINGS or re.match(r"^[1-6]\. ", text):
                level = "subheading"
            else:
                level = "reading" if kind == "record" else "body"
            elements.append(para(text, style[level]))
        if kind == "archaeology":
            plates_for("archaeology")
        if kind == "construct":
            plates_for("construct", item.get("constructId"))
        if index == len(sections) - 1:
            plates_for("planet")
    for index, plate in enumerate(plates):
        if index not in handled:
            append_plate(elements, style, plate)
    pdf.build(elements)
    return buffer.getvalue()
