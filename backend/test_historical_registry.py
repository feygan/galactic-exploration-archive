"""Opt-in Government Records through the same operations used by the desktop."""

from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from PIL import Image

from archive import Archive
import artwork
import dossier
from source import ArchiveError
from test_archive import make_game_file
from test_naval import add_naval_fixture


class HistoricalRegistryTest(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        root = Path(directory.name)
        self.source = root / "aurora.db"
        make_game_file(self.source)
        add_naval_fixture(self.source)
        with closing(sqlite3.connect(self.source)) as game:
            game.executescript("""
                ALTER TABLE FCT_Commander ADD COLUMN CommanderType INTEGER DEFAULT 0;
                CREATE TABLE FCT_Star (GameID INTEGER, SystemID INTEGER, StarID INTEGER, ComponentNumber INTEGER);
                INSERT INTO FCT_Star VALUES (8, 1, 501, 1);
                ALTER TABLE FCT_SystemBody ADD COLUMN StarID INTEGER;
                UPDATE FCT_SystemBody SET StarID = 501 WHERE SystemID = 1;
            """)
        self.archive = Archive(root / "archive")
        self.archive.setup({"gameId": 8, "raceId": 123, "databasePath": str(self.source)})
        event = self.archive.events({"category": "research"})["events"][0]
        self.event = {"eventId": event["id"]}

    def manual(self, scope, title):
        return self.archive.saveManualReport(scope | {"title": title, "sections": [
            {"title": "Record", "kind": "account", "paragraphs": ["The clerk signed the handover."]},
        ]})["reports"][0]

    def view(self, summary):
        return self.archive.historicalArchive({"entryId": summary["id"]})["entry"]

    def file_bytes(self, entry, asset):
        row = self.archive.historicalArchiveFile({"entryId": entry["id"], "fileId": asset["id"]})
        return Path(row["path"]).read_bytes()

    def test_event_without_reports_is_optional_idempotent_and_keeps_its_original_note(self):
        self.archive.eventNote(self.event | {"text": "Keep the signed order."})
        self.assertEqual(self.archive.historicalArchive({})["entries"], [])
        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(self.archive.keepHistoricalRecord, [self.event, self.event]))
        self.assertEqual(sorted(item["alreadyFiled"] for item in results), [False, True])
        entry = results[0]["entry"]
        self.assertEqual(entry["reportCount"], 0)
        self.assertEqual(self.archive.historicalArchive({})["entries"], [entry])
        self.archive.eventNote(self.event | {"text": "Later amendment"})
        self.manual(self.event | {"reportKind": "event"}, "Later report")
        self.assertEqual(self.view(entry)["event"]["note"], "Keep the signed order.")
        self.assertEqual(self.view(entry)["reports"], [])
        self.assertEqual(self.archive.historicalArchive({})["entries"], [entry])

    def test_event_and_selected_revision_preserve_exact_files_after_source_deletion_and_backup(self):
        source_before = self.source.read_bytes()
        scope = self.event | {"reportKind": "event"}
        first = self.manual(scope, "First dispatch")
        self.manual(scope, "Second dispatch")
        reference = {file["kind"]: Path(self.archive.eventReportFile(self.event | {"fileId": file["id"]})["path"]).read_bytes()
                     for file in first["files"]}
        linked = dossier.new_asset("artwork", "Dispatch.png", b"original illustration", "image/png", ".png",
                                   settings={"sourceReportId": first["id"]})
        other = dossier.new_asset("artwork", "Event.png", b"event illustration", "image/png", ".png")
        with self.archive.connect(write=True) as conn:
            for image in (linked, other):
                artwork.save(conn, (8, 123, "event", self.event["eventId"]), image)
        saved_event = self.archive.keepHistoricalRecord(self.event)["entry"]
        self.assertEqual((saved_event["reportCount"], saved_event["artworkCount"]), (2, 2))
        saved_report = self.archive.keepHistoricalRecord(scope | {"reportId": first["id"]})["entry"]
        self.assertEqual((saved_report["reportCount"], saved_report["artworkCount"]), (1, 1))
        other_event = self.archive.events({"category": "discovery"})["events"][0]["id"]
        with self.assertRaises(ArchiveError):
            self.archive.keepHistoricalRecord(scope | {"eventId": other_event, "reportId": first["id"]})
        image = self.view(saved_report)["artwork"][0]
        with self.assertRaises(ArchiveError):
            self.file_bytes(saved_event, image)
        self.archive.renameEventReport(scope | {"reportId": first["id"], "title": "Renamed the source"})
        self.archive.deleteEventReport(scope | {"reportId": first["id"], "confirmDeletion": True})
        with self.archive.connect(write=True) as conn:
            conn.execute("DELETE FROM record_artwork")
            conn.execute("DELETE FROM historical_events WHERE event_id = ?", (self.event["eventId"],))
        reopened = Archive(self.archive.file.parent)
        self.assertEqual(reopened.historicalArchive({})["entries"], [saved_report, saved_event])
        filed_revision = self.view(saved_report)["reports"][0]
        self.assertEqual(filed_revision["title"], "First dispatch")
        self.assertEqual({f["kind"]: self.file_bytes(saved_report, f) for f in filed_revision["files"]}, reference)
        self.assertEqual(self.file_bytes(saved_report, image), b"original illustration")
        backup_id = self.archive.backupCreate({})["id"]
        backup = self.archive.backupInspect({"backupId": backup_id})
        with self.assertRaises(ArchiveError):
            self.archive.removeHistoricalRecord({"entryId": saved_event["id"]})
        self.archive.removeHistoricalRecord({"entryId": saved_event["id"], "confirm": True})
        self.assertEqual(self.file_bytes(saved_report, image), b"original illustration")
        self.archive.backupRestore({"backupId": backup_id, "expectedSha256": backup["sha256"], "confirmRestore": True})
        self.assertEqual(len(self.view(saved_event)["artwork"]), 2)
        self.assertEqual(self.source.read_bytes(), source_before)

    def test_commander_report_survives_departure_and_unfiling_only_removes_the_filed_copy(self):
        scope = {"reportKind": "commander", "commanderId": 53}
        source = self.manual(scope, "Personnel record")
        entry = self.archive.keepHistoricalRecord(scope | {"reportId": source["id"]})["entry"]
        with closing(sqlite3.connect(self.source)) as game:
            game.execute("DELETE FROM FCT_Commander WHERE CommanderID = 53")
            game.commit()
        self.archive.sync({})
        with self.assertRaises(ArchiveError):
            self.archive.commander({"commanderId": 53})
        filed = self.view(entry)
        pdf = next(f for f in filed["reports"][0]["files"] if f["kind"] == "pdf")
        self.assertTrue(self.file_bytes(entry, pdf).startswith(b"%PDF"))
        with self.archive.connect(write=True) as conn:
            revision, record = self.archive.read_record(conn)
            record["settings"]["raceId"] = 456
            self.archive.save_record(conn, revision, record)
        self.assertEqual(self.archive.historicalArchive({})["entries"], [])
        with self.assertRaises(ArchiveError):
            self.file_bytes(entry, pdf)
        with self.archive.connect(write=True) as conn:
            revision, record = self.archive.read_record(conn)
            record["settings"]["raceId"] = 123
            self.archive.save_record(conn, revision, record)
        self.archive.removeHistoricalRecord({"entryId": entry["id"], "confirm": True})
        self.assertEqual(self.archive.commanderReport(scope)["reports"][0]["id"], source["id"])
        with self.assertRaises(ArchiveError):
            self.file_bytes(entry, pdf)

    def test_survey_and_stellar_reports_use_their_scoped_sources_and_preserve_typed_files(self):
        for scope in ({"reportKind": "survey", "bodyId": 100}, {"reportKind": "stellar", "systemId": 1, "starId": 501}):
            with self.subTest(scope=scope):
                report = self.manual(scope, "Exploration record")
                entry = self.archive.keepHistoricalRecord(scope | {"reportId": report["id"]})["entry"]
                wrong_scope = {"bodyId": 101} if scope["reportKind"] == "survey" else {"starId": None}
                with self.assertRaises(ArchiveError):
                    self.archive.keepHistoricalRecord(scope | wrong_scope | {"reportId": report["id"]})
                for asset in self.view(entry)["reports"][0]["files"]:
                    self.assertTrue(self.file_bytes(entry, asset))

    def test_illustrated_survey_files_attached_and_report_generated_artwork_only(self):
        body = {"bodyId": 100}
        image_path = self.source.parent / "survey-plate.png"
        Image.new("RGB", (12, 12), "#315781").save(image_path)
        scope = body | {"reportKind": "survey"}
        picture = self.archive.importArtwork(body | {"filePath": str(image_path)})["artwork"][0]
        self.archive.importArtwork(body | {"filePath": str(image_path)})
        report = self.archive.generateDossier(body | {"artworkId": picture["id"]})["reports"][0]
        generated = {"image_bytes": image_path.read_bytes(), "provider": "openai", "model": "test"}
        with patch("dossier.provider_model", return_value="test"), patch("ai_provider.generate_artwork", return_value=generated):
            self.archive.generateArtwork(body | {"sourceReportId": report["id"], "style": "Report reconstruction",
                                                 "prompt": "Use the foreground from this scene."})
        entry = self.archive.keepHistoricalRecord(scope | {"reportId": report["id"]})["entry"]
        self.assertEqual(entry["artworkCount"], 2)
        for picture in self.view(entry)["artwork"]:
            self.assertEqual(self.file_bytes(entry, picture), image_path.read_bytes())
