"""Persistent application alerts, independent of the game event log."""

from hashlib import sha256
import json

from history import table_exists, utc_now
from source import ArchiveError


TYPE_LABELS = {
    "model-update": "AI model checks",
    "report-complete": "Report completions",
    "xenology": "Xenology classifications",
    "stale-report": "Survey review alerts",
    "sync-warning": "Sync warnings",
    "database-error": "Database errors",
    "operation-error": "Archive operation errors",
}
PAGE_SIZE = 50


def has_archive_column(conn):
    return any(row[1] == "archived" for row in conn.execute("PRAGMA table_info(archive_notifications)"))


def install(conn):
    if not table_exists(conn, "archive_notifications"):
        conn.execute("""CREATE TABLE archive_notifications (
            id TEXT PRIMARY KEY, kind TEXT NOT NULL, severity TEXT NOT NULL, title TEXT NOT NULL,
            message TEXT NOT NULL, action TEXT, created_at TEXT NOT NULL, read INTEGER NOT NULL DEFAULT 0,
            dismissed INTEGER NOT NULL DEFAULT 0, archived INTEGER
        )""")
    elif not has_archive_column(conn):
        # Until the next successful sync, classify existing rows using the last sync time.
        conn.execute("ALTER TABLE archive_notifications ADD COLUMN archived INTEGER")


def muted_types(conn):
    if not table_exists(conn, "archive_muted_notification_types"):
        return set()
    return {row[0] for row in conn.execute("SELECT kind FROM archive_muted_notification_types")}


def type_label(kind):
    return TYPE_LABELS.get(kind, kind.replace("-", " ").capitalize())


def add(conn, kind, title, message, *, key=None, severity="info", action=None):
    if kind in muted_types(conn):
        return
    install(conn)
    stamp = utc_now()
    identity = sha256(f"{kind}:{key if key is not None else stamp + title + message}".encode()).hexdigest()
    conn.execute("""INSERT OR IGNORE INTO archive_notifications
        (id, kind, severity, title, message, action, created_at, archived) VALUES (?, ?, ?, ?, ?, ?, ?, 0)
    """, (identity, kind, severity, title, message, json.dumps(action) if action else None, stamp))


def view_condition(conn, view):
    archived = "COALESCE(archived, created_at < :last_sync)" if has_archive_column(conn) else "created_at < :last_sync"
    condition = f"(dismissed = 1 OR {archived})"
    return condition if view == "archived" else f"NOT {condition}"


def count_unread(conn, condition, last_sync):
    return conn.execute(f"SELECT COUNT(*) FROM archive_notifications WHERE read=0 AND {condition}",
                        {"last_sync": last_sync or ""}).fetchone()[0]


def unread_count(conn, last_sync=None):
    if not table_exists(conn, "archive_notifications"):
        return 0
    return count_unread(conn, view_condition(conn, "current"), last_sync)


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
        conn.execute("UPDATE archive_notifications SET dismissed=1, action=NULL WHERE id=?", (identity,))


def rename_report(conn, report_id, title):
    if table_exists(conn, "archive_notifications"):
        identity = sha256(f"report-complete:{report_id}".encode()).hexdigest()
        conn.execute("UPDATE archive_notifications SET message=? WHERE id=?", (title, identity))


def view_options(request):
    view, page, unread_only = (request.get("view", "current"), request.get("page", 1),
                               request.get("unreadOnly", False))
    if view not in ("current", "archived") or type(page) is not int or not 1 <= page <= 1_000_000:
        raise ArchiveError("input_invalid", "Choose a notification view and page.")
    if type(unread_only) is not bool:
        raise ArchiveError("input_invalid", "Choose whether to show unread notifications only.")
    return view, page, unread_only


def list_items(conn, request=None, last_sync=None):
    view, page, unread_only = view_options(request or {})
    mutes = [{"type": kind, "label": type_label(kind)} for kind in sorted(muted_types(conn), key=type_label)]
    result = {"items": [], "unreadCount": 0, "unreadInView": 0, "mutedTypes": mutes, "page": page, "hasMore": False}
    if not table_exists(conn, "archive_notifications"):
        return result
    condition = view_condition(conn, view)
    count = count_unread(conn, condition, last_sync)
    where = f"{condition} AND read=0" if unread_only else condition
    rows = conn.execute(f"""SELECT * FROM archive_notifications
        WHERE {where} ORDER BY created_at DESC, id DESC LIMIT :limit OFFSET :offset
    """, {"last_sync": last_sync or "", "limit": PAGE_SIZE + 1, "offset": (page - 1) * PAGE_SIZE}).fetchall()
    items = []
    for row in rows[:PAGE_SIZE]:
        action = json.loads(row["action"]) if row["action"] else None
        # Older warnings still have their original message, but the summary action opens today's summary.
        if view == "archived" and action and action.get("kind") == "sync-summary":
            action = action | {"label": "View latest sync summary"}
        items.append({"id": row["id"], "type": row["kind"], "typeLabel": type_label(row["kind"]),
                      "severity": row["severity"], "title": row["title"], "message": row["message"],
                      "createdAt": row["created_at"], "read": bool(row["read"]), "action": action})
    return result | {"items": items, "hasMore": len(rows) > PAGE_SIZE,
                     "unreadCount": count if view == "current" else unread_count(conn, last_sync),
                     "unreadInView": count}


def set_mute(conn, kind, muted):
    if not isinstance(kind, str) or (kind not in TYPE_LABELS and not (
        table_exists(conn, "archive_notifications") and conn.execute(
            "SELECT 1 FROM archive_notifications WHERE kind=? LIMIT 1", (kind,),
        ).fetchone()
    )):
        raise ArchiveError("selection_invalid", "Choose a notification type.")
    conn.execute("CREATE TABLE IF NOT EXISTS archive_muted_notification_types (kind TEXT PRIMARY KEY)")
    if muted:
        conn.execute("INSERT OR IGNORE INTO archive_muted_notification_types (kind) VALUES (?)", (kind,))
        if table_exists(conn, "archive_notifications"):
            install(conn)
            conn.execute("UPDATE archive_notifications SET archived=1 WHERE kind=?", (kind,))
    else:
        conn.execute("DELETE FROM archive_muted_notification_types WHERE kind=?", (kind,))


def change(conn, request, last_sync=None):
    command = request.get("action")
    if command not in ("read", "markAllRead", "dismiss", "muteType", "unmuteType"):
        raise ArchiveError("input_invalid", "Choose a notification action.")
    view, _page, _unread_only = view_options(request)
    exists = table_exists(conn, "archive_notifications")
    if command in ("muteType", "unmuteType"):
        set_mute(conn, request.get("type"), command == "muteType")
    elif command == "markAllRead":
        if exists:
            condition = view_condition(conn, view)
            conn.execute(f"UPDATE archive_notifications SET read=1 WHERE read=0 AND {condition}",
                         {"last_sync": last_sync or ""})
    else:
        identity = request.get("id")
        if not isinstance(identity, str) or len(identity) != 64 or not exists:
            raise ArchiveError("selection_invalid", "Choose an archive notification.")
        field = "read" if command == "read" else "dismissed"
        updated = conn.execute(f"UPDATE archive_notifications SET {field}=1 WHERE id=?", (identity,))
        if not updated.rowcount:
            raise ArchiveError("selection_invalid", "Choose an archive notification.")
    return list_items(conn, request, last_sync)


def sync_alerts(conn, summary, preferences):
    if table_exists(conn, "archive_notifications"):
        install(conn)
        conn.execute("UPDATE archive_notifications SET archived=1 WHERE archived IS NULL OR archived=0")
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
