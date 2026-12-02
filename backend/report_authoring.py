"""Editable report content and local report import/export."""

from io import BytesIO
import json
import re
from typing import NamedTuple
import unicodedata

import dossier
from archive_labels import MAX_LABEL_LENGTH, filename, label
from source import ArchiveError


EXTENSIONS = frozenset({".pdf", ".json", ".txt", ".md"})
MAX_SECTIONS = 128
MAX_PARAGRAPHS = 2048
MAX_TEXT = 200_000
MAX_PDF_TEXT_PAGES = 32
SECTION_KINDS = frozenset({
    "account", "archaeology", "construct", "creative", "evidence", "field",
    "fiction", "interpretation", "record", "source",
})
PARAGRAPH_BREAK = re.compile(r"\n[ \t]*\n+")
MARKDOWN_HEADING = re.compile(r"^ {0,3}(#{1,6})[ \t]+(.+?)(?:[ \t]+#+)?[ \t]*$")
MARKDOWN_FENCE = re.compile(r"^ {0,3}(`{3,}|~{3,})")


class ImportedReport(NamedTuple):
    fields: dict
    original_pdf: bytes | None = None
    original_name: str | None = None
    notice: str | None = None


def normalize_newlines(text):
    return text.replace("\r\n", "\n").replace("\r", "\n")


def invalid_prose_character(char):
    return char not in "\n\t" and unicodedata.category(char) in {"Cc", "Cs"}


def write_fields(request):
    """Accept only editable content. The caller supplies trusted archive metadata."""
    title = label(request.get("title"))
    supplied = request.get("sections")
    if not isinstance(supplied, list) or len(supplied) > MAX_SECTIONS:
        raise ArchiveError("input_invalid", f"Use up to {MAX_SECTIONS} sections in a report.")
    sections, char_count, paragraph_count = [], 0, 0
    for part in supplied:
        if not isinstance(part, dict):
            raise ArchiveError("input_invalid", "Each report section must contain a heading and body text.")
        heading = part.get("title", "")
        if not isinstance(heading, str):
            raise ArchiveError("input_invalid", "Enter a valid heading for each report section.")
        heading = label(heading, "section") if heading.strip() else ""
        kind = part.get("kind", "account")
        if not isinstance(kind, str) or kind not in SECTION_KINDS:
            raise ArchiveError("input_invalid", "Choose a supported report section type.")
        paragraphs = part.get("paragraphs")
        if not isinstance(paragraphs, list):
            raise ArchiveError("input_invalid", "Enter plain text for each report section.")
        paragraph_count += len(paragraphs)
        if paragraph_count > MAX_PARAGRAPHS:
            raise ArchiveError("input_invalid", f"Use up to {MAX_PARAGRAPHS:,} paragraphs in a report.")
        cleaned = []
        for text in paragraphs:
            if not isinstance(text, str):
                raise ArchiveError("input_invalid", "Enter plain text for each report section.")
            char_count += len(text)
            if char_count > MAX_TEXT:
                raise ArchiveError("input_invalid", f"Use up to {MAX_TEXT:,} characters of report text.")
            normalized = normalize_newlines(text)
            if any(invalid_prose_character(char) for char in normalized):
                raise ArchiveError("input_invalid", "Report text contains an unsupported control character.")
            if normalized.strip():
                cleaned.append(normalized.strip("\n"))
        if cleaned:
            sections.append({"title": heading, "kind": kind, "paragraphs": cleaned})
    if not sections:
        raise ArchiveError("input_invalid", "Write at least one paragraph before saving the report.")
    return {"title": title, "sections": sections}


def editor_draft(document=None, *, default_title="", display_title=None):
    document = document or {}
    draft = {
        "title": display_title or document.get("title") or default_title,
        "sections": [
            {"title": part.get("title", ""), "kind": part.get("kind", "account"), "paragraphs": part["paragraphs"]}
            for part in document.get("sections") or []
        ],
    }
    if notice := document.get("manualImportNotice"):
        draft["notice"] = notice
    return {"draft": draft}


def filename_title(path):
    name = " ".join(path.stem.replace("_", " ").split())[:MAX_LABEL_LENGTH].strip()
    return label(name or "Imported report")


def decode_text(payload):
    try:
        return payload.decode("utf-8-sig")
    except UnicodeError as exc:
        raise ArchiveError("file_format", "Choose a report saved as UTF-8 text.") from exc


def json_fields(payload, *, default_title=""):
    def invalid_constant(_value):
        raise ValueError("Unsupported numeric value.")

    try:
        data = json.loads(decode_text(payload), parse_constant=invalid_constant)
    except (ValueError, RecursionError) as exc:
        raise ArchiveError("file_format", "The selected file does not contain readable report JSON.") from exc
    if not isinstance(data, dict):
        raise ArchiveError("file_format", "Choose a report JSON object with a title and sections.")
    return write_fields({"title": data.get("title", default_title), "sections": data.get("sections")})


def plain_section(title, text):
    return {"title": title, "kind": "account", "paragraphs": PARAGRAPH_BREAK.split(text.strip())}


def markdown_fields(title, text):
    """Use Markdown headings as section titles and retain other content as text."""
    sections, current, heading, fence = [], [], "", None
    for line in text.split("\n"):
        if match := MARKDOWN_FENCE.match(line):
            marker = match[1]
            if fence is None:
                fence = marker
            elif marker[0] == fence[0] and len(marker) >= len(fence) and not line[match.end():].strip():
                fence = None
        if fence is None and (match := MARKDOWN_HEADING.fullmatch(line)):
            if not sections and not any(line.strip() for line in current) and not heading and match[1] == "#":
                title = match[2]
                current = []
            else:
                if current:
                    sections.append(plain_section(heading, "\n".join(current)))
                heading, current = match[2], []
        else:
            current.append(line)
    if current:
        sections.append(plain_section(heading, "\n".join(current)))
    return {"title": title, "sections": sections}


def pdf_text_sections(payload):
    """Extract an editable draft while leaving the imported PDF bytes intact."""
    from pypdf import PdfReader
    from pypdf.errors import PdfReadError

    if b"%PDF-" not in payload[:1024]:
        raise ArchiveError("file_format", "The selected file does not contain a PDF.")
    read_errors = (PdfReadError, OSError, ValueError, TypeError, KeyError, IndexError, RecursionError)
    try:
        reader = PdfReader(BytesIO(payload), strict=False)
        if reader.is_encrypted:
            raise ArchiveError("file_format", "Choose a PDF without password protection.")
        page_count = len(reader.pages)
        if not page_count:
            raise ArchiveError("file_format", "Choose a PDF with at least one page.")
    except read_errors as exc:
        raise ArchiveError("file_format", "The selected PDF could not be read.") from exc

    parts = []
    remaining = MAX_TEXT
    partial = page_count > MAX_PDF_TEXT_PAGES
    for index in range(min(page_count, MAX_PDF_TEXT_PAGES)):
        try:
            raw = normalize_newlines(reader.pages[index].extract_text() or "")
        except read_errors:
            partial = True
            continue
        partial = partial or len(raw) > remaining
        text = "".join(char for char in raw[:remaining] if not invalid_prose_character(char)).strip()
        if text:
            parts.append({"title": f"Page {index + 1}", "kind": "account", "paragraphs": [text]})
            remaining -= len(text)
        else:
            partial = True
        if not remaining:
            partial = partial or index + 1 < page_count
            break
    if not parts:
        notice = "This PDF has no readable text in the editable draft. Its original pages are saved with the import."
    elif partial:
        notice = "The draft contains the readable text available for editing. The imported PDF retains all original pages."
    else:
        notice = None
    return parts, notice


def import_file(file_path):
    path, payload = dossier.import_bytes(file_path, EXTENSIONS)
    suffix = path.suffix.lower()
    title = filename_title(path)
    if suffix == ".pdf":
        sections, notice = pdf_text_sections(payload)
        return ImportedReport({"title": title, "sections": sections}, payload, filename(path.stem, suffix), notice)
    if suffix == ".json":
        return ImportedReport(json_fields(payload, default_title=title))
    text = normalize_newlines(decode_text(payload))
    if len(text) > MAX_TEXT:
        raise ArchiveError("file_size", f"Choose a text report with up to {MAX_TEXT:,} characters.")
    fields = markdown_fields(title, text) if suffix == ".md" else {"title": title, "sections": [plain_section("", text)]}
    return ImportedReport(write_fields(fields))


def render_pdf(document, picture=None, *, emblem=None):
    """Typeset only the author's content in the shared archive presentation."""
    try:
        from reportlab.lib.pagesizes import A4, landscape
        from reportlab.platypus import BaseDocTemplate, Spacer
        from reportlab.platypus.doctemplate import LayoutError
        from survey_pdf import append_plate, page_template, para, title_branding, type_styles
    except ImportError as exc:
        raise ArchiveError("pdf_unavailable", "The PDF runtime is missing. Reapply the application update.") from exc

    letterhead = {
        "issuer": document.get("issuer") or "Galactic Exploration Archive",
        "directorate": document.get("directorate") or "Archive reports",
        "subtitle": document.get("subtitle") or "",
    }
    document = document | letterhead
    try:
        styles = type_styles(document)
        buffer = BytesIO()
        pdf = BaseDocTemplate(buffer, pagesize=A4, title=document["title"], author=document["issuer"],
                              subject=document["subtitle"], allowSplitting=True)
        pdf.addPageTemplates([
            page_template("report", A4, document, emblem),
            page_template("plate-portrait", A4, document, emblem),
            page_template("plate-landscape", landscape(A4), document, emblem),
        ])
        blocks = [Spacer(1, 10)]
        if report_type := document.get("reportType"):
            blocks.append(para(report_type.upper(), styles["eyebrow"]))
        blocks.extend([para(document["title"], styles["title"]), *title_branding(document, styles), Spacer(1, 8)])
        for part in document["sections"]:
            if part.get("kind") == "fiction":
                label = para("FICTIONAL SCENE", styles["eyebrow"])
                label.keepWithNext = True
                blocks.append(label)
            if part["title"]:
                blocks.append(para(part["title"], styles["section"]))
            blocks.extend(para(text, styles["body"]) for text in part["paragraphs"])
        plates = picture if isinstance(picture, (tuple, list)) else ([picture] if picture else [])
        for plate in plates:
            append_plate(blocks, styles, {"bytes": plate, "kind": "custom"} if isinstance(plate, bytes) else plate)
        pdf.build(blocks)
        return buffer.getvalue()
    except (OSError, ValueError, LayoutError) as exc:
        raise ArchiveError("report_render_failed", "The report or its selected artwork could not be rendered.") from exc


def pdf_and_json(document, *, picture=None, emblem=None, imported=None):
    name = f"{document['title']} {document['gameDate']}" if document.get("gameDate") else document["title"]
    if imported and imported.original_pdf is not None:
        pdf, pdf_name = imported.original_pdf, imported.original_name
    else:
        pdf, pdf_name = render_pdf(document, picture, emblem=emblem), filename(name, ".pdf")
    return [
        dossier.new_asset("pdf", pdf_name, pdf, "application/pdf", ".pdf"),
        dossier.new_asset("json", filename(name, ".json"), dossier.encode(document).encode("utf-8"),
                          "application/json", ".json"),
    ]
