"""Store and reopen sector report revisions in their campaign and civilisation."""

from hashlib import sha256
import json
import re
from uuid import uuid4

import artwork
import branding
import dossier
import report_authoring
import report_titles
import sector_artwork
import sector_story
from archive_labels import filename
from creative_choices import report_options
from event_reports import text
from history import table_exists
from source import ArchiveError


def report_scope(record, request):
    sector_id = request.get("sectorId")
    if type(sector_id) is not int or not 1 <= sector_id <= 2**53 - 1:
        raise ArchiveError("selection_invalid", "Select a sector from the current campaign.")
    return record["campaign"]["gameId"], record["settings"]["raceId"], sector_id


def report_rows(conn, scope):
    if not table_exists(conn, "sector_reports"):
        return []
    return conn.execute("""SELECT id, created_at, document FROM sector_reports
        WHERE game_id = ? AND race_id = ? AND sector_id = ?
        ORDER BY created_at DESC, rowid DESC""", scope).fetchall()


def report_document(conn, scope, report_id):
    report_id = report_titles.report_id({"reportId": report_id})
    row = conn.execute("""SELECT document FROM sector_reports
        WHERE id = ? AND game_id = ? AND race_id = ? AND sector_id = ?""",
        (report_id, *scope),
    ).fetchone() if table_exists(conn, "sector_reports") else None
    if row is None:
        raise ArchiveError("report_unavailable", "Select a saved report revision for this sector.")
    return json.loads(row["document"])


def facts(record, label, current):
    from sector_governor import appointment_for

    appointment = appointment_for(record, label["sectorId"])
    return {
        "name": label["sectorName"],
        "snapshotDate": label["gameDate"],
        **{key: current.get(key) for key in (
            "headquarters", "currentGovernor", "requirement", "systemCount", "colonyCount",
            "inhabitedColonyCount", "populationMillions", "coverage", "roles", "systems", "colonies",
        )},
        "appointment": appointment and {
            "commanderId": appointment.get("commanderId"), "name": text(appointment.get("name"), 140),
            "date": appointment.get("date"), "method": appointment.get("method"),
            "narrative": text(appointment.get("narrative"), 1800),
        },
    }


def target(conn, record, request, *, require_current=False):
    scope = report_scope(record, request)
    campaign = record["campaign"]
    sector = campaign.get("sectorDirectory", {}).get("records", {}).get(str(scope[2]))
    if sector is not None:
        details = {"sectorName": sector["name"], "headquarters": sector.get("headquarters"),
                   "gameDate": campaign.get("gameDate")}
    else:
        if require_current:
            raise ArchiveError("sector_unavailable", "Sync the current campaign to generate a sector report.")
        latest = next(iter(report_rows(conn, scope)), None)
        if latest:
            document = json.loads(latest["document"])
            details = document["evidence"] | {"sectorName": document["sectorName"], "gameDate": document["gameDate"]}
        else:
            details = sector_artwork.saved_target(conn, scope)
        if details is None:
            raise ArchiveError("selection_invalid", "This sector is unavailable in the current campaign snapshot.")
    headquarters = details.get("headquarters") or {}
    label = {
        "targetKind": "sector", "targetId": scope[2], "sectorId": scope[2],
        "sectorName": details["sectorName"], "title": details["sectorName"], "gameDate": details["gameDate"],
        "headquarters": details.get("headquarters"),
        "bodyId": headquarters.get("bodyId"), "systemId": headquarters.get("systemId"),
        "systemName": headquarters.get("systemName"),
    }
    return scope, label, sector


def visible_reports(conn, record):
    if not table_exists(conn, "sector_reports"):
        return
    titles = report_titles.titles(conn, "sector")
    rows = conn.execute("""SELECT id, sector_id, created_at, document FROM sector_reports
        WHERE game_id = ? AND race_id = ? ORDER BY created_at DESC, rowid DESC""",
        (record["campaign"]["gameId"], record["settings"]["raceId"]),
    )
    for row in rows:
        document = json.loads(row["document"])
        yield {"reportId": row["id"], "sectorId": row["sector_id"], "sectorName": document["sectorName"],
               "createdAt": row["created_at"], "document": document, "title": titles.get(row["id"])}


def report_manifest(conn, record, scope, label, current):
    titles = report_titles.titles(conn, "sector")
    reports = []
    for row in report_rows(conn, scope):
        document = json.loads(row["document"])
        files = conn.execute("""SELECT id, kind, name, mime_type, created_at FROM sector_report_files
            WHERE report_id = ? ORDER BY kind DESC""", (row["id"],))
        optional = {key: document.get(key) for key in (
            "model", "reportIdentifier", "classification", "authoredFromReportId", "manualImportNotice",
            "reportTheme", "reportStyle", "reportThemeLabel", "reportStyleLabel", "artworkId", "artworkSourceReportId",
        )}
        reports.append(optional | {
            "id": row["id"], "kind": "sector", "title": titles.get(row["id"], document["title"]),
            "template": document["template"], "createdAt": row["created_at"],
            "gameDate": document["gameDate"], "provider": document["provider"],
            "canIllustrateRevision": document["provider"] != "imported" or bool(document["sections"]),
            "files": [dossier.asset_manifest(file) for file in files],
        })
    return label | {
        "target": label, "reportKind": "sector", "canGenerate": current is not None,
        "latestReportId": reports[0]["id"] if reports else None, "reports": reports,
        "artwork": artwork.artwork_items(conn, (scope[0], scope[1], "sector", scope[2])),
        "reportClassification": branding.settings_profile(record)["classifications"]["colonial"],
        "providers": dossier.provider_manifest(dossier.preferences(record["settings"])),
        "defaultTemplate": sector_story.TEMPLATE,
        "templates": [{"id": sector_story.TEMPLATE, "label": sector_story.REPORT_TYPE}],
    } | report_options(sector_story.REPORT_THEMES, sector_story.REPORT_STYLES)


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
    picture = artwork.selected_image(conn, record, "sector", scope[2], artwork_id)
    if original is not None and not picture:
        raise ArchiveError("input_invalid", "Choose artwork to create an illustrated report revision.")
    conn.rollback()
    when = dossier.timestamp()
    if original is not None:
        imprint = branding.allocate_report(record, "colonial", original.get("classification"))
        document = original | {"reportIdentifier": imprint["reportIdentifier"],
                               "generatedAtUtc": when, "artworkSourceReportId": source_id}
    else:
        template = request.get("template", sector_story.TEMPLATE)
        provider = request.get("provider", "local")
        if template != sector_story.TEMPLATE or provider not in ("local", "openai"):
            raise ArchiveError("input_invalid", "Choose a supported sector template and writing method.")
        preset = sector_story.preset(request)
        model = dossier.provider_model(record, "textModel") if provider == "openai" else None
        imprint = branding.allocate_report(record, "colonial", request.get("classification"))
        document = sector_story.compose(facts(record, label, current), imprint, provider, model, when, preset)
    document.update(targetId=scope[2], sectorId=scope[2],
                    archiveIdentity={"gameId": scope[0], "raceId": scope[1], "sectorId": scope[2]})
    if picture:
        document["artworkId"] = artwork_id
    files = report_authoring.pdf_and_json(document, picture=picture, emblem=branding.emblem_bytes(record))
    return scope, document, files


def install(conn):
    conn.execute("""CREATE TABLE IF NOT EXISTS sector_reports (
        id TEXT PRIMARY KEY, game_id INTEGER NOT NULL, race_id INTEGER NOT NULL, sector_id INTEGER NOT NULL,
        created_at TEXT NOT NULL, document TEXT NOT NULL
    )""")
    conn.execute("""CREATE TABLE IF NOT EXISTS sector_report_files (
        id TEXT PRIMARY KEY, report_id TEXT NOT NULL, kind TEXT NOT NULL, name TEXT NOT NULL,
        mime_type TEXT NOT NULL, suffix TEXT NOT NULL, created_at TEXT NOT NULL,
        sha256 TEXT NOT NULL, payload BLOB NOT NULL
    )""")
    conn.execute("""CREATE INDEX IF NOT EXISTS sector_reports_by_target
        ON sector_reports(game_id, race_id, sector_id, created_at DESC)""")
    conn.execute("CREATE INDEX IF NOT EXISTS sector_report_files_by_report ON sector_report_files(report_id)")


def save(conn, scope, document, assets):
    install(conn)
    report_id = uuid4().hex
    conn.execute("INSERT INTO sector_reports VALUES (?, ?, ?, ?, ?, ?)",
                 (report_id, *scope, dossier.timestamp(), dossier.encode(document)))
    conn.executemany("INSERT INTO sector_report_files VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)", [
        (asset["id"], report_id, asset["kind"], asset["name"], asset["mimeType"], asset["suffix"],
         asset["createdAt"], sha256(asset["payload"]).hexdigest(), asset["payload"])
        for asset in assets
    ])
    return report_id


def rename(conn, record, request):
    report_id = report_titles.report_id(request)
    scope, label, current = target(conn, record, request)
    report_document(conn, scope, report_id)
    title = report_titles.save(conn, "sector", report_id, request.get("title"))
    rows = conn.execute("SELECT id, suffix FROM sector_report_files WHERE report_id = ?", (report_id,))
    conn.executemany("UPDATE sector_report_files SET name = ? WHERE id = ?",
                     [(filename(title, row["suffix"]), row["id"]) for row in rows])
    return report_manifest(conn, record, scope, label, current)


def delete(conn, record, request):
    report_id = dossier.confirmed_report_id(request)
    scope, label, current = target(conn, record, request)
    report_document(conn, scope, report_id)
    files = [dict(row) for row in conn.execute("SELECT id, suffix FROM sector_report_files WHERE report_id = ?", (report_id,))]
    conn.execute("DELETE FROM sector_report_files WHERE report_id = ?", (report_id,))
    conn.execute("DELETE FROM sector_reports WHERE id = ?", (report_id,))
    report_titles.remove(conn, "sector", report_id)
    return report_manifest(conn, record, scope, label, current), files


def file(conn, record, archive_dir, request):
    scope = report_scope(record, request)
    file_id = request.get("fileId")
    if not table_exists(conn, "sector_reports") or not isinstance(file_id, str) or not re.fullmatch(r"[0-9a-f]{32}", file_id):
        raise ArchiveError("file_unavailable", "Select a file belonging to this sector report.")
    row = conn.execute("""SELECT f.* FROM sector_report_files f JOIN sector_reports r ON f.report_id = r.id
        WHERE f.id = ? AND r.game_id = ? AND r.race_id = ? AND r.sector_id = ?""", (file_id, *scope)).fetchone()
    if row is None:
        raise ArchiveError("file_unavailable", "Select a file belonging to this sector report.")
    return dossier.asset_manifest(row) | {"path": str(dossier.export_path(row, archive_dir))}
