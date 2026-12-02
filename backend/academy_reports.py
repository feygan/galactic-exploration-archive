"""Store and reopen academy dossier revisions in their campaign and civilisation."""

from hashlib import sha256
import json
import re
from uuid import uuid4

import academy_artwork
import academy_service
import academy_story
import artwork
import branding
import dossier
import report_authoring
import report_titles
from archive_labels import filename
from creative_choices import report_options
from event_reports import text
from history import table_exists
from source import ArchiveError


def report_scope(record, request):
    academy_id = request.get("academyId")
    if (not isinstance(academy_id, str) or not re.fullmatch(r"[1-9][0-9]{0,15}", academy_id)
            or int(academy_id) > 2**53 - 1):
        raise ArchiveError("selection_invalid", "Select an academy from the current campaign.")
    return record["campaign"]["gameId"], record["settings"]["raceId"], academy_id


def report_rows(conn, scope):
    if not table_exists(conn, "academy_reports"):
        return []
    return conn.execute("""SELECT id, created_at, document FROM academy_reports
        WHERE game_id = ? AND race_id = ? AND academy_id = ?
        ORDER BY created_at DESC, rowid DESC""", scope).fetchall()


def report_document(conn, scope, report_id):
    report_id = report_titles.report_id({"reportId": report_id})
    row = conn.execute("""SELECT document FROM academy_reports
        WHERE id = ? AND game_id = ? AND race_id = ? AND academy_id = ?""",
        (report_id, *scope),
    ).fetchone() if table_exists(conn, "academy_reports") else None
    if row is None:
        raise ArchiveError("report_unavailable", "Select a saved report revision for this academy.")
    return json.loads(row["document"])


def facts(_record, label, current):
    academy, profile = current
    incumbent = academy.get("auroraCommandant")
    appointment = profile.get("appointment")
    return {
        "name": label["academyName"],
        "nameIsCustom": bool(profile.get("name") and profile["name"] != academy.get("auroraName")),
        "snapshotDate": academy_story.dated(label.get("gameDate")),
        "academyType": profile.get("academyType"),
        "installationCount": academy.get("installationCount"),
        "bodyId": academy.get("bodyId"), "bodyName": text(academy.get("bodyName"), 140),
        "systemId": academy.get("systemId"), "systemName": text(academy.get("systemName"), 140),
        "colonyName": text(academy.get("colonyName"), 140),
        "terrainName": text(academy.get("terrainName"), 140), "populationMillions": academy.get("populationMillions"),
        "auroraName": text(academy.get("auroraName"), 140),
        "auroraCommandant": incumbent and {
            "commanderId": incumbent.get("commanderId"), "name": text(incumbent.get("name"), 140),
        },
        "appointment": appointment and {
            "commanderId": appointment.get("commanderId"), "name": text(appointment.get("name"), 140),
            "rank": text(appointment.get("rank"), 140),
            "previousAssignment": text(appointment.get("previousAssignment"), 200),
            "date": academy_story.dated(appointment.get("date")),
            "academyType": appointment.get("academyType"),
            "narrative": text(appointment.get("narrative"), 1800),
        },
    }


def target(conn, record, request, *, require_current=False):
    scope = report_scope(record, request)
    campaign = record["campaign"]
    academy = campaign.get("academyDirectory", {}).get("records", {}).get(scope[2])
    current = None
    if academy is not None:
        profile = academy_service.profile_for(record, academy)
        name = (text(profile.get("name"), 140) or text(academy.get("auroraName"), 140)
                or f"{text(academy.get('colonyName'), 110) or 'Colony'} Academy")
        details = academy | {"academyName": name, "academyType": profile.get("academyType"),
                             "gameDate": campaign.get("gameDate")}
        current = (academy, profile)
    else:
        if require_current:
            raise ArchiveError("academy_unavailable", "Sync the current colony snapshot to generate an academy dossier.")
        latest = next(iter(report_rows(conn, scope)), None)
        if latest:
            document = json.loads(latest["document"])
            details = document["evidence"] | {"academyName": document["academyName"],
                                               "gameDate": document["gameDate"]}
        else:
            details = academy_artwork.saved_target(conn, scope)
        if details is None:
            raise ArchiveError("selection_invalid", "This academy is unavailable in the current colony snapshot.")
    label = {key: details.get(key) for key in (
        "academyName", "academyType", "colonyName", "bodyId", "bodyName", "systemId", "systemName", "gameDate",
    )}
    return scope, label | {
        "targetKind": "academy", "targetId": scope[2], "academyId": scope[2], "title": label["academyName"],
    }, current


def classification(label):
    return academy_story.CLASSIFICATIONS.get(label.get("academyType"), "colonial")


def visible_reports(conn, record):
    if not table_exists(conn, "academy_reports"):
        return
    titles = report_titles.titles(conn, "academy")
    rows = conn.execute("""SELECT id, academy_id, created_at, document FROM academy_reports
        WHERE game_id = ? AND race_id = ? ORDER BY created_at DESC, rowid DESC""",
        (record["campaign"]["gameId"], record["settings"]["raceId"]),
    )
    for row in rows:
        document = json.loads(row["document"])
        yield {"reportId": row["id"], "academyId": row["academy_id"], "academyName": document["academyName"],
               "createdAt": row["created_at"], "document": document, "title": titles.get(row["id"])}


def report_manifest(conn, record, scope, label, current):
    titles = report_titles.titles(conn, "academy")
    reports = []
    for row in report_rows(conn, scope):
        document = json.loads(row["document"])
        files = conn.execute("""SELECT id, kind, name, mime_type, created_at FROM academy_report_files
            WHERE report_id = ? ORDER BY kind DESC""", (row["id"],))
        optional = {key: document.get(key) for key in (
            "model", "reportIdentifier", "classification", "authoredFromReportId", "manualImportNotice",
            "reportTheme", "reportStyle", "reportThemeLabel", "reportStyleLabel", "artworkId", "artworkSourceReportId",
        )}
        reports.append(optional | {
            "id": row["id"], "kind": "academy", "title": titles.get(row["id"], document["title"]),
            "template": document["template"], "createdAt": row["created_at"],
            "gameDate": document["gameDate"], "provider": document["provider"],
            "canIllustrateRevision": document["provider"] != "imported" or bool(document["sections"]),
            "files": [dossier.asset_manifest(file) for file in files],
        })
    return label | {
        "target": label, "reportKind": "academy", "canGenerate": current is not None,
        "latestReportId": reports[0]["id"] if reports else None, "reports": reports,
        "artwork": artwork.artwork_items(conn, (scope[0], scope[1], "academy", scope[2])),
        "reportClassification": branding.settings_profile(record)["classifications"][classification(label)],
        "providers": dossier.provider_manifest(dossier.preferences(record["settings"])),
        "defaultTemplate": academy_story.TEMPLATE,
        "templates": [{"id": academy_story.TEMPLATE, "label": academy_story.REPORT_TYPE}],
    } | report_options(academy_story.REPORT_THEMES, academy_story.REPORT_STYLES)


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
    picture = artwork.selected_image(conn, record, "academy", scope[2], artwork_id)
    if original is not None and not picture:
        raise ArchiveError("input_invalid", "Choose artwork to create an illustrated report revision.")
    conn.rollback()
    when = dossier.timestamp()
    if original is not None:
        imprint = branding.allocate_report(record, classification(original["evidence"]), original.get("classification"))
        document = original | {"reportIdentifier": imprint["reportIdentifier"],
                               "generatedAtUtc": when, "artworkSourceReportId": source_id}
    else:
        template = request.get("template", academy_story.TEMPLATE)
        provider = request.get("provider", "local")
        if template != academy_story.TEMPLATE or provider not in ("local", "openai"):
            raise ArchiveError("input_invalid", "Choose a supported academy template and writing method.")
        preset = academy_story.preset(request)
        model = dossier.provider_model(record, "textModel") if provider == "openai" else None
        imprint = branding.allocate_report(record, classification(label), request.get("classification"))
        document = academy_story.compose(facts(record, label, current), imprint, provider, model, when, preset)
    document.update(targetId=scope[2], academyId=scope[2],
                    archiveIdentity={"gameId": scope[0], "raceId": scope[1], "academyId": scope[2]})
    if picture:
        document["artworkId"] = artwork_id
    files = report_authoring.pdf_and_json(document, picture=picture, emblem=branding.emblem_bytes(record))
    return scope, document, files


def install(conn):
    conn.execute("""CREATE TABLE IF NOT EXISTS academy_reports (
        id TEXT PRIMARY KEY, game_id INTEGER NOT NULL, race_id INTEGER NOT NULL, academy_id TEXT NOT NULL,
        created_at TEXT NOT NULL, document TEXT NOT NULL
    )""")
    conn.execute("""CREATE TABLE IF NOT EXISTS academy_report_files (
        id TEXT PRIMARY KEY, report_id TEXT NOT NULL, kind TEXT NOT NULL, name TEXT NOT NULL,
        mime_type TEXT NOT NULL, suffix TEXT NOT NULL, created_at TEXT NOT NULL,
        sha256 TEXT NOT NULL, payload BLOB NOT NULL
    )""")
    conn.execute("""CREATE INDEX IF NOT EXISTS academy_reports_by_target
        ON academy_reports(game_id, race_id, academy_id, created_at DESC)""")
    conn.execute("CREATE INDEX IF NOT EXISTS academy_report_files_by_report ON academy_report_files(report_id)")


def save(conn, scope, document, assets):
    install(conn)
    report_id = uuid4().hex
    conn.execute("INSERT INTO academy_reports VALUES (?, ?, ?, ?, ?, ?)",
                 (report_id, *scope, dossier.timestamp(), dossier.encode(document)))
    conn.executemany("INSERT INTO academy_report_files VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)", [
        (asset["id"], report_id, asset["kind"], asset["name"], asset["mimeType"], asset["suffix"],
         asset["createdAt"], sha256(asset["payload"]).hexdigest(), asset["payload"])
        for asset in assets
    ])
    return report_id


def rename(conn, record, request):
    report_id = report_titles.report_id(request)
    scope, label, current = target(conn, record, request)
    report_document(conn, scope, report_id)
    title = report_titles.save(conn, "academy", report_id, request.get("title"))
    rows = conn.execute("SELECT id, suffix FROM academy_report_files WHERE report_id = ?", (report_id,))
    conn.executemany("UPDATE academy_report_files SET name = ? WHERE id = ?",
                     [(filename(title, row["suffix"]), row["id"]) for row in rows])
    return report_manifest(conn, record, scope, label, current)


def delete(conn, record, request):
    report_id = dossier.confirmed_report_id(request)
    scope, label, current = target(conn, record, request)
    report_document(conn, scope, report_id)
    files = [dict(row) for row in conn.execute("SELECT id, suffix FROM academy_report_files WHERE report_id = ?", (report_id,))]
    conn.execute("DELETE FROM academy_report_files WHERE report_id = ?", (report_id,))
    conn.execute("DELETE FROM academy_reports WHERE id = ?", (report_id,))
    report_titles.remove(conn, "academy", report_id)
    return report_manifest(conn, record, scope, label, current), files


def file(conn, record, archive_dir, request):
    scope = report_scope(record, request)
    file_id = request.get("fileId")
    if not table_exists(conn, "academy_reports") or not isinstance(file_id, str) or not re.fullmatch(r"[0-9a-f]{32}", file_id):
        raise ArchiveError("file_unavailable", "Select a file belonging to this academy dossier.")
    row = conn.execute("""SELECT f.* FROM academy_report_files f JOIN academy_reports r ON f.report_id = r.id
        WHERE f.id = ? AND r.game_id = ? AND r.race_id = ? AND r.academy_id = ?""", (file_id, *scope)).fetchone()
    if row is None:
        raise ArchiveError("file_unavailable", "Select a file belonging to this academy dossier.")
    return dossier.asset_manifest(row) | {"path": str(dossier.export_path(row, archive_dir))}
