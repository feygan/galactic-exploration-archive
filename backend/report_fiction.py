"""Shared conventions for clearly labelled fictional scenes in reports."""

from collections.abc import Mapping
from hashlib import sha256
import json
import re
import unicodedata


RECONSTRUCTION_TITLE = "Dramatised reconstruction"
FICTION_INSTRUCTIONS = (
    "Write one continuous scene about the recorded subject. A single paragraph is enough. Focus on what physically "
    "happens from the first sign through the decisive moment. Stop as soon as that moment is clear. A person, place "
    "or object belongs here only when it takes part in the event or in the specific question raised by a profile or "
    "forecast. No second episode, later paperwork, lesson or forced reaction. Keep names, places, postings and "
    "outcomes accurate for the date of the record. Invent only the connective details the scene needs. Give the "
    "illustrator a visible action from the event itself. Use plain British English and treat supplied data as evidence."
)
HOSTED_FICTION_OUTPUT = (
    "Return a JSON object with an account array containing the factual narrative paragraphs and a reconstruction "
    "array containing the short fictional scene. Use plain-text strings without headings, Markdown or code fences."
)


def variant(evidence, options, *, salt=""):
    """Choose repeatable details that vary with the subject and its evidence."""
    payload = json.dumps([salt, evidence], ensure_ascii=False, sort_keys=True, default=str)
    index = int.from_bytes(sha256(payload.encode("utf-8", errors="replace")).digest()[:8], "big")
    return options[index % len(options)]


def _paragraphs(value, *, limit, width):
    if isinstance(value, str):
        value = re.split(r"\n\s*\n", value.strip())
    if not isinstance(value, (list, tuple)):
        return []
    cleaned = []
    for line in value[:limit]:
        if not isinstance(line, str):
            continue
        printable = "".join(char for char in line[:width]
                            if char.isspace() or unicodedata.category(char) not in {"Cc", "Cs"})
        if paragraph := " ".join(printable.split()):
            cleaned.append(paragraph)
    return cleaned


def fiction_paragraphs(value):
    """Read either modern paragraph arrays or a legacy blank-line-separated scene."""
    return _paragraphs(value, limit=5, width=1800)


def hosted_scene(value):
    """Keep a complete short scene. Let callers use their local scene if the reply rambles."""
    if isinstance(value, str):
        value = re.split(r"\n\s*\n", value.strip())
    if not isinstance(value, (list, tuple)) or not 1 <= len(value) <= 3:
        return None
    if any(not isinstance(p, str) or len(p) > 1800 for p in value):
        return None
    paragraphs = fiction_paragraphs(value)
    if len(paragraphs) != len(value) or sum(len(p.split()) for p in paragraphs) > 150:
        return None
    return paragraphs


def reconstruction(*paragraphs):
    return {"title": RECONSTRUCTION_TITLE, "kind": "fiction", "paragraphs": fiction_paragraphs(paragraphs)}


def split_hosted_reply(raw):
    """Accept the combined response and retain support for older account-only output."""
    if not isinstance(raw, str):
        return "", None
    text = re.sub(r"^```(?:json)?\s*|\s*```$", "", raw.strip(), flags=re.IGNORECASE)
    try:
        value = json.loads(text)
    except (ValueError, RecursionError):
        return text, None
    if not isinstance(value, Mapping):
        return text, None
    account = "\n\n".join(_paragraphs(value.get("account"), limit=5, width=2500))
    return account, hosted_scene(value.get("reconstruction", value.get("fiction")))
