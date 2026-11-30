"""Persistent application alerts, independent of the game event log."""

from hashlib import sha256
import json

from history import table_exists, utc_now
from source import ArchiveError


def add(conn, kind, title, message, *, key=None, severity="info", action=None):
    conn.execute("""CREATE TABLE IF NOT EXISTS archive_notifications (
        id TEXT PRIMARY KEY, kind TEXT NOT NULL, severity TEXT NOT NULL, title TEXT NOT NULL,
        message TEXT NOT NULL, action TEXT, created_at TEXT NOT NULL, read INTEGER NOT NULL DEFAULT 0,
        dismissed INTEGER NOT NULL DEFAULT 0
    )""")
    stamp = utc_now()
    identity = sha256(f"{kind}:{key if key is not None else stamp + title + message}".encode()).hexdigest()
    conn.execute("""INSERT OR IGNORE INTO archive_notifications
        (id, kind, severity, title, message, action, created_at) VALUES (?, ?, ?, ?, ?, ?, ?)
    """, (identity, kind, severity, title, message, json.dumps(action) if action else None, stamp))


def unread_count(conn):
    if not table_exists(conn, "archive_notifications"):
        return 0
    return conn.execute("SELECT COUNT(*) FROM archive_notifications WHERE read=0 AND dismissed=0").fetchone()[0]


def stale_key(report):
    return json.dumps([report.get("reportId"), report["bodyId"], report.get("reasons", [])], sort_keys=True)


def resolve_stale(conn, reviews):
    if not table_exists(conn, "archive_notifications"):
        return
    current = {sha256(f"stale-report:{stale_key(report)}".encode()).hexdigest() for report in reviews}
    rows = conn.execute("SELECT id FROM archive_notifications WHERE kind='stale-report' AND dismissed=0").fetchall()
    conn.executemany("UPDATE archive_notifications SET dismissed=1 WHERE id=?", [row for row in rows if row[0] not in current])


def dismiss_report(conn, report_id):
    if table_exists(conn, "archive_notifications"):
        identity = sha256(f"report-complete:{report_id}".encode()).hexdigest()
        conn.execute("UPDATE archive_notifications SET dismissed=1 WHERE id=?", (identity,))


def rename_report(conn, report_id, title):
    if table_exists(conn, "archive_notifications"):
        identity = sha256(f"report-complete:{report_id}".encode()).hexdigest()
        conn.execute("UPDATE archive_notifications SET message=? WHERE id=?", (title, identity))


def list_items(conn):
    if not table_exists(conn, "archive_notifications"):
        return {"items": [], "unreadCount": 0}
    rows = conn.execute("""SELECT * FROM archive_notifications
        WHERE dismissed=0 ORDER BY created_at DESC, id DESC""")
    return {"items": [
        {"id": row["id"], "type": row["kind"], "severity": row["severity"], "title": row["title"],
         "message": row["message"], "createdAt": row["created_at"], "read": bool(row["read"]),
         "action": json.loads(row["action"]) if row["action"] else None}
        for row in rows
    ], "unreadCount": unread_count(conn)}


def change(conn, request):
    command = request.get("action")
    if command not in ("read", "markAllRead", "dismiss"):
        raise ArchiveError("input_invalid", "Choose a notification action.")
    exists = table_exists(conn, "archive_notifications")
    if command == "markAllRead":
        if exists:
            conn.execute("UPDATE archive_notifications SET read=1 WHERE dismissed=0")
    else:
        identity = request.get("id")
        if not isinstance(identity, str) or len(identity) != 64 or not exists:
            raise ArchiveError("selection_invalid", "Choose an archive notification.")
        field = "read" if command == "read" else "dismissed"
        updated = conn.execute(f"UPDATE archive_notifications SET {field}=1 WHERE id=? AND dismissed=0", (identity,))
        if not updated.rowcount:
            raise ArchiveError("selection_invalid", "Choose an archive notification.")
    return list_items(conn)


def sync_alerts(conn, summary, preferences):
    resolve_stale(conn, summary["reportsNeedingAttention"])
    if preferences.get("syncResults", True):
        for warning in summary["warnings"]:
            add(conn, "sync-warning", "Sync warning", warning, severity="warning", key=warning,
                action={"kind": "sync-summary", "label": "View sync summary"})
        for report in summary["reportsNeedingAttention"]:
            name = report.get("name") or "this body"
            add(conn, "stale-report", "Survey needs review", f"A published survey for {name} has newer source data.",
                severity="warning", key=stale_key(report), action={"kind": "dossier", "systemId": report["systemId"],
                "bodyId": report["bodyId"], "reportId": report.get("reportId"), "label": "Open dossier"})


def failure(conn, operation, message):
    if operation in ("sync", "settings"):
        title = "Sync could not complete" if operation == "sync" else "Database setting could not be saved"
        add(conn, "database-error", title, message, severity="error",
            action={"kind": "settings", "label": "Open settings"})
    else:
        add(conn, "operation-error", "Archive operation failed", message, severity="error")
