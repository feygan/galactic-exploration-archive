"""Exercise backup recovery with persistent state and binary archive assets."""

from contextlib import closing
import json
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import backup
from source import ArchiveError


REPORT = b"%PDF archived report bytes"
ARTWORK = b"\x89PNG archived artwork bytes"


def create_archive(path, name, note="original"):
    path.parent.mkdir(parents=True, exist_ok=True)
    document = {
        "settings": {
            "gameId": 1, "raceId": 2, "databasePath": "AuroraDB.db",
            "branding": {"name": name, "motto": "Beyond the stars"},
            "backups": {"automatic": False, "retention": 4},
        },
        "campaign": {
            "gameName": "Example campaign", "gameDate": "2180-02-13",
            "identity": {}, "systems": {}, "bodies": {}, "jumps": {},
        },
        "mapSettings": {"positions": [{"systemId": 2, "x": 100, "y": 150}]},
        "ignoredEventCategories": ["combat"],
        "bodyNotes": {"1": note},
    }
    with closing(sqlite3.connect(path)) as conn, conn:
        conn.execute(f"PRAGMA application_id = {backup.APPLICATION_ID}")
        conn.execute(f"PRAGMA user_version = {backup.ARCHIVE_SCHEMA_VERSION}")
        conn.execute("CREATE TABLE archive_record (singleton INTEGER PRIMARY KEY, revision INTEGER NOT NULL, document TEXT NOT NULL)")
        conn.execute("INSERT INTO archive_record VALUES (1, 1, ?)", (json.dumps(document),))
        conn.execute("CREATE TABLE survey_assets (id TEXT PRIMARY KEY, payload BLOB NOT NULL)")
        conn.executemany("INSERT INTO survey_assets VALUES (?, ?)", (("art", ARTWORK), ("report", REPORT)))
        conn.execute("CREATE TABLE historical_events (name TEXT)")
        conn.execute("INSERT INTO historical_events VALUES ('Sol discovered')")


class BackupTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.archive_dir = self.root / "ArchiveData"
        self.archive = self.archive_dir / backup.ARCHIVE_NAME
        create_archive(self.archive, "Original civilisation")

    def current_document(self):
        with closing(sqlite3.connect(self.archive)) as conn:
            return json.loads(conn.execute("SELECT document FROM archive_record").fetchone()[0])

    def set_note(self, note):
        document = self.current_document()
        document["bodyNotes"]["1"] = note
        with closing(sqlite3.connect(self.archive)) as conn, conn:
            conn.execute("UPDATE archive_record SET document = ?, revision = revision + 1", (json.dumps(document),))

    def restore_request(self, selector):
        preview = backup.inspect_backup(self.archive_dir, selector)
        return selector | {"expectedSha256": preview["sha256"], "confirmRestore": True}

    def test_restores_state_reports_images_and_pre_restore_safety(self):
        initial = self.current_document()
        created = backup.create_backup(self.archive_dir)
        request = self.restore_request({"backupId": created["id"]})
        self.set_note("written after the backup")
        with closing(sqlite3.connect(self.archive)) as conn, conn:
            conn.execute("DELETE FROM survey_assets")
            conn.execute("DELETE FROM historical_events")
        before_restore = self.current_document()
        result = backup.restore_backup(self.archive_dir, request)
        self.assertEqual(result["restored"]["civilisation"], "Original civilisation")
        self.assertEqual(self.current_document(), initial)
        with closing(sqlite3.connect(self.archive)) as conn:
            self.assertEqual(conn.execute("SELECT payload FROM survey_assets ORDER BY id").fetchall(), [(ARTWORK,), (REPORT,)])
            self.assertEqual(conn.execute("SELECT name FROM historical_events").fetchall(), [("Sol discovered",)])
            self.assertEqual(conn.execute("PRAGMA integrity_check").fetchone(), ("ok",))
        safety = self.archive_dir / "backups" / result["safetyBackup"]["id"]
        with closing(sqlite3.connect(safety)) as conn:
            self.assertEqual(json.loads(conn.execute("SELECT document FROM archive_record").fetchone()[0]), before_restore)
            self.assertEqual(conn.execute("SELECT count(*) FROM survey_assets").fetchone(), (0,))

    def test_exports_and_restores_into_unconfigured_archive(self):
        created = backup.create_backup(self.archive_dir)
        path = self.root / "External copy.gea-backup"
        export = {"targetPath": str(path), "backupId": created["id"]}
        self.assertEqual(backup.export_backup(self.archive_dir, export), {"filename": path.name})
        with self.assertRaisesRegex(ArchiveError, "new backup filename"):
            backup.export_backup(self.archive_dir, export)
        clean = self.root / "Fresh ArchiveData"
        selector = {"filePath": str(path)}
        preview = backup.inspect_backup(clean, selector)
        result = backup.restore_backup(clean, selector | {"expectedSha256": preview["sha256"], "confirmRestore": True})
        self.assertIsNone(result["safetyBackup"])
        with closing(sqlite3.connect(clean / backup.ARCHIVE_NAME)) as conn:
            self.assertEqual(conn.execute("SELECT count(*) FROM survey_assets").fetchone(), (2,))
        self.assertEqual(backup.content_digest(path), preview["sha256"])

    def test_automatic_snapshot_during_reserved_transaction_and_retention(self):
        settings = backup.validate_preferences({"retention": 1})
        first = backup.create_backup(self.archive_dir, settings)
        unrelated = self.archive_dir / "backups" / "gea-20000101T000000000000Z-manual-1234abcd.gea-backup"
        unrelated.write_bytes(b"Not a Galactic Exploration Archive file")
        with closing(sqlite3.connect(self.archive, isolation_level=None)) as reserved:
            reserved.execute("BEGIN IMMEDIATE")
            automatic = backup.create_backup(self.archive_dir, settings, kind="automatic")
            reserved.rollback()
        self.assertTrue(unrelated.exists())
        self.assertNotEqual(automatic["id"], first["id"])
        self.assertEqual(backup.list_backups(self.archive_dir, settings)["backups"], [automatic])
        self.assertEqual(backup.preferences({"retention": 31}), backup.DEFAULT_PREFERENCES)
        for invalid in ({"automatic": 1}, {"retention": True}, {"retention": 0}, {"extra": 1}):
            with self.assertRaises(ArchiveError):
                backup.validate_preferences(invalid)

    def test_rejects_unconfirmed_changed_corrupt_and_wrong_kind_without_mutating_archive(self):
        created = backup.create_backup(self.archive_dir)
        path = self.root / "Wrong.gea-backup"
        path.write_bytes(b"not a backup")
        with self.assertRaises(ArchiveError):
            backup.inspect_backup(self.archive_dir, {"filePath": str(path)})
        with self.assertRaises(ArchiveError):
            backup.inspect_backup(self.archive_dir, {"backupId": "../AuroraDB.db"})
        with self.assertRaises(ArchiveError):
            backup.export_backup(self.archive_dir, {"backupId": created["id"], "targetPath": str(self.root / "AuroraDB.db")})
        self.set_note("live data survives")
        digest = backup.content_digest(self.archive)
        request = self.restore_request({"backupId": created["id"]})
        with self.assertRaisesRegex(ArchiveError, "confirm"):
            backup.restore_backup(self.archive_dir, request | {"confirmRestore": False})
        with self.assertRaisesRegex(ArchiveError, "changed after review"):
            backup.restore_backup(self.archive_dir, request | {"expectedSha256": "a" * 64})
        self.assertEqual(backup.content_digest(self.archive), digest)
        self.assertEqual(len(backup.list_backups(self.archive_dir)["backups"]), 1)

    def test_application_validation_rejects_restore_before_changing_state(self):
        created = backup.create_backup(self.archive_dir)
        request = self.restore_request({"backupId": created["id"]})
        self.set_note("live data survives semantic validation failure")
        digest = backup.content_digest(self.archive)

        def validate(conn, record):
            self.assertIsInstance(conn.execute("SELECT revision FROM archive_record").fetchone(), sqlite3.Row)
            raise KeyError("missing required archive shape")

        with self.assertRaisesRegex(ArchiveError, "archive records are invalid"):
            backup.restore_backup(self.archive_dir, request, validate=validate)
        self.assertEqual(backup.content_digest(self.archive), digest)
        self.assertEqual(len(backup.list_backups(self.archive_dir)["backups"]), 1)

    def test_restore_failure_keeps_active_database_and_safety_snapshot(self):
        with closing(sqlite3.connect(self.archive)) as conn, conn:
            conn.execute("INSERT INTO survey_assets VALUES ('large-art', ?)", (b"A" * 100000,))
        created = backup.create_backup(self.archive_dir)
        self.set_note("new live note")
        digest = backup.content_digest(self.archive)
        request = self.restore_request({"backupId": created["id"]})
        real_copy = backup.copy_snapshot
        calls = []
        interrupted = []

        def fail_second_copy(source, destination):
            calls.append(len(calls))
            if len(calls) == 2:
                def interrupt(status, remaining, _total):
                    if status == sqlite3.SQLITE_OK and remaining > 0:
                        interrupted.append(remaining)
                        raise sqlite3.OperationalError("test restore failure")

                source.backup(destination, pages=1, progress=interrupt)
            else:
                real_copy(source, destination)

        with patch.object(backup, "copy_snapshot", wraps=fail_second_copy):
            with self.assertRaisesRegex(ArchiveError, "could not be restored"):
                backup.restore_backup(self.archive_dir, request)
        self.assertTrue(interrupted)
        self.assertEqual(backup.content_digest(self.archive), digest)
        self.assertIn("safety", {entry["kind"] for entry in backup.list_backups(self.archive_dir)["backups"]})
        self.assertFalse(list(self.archive_dir.glob(".gea-*.tmp")))


if __name__ == "__main__":
    unittest.main()
