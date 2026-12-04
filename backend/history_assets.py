"""Write-once PDF and JSON files for historical event reports."""

from hashlib import sha256
import json
import re
from uuid import uuid4

import artwork
import branding
import dossier
import event_artwork
import event_reports
import report_authoring
import report_titles
from archive_labels import filename
from history import event_context, table_exists
from source import ArchiveError


def manifest(conn, record, event_id):
    event = event_context(conn, record, event_id)
    reports = []
    if table_exists(conn, "historical_reports"):
        names = report_titles.titles(conn, "event")
        rows = conn.execute(
            """SELECT id, created_at, document FROM historical_reports WHERE event_id = ?
               ORDER BY created_at DESC, rowid DESC""", (event_id,),
        )
        for row in rows:
            data = json.loads(row["document"])
            provenance = data.get("provenance")
            files = conn.execute(
                "SELECT id, kind, name, mime_type, created_at FROM historical_report_files WHERE report_id = ? ORDER BY kind DESC",
                (row["id"],),
            )
            reports.append({
                "id": row["id"], "eventId": event_id, "title": names.get(row["id"], data["title"]), "kind": data["kind"],
                "template": data["template"], "createdAt": row["created_at"], "gameDate": data["gameDate"],
                "reportIdentifier": data.get("reportIdentifier"), "classification": data.get("classification"),
                "reportTheme": data.get("reportTheme"), "reportStyle": data.get("reportStyle"),
                "reportThemeLabel": data.get("reportThemeLabel"), "reportStyleLabel": data.get("reportStyleLabel"),
                "authoredFromReportId": data.get("authoredFromReportId"), "manualImportNotice": data.get("manualImportNotice"),
                "canIllustrateRevision": event_artwork.can_illustrate_revision(data),
                "writingNotice": provenance.get("writingNotice") if isinstance(provenance, dict) else None,
                "provider": data["provider"], "model": data["model"], "files": [dossier.asset_manifest(asset) for asset in files],
            })
    return {
        "event": event, "reports": reports, "latestReportId": reports[0]["id"] if reports else None,
        "providers": dossier.provider_manifest(dossier.preferences(record["settings"])),
        "artwork": artwork.manifest(conn, record, {"targetKind": "event", "targetId": event_id})["artwork"],
        "reportClassifications": branding.settings_profile(record)["classifications"],
        **event_reports.event_report_templates(event),
    }


def require_report(conn, event_id, report_id):
    exists = table_exists(conn, "historical_reports") and conn.execute(
        "SELECT 1 FROM historical_reports WHERE id = ? AND event_id = ?", (report_id, event_id),
    ).fetchone()
    if not exists:
        raise ArchiveError("report_unavailable", "Select an existing report version for this event.")


def rename(conn, record, request):
    report_id = report_titles.report_id(request)
    event_id = request.get("eventId")
    event_context(conn, record, event_id)
    require_report(conn, event_id, report_id)
    title = report_titles.save(conn, "event", report_id, request.get("title"))
    files = conn.execute("SELECT id, suffix FROM historical_report_files WHERE report_id = ?", (report_id,)).fetchall()
    conn.executemany("UPDATE historical_report_files SET name = ? WHERE id = ?", [
        (filename(title, asset["suffix"]), asset["id"]) for asset in files
    ])
    return manifest(conn, record, event_id)


def delete(conn, record, request):
    report_id = dossier.confirmed_report_id(request)
    event_id = request.get("eventId")
    event_context(conn, record, event_id)
    require_report(conn, event_id, report_id)
    removed_files = [dict(row) for row in conn.execute(
        "SELECT id, suffix FROM historical_report_files WHERE report_id = ?", (report_id,),
    )]
    conn.execute("DELETE FROM historical_report_files WHERE report_id = ?", (report_id,))
    conn.execute("DELETE FROM historical_reports WHERE id = ? AND event_id = ?", (report_id, event_id))
    report_titles.remove(conn, "event", report_id)
    return manifest(conn, record, event_id), removed_files


def prepare(conn, record, request):
    event = event_context(conn, record, request.get("eventId"))
    if event["reportCount"] and request.get("confirmRegeneration") is not True:
        raise ArchiveError("regeneration_confirmation_required", "Approve a new report revision before regenerating this event.")
    artwork_id = request.get("artworkId")
    picture = artwork.selected_image(conn, record, "event", event["id"], artwork_id) if artwork_id else None
    source_report = event_artwork.saved_report(conn, event["id"], request.get("sourceReportId"))
    if source_report and (not picture or not event_artwork.can_illustrate_revision(source_report["document"])):
        raise ArchiveError("input_invalid", "Choose an existing report and an image to create an illustrated revision.")
    conn.rollback()
    if source_report:
        original = source_report["document"]
        imprint = branding.allocate_report(record, original["template"], original.get("classification"))
        document = original | {"generatedAtUtc": dossier.timestamp(), "reportIdentifier": imprint["reportIdentifier"],
                               "artworkId": artwork_id, "artworkSourceReportId": source_report["id"]}
        if document["provider"] in ("manual", "imported"):
            return event["id"], document, report_authoring.pdf_and_json(
                document, picture=picture, emblem=branding.emblem_bytes(record),
            )
        pdf = event_reports.render_event_pdf(document, artwork=picture, emblem=branding.emblem_bytes(record))
        return event["id"], document, report_files(document, pdf)
    provider = request.get("provider", "local")
    if provider not in ("local", "openai"):
        raise ArchiveError("input_invalid", "Choose a supported event report provider.")
    model = dossier.provider_model(record, "textModel") if provider == "openai" else None
    campaign = record["campaign"]
    approved = {key: campaign[key] for key in ("gameId", "gameName", "gameDate", "identity")}
    approved["raceId"] = record["settings"]["raceId"]
    template = event_reports.select_template(event, request.get("template"))
    preset = event_reports.report_preset(request)
    imprint = branding.allocate_report(record, template, request.get("classification"))
    result = event_reports.compose_event_report(
        event=event, campaign=approved, report_metadata=imprint, template=template,
        provider=provider, model=model, artwork=picture, emblem=branding.emblem_bytes(record), preset=preset,
    )
    document = result["document"]
    if picture:
        document["artworkId"] = artwork_id
    return event["id"], document, report_files(document, result["pdf"])


def editor_draft(conn, record, request):
    event = event_context(conn, record, request.get("eventId"))
    source = event_artwork.saved_report(conn, event["id"], request.get("reportId"))
    return report_authoring.editor_draft(
        source["document"] if source else None,
        default_title=event["title"], display_title=source["title"] if source else None,
    )


def prepare_authored(conn, record, request, *, fields, imported=None):
    event = event_context(conn, record, request.get("eventId"))
    source = event_artwork.saved_report(conn, event["id"], request.get("sourceReportId"))
    original = source["document"] if source else {}
    template = event_reports.select_template(event, original.get("template"))
    artwork_id = original.get("artworkId")
    try:
        picture = artwork.selected_image(conn, record, "event", event["id"], artwork_id)
    except ArchiveError as exc:
        if exc.code != "file_unavailable":
            raise
        picture = None
    conn.rollback()
    imprint = branding.allocate_report(record, template, original.get("classification"))
    if not original:
        campaign = record["campaign"] | {"raceId": record["settings"]["raceId"]}
        original = event_reports.prepare_event_report(event=event, campaign=campaign, template=template)
    document = original | imprint | fields | {
        "headline": fields["title"], "provider": "imported" if imported else "manual", "model": None,
        "generatedAtUtc": dossier.timestamp(), "artworkId": artwork_id if picture else None,
        "provenance": {
            "observations": original.get("provenance", {}).get("observations"),
            "composition": "Imported report" if imported else "Manually written report",
        },
    }
    document.pop("manualImportNotice", None)
    if imported and imported.notice:
        document["manualImportNotice"] = imported.notice
    if source:
        document["authoredFromReportId"] = source["id"]
    files = report_authoring.pdf_and_json(document, picture=picture, emblem=branding.emblem_bytes(record), imported=imported)
    return event["id"], document, files


def report_files(document, pdf):
    name = document["title"] + " " + (document["gameDate"] or "Undated")
    document_bytes = dossier.encode(document).encode("utf-8")
    return [
        dossier.new_asset("pdf", name + ".pdf", pdf, "application/pdf", ".pdf"),
        dossier.new_asset("json", name + ".json", document_bytes, "application/json", ".json"),
    ]


def install(conn):
    conn.execute("""CREATE TABLE IF NOT EXISTS historical_reports (
        id TEXT PRIMARY KEY, event_id TEXT NOT NULL, created_at TEXT NOT NULL, document TEXT NOT NULL
    )""")
    conn.execute("""CREATE TABLE IF NOT EXISTS historical_report_files (
        id TEXT PRIMARY KEY, report_id TEXT NOT NULL, kind TEXT NOT NULL,
        name TEXT NOT NULL, mime_type TEXT NOT NULL, suffix TEXT NOT NULL, created_at TEXT NOT NULL,
        sha256 TEXT NOT NULL, payload BLOB NOT NULL
    )""")
    conn.execute("CREATE INDEX IF NOT EXISTS historical_reports_by_event ON historical_reports(event_id, created_at DESC)")
    conn.execute("CREATE INDEX IF NOT EXISTS historical_report_files_by_report ON historical_report_files(report_id)")


def save(conn, event_id, document, assets):
    install(conn)
    report_id = uuid4().hex
    conn.execute("INSERT INTO historical_reports VALUES (?, ?, ?, ?)",
                 (report_id, event_id, dossier.timestamp(), dossier.encode(document)))
    for asset in assets:
        payload = asset["payload"]
        conn.execute("INSERT INTO historical_report_files VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)", (
            asset["id"], report_id, asset["kind"], asset["name"], asset["mimeType"], asset["suffix"],
            asset["createdAt"], sha256(payload).hexdigest(), payload,
        ))
    return report_id


def file(conn, record, archive_dir, request):
    event_id = request.get("eventId")
    file_id = request.get("fileId")
    event_context(conn, record, event_id)
    if not table_exists(conn, "historical_reports") or not isinstance(file_id, str) or re.fullmatch("[0-9a-f]{32}", file_id) is None:
        raise ArchiveError("file_unavailable", "Select a validated file linked to this event report.")
    row = conn.execute("""
        SELECT f.* FROM historical_report_files f JOIN historical_reports r ON f.report_id = r.id
        WHERE r.event_id = ? AND f.id = ?
    """, (event_id, file_id)).fetchone()
    if row is None:
        raise ArchiveError("file_unavailable", "Select a validated file linked to this event report.")
    return dossier.asset_manifest(row) | {"path": str(dossier.export_path(row, archive_dir))}
