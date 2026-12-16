"""Player-filed Government Records. Each accession owns its frozen text and file versions."""

import json
from uuid import uuid4

import dossier
import history
import history_assets
import notes
import report_titles
import stellar_reports
import subject_authoring
from source import ArchiveError


def install(conn):
    conn.execute("""CREATE TABLE IF NOT EXISTS government_records (
        id TEXT PRIMARY KEY, game_id INTEGER NOT NULL, race_id INTEGER NOT NULL,
        record_type TEXT NOT NULL, source_kind TEXT NOT NULL, source_id TEXT NOT NULL,
        filed_at TEXT NOT NULL, summary TEXT NOT NULL, detail TEXT NOT NULL,
        UNIQUE (game_id, race_id, record_type, source_kind, source_id)
    )""")
    conn.execute("""CREATE TABLE IF NOT EXISTS government_record_files (
        id TEXT PRIMARY KEY, entry_id TEXT NOT NULL, name TEXT NOT NULL, kind TEXT NOT NULL,
        mime_type TEXT NOT NULL, suffix TEXT NOT NULL, created_at TEXT NOT NULL, sha256 TEXT NOT NULL
    )""")
    conn.execute("CREATE INDEX IF NOT EXISTS government_files_by_entry ON government_record_files(entry_id)")
    conn.execute("CREATE INDEX IF NOT EXISTS government_files_by_digest ON government_record_files(sha256)")
    conn.execute("""CREATE TABLE IF NOT EXISTS government_file_contents (
        sha256 TEXT PRIMARY KEY, payload BLOB NOT NULL
    )""")


def campaign_scope(record):
    return record["campaign"]["gameId"], record["settings"]["raceId"]


def entry_row(conn, record, entry_id):
    row = None
    if isinstance(entry_id, str) and history.table_exists(conn, "government_records"):
        row = conn.execute("""SELECT * FROM government_records
            WHERE id = ? AND game_id = ? AND race_id = ?""", (entry_id, *campaign_scope(record))).fetchone()
    if row is None:
        raise ArchiveError("record_unavailable", "Select a filed item from Government Records.")
    return row


def read(conn, record, request):
    if "entryId" in request:
        row = entry_row(conn, record, request["entryId"])
        return {"entry": json.loads(row["summary"]) | json.loads(row["detail"])}
    if not history.table_exists(conn, "government_records"):
        return {"entries": []}
    rows = conn.execute("""SELECT summary FROM government_records
        WHERE game_id = ? AND race_id = ? ORDER BY filed_at DESC, rowid DESC""", campaign_scope(record))
    return {"entries": [json.loads(row["summary"]) for row in rows]}


def event_subject(event):
    evidence = event["evidence"]
    people = [p["name"] for p in (evidence.get("participants") or []) if isinstance(p, dict) and p.get("name")]
    return ", ".join(people) or evidence.get("commanderName") or event.get("systemName") or event.get("typeLabel") or ""


def source_manifest(conn, record, request, kind):
    if kind == "event":
        manifest = history_assets.manifest(conn, record, request.get("eventId"))
        event = manifest["event"]
        event["note"] = notes.read_event_note(conn, record, {"eventId": event["id"]})["text"]
        return manifest, event_subject(event), "historical"
    if kind == "survey":
        manifest = dossier.read_dossier(conn, record, request.get("bodyId"))
        return manifest, manifest["bodyName"], "survey"
    if kind == "xeno":
        import xeno_reports
        module = xeno_reports
    elif kind == "stellar":
        module = stellar_reports
    elif isinstance(kind, str) and kind in subject_authoring.SUBJECTS:
        module = subject_authoring.SUBJECTS[kind][0]
    else:
        raise ArchiveError("input_invalid", "Choose a saved report or an event to keep in Government Records.")
    manifest = module.manifest(conn, record, request)
    return manifest, manifest["target"]["title"], kind.replace("-", "_")


def frozen_file(conn, entry_id, table, item):
    # The table is chosen by the scoped source manifest, never by the caller.
    file_id = uuid4().hex
    row = conn.execute(f"SELECT sha256, suffix FROM {table} WHERE id = ?", (item["id"],)).fetchone()
    if row is None:
        raise ArchiveError("file_unavailable", "A file attached to this record is unavailable.")
    if not conn.execute("SELECT 1 FROM government_file_contents WHERE sha256 = ?", (row["sha256"],)).fetchone():
        conn.execute(f"""INSERT INTO government_file_contents (sha256, payload)
            SELECT sha256, payload FROM {table} WHERE id = ?""", (item["id"],))
    conn.execute("""INSERT INTO government_record_files
        (id, entry_id, name, kind, mime_type, suffix, created_at, sha256) VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
        (file_id, entry_id, item["name"], item["kind"], item["mimeType"], row["suffix"], item["createdAt"], row["sha256"]))
    return {key: item[key] for key in ("name", "kind", "mimeType", "createdAt")} | {"id": file_id}


def report_picture_ids(conn, family, report):
    # Legacy report manifests and imported surveys can omit the embedded illustration.
    row = conn.execute(f"SELECT document FROM {family}_reports WHERE id = ?", (report["id"],)).fetchone()
    embedded = json.loads(row["document"]).get("artworkId") if row and row["document"] else None
    ids = {item["id"] for item in report["files"] if item["kind"] == "artwork"}
    if embedded:
        ids.add(embedded)
    return ids


def file_record(conn, record, request):
    entire_event = "reportId" not in request and "reportKind" not in request
    record_type = "event" if entire_event else "report"
    kind = "event" if entire_event else request.get("reportKind")
    source_id = request.get("eventId") if entire_event else report_titles.report_id(request)
    manifest, subject, family = source_manifest(conn, record, request, kind)
    file_table = "survey_assets" if kind == "survey" else family + "_report_files"
    event = manifest.get("event")
    reports = manifest["reports"]
    if not entire_event:
        reports = [item for item in reports if item["id"] == source_id]
        if not reports:
            raise ArchiveError("report_unavailable", "Select a report revision belonging to this record.")
    install(conn)
    key = (*campaign_scope(record), record_type, kind, source_id)
    old = conn.execute("""SELECT summary FROM government_records WHERE
        game_id = ? AND race_id = ? AND record_type = ? AND source_kind = ? AND source_id = ?""", key).fetchone()
    if old:
        return {"entry": json.loads(old["summary"]), "alreadyFiled": True}

    entry_id = uuid4().hex
    selected_images = set() if entire_event else report_picture_ids(conn, family, reports[0])
    stored_reports = []
    for report in reports:
        files = [frozen_file(conn, entry_id, file_table, item) for item in report["files"] if item["kind"] != "artwork"]
        stored_reports.append({key: report.get(key) for key in
                               ("id", "title", "gameDate", "createdAt", "reportIdentifier", "classification", "provider")}
                              | {"files": files})
    artwork = []
    for item in manifest.get("artwork", []):
        source_revision = item.get("sourceReportId") or (item.get("settings") or {}).get("sourceReportId")
        if entire_event or item["id"] in selected_images or source_revision == source_id:
            table = "survey_assets" if kind == "survey" and item.get("sourceKind") != "terraforming" else "record_artwork"
            artwork.append(frozen_file(conn, entry_id, table, item))
    source = event if entire_event else reports[0]
    summary = {"id": entry_id, "recordType": record_type, "sourceKind": kind, "sourceId": source_id,
               "title": source["title"], "subject": subject, "gameDate": source.get("gameDate"),
               "filedAt": dossier.timestamp(), "reportCount": len(reports), "artworkCount": len(artwork)}
    detail = {"event": event, "reports": stored_reports, "artwork": artwork}
    conn.execute("INSERT INTO government_records VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                 (entry_id, *key, summary["filedAt"], dossier.encode(summary), dossier.encode(detail)))
    return {"entry": summary, "alreadyFiled": False}


def file(conn, record, directory, request):
    row = entry_row(conn, record, request.get("entryId"))
    file_id = request.get("fileId")
    asset = conn.execute("""SELECT f.*, c.payload FROM government_record_files f
        JOIN government_file_contents c ON c.sha256 = f.sha256 WHERE f.entry_id = ? AND f.id = ?""",
        (row["id"], file_id)).fetchone() if isinstance(file_id, str) else None
    if not asset:
        raise ArchiveError("file_unavailable", "Choose a file belonging to this filed item.")
    return dossier.asset_manifest(asset) | {"path": str(dossier.export_path(asset, directory))}


def remove_attachment(conn, row, attachment):
    """Remove one filed image or one complete report from a filed event."""
    summary, detail = json.loads(row["summary"]), json.loads(row["detail"])
    if not isinstance(attachment, dict) or not isinstance(attachment.get("id"), str) or not attachment["id"]:
        raise ArchiveError("input_invalid", "Choose a filed report or illustration to remove.")
    kind = attachment.get("kind")
    if kind == "artwork":
        items = detail["artwork"]
    elif kind == "report" and row["record_type"] == "event":
        items = detail["reports"]
    else:
        raise ArchiveError("input_invalid", "Choose an artwork copy or a report within a filed event.")
    item = next((candidate for candidate in items if candidate["id"] == attachment["id"]), None)
    if not item:
        raise ArchiveError("file_unavailable", "This attachment does not belong to the selected record.")
    items.remove(item)
    summary[kind + "Count"] = len(items)
    conn.execute("UPDATE government_records SET summary = ?, detail = ? WHERE id = ?",
                 (dossier.encode(summary), dossier.encode(detail), row["id"]))
    return {file["id"] for file in (item["files"] if kind == "report" else [item])}


def remove(conn, record, request):
    if request.get("confirm") is not True:
        raise ArchiveError("confirmation_required", "Confirm removal of the filed copy from Government Records.")
    if request.keys() - {"entryId", "confirm", "attachment"}:
        raise ArchiveError("input_invalid", "Choose a filed item or one of its attachments.")
    row = entry_row(conn, record, request.get("entryId"))
    files = conn.execute("SELECT id, suffix, sha256 FROM government_record_files WHERE entry_id = ?", (row["id"],)).fetchall()
    if "attachment" in request:
        ids = remove_attachment(conn, row, request["attachment"])
        files = [file for file in files if file["id"] in ids]
        conn.executemany("DELETE FROM government_record_files WHERE entry_id = ? AND id = ?",
                         [(row["id"], file["id"]) for file in files])
    else:
        conn.execute("DELETE FROM government_record_files WHERE entry_id = ?", (row["id"],))
        conn.execute("DELETE FROM government_records WHERE id = ?", (row["id"],))
    conn.executemany("""DELETE FROM government_file_contents WHERE sha256 = ?
        AND NOT EXISTS (SELECT 1 FROM government_record_files WHERE sha256 = ?)""",
        [(digest, digest) for digest in {item["sha256"] for item in files}])
    return files
