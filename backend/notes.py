"""Player-authored notes stored independently from Aurora's event evidence."""

from exploration import validated_text
from history import event_context, event_query, manifest, table_exists, utc_now


def read_event_note(conn, record, request):
    event_id = event_context(conn, record, request.get("eventId"))["id"]
    row = (
        conn.execute("SELECT note, updated_at FROM historical_notes WHERE event_id = ?", (event_id,)).fetchone()
        if table_exists(conn, "historical_notes") else None
    )
    return {"eventId": event_id, "text": row["note"] if row else "", "updatedAt": row["updated_at"] if row else None}


def write_event_note(conn, record, request):
    current = read_event_note(conn, record, request)
    note = validated_text(request.get("text"), 4000)
    if note == current["text"]:
        return current
    event_id = current["eventId"]
    if not note:
        conn.execute("DELETE FROM historical_notes WHERE event_id = ?", (event_id,))
        return {"eventId": event_id, "text": "", "updatedAt": None}
    conn.execute("""CREATE TABLE IF NOT EXISTS historical_notes (
        event_id TEXT PRIMARY KEY, note TEXT NOT NULL, updated_at TEXT NOT NULL
    )""")
    written_at = utc_now()
    conn.execute("""INSERT INTO historical_notes (event_id, note, updated_at) VALUES (?, ?, ?)
        ON CONFLICT(event_id) DO UPDATE SET note = excluded.note, updated_at = excluded.updated_at
    """, (event_id, note, written_at))
    return {"eventId": event_id, "text": note, "updatedAt": written_at}


def visible_event_notes(conn, record):
    """Yield notes only when their parent event is currently player-visible."""
    if not table_exists(conn, "historical_notes"):
        return
    query = event_query(conn)
    if not query:
        return
    rows = conn.execute(f"""
        SELECT dated_event.*, n.note, n.updated_at FROM historical_notes n
        JOIN ({query}) AS dated_event ON dated_event.event_id = n.event_id
        ORDER BY n.updated_at DESC, n.event_id
    """)
    for row in rows:
        event = manifest(row, record)
        if event is not None:
            yield {"eventId": event["id"], "text": row["note"], "updatedAt": row["updated_at"], "event": event}
