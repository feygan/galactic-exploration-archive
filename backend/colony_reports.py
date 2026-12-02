"""Save colony report revisions and resolve files within the selected campaign."""

from hashlib import sha256
import json
import re
from uuid import uuid4

import artwork
import branding
import colony_creative
import colony_story
import dossier
import report_authoring
import report_titles
from archive_labels import filename
from history import table_exists
from source import ArchiveError


def report_scope(record, request):
    colony_id = request.get("colonyId")
    if type(colony_id) is not int or not 0 < colony_id <= 2**53 - 1:
        raise ArchiveError("selection_invalid", "Select a colony from the colony list.")
    return record["campaign"]["gameId"], record["settings"]["raceId"], colony_id


def report_rows(conn, scope):
    if not table_exists(conn, "colony_reports"):
        return []
    return conn.execute("""SELECT id, created_at, document FROM colony_reports
        WHERE game_id = ? AND race_id = ? AND colony_id = ? ORDER BY created_at DESC, rowid DESC""", scope).fetchall()


def report_document(conn, scope, report_id):
    report_id = report_titles.report_id({"reportId": report_id})
    row = conn.execute("""SELECT document FROM colony_reports
        WHERE id = ? AND game_id = ? AND race_id = ? AND colony_id = ?""", (report_id, *scope)).fetchone() if table_exists(conn, "colony_reports") else None
    if row is None:
        raise ArchiveError("report_unavailable", "Select an existing report revision for this colony.")
    return json.loads(row["document"])


def target(conn, record, request, *, require_current=False):
    from colony_data import colony as colony_detail

    scope = report_scope(record, request)
    colony_id = scope[2]
    try:
        detail = colony_detail(record, {"colonyId": colony_id})
    except ArchiveError as exc:
        if exc.code != "selection_invalid":
            raise
        detail = {}
    current = detail if detail.get("status") == "ready" and detail.get("colony") else None
    if current is None:
        if require_current:
            raise ArchiveError("colony_unavailable", "Select a colony available in the latest colony snapshot to generate a report.")
        reports = report_rows(conn, scope)
        if not reports:
            raise ArchiveError("selection_invalid", "The selected colony is unavailable in the current colony snapshot.")
        previous = json.loads(reports[0]["document"])
        evidence = previous["evidence"]
        source = {key: evidence.get(key) for key in ("systemName", "bodyName", "type")}
        campaign = record["campaign"]
        system_id, body_id = evidence.get("systemId"), evidence.get("bodyId")
        body = campaign["bodies"].get(str(body_id))
        if str(system_id) in campaign["systems"]:
            source["systemId"] = system_id
            if body and body.get("systemId") == system_id:
                source["bodyId"] = body_id
        source["name"] = previous["colonyName"]
        date = previous.get("gameDate")
    else:
        source, date = current["colony"], current.get("gameDate")
    name = colony_story.optional_text(source, "name") or "Colony"
    label = {key: source.get(key) for key in ("systemId", "systemName", "bodyId", "bodyName")}
    label["colonyType"] = source.get("type")
    return scope, label | {
        "targetKind": "colony", "targetId": colony_id, "colonyId": colony_id,
        "colonyName": name, "title": name, "gameDate": date,
    }, current


def facts(record, label, current):
    from governor_service import appointment_for

    body = record["campaign"]["bodies"].get(str(label.get("bodyId")))
    appointment = appointment_for(record, label["colonyId"])
    return colony_story.approved_facts(label, current, body, appointment=appointment)


def approved_survey(conn, record, evidence):
    return colony_creative.survey_biosphere(conn, record, evidence.get("bodyId"), evidence.get("systemId"),
                                          evidence.get("snapshotDate"))


def visible_reports(conn, record):
    if not table_exists(conn, "colony_reports"):
        return
    names = report_titles.titles(conn, "colony")
    rows = conn.execute("""SELECT id, colony_id, created_at, document FROM colony_reports
        WHERE game_id = ? AND race_id = ? ORDER BY created_at DESC, rowid DESC""",
        (record["campaign"]["gameId"], record["settings"]["raceId"]),
    )
    for row in rows:
        document = json.loads(row["document"])
        yield {"reportId": row["id"], "colonyId": row["colony_id"], "colonyName": document["colonyName"],
               "createdAt": row["created_at"], "document": document, "title": names.get(row["id"])}


def report_manifest(conn, record, scope, label, current):
    report_names = report_titles.titles(conn, "colony")
    reports = []
    for row in report_rows(conn, scope):
        document = json.loads(row["document"])
        files = conn.execute("""SELECT id, kind, name, mime_type, created_at FROM colony_report_files
            WHERE report_id = ? ORDER BY kind DESC""", (row["id"],))
        reports.append({
            "id": row["id"], "kind": "colony", "title": report_names.get(row["id"], document["title"]),
            "template": document["template"], "createdAt": row["created_at"], "gameDate": document["gameDate"],
            "reportIdentifier": document.get("reportIdentifier"), "classification": document.get("classification"),
            "provider": document["provider"], "model": document.get("model"),
            "authoredFromReportId": document.get("authoredFromReportId"),
            "manualImportNotice": document.get("manualImportNotice"),
            "canIllustrateRevision": document["provider"] != "imported" or bool(document["sections"]),
            "artworkId": document.get("artworkId"), "artworkSourceReportId": document.get("artworkSourceReportId"),
            **{key: document.get("creativeDirection", {}).get(key) for key in ("theme", "biosphere", "reportStyle")},
            "files": [dossier.asset_manifest(file) for file in files],
        })
    pictures = artwork.manifest(conn, record, label)["artwork"] if current or reports else []
    return label | {
        "target": label, "reportKind": "colony", "canGenerate": current is not None,
        "latestReportId": reports[0]["id"] if reports else None, "reports": reports, "artwork": pictures,
        "reportClassification": branding.settings_profile(record)["classifications"]["colonial"],
        "providers": dossier.provider_manifest(dossier.preferences(record["settings"])),
        "defaultTemplate": colony_story.TEMPLATE,
        "templates": [{"id": colony_story.TEMPLATE, "label": colony_story.REPORT_TYPE}],
        **colony_creative.manifest(approved_survey(conn, record, label | {"snapshotDate": label.get("gameDate")})),
        **colony_creative.report_styles(),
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
    picture = artwork.selected_image(conn, record, "colony", scope[2], artwork_id)
    if original is not None and not picture:
        raise ArchiveError("input_invalid", "Choose artwork to create an illustrated report revision.")
    if original is None:
        creative = colony_creative.selections(request.get("theme"), request.get("biosphere"))
        report_style = colony_creative.report_style(request.get("reportStyle"))
        evidence = facts(record, label, current)
        evidence["surveyBiosphere"] = approved_survey(conn, record, evidence)
    conn.rollback()
    if original is not None:
        imprint = branding.allocate_report(record, "colonial", original.get("classification"))
        document = original | {"reportIdentifier": imprint["reportIdentifier"],
                               "generatedAtUtc": dossier.timestamp(), "artworkSourceReportId": source_id}
    else:
        template = request.get("template", colony_story.TEMPLATE)
        provider = request.get("provider", "local")
        if template != colony_story.TEMPLATE or provider not in ("local", "openai"):
            raise ArchiveError("input_invalid", "Choose a supported colony report template and writing method.")
        model = dossier.provider_model(record, "textModel") if provider == "openai" else None
        imprint = branding.allocate_report(record, "colonial", request.get("classification"))
        document = colony_story.compose(evidence, imprint, provider, model, dossier.timestamp(),
                                        creative=creative, report_style=report_style)
    document["archiveIdentity"] = {"gameId": scope[0], "raceId": scope[1], "colonyId": scope[2]}
    document["targetId"] = document["colonyId"] = scope[2]
    if picture:
        document["artworkId"] = artwork_id
    if document["provider"] in ("manual", "imported"):
        return scope, document, report_authoring.pdf_and_json(document, picture=picture, emblem=branding.emblem_bytes(record))
    pdf = colony_story.render(document, picture, branding.emblem_bytes(record))
    name = f"{document['title']} {document['gameDate'] or 'Undated'}"
    return scope, document, [
        dossier.new_asset("pdf", filename(name, ".pdf"), pdf, "application/pdf", ".pdf"),
        dossier.new_asset("json", filename(name, ".json"), dossier.encode(document).encode("utf-8"),
                          "application/json", ".json"),
    ]


def install(conn):
    conn.execute("""CREATE TABLE IF NOT EXISTS colony_reports (
        id TEXT PRIMARY KEY, game_id INTEGER NOT NULL, race_id INTEGER NOT NULL, colony_id INTEGER NOT NULL,
        created_at TEXT NOT NULL, document TEXT NOT NULL
    )""")
    conn.execute("""CREATE TABLE IF NOT EXISTS colony_report_files (
        id TEXT PRIMARY KEY, report_id TEXT NOT NULL, kind TEXT NOT NULL, name TEXT NOT NULL,
        mime_type TEXT NOT NULL, suffix TEXT NOT NULL, created_at TEXT NOT NULL,
        sha256 TEXT NOT NULL, payload BLOB NOT NULL
    )""")
    conn.execute("""CREATE INDEX IF NOT EXISTS colony_reports_by_target
        ON colony_reports(game_id, race_id, colony_id, created_at DESC)""")
    conn.execute("CREATE INDEX IF NOT EXISTS colony_report_files_by_report ON colony_report_files(report_id)")


def save(conn, scope, document, assets):
    install(conn)
    report_id = uuid4().hex
    conn.execute("INSERT INTO colony_reports VALUES (?, ?, ?, ?, ?, ?)",
                 (report_id, *scope, dossier.timestamp(), dossier.encode(document)))
    conn.executemany("INSERT INTO colony_report_files VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)", [
        (asset["id"], report_id, asset["kind"], asset["name"], asset["mimeType"], asset["suffix"],
         asset["createdAt"], sha256(asset["payload"]).hexdigest(), asset["payload"])
        for asset in assets
    ])
    return report_id


def rename(conn, record, request):
    report_id = report_titles.report_id(request)
    scope, label, current = target(conn, record, request)
    report_document(conn, scope, report_id)
    title = report_titles.save(conn, "colony", report_id, request.get("title"))
    rows = conn.execute("SELECT id, suffix FROM colony_report_files WHERE report_id = ?", (report_id,))
    conn.executemany("UPDATE colony_report_files SET name = ? WHERE id = ?",
                     [(filename(title, row["suffix"]), row["id"]) for row in rows])
    return report_manifest(conn, record, scope, label, current)


def delete(conn, record, request):
    report_id = dossier.confirmed_report_id(request)
    scope, label, current = target(conn, record, request)
    report_document(conn, scope, report_id)
    files = [dict(row) for row in conn.execute("SELECT id, suffix FROM colony_report_files WHERE report_id = ?", (report_id,))]
    conn.execute("DELETE FROM colony_report_files WHERE report_id = ?", (report_id,))
    conn.execute("DELETE FROM colony_reports WHERE id = ?", (report_id,))
    report_titles.remove(conn, "colony", report_id)
    return report_manifest(conn, record, scope, label, current), files


def file(conn, record, archive_dir, request):
    scope = report_scope(record, request)
    file_id = request.get("fileId")
    if not table_exists(conn, "colony_reports") or not isinstance(file_id, str) or not re.fullmatch(r"[0-9a-f]{32}", file_id):
        raise ArchiveError("file_unavailable", "Select a validated file linked to this colony report.")
    row = conn.execute("""SELECT f.* FROM colony_report_files f JOIN colony_reports r ON f.report_id = r.id
        WHERE f.id = ? AND r.game_id = ? AND r.race_id = ? AND r.colony_id = ?""", (file_id, *scope)).fetchone()
    if row is None:
        raise ArchiveError("file_unavailable", "Select a validated file linked to this colony report.")
    return dossier.asset_manifest(row) | {"path": str(dossier.export_path(row, archive_dir))}
