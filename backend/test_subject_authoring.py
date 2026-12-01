"""Exercise authoring through the native report operations and revisions."""

from contextlib import closing
import json
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
import unittest

from PIL import Image
from pypdf import PdfReader, PdfWriter

from archive import Archive
from source import ArchiveError
from test_archive import make_game_file
from test_naval import add_naval_fixture
from test_ship_data import add_ship_details_fixture


class SubjectAuthoringTest(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.source = self.root / "fixture.db"
        make_game_file(self.source)
        add_naval_fixture(self.source)
        add_ship_details_fixture(self.source)
        with closing(sqlite3.connect(self.source)) as game:
            game.executescript("""
                CREATE TABLE FCT_Star (GameID INTEGER, SystemID INTEGER, StarID INTEGER, ComponentNumber INTEGER);
                INSERT INTO FCT_Star VALUES (8, 1, 501, 1);
                ALTER TABLE FCT_SystemBody ADD COLUMN StarID INTEGER;
                UPDATE FCT_SystemBody SET StarID = 501 WHERE SystemID = 1;
                ALTER TABLE FCT_Population ADD COLUMN SystemBodyID INTEGER;
                ALTER TABLE FCT_Population ADD COLUMN Population REAL;
                UPDATE FCT_Population SET SystemBodyID = 100, Population = 3.5 WHERE PopulationID = 11;
                ALTER TABLE FCT_Commander ADD COLUMN CommanderType INTEGER DEFAULT 0;
            """)
        self.source_bytes = self.source.read_bytes()
        self.archive = Archive(self.root / "archive")
        self.archive.setup({"databasePath": str(self.source), "gameId": 8, "raceId": 123})

    def file(self, operation, scope, report, kind):
        asset = next(file for file in report["files"] if file["kind"] == kind)
        return Path(getattr(self.archive, operation)(scope | {"fileId": asset["id"]})["path"])

    def text(self, operation, scope, report):
        path = self.file(operation, scope, report, "pdf")
        return "\n".join(page.extract_text() for page in PdfReader(path).pages)

    def test_all_directory_and_stellar_scopes_save_blank_compositions_as_native_reports(self):
        scopes = (
            ("stellarReportFile", {"reportKind": "stellar", "systemId": 1}),
            ("stellarReportFile", {"reportKind": "stellar", "systemId": 1, "starId": 501}),
            ("fleetReportFile", {"reportKind": "fleet", "fleetId": "fleet:41"}),
            ("shipReportFile", {"reportKind": "ship", "shipId": 31}),
            ("shipClassReportFile", {"reportKind": "ship-class", "classId": 61}),
            ("colonyReportFile", {"reportKind": "colony", "colonyId": 11}),
            ("commanderReportFile", {"reportKind": "commander", "commanderId": 53}),
        )
        sections = [{"title": "Handover", "kind": "account", "paragraphs": ["Check the liaison ledger."]}]
        for operation, scope in scopes:
            with self.subTest(scope=scope):
                blank = self.archive.reportEditor(scope)["draft"]
                self.assertTrue(blank["title"])
                self.assertEqual(blank["sections"], [])
                manifest = self.archive.saveManualReport(scope | {"title": "Handover report", "sections": sections})
                report = manifest["reports"][0]
                self.assertEqual(report["id"], manifest["savedReportId"])
                document = json.loads(self.file(operation, scope, report, "json").read_bytes())
                self.assertEqual(document["sections"], sections)
                identity = document["archiveIdentity"]
                self.assertEqual({key: identity[key] for key in scope if key != "reportKind"},
                                 {key: value for key, value in scope.items() if key != "reportKind"})
                self.assertTrue(document["evidence"])
                pdf = self.text(operation, scope, report)
                self.assertIn(sections[0]["paragraphs"][0], pdf)
                self.assertNotIn("From the archive", pdf)
        self.assertEqual(self.source.read_bytes(), self.source_bytes)

    def test_ship_edit_keeps_source_pdf_and_illustrated_derivative_uses_manual_body(self):
        scope = {"reportKind": "ship", "shipId": 31}
        image_path = self.root / "ship.png"
        Image.new("RGB", (20, 20), "#137373").save(image_path)
        gallery = {"targetKind": "ship", "targetId": 31}
        original_art = self.archive.importRecordArtwork(gallery | {"filePath": str(image_path)})["artwork"][0]["id"]
        original = self.archive.generateShipReport(scope | {"artworkId": original_art})["reports"][0]
        source_pdf = self.file("shipReportFile", scope, original, "pdf").read_bytes()
        self.archive.renameShipReport(scope | {"reportId": original["id"], "title": "Branded revision"})
        draft = self.archive.reportEditor(scope | {"reportId": original["id"]})["draft"]
        self.assertEqual(draft["title"], "Branded revision")
        self.assertTrue(draft["sections"])
        edit = {"title": "Captain's own record", "sections": [{"title": "", "paragraphs": ["Only this sentence."]}]}
        revised = self.archive.saveManualReport(scope | edit | {"sourceReportId": original["id"]})["reports"][0]
        self.assertEqual(revised["artworkId"], original_art)
        self.assertEqual(revised["authoredFromReportId"], original["id"])
        self.assertEqual(self.file("shipReportFile", scope, original, "pdf").read_bytes(), source_pdf)
        derived = self.archive.generateShipReport(scope | {
            "artworkId": original_art, "sourceReportId": revised["id"], "confirmRegeneration": True,
        })["reports"][0]
        self.assertEqual(derived["provider"], "manual")
        self.assertEqual(derived["artworkSourceReportId"], revised["id"])
        pdf = self.text("shipReportFile", scope, derived)
        self.assertIn("Only this sentence.", pdf)
        self.assertNotIn("Technical and service assessment", pdf)
        self.assertNotIn("Class design", pdf)
        with self.assertRaises(ArchiveError) as error:
            self.archive.saveManualReport((scope | {"shipId": 32}) | edit | {"sourceReportId": original["id"]})
        self.assertEqual(error.exception.code, "report_unavailable")
        self.archive.deleteRecordArtwork(gallery | {"fileId": original_art, "confirm": True})
        after_art_removal = self.archive.saveManualReport(scope | edit | {"sourceReportId": original["id"]})["reports"][0]
        self.assertIsNone(after_art_removal["artworkId"])
        self.assertEqual(self.file("shipReportFile", scope, original, "pdf").read_bytes(), source_pdf)

    def test_pdf_scan_is_preserved_and_receives_an_editable_revision(self):
        scope = {"reportKind": "stellar", "systemId": 1, "starId": 501}
        pdf_path = self.root / "Field scan.pdf"
        writer = PdfWriter()
        writer.add_blank_page(width=612, height=792)
        writer.write(pdf_path)
        imported = self.archive.importManualReport(scope | {"filePath": str(pdf_path)})["reports"][0]
        self.assertEqual(self.file("stellarReportFile", scope, imported, "pdf").read_bytes(), pdf_path.read_bytes())
        draft = self.archive.reportEditor(scope | {"reportId": imported["id"]})["draft"]
        self.assertEqual(draft["sections"], [])
        self.assertIn("no readable text", draft["notice"])
        revised = self.archive.saveManualReport(scope | {
            "sourceReportId": imported["id"], "title": "Transcribed notes",
            "sections": [{"title": "Log", "paragraphs": ["Manual transcription."]}],
        })["reports"][0]
        self.assertIsNone(revised["manualImportNotice"])
        self.assertIn("Manual transcription.", self.text("stellarReportFile", scope, revised))
