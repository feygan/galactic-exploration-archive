"""User-editable display labels and portable export filenames."""

import re
import unicodedata

from source import ArchiveError


MAX_LABEL_LENGTH = 160
INVALID_FILENAME = re.compile(r'[<>:"/\\|?*\x00-\x1f]')
DEVICE_NAMES = re.compile(r"(?:CON|PRN|AUX|NUL|COM[1-9¹²³]|LPT[1-9¹²³])", re.IGNORECASE)


def label(value, noun="report"):
    if not isinstance(value, str) or any(unicodedata.category(char) in {"Cc", "Cs"} for char in value):
        raise ArchiveError("input_invalid", f"Enter a valid title for this {noun}.")
    title = " ".join(unicodedata.normalize("NFC", value).split())
    if not title or len(title) > MAX_LABEL_LENGTH:
        raise ArchiveError("input_invalid", f"Enter a title of 1 to {MAX_LABEL_LENGTH} characters for this {noun}.")
    return title


def filename(title, suffix):
    stem = INVALID_FILENAME.sub("_", title)[:MAX_LABEL_LENGTH - len(suffix)].rstrip(". ") or "Archive file"
    if DEVICE_NAMES.fullmatch(stem.split(".", 1)[0]):
        stem = "_" + stem[:MAX_LABEL_LENGTH - len(suffix) - 1]
    return stem + suffix
