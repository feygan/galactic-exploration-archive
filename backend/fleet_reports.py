"""Manage saved fleet report revisions and their PDF and JSON files."""

from hashlib import sha256
import json
import re
from uuid import uuid4

import artwork
import branding
import dossier
import fleet_story
import naval
import naval_report_choices as presets
import report_authoring
import report_titles
from archive_labels import filename
from creative_choices import report_options, report_selection
from history import table_exists
from source import ArchiveError


FLEET_ID = re.compile(r"(?:fleet|subfleet):[0-9]{1,19}\Z")


def report_scope(record, request):
    fleet_id = request.get("fleetId")
    if not isinstance(fleet_id, str) or not FLEET_ID.fullmatch(fleet_id):
        raise ArchiveError("selection_invalid", "Select a fleet from Naval Organisation.")
    return record["campaign"]["gameId"], record["settings"]["raceId"], fleet_id


def report_rows(conn, scope):
    if not table_exists(conn, "fleet_reports"):
        return []
    return conn.execute("""SELECT id, created_at, document FROM fleet_reports
        WHERE game_id = ? AND race_id = ? AND fleet_id = ? ORDER BY created_at DESC, rowid DESC""", scope).fetchall()


def report_document(conn, scope, report_id):
    report_id = report_titles.report_id({"reportId": report_id})
    row = conn.execute("""SELECT document FROM fleet_reports
        WHERE id = ? AND game_id = ? AND race_id = ? AND fleet_id = ?""", (report_id, *scope)).fetchone() if table_exists(conn, "fleet_reports") else None
    if row is None:
        raise ArchiveError("report_unavailable", "Select an existing report revision for this fleet.")
    return json.loads(row["document"])


def target(conn, record, request, *, require_current=False):
    scope = report_scope(record, request)
    fleet_id = scope[2]
    try:
        detail = naval.organisation(record, {"fleetId": fleet_id})
    except ArchiveError as exc:
        if exc.code != "selection_invalid":
            raise
        detail = {}
    fleet = detail.get("fleet")
    current = detail if detail.get("status") == "ready" and fleet is not None else None
    if current:
        name = fleet_story.optional_text(fleet, "name") or "Fleet"
        place = fleet_story.optional_text(fleet, "systemName")
        date, system_id = detail.get("gameDate"), fleet.get("systemId")
        kind = fleet["fleetKind"]
    else:
        if require_current:
            raise ArchiveError("fleet_unavailable", "Select a fleet available in the latest naval snapshot to generate a report.")
        reports = report_rows(conn, scope)
        if not reports:
            raise ArchiveError("selection_invalid", "The selected fleet is unavailable in the current naval snapshot.")
        previous = json.loads(reports[0]["document"])
        evidence = previous["evidence"]
        name, place = previous["fleetName"], evidence.get("systemName")
        date, system_id = previous.get("gameDate"), None
        kind = evidence["fleetKind"]
    return scope, {
        "targetKind": "fleet", "targetId": fleet_id, "fleetId": fleet_id,
        "fleetName": name, "title": name, "gameDate": date, "fleetKind": kind,
        "systemId": system_id, "systemName": place,
    }, current


def facts(record, label, current):
    return fleet_story.approved_facts(label, current, naval.organisation(record, {}))


def visible_reports(conn, record):
    if not table_exists(conn, "fleet_reports"):
        return
    names = report_titles.titles(conn, "fleet")
    rows = conn.execute("""SELECT id, fleet_id, created_at, document FROM fleet_reports
        WHERE game_id = ? AND race_id = ? ORDER BY created_at DESC, rowid DESC""",
        (record["campaign"]["gameId"], record["settings"]["raceId"]),
    )
    for row in rows:
        document = json.loads(row["document"])
        yield {"reportId": row["id"], "fleetId": row["fleet_id"], "fleetName": document["fleetName"],
               "createdAt": row["created_at"], "document": document, "title": names.get(row["id"])}


def report_manifest(conn, record, scope, label, current):
    report_names = report_titles.titles(conn, "fleet")
    reports = []
    for row in report_rows(conn, scope):
        document = json.loads(row["document"])
        files = conn.execute("""SELECT id, kind, name, mime_type, created_at FROM fleet_report_files
            WHERE report_id = ? ORDER BY kind DESC""", (row["id"],))
        reports.append({
            "id": row["id"], "kind": "fleet", "title": report_names.get(row["id"], document["title"]),
            "template": document["template"], "createdAt": row["created_at"], "gameDate": document["gameDate"],
            "reportIdentifier": document.get("reportIdentifier"), "classification": document.get("classification"),
            "reportTheme": document.get("reportTheme"), "reportStyle": document.get("reportStyle"),
            "reportThemeLabel": document.get("reportThemeLabel"), "reportStyleLabel": document.get("reportStyleLabel"),
            "provider": document["provider"], "model": document.get("model"),
            "authoredFromReportId": document.get("authoredFromReportId"),
            "manualImportNotice": document.get("manualImportNotice"),
            "canIllustrateRevision": document["provider"] != "imported" or bool(document["sections"]),
            "artworkId": document.get("artworkId"), "artworkSourceReportId": document.get("artworkSourceReportId"),
            "files": [dossier.asset_manifest(file) for file in files],
        })
    pictures = artwork.manifest(conn, record, label)["artwork"] if current or reports else []
    return label | report_options(presets.FLEET_THEMES, presets.REPORT_STYLES) | {
        "target": label, "reportKind": "fleet", "canGenerate": current is not None,
        "latestReportId": reports[0]["id"] if reports else None, "reports": reports, "artwork": pictures,
        "reportClassification": branding.settings_profile(record)["classifications"]["military"],
        "providers": dossier.provider_manifest(dossier.preferences(record["settings"])),
        "defaultTemplate": fleet_story.TEMPLATE,
        "templates": [{"id": fleet_story.TEMPLATE, "label": fleet_story.REPORT_TYPE}],
    }


def manifest(conn, record, request):
    return report_manifest(conn, record, *target(conn, record, request))


def prepare(conn, record, request):
    source_id = request.get("sourceReportId")
    scope, label, current = target(conn, record, request, require_current=source_id is None)
    if report_rows(conn, scope) and request.get("confirmRegeneration") is not True:
        raise ArchiveError("regeneration_confirmation_required", "Approve a new report revision before generating it.")
    original = report_document(conn, scope, source_id) if source_id is not None else None
    if original and original["provider"] == "imported" and not original["sections"]:
        raise ArchiveError("input_invalid", "Write an editable revision before illustrating this imported PDF.")
    artwork_id = request.get("artworkId")
    picture = artwork.selected_image(conn, record, "fleet", scope[2], artwork_id)
    if source_id is not None and not picture:
        raise ArchiveError("input_invalid", "Choose an artwork file to create an illustrated report revision.")
    conn.rollback()
    if source_id is not None:
        imprint = branding.allocate_report(record, "military", original.get("classification"))
        document = original | {"reportIdentifier": imprint["reportIdentifier"],
                               "generatedAtUtc": dossier.timestamp(), "artworkSourceReportId": source_id}
    else:
        template = request.get("template", fleet_story.TEMPLATE)
        provider = request.get("provider", "local")
        if template != fleet_story.TEMPLATE or provider not in ("local", "openai"):
            raise ArchiveError("input_invalid", "Choose a supported fleet report template and writing method.")
        choices = report_selection(request, presets.FLEET_THEMES, presets.REPORT_STYLES)
        model = dossier.provider_model(record, "textModel") if provider == "openai" else None
        imprint = branding.allocate_report(record, "military", request.get("classification"))
        document = fleet_story.compose(facts(record, label, current), imprint, provider, model, dossier.timestamp(), choices=choices)
    document["archiveIdentity"] = {"gameId": scope[0], "raceId": scope[1], "fleetId": scope[2]}
    document["targetId"] = scope[2]
    document["fleetId"] = scope[2]
    if picture:
        document["artworkId"] = artwork_id
    if document["provider"] in ("manual", "imported"):
        return scope, document, report_authoring.pdf_and_json(document, picture=picture, emblem=branding.emblem_bytes(record))
    pdf = fleet_story.render(document, picture, branding.emblem_bytes(record))
    name = f"{document['title']} {document['gameDate'] or 'Undated'}"
    return scope, document, [
        dossier.new_asset("pdf", filename(name, ".pdf"), pdf, "application/pdf", ".pdf"),
        dossier.new_asset("json", filename(name, ".json"), dossier.encode(document).encode("utf-8"),
                          "application/json", ".json"),
    ]


def install(conn):
    conn.execute("""CREATE TABLE IF NOT EXISTS fleet_reports (
        id TEXT PRIMARY KEY, game_id INTEGER NOT NULL, race_id INTEGER NOT NULL, fleet_id TEXT NOT NULL,
        created_at TEXT NOT NULL, document TEXT NOT NULL
    )""")
    conn.execute("""CREATE TABLE IF NOT EXISTS fleet_report_files (
        id TEXT PRIMARY KEY, report_id TEXT NOT NULL, kind TEXT NOT NULL, name TEXT NOT NULL,
        mime_type TEXT NOT NULL, suffix TEXT NOT NULL, created_at TEXT NOT NULL,
        sha256 TEXT NOT NULL, payload BLOB NOT NULL
    )""")
    conn.execute("""CREATE INDEX IF NOT EXISTS fleet_reports_by_target
        ON fleet_reports(game_id, race_id, fleet_id, created_at DESC)""")
    conn.execute("CREATE INDEX IF NOT EXISTS fleet_report_files_by_report ON fleet_report_files(report_id)")


def save(conn, scope, document, assets):
    install(conn)
    report_id = uuid4().hex
    conn.execute("INSERT INTO fleet_reports VALUES (?, ?, ?, ?, ?, ?)",
                 (report_id, *scope, dossier.timestamp(), dossier.encode(document)))
    for file in assets:
        payload = file["payload"]
        conn.execute("INSERT INTO fleet_report_files VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)", (
            file["id"], report_id, file["kind"], file["name"], file["mimeType"], file["suffix"],
            file["createdAt"], sha256(payload).hexdigest(), payload,
        ))
    return report_id


def rename(conn, record, request):
    report_id = report_titles.report_id(request)
    scope, label, current = target(conn, record, request)
    report_document(conn, scope, report_id)
    title = report_titles.save(conn, "fleet", report_id, request.get("title"))
    rows = conn.execute("SELECT id, suffix FROM fleet_report_files WHERE report_id = ?", (report_id,))
    conn.executemany("UPDATE fleet_report_files SET name = ? WHERE id = ?",
                     [(filename(title, row["suffix"]), row["id"]) for row in rows])
    return report_manifest(conn, record, scope, label, current)


def delete(conn, record, request):
    report_id = dossier.confirmed_report_id(request)
    scope, label, current = target(conn, record, request)
    report_document(conn, scope, report_id)
    files = [dict(row) for row in conn.execute("SELECT id, suffix FROM fleet_report_files WHERE report_id = ?", (report_id,))]
    conn.execute("DELETE FROM fleet_report_files WHERE report_id = ?", (report_id,))
    conn.execute("DELETE FROM fleet_reports WHERE id = ?", (report_id,))
    report_titles.remove(conn, "fleet", report_id)
    return report_manifest(conn, record, scope, label, current), files


def file(conn, record, archive_dir, request):
    scope = report_scope(record, request)
    file_id = request.get("fileId")
    if not table_exists(conn, "fleet_reports") or not isinstance(file_id, str) or not re.fullmatch(r"[0-9a-f]{32}", file_id):
        raise ArchiveError("file_unavailable", "Select a validated file linked to this fleet report.")
    row = conn.execute("""SELECT f.* FROM fleet_report_files f JOIN fleet_reports r ON f.report_id = r.id
        WHERE f.id = ? AND r.game_id = ? AND r.race_id = ? AND r.fleet_id = ?""", (file_id, *scope)).fetchone()
    if row is None:
        raise ArchiveError("file_unavailable", "Select a validated file linked to this fleet report.")
    return dossier.asset_manifest(row) | {"path": str(dossier.export_path(row, archive_dir))}
