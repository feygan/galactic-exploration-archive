"""Selected-version report deletion and ownership checks."""

from contextlib import closing
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from archive import Archive
import artwork
import dossier
import history_assets
from source import ArchiveError
from test_archive import make_game_file


class ReportDeletionTest(unittest.TestCase):
    def setUp(self):
        temporary = TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        root = Path(temporary.name)
        source = root / "aurora.db"
        make_game_file(source)
        with closing(sqlite3.connect(source)) as game:
            game.executescript("""
                CREATE TABLE FCT_Star (GameID INTEGER, SystemID INTEGER, StarID INTEGER, ComponentNumber INTEGER);
                INSERT INTO FCT_Star VALUES (8, 1, 501, 1);
                ALTER TABLE FCT_SystemBody ADD COLUMN StarID INTEGER;
                UPDATE FCT_SystemBody SET StarID = 501 WHERE SystemID = 1;
            """)
        self.archive = Archive(root / "archive")
        self.archive.setup({"databasePath": str(source), "gameId": 8, "raceId": 123})
        self.event_id = self.archive.events({"category": "research"})["events"][0]["id"]

    def delete(self, action, request):
        with self.archive.connect(write=True) as conn:
            _revision, record = self.archive.read_record(conn)
            return action(conn, record, request)

    def test_survey_delete_scopes_to_selected_revision_and_detaches_legacy_artwork(self):
        with patch("survey_report.render_survey_pdf", return_value=b"%PDF fixture\n"):
            self.archive.generateDossier({"bodyId": 100})
            dossier_manifest = self.archive.generateDossier({"bodyId": 100, "mode": "resurvey", "confirmRegeneration": True})
        newest, earlier = dossier_manifest["reports"]
        owned_files = {item["id"] for item in newest["files"]}
        preserved_files = {item["id"] for item in earlier["files"]}
        next_number = self.archive.state({})["settings"]["branding"]["reportNextNumber"]
        legacy_art = dossier.new_asset("artwork", "Legacy image.png", b"legacy art", "image/png", ".png")
        gallery_art = dossier.new_asset("artwork", "Gallery image.png", b"gallery art", "image/png", ".png")
        with self.archive.connect(write=True) as conn:
            _revision, record = self.archive.read_record(conn)
            selection = dossier.context(record, 100)[4]
            dossier.save_asset(conn, selection, legacy_art, newest["id"])
            dossier.save_asset(conn, selection, gallery_art)

        request = {"bodyId": 100, "reportId": newest["id"], "confirmDeletion": True}
        with self.assertRaises(ArchiveError) as unconfirmed:
            self.delete(dossier.delete_report, request | {"confirmDeletion": "true"})
        self.assertEqual(unconfirmed.exception.code, "deletion_confirmation_required")
        with self.assertRaises(ArchiveError) as wrong_owner:
            self.delete(dossier.delete_report, request | {"bodyId": 101})
        self.assertEqual(wrong_owner.exception.code, "report_unavailable")

        result, removed = self.delete(dossier.delete_report, request)
        self.assertEqual({file["id"] for file in removed}, owned_files)
        self.assertEqual(result["latestReportId"], earlier["id"])
        self.assertTrue(result["baselineAvailable"])
        self.assertEqual({file["id"] for file in result["reports"][0]["files"]}, preserved_files)
        self.assertEqual({image["id"] for image in result["artwork"]}, {legacy_art["id"], gallery_art["id"]})
        with self.archive.connect() as conn:
            row = conn.execute("SELECT report_id, payload FROM survey_assets WHERE id = ?", (legacy_art["id"],)).fetchone()
            self.assertEqual((row["report_id"], row["payload"]), (None, b"legacy art"))
        self.assertEqual(self.archive.state({})["settings"]["branding"]["reportNextNumber"], next_number)
        with self.assertRaises(ArchiveError) as deleted:
            self.archive.dossierFile({"bodyId": 100, "fileId": next(iter(owned_files))})
        self.assertEqual(deleted.exception.code, "file_unavailable")

    def test_event_delete_preserves_other_revisions_artwork_and_inbox_decisions(self):
        self.archive.eventAction({"eventId": self.event_id, "action": "dismiss"})
        self.archive.eventAction({"eventId": self.event_id, "action": "saveToJournal"})
        with patch("event_reports.render_event_pdf", return_value=b"%PDF fixture\n"):
            self.archive.generateEventReport({"eventId": self.event_id})
            event_manifest = self.archive.generateEventReport({"eventId": self.event_id, "confirmRegeneration": True})
        newest, earlier = event_manifest["reports"]
        next_number = self.archive.state({})["settings"]["branding"]["reportNextNumber"]
        image = dossier.new_asset("artwork", "Event plate.png", b"event illustration", "image/png", ".png")
        with self.archive.connect(write=True) as conn:
            _revision, record = self.archive.read_record(conn)
            identity, _detail = artwork.context(conn, record, "event", self.event_id)
            artwork.save(conn, identity, image)
        file_id = next(item["id"] for item in earlier["files"] if item["kind"] == "pdf")
        materialized = self.archive.eventReportFile({"eventId": self.event_id, "fileId": file_id})

        request = {"eventId": self.event_id, "reportId": earlier["id"], "confirmDeletion": True}
        other_event = self.archive.events({"category": "discovery"})["events"][0]["id"]
        with self.assertRaises(ArchiveError) as wrong_owner:
            self.delete(history_assets.delete, request | {"eventId": other_event})
        self.assertEqual(wrong_owner.exception.code, "report_unavailable")
        result, removed = self.delete(history_assets.delete, request)
        self.assertEqual({file["id"] for file in removed}, {file["id"] for file in earlier["files"]})
        self.assertEqual(result["latestReportId"], newest["id"])
        self.assertEqual(result["event"]["inboxStatus"], "generated")
        self.assertEqual(result["artwork"][0]["id"], image["id"])
        self.assertEqual(Path(materialized["path"]).read_bytes(), b"%PDF fixture\n")

        result, _removed = self.delete(history_assets.delete, request | {"reportId": newest["id"]})
        self.assertEqual(result["reports"], [])
        self.assertEqual(result["event"]["inboxStatus"], "dismissed")
        self.assertTrue(result["event"]["journal"])
        self.assertEqual(result["artwork"][0]["id"], image["id"])
        self.assertEqual(self.archive.state({})["settings"]["branding"]["reportNextNumber"], next_number)

    def test_failed_report_deletion_rolls_back_file_rows(self):
        with patch("event_reports.render_event_pdf", return_value=b"%PDF fixture\n"):
            event_manifest = self.archive.generateEventReport({"eventId": self.event_id})
        report = event_manifest["reports"][0]
        with self.archive.connect(write=True) as conn:
            conn.execute("""
                CREATE TRIGGER reject_report_delete BEFORE DELETE ON historical_reports
                BEGIN SELECT RAISE(ABORT, 'simulated archive write failure'); END
            """)
        with self.assertRaises(sqlite3.IntegrityError):
            self.delete(history_assets.delete, {"eventId": self.event_id, "reportId": report["id"], "confirmDeletion": True})
        self.assertEqual(self.archive.eventReport({"eventId": self.event_id}), event_manifest)


if __name__ == "__main__":
    unittest.main()
