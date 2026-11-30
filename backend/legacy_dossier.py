"""Recognise legacy Surveyor archives without guessing their body or baseline."""

from datetime import datetime
from io import BytesIO
import json
import re

from source import ArchiveError, finite_number


def match_text(text):
    return " ".join(re.findall(r"[^\W_]+", text.casefold())) if isinstance(text, str) else ""


def archive_date(value):
    if isinstance(value, str):
        for style in ("%Y-%m-%d", "%d %B %Y", "%d %b %Y"):
            try:
                return datetime.strptime(value.strip(), style).date().isoformat()
            except ValueError:
                continue
    return None


def survey_text_date(text):
    match = re.search(r"(?im)^\s*Survey date[^\w\n]*([\w -]+)$", text)
    return archive_date(match.group(1)) if match else None


def baseline_value(native, day, ecological_text=None, terrain=None):
    return {
        "schemaVersion": 1, "assessmentMethod": "survey-record-import-v1", "initialDate": day,
        "nativeStatus": native, "originConfidence": "documented", "rollingSource": None,
        "ecologicalBaseline": {
            "terrain": terrain, "functionalEcology": ecological_text, "uncertainty": "Legacy survey record.",
            "introductions": [],
        },
    }


def first_number(text, pattern, precision):
    match = re.search(pattern, text, re.I)
    if match:
        try:
            return round(float(match.group(1).replace(",", "")), precision)
        except ValueError:
            pass
    return None


def legacy_pdf(content, campaign, body, star, system):
    from pypdf import PdfReader
    from pypdf.errors import PdfReadError

    if b"%PDF-" not in content[:1024]:
        raise ArchiveError("file_format", "The selected file does not contain a PDF.")
    documents = []
    try:
        pdf = PdfReader(BytesIO(content), strict=False)
        if pdf.is_encrypted or not 1 <= len(pdf.pages) <= 80:
            raise ArchiveError("file_format", "Choose an unencrypted survey PDF with up to 80 pages.")
        for page in pdf.pages[:32]:
            documents.append((page.extract_text() or "")[:25000])
    except (PdfReadError, OSError, ValueError, TypeError, KeyError) as exc:
        raise ArchiveError("file_format", "The selected PDF could not be read.") from exc

    text = "\n".join(documents)
    records = list(re.finditer(r"(?im)^\s*Survey Record\s*$", text))
    if not records:
        return None, None, None
    record = text[records[-1].end():]
    location = re.search(r"(?im)^\s*Survey location[^\w\n]*(.+)$", record)
    if not location:
        return None, None, None
    parts = [value.strip() for value in location.group(1).split(",")]
    if len(parts) != 3:
        return None, None, None
    system_text = match_text(system["name"])
    body_text = match_text(body["name"])
    if match_text(parts[0]) != body_text or match_text(parts[2]) not in {system_text, f"{system_text} system"}:
        raise ArchiveError("body_mismatch", "The PDF's Survey Record names a different body or system.")
    component = match_text((star or {}).get("component"))
    host = match_text(parts[1])
    if component and host not in {f"{system_text} {component}", f"star {component}"}:
        if re.fullmatch(rf"(?:{re.escape(system_text)}|star)\s+[a-z]", host):
            raise ArchiveError("body_mismatch", "The PDF's Survey Record names a different host star.")
        return None, None, None
    if not component:
        return None, None, None

    day = survey_text_date(record)
    if day and day > campaign["gameDate"]:
        raise ArchiveError("body_mismatch", "The PDF's in-game survey date follows the archive's current save.")
    if day is None:
        return None, None, None
    observations = {}
    for key, pattern, precision in (
        ("surfaceTemperatureC", r"(?:mean surface temperature|mean temperature|bulk mean)\s*(-?[0-9]+(?:\.[0-9]+)?)", 1),
        ("atmospherePressureAtm", r"(?:total atmospheric\s*pressure|^Atmosphere[^\w\n]*)\s*([0-9]+(?:\.[0-9]+)?)\s*atm", 4),
        ("hydrospherePercent", r"(?:hydrosphere coverage|hydrographic extent[^\w\n]*)\s*([0-9]+(?:\.[0-9]+)?)\s*(?:%|per cent)", 2),
    ):
        value = first_number(record, "(?m)" + pattern, precision)
        if value is not None:
            observations[key] = value
    baseline = None
    initial = re.search(r"(?im)^\s*initial\s+(?:planetary\s+|biosphere\s+)?survey\b", text)
    if initial:
        native = None
        if re.search(r"(?i)\bnative biosphere\s+(?:present|detected|confirmed|documented)\b", record):
            native = "native-life"
        elif re.search(r"(?i)\bno native biosphere\s+(?:identified|detected|recorded)\b|\bnative biosphere\s+absent\b", record):
            native = "sterile"
        if native:
            baseline = baseline_value(native, day)
    return baseline, observations or None, day


def strict_json(content):
    def invalid_value(_value):
        raise ValueError("Unsupported numeric value.")
    try:
        result = json.loads(content.decode("utf-8-sig"), parse_constant=invalid_value)
    except (UnicodeError, ValueError, RecursionError) as exc:
        raise ArchiveError("file_format", "The selected file does not contain readable Surveyor JSON.") from exc
    if not isinstance(result, dict):
        raise ArchiveError("file_format", "The selected file does not contain a Surveyor JSON object.")
    return result


def legacy_json(content, campaign, body, star, system, selection):
    from survey_report import validate_baseline

    data = strict_json(content)
    if "archiveIdentity" in data:
        if data["archiveIdentity"] != selection:
            raise ArchiveError("body_mismatch", "The JSON's archive identity belongs to a different body, host star, or campaign.")
        evidence = data.get("evidence")
        day = archive_date(evidence.get("gameDate")) if isinstance(evidence, dict) else None
        if day and day > campaign["gameDate"]:
            raise ArchiveError("body_mismatch", "The JSON's survey date follows the archive's current save.")
        baseline = data.get("baseline")
        if not validate_baseline(baseline):
            baseline = None
        observations = data.get("archiveObservations")
        return baseline, observations if isinstance(observations, dict) else None, day

    world, source, star_data = data.get("body"), data.get("source"), data.get("star")
    if not all(isinstance(part, dict) for part in (world, source, star_data)):
        raise ArchiveError("file_format", "The JSON has no recognised Surveyor body and host-star identity.")
    if world.get("system_body_id") != body["bodyId"] or star is None or star_data.get("star_id") != star["starId"]:
        raise ArchiveError("body_mismatch", "The JSON's body or host-star ID does not match this dossier.")
    if world.get("host_star_id") not in (None, star["starId"]):
        raise ArchiveError("body_mismatch", "The JSON's body and stellar records name different host stars.")
    if match_text(source.get("game_name")) != match_text(campaign["gameName"]) or match_text(source.get("player_empire")) != match_text(campaign["identity"]["raceName"]):
        raise ArchiveError("body_mismatch", "The JSON's saved-game or player civilisation differs from this archive.")
    system_data = data.get("system")
    if not isinstance(system_data, dict) or match_text(system_data.get("name")) != match_text(system["name"]):
        raise ArchiveError("body_mismatch", "The JSON's system name does not match this dossier.")
    day = archive_date(source.get("game_date"))
    if day and day > campaign["gameDate"]:
        raise ArchiveError("body_mismatch", "The JSON's survey date follows the archive's current save.")
    observations = {}
    climate = data.get("climate")
    atmosphere = data.get("atmosphere")
    hydrosphere = data.get("hydrosphere")
    for raw, source_field, target_field, rounding in (
        (climate, "mean_temperature_c", "surfaceTemperatureC", 1),
        (atmosphere, "total_pressure_atm", "atmospherePressureAtm", 4),
        (hydrosphere, "coverage_percent_game_value", "hydrospherePercent", 2),
    ):
        value = finite_number(raw.get(source_field)) if isinstance(raw, dict) else None
        if value is not None:
            observations[target_field] = round(value, rounding)
    return None, observations or None, day
