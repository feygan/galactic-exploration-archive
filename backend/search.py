"""Search player-visible archive records and linked report documents."""

from collections.abc import Mapping
from dataclasses import dataclass
from hashlib import sha256
from io import BytesIO
import json
import unicodedata

import dossier
from exploration import map_settings
import history
import report_titles
from source import ArchiveError


GROUPS = {
    "systems": "Systems",
    "bodies": "Planets and other bodies",
    "events": "Events",
    "xenology": "Xenology",
    "reports": "Reports",
    "artwork": "Artwork galleries",
    "history": "Historical records",
    "notes": "Notes",
}
BODY_CLASSES = {1: "Planet", 2: "Moon", 3: "Asteroid", 5: "Comet"}
MAX_QUERY = 160
RESULTS_PER_GROUP = 15
MAX_PDF_PAGES = 32
MAX_EXTRACTED_LENGTH = 160000


@dataclass(frozen=True)
class Candidate:
    identifier: str
    title: str
    subtitle: str
    text: tuple
    action: dict


def compact(value):
    return " ".join(value.split()) if isinstance(value, str) else ""


def folded(value):
    return unicodedata.normalize("NFKC", compact(value)).casefold()


def title_line(*values):
    return " · ".join(text for value in values if (text := compact(value)))


def strings(value):
    if isinstance(value, str):
        return (value,)
    if isinstance(value, list):
        return tuple(item for item in value if isinstance(item, str))
    return ()


def document_text(document):
    """Use the readable fields that the report viewer presents."""
    if not isinstance(document, Mapping):
        return ()
    parts = []
    for field in ("title", "subtitle", "headline", "issuer", "directorate", "reportType", "gameDate", "reportIdentifier", "classification"):
        parts.extend(strings(document.get(field)))
    branding = document.get("branding")
    if isinstance(branding, Mapping):
        for field in ("name", "organisation", "department", "letterhead", "motto"):
            parts.extend(strings(branding.get(field)))
    sections = document.get("sections")
    if isinstance(sections, list):
        for section in sections:
            if not isinstance(section, Mapping):
                continue
            for field in ("title", "heading", "paragraphs", "lines", "text"):
                parts.extend(strings(section.get(field)))
    return tuple(parts)


def report_label(document):
    if not isinstance(document, Mapping):
        return ""
    return title_line(document.get("reportIdentifier"), document.get("classification"))


def safe_json(value):
    try:
        return json.loads(value)
    except (ValueError, TypeError, UnicodeError, RecursionError):
        return None


def pdf_text(payload):
    from pypdf import PdfReader
    from pypdf.errors import PdfReadError

    parts = []
    remaining = MAX_EXTRACTED_LENGTH
    try:
        reader = PdfReader(BytesIO(payload), strict=False)
        if reader.is_encrypted:
            return ()
        for page in reader.pages[:MAX_PDF_PAGES]:
            text = compact(page.extract_text())[:remaining]
            if text:
                parts.append(text)
                remaining -= len(text)
            if not remaining:
                break
    except (PdfReadError, OSError, ValueError, TypeError, KeyError, IndexError, RecursionError):
        pass
    return tuple(parts)


def imported_text(conn, selection, report_id):
    rows = conn.execute("""
        SELECT kind, payload, sha256, identity
        FROM survey_assets
        WHERE body_id = ? AND report_id = ? AND kind IN ('pdf', 'json')
    """, (selection["bodyId"], report_id))
    parts = []
    for row in rows:
        if safe_json(row["identity"]) != selection:
            continue
        payload = row["payload"]
        if not isinstance(payload, bytes) or sha256(payload).hexdigest() != row["sha256"]:
            continue
        if row["kind"] == "pdf":
            parts.extend(pdf_text(payload))
        else:
            document = safe_json(payload.decode("utf-8-sig", errors="replace"))
            parts.extend(document_text(document))
    return tuple(parts)


def system_and_body_candidates(campaign):
    for system in campaign["systems"].values():
        yield "systems", Candidate(
            str(system["systemId"]), system["name"], "Discovered system", strings(system.get("gameDate")),
            {"kind": "system", "systemId": system["systemId"]},
        )
    for body in campaign["bodies"].values():
        system = campaign["systems"].get(str(body["systemId"]))
        if not system or not body.get("name"):
            continue
        category = BODY_CLASSES.get(body.get("bodyClass"), "Celestial body")
        yield "bodies", Candidate(
            str(body["bodyId"]), body["name"], title_line(system["name"], category), strings(body.get("bodyType")),
            {"kind": "body", "systemId": system["systemId"], "bodyId": body["bodyId"]},
        )


def survey_candidates(conn, record):
    if not dossier.installed(conn):
        return
    body_ids = conn.execute("SELECT DISTINCT body_id FROM survey_reports")
    names = report_titles.titles(conn, "survey")
    for row in body_ids:
        body_id = row["body_id"]
        visible = record["campaign"]["bodies"].get(str(body_id))
        if not visible or str(visible["systemId"]) not in record["campaign"]["systems"]:
            continue
        _campaign, body, _star, system, selection, _ready = dossier.context(record, body_id)
        for report in dossier.report_rows(conn, body_id, selection):
            imported = report["kind"] == "imported"
            document = safe_json(report["document"])
            parts = document_text(document)
            if imported:
                parts += imported_text(conn, selection, report["id"])
            yield "reports", Candidate(
                report["id"], names.get(report["id"], report["title"]),
                title_line("Imported dossier" if imported else "Planetary dossier", report_label(document), body["name"], system["name"], report["game_date"]),
                parts, {"kind": "dossier", "systemId": system["systemId"], "bodyId": body_id, "reportId": report["id"]},
            )


def stellar_candidates(conn, record):
    from stellar_reports import visible_reports

    for report in visible_reports(conn, record):
        document = report["document"]
        label = "System report" if report["starId"] is None else "Star report"
        yield "reports", Candidate(
            report["reportId"], report["title"] or compact(document.get("title")) or report["starName"] or report["systemName"],
            title_line(label, report_label(document), report["starName"], report["systemName"], document.get("gameDate")),
            document_text(document), {"kind": "stellar-report", "systemId": report["systemId"],
                                      "starId": report["starId"], "reportId": report["reportId"]},
        )


def record_report_candidates(conn, record):
    import academy_reports
    import colony_reports
    import commander_reports
    import fleet_reports
    import sector_reports
    import ship_class_reports
    import ship_reports

    for kind, noun, label, module in (
        ("fleet", "fleet", "Fleet report", fleet_reports),
        ("ship", "ship", "Ship report", ship_reports),
        ("colony", "colony", "Colony report", colony_reports),
        ("ship-class", "class", "Ship class report", ship_class_reports),
        ("commander", "commander", "Commander report", commander_reports),
        ("academy", "academy", "Academy dossier", academy_reports),
        ("sector", "sector", "Sector report", sector_reports),
    ):
        subject_id = noun + "Id"
        for report in module.visible_reports(conn, record):
            document = report["document"]
            name = report[noun + "Name"]
            yield "reports", Candidate(
                report["reportId"], report["title"] or compact(document.get("title")) or name,
                title_line(label, report_label(document), name, document.get("gameDate")),
                document_text(document),
                {"kind": kind + "-report", subject_id: report[subject_id], "reportId": report["reportId"]},
            )


def xenology_candidates(conn, record):
    import xenology

    catalogue = xenology.catalogue(conn, record)
    visible = {item["id"]: item for item in catalogue["entries"] + catalogue["cards"]}
    scope = record["campaign"]["gameId"], record["settings"]["raceId"]
    for key, item in visible.items():
        lines = [word for section in item["sections"] for row in section["rows"]
                 for word in (row["label"], row["value"])]
        lines.extend(row["text"] for row in item["timeline"])
        lines.extend(t for chapter, lore in item["lore"].items() for t in (chapter, lore["text"]))
        lines.extend(visible[i]["name"] for i in item["links"])
        if assessment := item.get("assessment"):
            lines.extend((assessment["status"], assessment["label"], *assessment["alternatives"],
                          *assessment["reasons"], *assessment["limits"], *assessment.get("references", []),
                          *assessment.get("requirements", [])))
            for row in assessment.get("profiles", []):
                if row["support"] or row["against"]:
                    lines.extend([row["label"], *row["support"], *row["against"]])
                    lines.extend(group["label"] for group in row.get("categories", [])
                                 if group["support"] or group["against"])
        if encounters := item.get("encounters"):
            lines.extend(encounters["summary"] + encounters["systems"])
            lines.extend(event["text"] for event in encounters["history"])
        yield "xenology", Candidate(key, item["name"], item["classificationLabel"], tuple(lines),
                                    {"kind": "xenology", "entryId": key})
    if history.table_exists(conn, "xeno_reports"):
        titles = report_titles.titles(conn, "xeno")
        for rid, key, raw in conn.execute(
                "SELECT id, entry_id, document FROM xeno_reports WHERE game_id=? AND race_id=?", scope):
            if key not in visible:
                continue
            document = safe_json(raw) or {}
            yield "reports", Candidate(
                rid, titles.get(rid) or document.get("title") or visible[key]["name"],
                title_line("Xenology", visible[key]["name"], document.get("reportType"), document.get("gameDate")),
                document_text(document), {"kind": "xenology", "entryId": key, "reportId": rid},
            )
    if history.table_exists(conn, "record_artwork"):
        galleries = {}
        for key, name, raw in conn.execute("""SELECT target_id, name, details FROM record_artwork
                WHERE game_id=? AND race_id=? AND target_kind='xeno' AND kind='artwork'""", scope):
            if key in visible:
                galleries.setdefault(key, []).append((safe_json(raw) or {}).get("title") or name)
        for key, names in galleries.items():
            yield "artwork", Candidate("xeno:" + key, visible[key]["name"], "Xenology artwork", tuple(names),
                                       {"kind": "xenology", "entryId": key, "reportId": "gallery"})


def gallery_candidates(conn, record, approved_events):
    """Keep a gallery reachable after the last report or its subject has gone."""
    import artwork

    campaign = record["campaign"]
    if dossier.installed(conn):
        for row in conn.execute("SELECT DISTINCT body_id FROM survey_assets WHERE kind = 'artwork'"):
            body_id = row["body_id"]
            visible = campaign["bodies"].get(str(body_id))
            if not visible or str(visible["systemId"]) not in campaign["systems"]:
                continue
            _, body, _, system, selection, _ = dossier.context(record, body_id)
            names = tuple((safe_json(image["details"]) or {}).get("title") or image["name"]
                          for image in dossier.asset_rows(conn, body_id, selection) if image["kind"] == "artwork")
            if names:
                yield "artwork", Candidate(
                    f"body:{body_id}", body.get("name") or "Planetary dossier",
                    title_line("Planetary artwork", system["name"], "Open the Artwork tab"), names,
                    {"kind": "dossier", "systemId": system["systemId"], "bodyId": body_id},
                )
    if not history.table_exists(conn, "record_artwork"):
        return
    scope = (campaign["gameId"], record["settings"]["raceId"])
    rows = conn.execute("""SELECT DISTINCT target_kind, target_id FROM record_artwork
        WHERE game_id = ? AND race_id = ? AND kind = 'artwork'""", scope)
    for kind, raw_id in rows:
        if kind == "xeno":
            continue
        try:
            target = raw_id if kind in ("event", "fleet", "academy") else int(raw_id)
            if str(target) != raw_id or (kind == "event" and target not in approved_events):
                continue
            identity, detail = artwork.context(conn, record, kind, target)
        except (ArchiveError, ValueError, TypeError, KeyError):
            continue
        names = tuple(image.get("title") or image["name"] for image in artwork.artwork_items(conn, identity))
        if names:
            description = kind.replace("-", " ").capitalize() + " artwork"
            yield "artwork", Candidate(
                f"{kind}:{raw_id}", detail.get("title") or description,
                title_line(description, "Archived" if detail.get("currentSnapshot") is False else "", detail.get("systemName")),
                names, {"kind": "artwork", "targetKind": kind, "targetId": target},
            )


def event_candidates(conn, approved_events):
    for event in approved_events.values():
        category = event.get("typeLabel") or history.CATEGORIES.get(event["kind"], "Event")
        event_subtitle = title_line(category, event.get("systemName"), event.get("gameDate"))
        text = strings(event.get("summary"))
        yield "events", Candidate(
            event["id"], event["title"], event_subtitle, text, {"kind": "event", "eventId": event["id"]},
        )
        if event["journal"] or event["reportCount"] or event["kind"] == "discovery":
            yield "history", Candidate(
                event["id"], event["title"], title_line("Exploration journal", event_subtitle),
                text, {"kind": "history-event", "eventId": event["id"]},
            )
    if history.table_exists(conn, "historical_reports"):
        names = report_titles.titles(conn, "event")
        for row in conn.execute("SELECT id, event_id, document FROM historical_reports"):
            event = approved_events.get(row["event_id"])
            document = safe_json(row["document"])
            if not event or not isinstance(document, Mapping):
                continue
            yield "reports", Candidate(
                row["id"], names.get(row["id"]) or compact(document.get("title")) or event["title"],
                title_line(compact(document.get("reportType")) or "Event report", report_label(document), event.get("systemName"), event["gameDate"]),
                document_text(document), {"kind": "event-report", "eventId": event["id"], "reportId": row["id"]},
            )


def milestone_candidates(conn, campaign):
    if not history.table_exists(conn, "historical_milestones"):
        return
    for row in conn.execute("SELECT id, title, description, game_date, system_id FROM historical_milestones"):
        system_id = row["system_id"]
        system = campaign["systems"].get(str(system_id))
        if system_id is not None and system is None:
            continue
        yield "history", Candidate(
            row["id"], row["title"], title_line("Saved milestone", system["name"] if system else None, row["game_date"]),
            strings(row["description"]), {"kind": "milestone", "milestoneId": row["id"]},
        )


def note_candidates(conn, record):
    campaign = record["campaign"]
    preferences = map_settings(record)
    for note in preferences["annotations"]:
        system_id = note["systemId"]
        system = campaign["systems"][str(system_id)]
        yield "notes", Candidate(
            f"system:{system_id}", system["name"] + " system note", "System note", strings(note["note"]),
            {"kind": "system", "systemId": system_id, "focus": "note"},
        )
    for note in preferences["bodyNotes"]:
        body_id = note["bodyId"]
        body = campaign["bodies"][str(body_id)]
        system = campaign["systems"].get(str(body["systemId"]))
        if not system:
            continue
        yield "notes", Candidate(
            f"body:{body_id}", (body["name"] or f"Body #{body_id}") + " body note", title_line("Body note", system["name"]),
            strings(note["note"]), {"kind": "body", "systemId": system["systemId"], "bodyId": body_id, "focus": "note"},
        )
    if history.table_exists(conn, "historical_notes"):
        from notes import visible_event_notes

        for note in visible_event_notes(conn, record):
            event = note["event"]
            yield "notes", Candidate(
                "event:" + note["eventId"], "Note on " + event["title"], title_line("Event note", event.get("systemName"), event["gameDate"]),
                strings(note["text"]), {"kind": "event", "eventId": event["id"], "focus": "note"},
            )


def clip(text, location, length=172):
    if len(text) <= length:
        return text
    start = max(0, min(location - 42, len(text) - length))
    end = start + length
    return ("…" if start else "") + text[start:end].strip() + ("…" if end < len(text) else "")


def match(candidate, query, tokens):
    title, subtitle = folded(candidate.title), folded(candidate.subtitle)
    body = [(text, folded(text)) for value in candidate.text if (text := compact(value))]
    if not all(token in title or token in subtitle or any(token in searchable for _, searchable in body) for token in tokens):
        return None
    if title == query:
        rank = 0
    elif title.startswith(query):
        rank = 1
    elif all(token in title for token in tokens):
        rank = 2
    elif all(token in subtitle or token in title for token in tokens):
        rank = 3
    else:
        rank = 4
    snippet = ""
    for text, searchable in body:
        position = searchable.find(query)
        if position < 0:
            continue
        snippet = clip(text, position)
        break
    if not snippet:
        for text, searchable in body:
            location = next((searchable.find(token) for token in tokens if token in searchable), -1)
            if location >= 0:
                snippet = clip(text, location)
                break
    return rank, snippet


def archive_search(conn, record, request):
    raw = request.get("query", "")
    if not isinstance(raw, str) or len(raw) > MAX_QUERY or "\0" in raw:
        raise ArchiveError("input_invalid", f"Use a search query up to {MAX_QUERY} characters.")
    query = compact(raw)
    if not query:
        return {"query": "", "groups": []}
    term = folded(query)
    tokens = term.split()
    grouped = {key: [] for key in GROUPS}
    campaign = record["campaign"]
    approved_events = {event["id"]: event for event in history.events(conn, record, {})}
    sources = (
        system_and_body_candidates(campaign), survey_candidates(conn, record), stellar_candidates(conn, record),
        record_report_candidates(conn, record), event_candidates(conn, approved_events),
        xenology_candidates(conn, record),
        gallery_candidates(conn, record, approved_events), milestone_candidates(conn, campaign), note_candidates(conn, record),
    )
    for source in sources:
        for group, candidate in source:
            matched = match(candidate, term, tokens)
            if matched is not None:
                rank, snippet = matched
                result = {
                    "id": candidate.identifier, "title": candidate.title, "subtitle": candidate.subtitle,
                    "snippet": snippet, "action": candidate.action,
                }
                grouped[group].append((rank, folded(candidate.title), candidate.identifier, result))
    results = []
    for key, rows in grouped.items():
        if rows:
            rows.sort(key=lambda row: row[:3])
            results.append({
                "id": key, "label": GROUPS[key], "total": len(rows),
                "items": [row[3] for row in rows[:RESULTS_PER_GROUP]],
            })
    return {"query": query, "groups": results}
