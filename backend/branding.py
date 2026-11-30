"""Resolve reviewed civilisation identity and freeze branding into new reports."""

from base64 import b64decode, b64encode
from hashlib import sha256
from io import BytesIO
from pathlib import Path
import re

from source import ArchiveError


REPORT_CATEGORIES = ("dossier", "scientific", "military", "diplomatic", "colonial", "exploration")
IDENTITY_FIELDS = ("raceName", "raceTitle", "species", "flagFile", "accentColor")
BRANDING_TEXT = {
    "name": 240, "shortName": 240, "species": 240, "motto": 240,
    "organisation": 240, "department": 240, "letterhead": 240,
    "accentColor": 7, "flagFile": 240, "reportPrefix": 24,
}
NUMBER_MAX = 999_999_999_999
HEX_COLOR = re.compile(r"#[0-9a-fA-F]{6}\Z")
PREFIX = re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]{0,23}\Z")
EMBLEM_FORMATS = {"PNG", "JPEG", "WEBP"}
EMBLEM_SUFFIXES = {".png", ".jpg", ".jpeg", ".webp"}
EMBLEM_MAX_BYTES = 8 * 1024 * 1024


def brand_defaults(identity):
    return {
        "name": identity.get("raceTitle") or identity.get("raceName") or "",
        "shortName": identity.get("raceName") or "",
        "species": identity.get("species") or "",
        "motto": "",
        "organisation": "",
        "department": "",
        "letterhead": "",
        "accentColor": identity.get("accentColor") or "#60cde4",
        "flagFile": identity.get("flagFile") or "",
        "reportPrefix": "GEA",
        "reportNumberWidth": 4,
        "reportNextNumber": 1,
        "classifications": {category: "" for category in REPORT_CATEGORIES},
    }


def profile_text(value, limit, label):
    if not isinstance(value, str) or len(value) > limit or any(not c.isprintable() for c in value):
        raise ArchiveError("input_invalid", f"{label} must be text of up to {limit} characters.")
    return value.strip()


def classification(value):
    return profile_text(value, 80, "A report classification")


def settings_profile(record):
    defaults = brand_defaults(effective_identity(record))
    saved = record["settings"]["branding"]
    return defaults | saved | {"classifications": defaults["classifications"] | saved.get("classifications", {})}


def validate_branding(update, current):
    if not isinstance(update, dict):
        raise ArchiveError("input_invalid", "Civilisation branding must be an object.")
    default = brand_defaults({})
    merged = default | current
    for field, limit in BRANDING_TEXT.items():
        if field in update:
            merged[field] = profile_text(update[field], limit, "A civilisation branding field")
    if merged["accentColor"] and not HEX_COLOR.fullmatch(merged["accentColor"]):
        raise ArchiveError("input_invalid", "Use a six-digit hexadecimal accent colour.")
    if any(c in merged["flagFile"] for c in "\\/:") or merged["flagFile"] in {".", ".."}:
        raise ArchiveError("input_invalid", "Flag references must use a filename.")
    if merged["reportPrefix"] and not PREFIX.fullmatch(merged["reportPrefix"]):
        raise ArchiveError("input_invalid", "Use up to 24 letters, numbers, hyphens or underscores for the report prefix.")
    if "reportNumberWidth" in update:
        width = update["reportNumberWidth"]
        if type(width) is not int or not 1 <= width <= 12:
            raise ArchiveError("input_invalid", "Choose between 1 and 12 digits for report numbering.")
        merged["reportNumberWidth"] = width
    if "reportNextNumber" in update:
        number = update["reportNextNumber"]
        if type(number) is not int or not merged["reportNextNumber"] <= number <= NUMBER_MAX + 1:
            raise ArchiveError("input_invalid", "The next report number must be a whole number at or above the current sequence.")
        merged["reportNextNumber"] = number
    classes = update.get("classifications", {})
    if not isinstance(classes, dict) or classes.keys() - set(REPORT_CATEGORIES):
        raise ArchiveError("input_invalid", "Choose a supported report category for each classification.")
    merged["classifications"] = (default["classifications"] | merged["classifications"]
                                 | {key: classification(value) for key, value in classes.items()})
    return merged


def update_branding(record, update):
    current = settings_profile(record)
    converted = validate_branding(update, current)
    mark_branding_overrides(record, current, converted)
    record["settings"]["branding"] = converted


def mark_branding_overrides(record, previous, updated):
    fields = {"name", "shortName", "species", "flagFile", "accentColor"}
    overrides = set(record.get("brandingOverrides", ()))
    source = brand_defaults(effective_identity(record))
    for key in fields:
        if updated[key] != previous[key] or previous[key] != source[key]:
            if updated[key] != source[key]:
                overrides.add(key)
            else:
                overrides.discard(key)
    if overrides:
        record["brandingOverrides"] = sorted(overrides)
    else:
        record.pop("brandingOverrides", None)


def effective_identity(record):
    return record.get("approvedIdentity", record["campaign"]["identity"])


def observe_identity(record, previous):
    """Keep the old approved values when a newly synchronised save changes identity."""
    record.setdefault("approvedIdentity", previous.copy())
    latest = record["campaign"]["identity"]
    rejected = record.get("rejectedIdentity", {})
    record["rejectedIdentity"] = {
        key: value for key, value in rejected.items() if not latest.get(key) or latest[key] == value
    }
    discover_emblem(record)


def identity_review(record):
    previous = effective_identity(record)
    latest = record["campaign"]["identity"]
    rejected = record.get("rejectedIdentity", {})
    return [
        {"field": key, "previous": previous.get(key), "current": latest[key]}
        for key in IDENTITY_FIELDS
        if latest.get(key) and latest[key] != previous.get(key) and latest[key] != rejected.get(key)
    ]


def review_identity(record, request):
    if not isinstance(request, dict) or request.get("decision") not in ("approve", "reject"):
        raise ArchiveError("input_invalid", "Approve or reject the displayed civilisation identity changes.")
    changes = request.get("changes")
    pending = identity_review(record)
    if (not isinstance(changes, list) or not changes or any(change not in pending for change in changes)
            or len({change["field"] for change in changes}) != len(changes)):
        raise ArchiveError("identity_review_conflict", "The proposed civilisation identity has changed. Review the latest values.")
    revisions = {change["field"]: change["current"] for change in changes}
    if request["decision"] == "reject":
        record["rejectedIdentity"] = record.get("rejectedIdentity", {}) | revisions
        return
    previous_identity = effective_identity(record)
    previous_defaults = brand_defaults(previous_identity)
    current_branding = settings_profile(record)
    record["approvedIdentity"] = previous_identity | revisions
    defaults = brand_defaults(record["approvedIdentity"])
    overrides = set(record.get("brandingOverrides", ()))
    for key in ("name", "shortName", "species", "flagFile", "accentColor"):
        if key not in overrides and current_branding[key] == previous_defaults[key]:
            current_branding[key] = defaults[key]
    record["settings"]["branding"] = current_branding
    discover_emblem(record)


def set_emblem(record, value):
    if value is None:
        record.pop("brandingEmblem", None)
    else:
        if not isinstance(value, str) or not value.strip():
            raise ArchiveError("file_unavailable", "Choose a local emblem image.")
        record["brandingEmblem"] = read_emblem(Path(value), "custom")
    record["emblemOverride"] = True


def discover_emblem(record):
    """Copy the approved race flag from the selected save's Aurora folder when available."""
    if record.get("emblemOverride"):
        return
    current = record.get("brandingEmblem")
    filename = effective_identity(record).get("flagFile")
    if not filename or (current and current.get("name") == filename):
        return
    try:
        root = Path(record["settings"]["databasePath"]).parent.resolve(strict=True)
        directory = (root / "Flags").resolve(strict=True)
        candidate = (directory / filename).resolve(strict=True)
        if directory.parent == root and candidate.parent == directory and candidate.is_file():
            record["brandingEmblem"] = read_emblem(candidate, "aurora")
            return
    except (OSError, RuntimeError, ValueError, ArchiveError):
        # A save copy may be stored separately from the game's optional image files.
        pass
    record.pop("brandingEmblem", None)


def read_emblem(path, provenance):
    try:
        from PIL import Image, ImageOps
    except ImportError as exc:
        raise ArchiveError("image_unavailable", "The image runtime is missing. Reapply the application update.") from exc
    if path.suffix.lower() not in EMBLEM_SUFFIXES:
        raise ArchiveError("file_format", "Choose a PNG, JPEG or WebP emblem image.")
    try:
        with path.open("rb") as handle:
            content = handle.read(EMBLEM_MAX_BYTES + 1)
    except (OSError, ValueError) as exc:
        raise ArchiveError("file_unavailable", "The selected emblem could not be read.") from exc
    if not content or len(content) > EMBLEM_MAX_BYTES:
        raise ArchiveError("file_size", "The emblem image must be non-empty and no larger than 8 MiB.")
    result = BytesIO()
    try:
        with Image.open(BytesIO(content)) as image:
            if image.format not in EMBLEM_FORMATS or image.width * image.height > 16_000_000:
                raise ArchiveError("file_format", "Choose a PNG, JPEG or WebP emblem of no more than 16 million pixels.")
            prepared = ImageOps.exif_transpose(image).convert("RGBA")
            prepared.thumbnail((256, 256), Image.Resampling.LANCZOS)
            prepared.save(result, format="PNG", optimize=True)
    except (OSError, ValueError, Image.DecompressionBombError) as exc:
        raise ArchiveError("file_format", "The emblem image is corrupt or cannot be read.") from exc
    raw = result.getvalue()
    return {
        "name": path.name[:240], "sha256": sha256(raw).hexdigest(), "data": b64encode(raw).decode("ascii"),
        "source": provenance,
    }


def public_settings(record):
    profile = settings_profile(record)
    asset = record.get("brandingEmblem")
    emblem = None
    if asset:
        emblem = {"name": asset["name"], "source": asset.get("source", "custom"), "dataUrl": "data:image/png;base64," + asset["data"]}
    return profile | {"emblem": emblem}


def emblem_bytes(record):
    asset = record.get("brandingEmblem")
    return b64decode(asset["data"], validate=True) if asset else None


def allocate_report(record, category, override=None):
    """Allocate in memory. The caller saves the increment and document together."""
    profile = settings_profile(record)
    report_classification = profile["classifications"][category] if override is None else classification(override)
    number = profile["reportNextNumber"]
    identifier = None
    if profile["reportPrefix"]:
        if number > NUMBER_MAX:
            raise ArchiveError("report_sequence_exhausted", "The configured report numbering sequence is exhausted.")
        identifier = f"{profile['reportPrefix']}-{number:0{profile['reportNumberWidth']}d}"
        record["settings"]["branding"] = profile | {"reportNextNumber": number + 1}
    asset = record.get("brandingEmblem")
    fields = ("name", "shortName", "species", "motto", "organisation", "department", "letterhead", "accentColor", "flagFile")
    report_branding = {key: profile[key] for key in fields}
    if asset:
        report_branding["emblem"] = {"name": asset["name"], "sha256": asset["sha256"], "source": asset.get("source", "custom")}
    return {
        "branding": report_branding,
        "classification": report_classification,
        "reportIdentifier": identifier,
        "civilisationIdentity": effective_identity(record).copy(),
    }
