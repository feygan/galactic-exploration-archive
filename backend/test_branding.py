"""Verify the branding approval boundary and the frozen report imprint."""

from contextlib import closing
from io import BytesIO
import json
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from archive import Archive
from event_reports import compose_event_report
from source import ArchiveError
from test_archive import make_game_file
from test_event_reports import CAMPAIGN, EVENT


class BrandingTest(unittest.TestCase):
    def setUp(self):
        temporary = TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.source = self.root / "aurora.db"
        make_game_file(self.source)
        with closing(sqlite3.connect(self.source)) as game:
            game.executescript("""
                ALTER TABLE FCT_Race ADD COLUMN RaceTitle TEXT;
                UPDATE FCT_Race SET RaceTitle = 'Old designation' WHERE RaceID = 123;
            """)
        self.archive = Archive(self.root / "archive")
        self.archive.setup({"databasePath": str(self.source), "gameId": 8, "raceId": 123})

    def change_title(self, title):
        with closing(sqlite3.connect(self.source)) as source, source:
            source.execute("UPDATE FCT_Race SET RaceTitle = ? WHERE RaceID = 123", (title,))

    def test_pending_identity_is_stable_until_review_and_branding_override_survives(self):
        self.archive.settings({"branding": {"name": "Custom issuing authority", "motto": "Per aspera"}})
        self.change_title("First proposal")
        synced = self.archive.sync({})
        self.assertEqual(synced["identity"]["raceTitle"], "Old designation")
        proposal = synced["identityReview"]
        self.assertEqual(proposal, [{"field": "raceTitle", "previous": "Old designation", "current": "First proposal"}])
        self.assertEqual(self.archive.sync({})["identityReview"], proposal)
        rejected = self.archive.settings({"identityReview": {"decision": "reject", "changes": proposal}})
        self.assertEqual(rejected["identityReview"], [])
        self.assertEqual(self.archive.sync({})["identityReview"], [])
        self.change_title("Second proposal")
        next_proposal = self.archive.sync({})["identityReview"]
        with self.assertRaisesRegex(ArchiveError, "proposed civilisation identity has changed"):
            self.archive.settings({"identityReview": {"decision": "approve", "changes": proposal}})
        approved = self.archive.settings({"identityReview": {"decision": "approve", "changes": next_proposal}})
        self.assertEqual(approved["identity"]["raceTitle"], "Second proposal")
        self.assertEqual(approved["settings"]["branding"]["name"], "Custom issuing authority")
        self.assertEqual(approved["settings"]["branding"]["motto"], "Per aspera")

    def report_file(self, report, kind):
        selected = next(file for file in report["files"] if file["kind"] == kind)
        return Path(self.archive.eventReportFile({"eventId": report["eventId"], "fileId": selected["id"]})["path"])

    def test_aurora_flag_is_imported_and_an_explicit_removal_persists(self):
        try:
            from PIL import Image
        except ImportError:
            self.skipTest("Image runtime dependencies unavailable")
        directory = self.source.parent / "Flags"
        directory.mkdir()
        Image.new("RGB", (25, 15), "#dd7733").save(directory / "game-flag.jpg")
        with closing(sqlite3.connect(self.source)) as source:
            source.executescript("""
                ALTER TABLE FCT_Race ADD COLUMN FlagPic TEXT;
                UPDATE FCT_Race SET FlagPic = 'game-flag.jpg' WHERE RaceID = 123;
            """)
        changes = self.archive.sync({})["identityReview"]
        self.assertIsNone(self.archive.state({})["settings"]["branding"]["emblem"])
        approved = self.archive.settings({"identityReview": {"decision": "approve", "changes": changes}})
        emblem = approved["settings"]["branding"]["emblem"]
        self.assertEqual(emblem["name"], "game-flag.jpg")
        self.assertEqual(emblem["source"], "aurora")
        self.assertTrue(emblem["dataUrl"].startswith("data:image/png;base64,"))
        self.archive.settings({"brandingEmblemPath": None})
        self.assertIsNone(self.archive.sync({})["settings"]["branding"]["emblem"])

    def test_event_pdf_includes_frozen_classification_number_and_emblem(self):
        try:
            from PIL import Image
            from pypdf import PdfReader
        except ImportError:
            self.skipTest("PDF runtime dependencies unavailable")
        emblem = self.root / "flag.png"
        Image.new("RGBA", (100, 55), "#66ccff").save(emblem)
        self.archive.settings({
            "brandingEmblemPath": str(emblem),
            "branding": {
                "name": "Expedition authority", "motto": "Per aspera", "letterhead": "ARCHIVE DIRECTORATE",
                "organisation": "Survey Command", "department": "Historical Office", "accentColor": "#010102",
                "reportPrefix": "EXP", "reportNextNumber": 10, "reportNumberWidth": 5,
                "classifications": {"scientific": "Internal"},
            },
        })
        emblem.unlink()
        event_id = self.archive.sync({})["dashboard"]["significantEvents"][0]["id"]
        request = {"eventId": event_id, "template": "scientific"}
        with patch("event_reports.generate_event_narrative") as provider:
            report = self.archive.generateEventReport(request)["reports"][0]
            provider.assert_not_called()
        baseline = json.loads(self.report_file(report, "json").read_text(encoding="utf-8"))
        self.assertEqual(baseline["reportIdentifier"], "EXP-00010")
        self.assertEqual(baseline["classification"], "Internal")
        self.assertEqual(baseline["civilisationIdentity"]["raceTitle"], "Old designation")
        reader = PdfReader(self.report_file(report, "pdf"))
        self.assertEqual(reader.metadata.author, "Expedition authority")
        self.assertTrue(reader.pages[0].images)
        text = reader.pages[0].extract_text()
        for expected in ("ARCHIVE DIRECTORATE", "Survey Command", "HISTORICAL OFFICE", "Per aspera", "Internal", "EXP-00010"):
            self.assertIn(expected, text)
        self.archive.settings({"brandingEmblemPath": None, "branding": {"name": "New authority"}})
        regenerated = self.archive.generateEventReport(request | {"confirmRegeneration": True, "classification": ""})["reports"][0]
        self.assertEqual(regenerated["reportIdentifier"], "EXP-00011")
        self.assertEqual(regenerated["classification"], "")
        self.assertEqual(json.loads(self.report_file(report, "json").read_text(encoding="utf-8")), baseline)
        self.assertEqual(self.archive.state({})["settings"]["branding"]["reportNextNumber"], 12)

    def test_embeds_event_artwork_as_a_separate_plate(self):
        try:
            from PIL import Image
            from pypdf import PdfReader
        except ImportError:
            self.skipTest("PDF runtime dependencies unavailable")
        artwork = BytesIO()
        Image.new("RGB", (400, 200), "#66ccff").save(artwork, format="PNG")
        report = compose_event_report(event=EVENT, campaign=CAMPAIGN, artwork=artwork.getvalue())
        pdf = PdfReader(BytesIO(report["pdf"]))
        plate = pdf.pages[-1]
        self.assertIn("Event artwork", plate.extract_text())
        self.assertTrue(plate.images)
        self.assertGreater(plate.mediabox.width, plate.mediabox.height)
