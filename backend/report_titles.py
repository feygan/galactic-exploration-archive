"""Display names for saved report revisions, separate from their document data."""

import re

from archive_labels import label
from source import ArchiveError


def report_id(request):
    value = request.get("reportId")
    if not isinstance(value, str) or re.fullmatch(r"[0-9a-f]{32}", value) is None:
        raise ArchiveError("report_unavailable", "Select an existing report version for this record.")
    return value


def installed(conn):
    return conn.execute("SELECT 1 FROM sqlite_schema WHERE type = 'table' AND name = 'report_display_titles'").fetchone() is not None


def titles(conn, family):
    if conn is None or not installed(conn):
        return {}
    return dict(conn.execute("SELECT report_id, title FROM report_display_titles WHERE family = ?", (family,)))


def save(conn, family, identifier, value):
    title = label(value)
    conn.execute("""CREATE TABLE IF NOT EXISTS report_display_titles (
        family TEXT NOT NULL, report_id TEXT NOT NULL, title TEXT NOT NULL, PRIMARY KEY (family, report_id)
    )""")
    conn.execute("""INSERT INTO report_display_titles (family, report_id, title) VALUES (?, ?, ?)
        ON CONFLICT(family, report_id) DO UPDATE SET title = excluded.title""", (family, identifier, title))
    return title


def remove(conn, family, identifier):
    if installed(conn):
        conn.execute("DELETE FROM report_display_titles WHERE family = ? AND report_id = ?", (family, identifier))
