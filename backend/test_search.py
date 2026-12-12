"""Visibility, exact links and report text coverage for archive search."""

from contextlib import closing
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from archive import Archive
import artwork
import dossier
from search import archive_search
from source import ArchiveError
from test_archive import make_game_file


class ArchiveSearchTest(unittest.TestCase):
    def setUp(self):
        temporary = TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.directory = Path(temporary.name)
        self.source = self.directory / "source.db"
        make_game_file(self.source)
        with closing(sqlite3.connect(self.source)) as save:
            save.executescript("""
                CREATE TABLE FCT_Star (GameID, SystemID, StarID, ComponentNumber, Luminosity);
                INSERT INTO FCT_Star VALUES (8, 1, 501, 1, 1.0);
                ALTER TABLE FCT_SystemBody ADD COLUMN StarID INTEGER;
                ALTER TABLE FCT_SystemBody ADD COLUMN PlanetNumber INTEGER;
                ALTER TABLE FCT_SystemBody ADD COLUMN OrbitNumber INTEGER;
                ALTER TABLE FCT_SystemBody ADD COLUMN ParentBodyID INTEGER;
                CREATE TABLE FCT_SystemBodyName (GameID, RaceID, SystemID, SystemBodyID, Name);
                UPDATE FCT_SystemBody SET StarID = 501, PlanetNumber = 1 WHERE SystemBodyID = 100;
                UPDATE FCT_SystemBody SET StarID = 501, PlanetNumber = 1, OrbitNumber = 1, ParentBodyID = 100 WHERE SystemBodyID = 101;
                INSERT INTO FCT_SystemBodyName VALUES (8, 123, 1, 100, 'Hearth'), (8, 123, 1, 101, 'Crémaillère'), (8, 456, 3, 102, 'Secret moon');
            """)
        self.source_version = self.source.read_bytes()
        self.archive = Archive(self.directory / "archive")
        self.archive.setup({"databasePath": str(self.source), "gameId": 8, "raceId": 123})

    def search(self, query):
        with self.archive.connect() as conn:
            _, record = self.archive.read_record(conn)
            output = archive_search(conn, record, {"query": query})
        return {group["id"]: group for group in output["groups"]}

    def test_known_targets_only_and_search_is_read_only(self):
        archive_version = self.archive.file.read_bytes()
        home = self.search("  hOMe ")["systems"]["items"][0]
        self.assertEqual(home["action"], {"kind": "system", "systemId": 1})
        moon = self.search("cre\u0301maille\u0300re")["bodies"]["items"][0]
        self.assertEqual(moon["action"], {"kind": "body", "systemId": 1, "bodyId": 101})
        self.assertEqual(self.search("Secret moon"), {})
        self.assertEqual(self.search("Hidden"), {})
        self.assertEqual(self.search("Undiscovered system research"), {})
        self.assertEqual(self.search("Spacemaster"), {})
        self.assertEqual(self.search("' OR 1=1 --"), {})
        self.assertEqual(self.archive.file.read_bytes(), archive_version)
        self.assertEqual(self.source.read_bytes(), self.source_version)

    def test_approved_report_content_links_to_exact_revision(self):
        with self.archive.connect(write=True) as conn:
            _, record = self.archive.read_record(conn)
            _, _, _, _, identity, _ = dossier.context(record, 100)
            item = {
                "id": "approved", "createdAt": "2026-11-29T12:00:00Z", "gameDate": "2050-01-02",
                "kind": "initial", "title": "Hearth Planetary Survey", "provider": "local", "model": None,
                "document": {
                    "reportIdentifier": "UEX-0031", "classification": "Red Amber",
                    "sections": [{"title": "Follow-up targets", "paragraphs": ["Locate the copper heliograph."]}],
                },
                "evidence": None, "assets": [],
            }
            dossier.save_report(conn, identity, item)
            pending = item | {"id": "unapproved", "title": "Unapproved tungsten heliograph"}
            dossier.save_report(conn, identity | {"raceId": 456}, pending)
        report = self.search("copper heliograph")["reports"]["items"][0]
        self.assertIn("Locate the copper heliograph.", report["snippet"])
        self.assertEqual(report["action"], {"kind": "dossier", "systemId": 1, "bodyId": 100, "reportId": "approved"})
        self.assertEqual(self.search("uex-0031")["reports"]["items"][0]["action"], report["action"])
        self.assertEqual(self.search("tungsten heliograph"), {})

    def test_gallery_search_only_uses_visible_subjects_and_owned_artwork_names(self):
        def image(name):
            return dossier.new_asset("artwork", name + ".png", b"image", "image/png", ".png",
                                     prompt="Private illustration prompt")

        with self.archive.connect(write=True) as conn:
            _, record = self.archive.read_record(conn)
            selection = dossier.context(record, 100)[4]
            dossier.install(conn)
            dossier.save_asset(conn, selection, image("Geothermal vents"))
            dossier.save_asset(conn, selection | {"raceId": 456}, image("Hidden planetary illustration"))
            artwork.save(conn, (8, 123, "system", "1"), image("Bronze observatory"))
            artwork.save(conn, (8, 123, "system", "3"), image("Hidden system illustration"))
            artwork.save(conn, (8, 456, "system", "1"), image("Hidden rival illustration"))
            artwork.save(conn, (27, 123, "system", "1"), image("Hidden campaign illustration"))
        self.assertEqual(self.search("Hidden illustration"), {})
        self.assertEqual(self.search("Private illustration prompt"), {})
        self.assertEqual(self.search("Geothermal vents")["artwork"]["items"][0]["action"],
                         {"kind": "dossier", "systemId": 1, "bodyId": 100})
        self.assertEqual(self.search("Bronze observatory")["artwork"]["items"][0]["action"],
                         {"kind": "artwork", "targetKind": "system", "targetId": 1})

    def test_imported_pdf_selectable_text_and_owned_file_integrity(self):
        from pypdf import PdfWriter
        from pypdf.generic import DecodedStreamObject, DictionaryObject, NameObject

        path = self.directory / "Hearth survey field notes.pdf"
        writer = PdfWriter()
        page = writer.add_blank_page(width=612, height=792)
        name = NameObject
        font = DictionaryObject({name("/Type"): name("/Font"), name("/Subtype"): name("/Type1"), name("/BaseFont"): name("/Helvetica")})
        page[name("/Resources")] = DictionaryObject({name("/Font"): DictionaryObject({name("/F1"): font})})
        stream = DecodedStreamObject()
        stream.set_data(b"BT /F1 12 Tf 50 750 Td (An infrared abacus was recovered in a field consultation.) Tj ET")
        page[name("/Contents")] = stream
        writer.write(path)
        stored = self.archive.importDossier({"bodyId": 100, "filePath": str(path), "confirmLink": True})
        identifier = stored["reports"][0]["id"]
        match = self.search("infrared abacus")["reports"]["items"][0]
        self.assertEqual(match["action"]["reportId"], identifier)
        self.assertIn("infrared abacus", match["snippet"])
        with self.archive.connect(write=True) as conn:
            conn.execute("UPDATE survey_assets SET sha256 = 'wrong' WHERE report_id = ?", (identifier,))
        self.assertEqual(self.search("infrared abacus"), {})
        self.assertEqual(self.search("Hearth survey field notes")["reports"]["items"][0]["id"], identifier)

    def test_full_historical_records_event_report_and_note_links(self):
        [event] = self.archive.events({"category": "research"})["events"]
        event_id = event["id"]
        self.archive.eventAction({"eventId": event_id, "action": "dismiss"})
        self.archive.eventAction({"eventId": event_id, "action": "saveToJournal"})
        results = self.search(event["title"])
        self.assertEqual(results["events"]["items"][0]["action"], {"kind": "event", "eventId": event_id})
        self.assertEqual(results["history"]["items"][0]["action"], {"kind": "history-event", "eventId": event_id})
        with patch("event_reports.render_event_pdf", return_value=b"%PDF-test\n"), \
             patch("event_reports.offline_story", return_value=(event["title"], ["The registry tracked a copper dispatch."])):
            generated = self.archive.generateEventReport({"eventId": event_id, "template": "diplomatic"})
        report = self.search("copper dispatch")["reports"]["items"][0]
        self.assertEqual(report["action"], {
            "kind": "event-report", "eventId": event_id, "reportId": generated["reports"][0]["id"],
        })
        output = self.archive.createMilestone({"title": "Lighthouse record", "description": "Test the violet beacon."})
        marker = next(item for item in output["milestones"] if item["provenance"] == "manual")
        self.assertEqual(self.search("violet beacon")["history"]["items"][0]["action"], {"kind": "milestone", "milestoneId": marker["id"]})
        self.archive.mapSettings({"annotation": {"systemId": 1, "note": "Sealed astrometric ledger."}})
        self.archive.mapSettings({"bodyNote": {"bodyId": 100, "note": "Check the open flamemeter."}})
        self.archive.eventNote({"eventId": event_id, "text": "Recover the silk ephemeris."})
        self.assertEqual(
            self.search("sealed astrometric")["notes"]["items"][0]["action"],
            {"kind": "system", "systemId": 1, "focus": "note"},
        )
        self.assertEqual(
            self.search("open flamemeter")["notes"]["items"][0]["action"],
            {"kind": "body", "systemId": 1, "bodyId": 100, "focus": "note"},
        )
        self.assertEqual(
            self.search("silk ephemeris")["notes"]["items"][0]["action"],
            {"kind": "event", "eventId": event_id, "focus": "note"},
        )

    def test_invalid_query_has_public_validation(self):
        for query in (None, ["Home"], "x" * 161, "\0"):
            with self.subTest(query=query):
                with self.assertRaises(ArchiveError) as error:
                    self.search(query)
                self.assertEqual(error.exception.code, "input_invalid")


if __name__ == "__main__":
    unittest.main()
