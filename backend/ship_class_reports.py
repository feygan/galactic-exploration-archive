"""Save design report revisions within their campaign, civilisation, and class."""

from hashlib import sha256
import json
import re
from uuid import uuid4

import artwork
import branding
import dossier
import naval_art_roles
import naval_report_choices as presets
import report_authoring
import report_titles
import ship_story
import ship_class_artwork
import ship_class_story
import ship_classes
from archive_labels import filename
from creative_choices import report_options, report_selection
from history import table_exists
from source import ArchiveError


def report_scope(record, request):
    return record["campaign"]["gameId"], record["settings"]["raceId"], ship_classes.checked_id(request.get("classId"))


def report_rows(conn, scope):
    if not table_exists(conn, "ship_class_reports"):
        return []
    return conn.execute("""SELECT id, created_at, document FROM ship_class_reports
        WHERE game_id = ? AND race_id = ? AND class_id = ? ORDER BY created_at DESC, rowid DESC""", scope).fetchall()


def report_document(conn, scope, report_id):
    report_id = report_titles.report_id({"reportId": report_id})
    row = conn.execute("""SELECT document FROM ship_class_reports
        WHERE id = ? AND game_id = ? AND race_id = ? AND class_id = ?""", (report_id, *scope)).fetchone() if table_exists(conn, "ship_class_reports") else None
    if row is None:
        raise ArchiveError("report_unavailable", "Select an existing report revision for this class.")
    return json.loads(row["document"])


def target(conn, record, request, *, require_current=False):
    scope = report_scope(record, request)
    class_id = scope[2]
    try:
        detail = ship_classes.detail(conn, record, request)
    except ArchiveError as exc:
        if exc.code != "selection_invalid":
            raise
        detail = {}
    current = detail if detail.get("status") == "ready" and detail.get("design") else None
    if current is not None:
        name, date = current["design"]["name"], current.get("gameDate")
    else:
        if require_current:
            raise ArchiveError("ship_class_unavailable", "Choose a class from the latest sync to generate a class report.")
        reports = report_rows(conn, scope)
        if reports:
            previous = json.loads(reports[0]["document"])
            name, date = previous["className"], previous.get("gameDate")
        else:
            saved = ship_class_artwork.saved_target(conn, scope)
            if saved is None:
                raise ArchiveError("selection_invalid", "This class is unavailable in the current design catalogue.")
            name, date = saved.get("className") or "Archived ship class", saved.get("gameDate")
    label = {"targetKind": "ship-class", "targetId": class_id, "classId": class_id,
             "className": name, "title": name, "gameDate": date}
    return scope, label, current


def facts(_record, label, current):
    return ship_class_story.facts(label, current)


def visible_reports(conn, record):
    if not table_exists(conn, "ship_class_reports"):
        return
    names = report_titles.titles(conn, "ship-class")
    rows = conn.execute("""SELECT id, class_id, created_at, document FROM ship_class_reports
        WHERE game_id = ? AND race_id = ? ORDER BY created_at DESC, rowid DESC""",
        (record["campaign"]["gameId"], record["settings"]["raceId"]),
    )
    for row in rows:
        document = json.loads(row["document"])
        yield {"reportId": row["id"], "classId": row["class_id"], "className": document["className"],
               "createdAt": row["created_at"], "document": document, "title": names.get(row["id"])}


def report_manifest(conn, record, scope, label, current):
    report_names = report_titles.titles(conn, "ship-class")
    reports = []
    for row in report_rows(conn, scope):
        document = json.loads(row["document"])
        files = conn.execute("""SELECT id, kind, name, mime_type, created_at FROM ship_class_report_files
            WHERE report_id = ? ORDER BY kind DESC""", (row["id"],))
        reports.append({
            "id": row["id"], "kind": "ship-class", "title": report_names.get(row["id"], document["title"]),
            "template": document["template"], "createdAt": row["created_at"], "gameDate": document["gameDate"],
            "reportIdentifier": document.get("reportIdentifier"), "classification": document.get("classification"),
            "reportTheme": document.get("reportTheme"), "reportStyle": document.get("reportStyle"),
            "reportThemeLabel": document.get("reportThemeLabel"), "reportStyleLabel": document.get("reportStyleLabel"),
            "navalRoles": document.get("navalRoles"), "navalRoleLabels": document.get("navalRoleLabels"),
            "provider": document["provider"], "model": document.get("model"),
            "authoredFromReportId": document.get("authoredFromReportId"),
            "manualImportNotice": document.get("manualImportNotice"),
            "canIllustrateRevision": document["provider"] != "imported" or bool(document["sections"]),
            "artworkId": document.get("artworkId"), "artworkSourceReportId": document.get("artworkSourceReportId"),
            "files": [dossier.asset_manifest(file) for file in files],
        })
    pictures = (artwork.manifest(conn, record, label)["artwork"]
                if current or reports or ship_class_artwork.saved_target(conn, scope) is not None else [])
    return label | report_options(presets.SHIP_THEMES, presets.REPORT_STYLES) | naval_art_roles.manifest() | {
        "target": label, "reportKind": "ship-class", "canGenerate": current is not None,
        "latestReportId": reports[0]["id"] if reports else None, "reports": reports, "artwork": pictures,
        "reportClassification": branding.settings_profile(record)["classifications"]["military"],
        "providers": dossier.provider_manifest(dossier.preferences(record["settings"])),
        "defaultTemplate": ship_class_story.TEMPLATE,
        "templates": [{"id": ship_class_story.TEMPLATE, "label": ship_class_story.REPORT_TYPE}],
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
    picture = artwork.selected_image(conn, record, "ship-class", scope[2], artwork_id)
    if original is not None and not picture:
        raise ArchiveError("input_invalid", "Choose artwork to create an illustrated report revision.")
    conn.rollback()
    if original is not None:
        imprint = branding.allocate_report(record, "military", original.get("classification"))
        document = original | {"reportIdentifier": imprint["reportIdentifier"],
                               "generatedAtUtc": dossier.timestamp(), "artworkSourceReportId": source_id}
    else:
        template = request.get("template", ship_class_story.TEMPLATE)
        provider = request.get("provider", "local")
        if template != ship_class_story.TEMPLATE or provider not in ("local", "openai"):
            raise ArchiveError("input_invalid", "Choose a supported class report template and writing method.")
        choices = report_selection(request, presets.SHIP_THEMES, presets.REPORT_STYLES)
        naval_roles = naval_art_roles.selection(request)
        model = dossier.provider_model(record, "textModel") if provider == "openai" else None
        imprint = branding.allocate_report(record, "military", request.get("classification"))
        document = ship_class_story.compose(facts(record, label, current), imprint, provider, model, dossier.timestamp(),
                                            choices=choices, naval_roles=naval_roles)
    document["archiveIdentity"] = {"gameId": scope[0], "raceId": scope[1], "classId": scope[2]}
    document["targetId"] = document["classId"] = scope[2]
    if picture:
        document["artworkId"] = artwork_id
    if document["provider"] in ("manual", "imported"):
        return scope, document, report_authoring.pdf_and_json(document, picture=picture, emblem=branding.emblem_bytes(record))
    pdf = ship_story.render(document, picture, branding.emblem_bytes(record))
    name = f"{document['title']} {document['gameDate'] or 'Undated'}"
    return scope, document, [
        dossier.new_asset("pdf", filename(name, ".pdf"), pdf, "application/pdf", ".pdf"),
        dossier.new_asset("json", filename(name, ".json"), dossier.encode(document).encode("utf-8"),
                          "application/json", ".json"),
    ]


def install(conn):
    conn.execute("""CREATE TABLE IF NOT EXISTS ship_class_reports (
        id TEXT PRIMARY KEY, game_id INTEGER NOT NULL, race_id INTEGER NOT NULL, class_id INTEGER NOT NULL,
        created_at TEXT NOT NULL, document TEXT NOT NULL
    )""")
    conn.execute("""CREATE TABLE IF NOT EXISTS ship_class_report_files (
        id TEXT PRIMARY KEY, report_id TEXT NOT NULL, kind TEXT NOT NULL, name TEXT NOT NULL,
        mime_type TEXT NOT NULL, suffix TEXT NOT NULL, created_at TEXT NOT NULL,
        sha256 TEXT NOT NULL, payload BLOB NOT NULL
    )""")
    conn.execute("""CREATE INDEX IF NOT EXISTS ship_class_reports_by_target
        ON ship_class_reports(game_id, race_id, class_id, created_at DESC)""")
    conn.execute("CREATE INDEX IF NOT EXISTS ship_class_report_files_by_report ON ship_class_report_files(report_id)")


def save(conn, scope, document, assets):
    install(conn)
    report_id = uuid4().hex
    conn.execute("INSERT INTO ship_class_reports VALUES (?, ?, ?, ?, ?, ?)",
                 (report_id, *scope, dossier.timestamp(), dossier.encode(document)))
    conn.executemany("INSERT INTO ship_class_report_files VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)", [
        (asset["id"], report_id, asset["kind"], asset["name"], asset["mimeType"], asset["suffix"],
         asset["createdAt"], sha256(asset["payload"]).hexdigest(), asset["payload"])
        for asset in assets
    ])
    return report_id


def rename(conn, record, request):
    report_id = report_titles.report_id(request)
    scope, label, current = target(conn, record, request)
    report_document(conn, scope, report_id)
    title = report_titles.save(conn, "ship-class", report_id, request.get("title"))
    rows = conn.execute("SELECT id, suffix FROM ship_class_report_files WHERE report_id = ?", (report_id,))
    conn.executemany("UPDATE ship_class_report_files SET name = ? WHERE id = ?",
                     [(filename(title, row["suffix"]), row["id"]) for row in rows])
    return report_manifest(conn, record, scope, label, current)


def delete(conn, record, request):
    report_id = dossier.confirmed_report_id(request)
    scope, label, current = target(conn, record, request)
    report_document(conn, scope, report_id)
    files = [dict(row) for row in conn.execute("SELECT id, suffix FROM ship_class_report_files WHERE report_id = ?", (report_id,))]
    conn.execute("DELETE FROM ship_class_report_files WHERE report_id = ?", (report_id,))
    conn.execute("DELETE FROM ship_class_reports WHERE id = ?", (report_id,))
    report_titles.remove(conn, "ship-class", report_id)
    return report_manifest(conn, record, scope, label, current), files


def file(conn, record, archive_dir, request):
    scope = report_scope(record, request)
    file_id = request.get("fileId")
    if not table_exists(conn, "ship_class_reports") or not isinstance(file_id, str) or not re.fullmatch(r"[0-9a-f]{32}", file_id):
        raise ArchiveError("file_unavailable", "Select a validated file linked to this class report.")
    row = conn.execute("""SELECT f.* FROM ship_class_report_files f JOIN ship_class_reports r ON f.report_id = r.id
        WHERE f.id = ? AND r.game_id = ? AND r.race_id = ? AND r.class_id = ?""", (file_id, *scope)).fetchone()
    if row is None:
        raise ArchiveError("file_unavailable", "Select a validated file linked to this class report.")
    return dossier.asset_manifest(row) | {"path": str(dossier.export_path(row, archive_dir))}
