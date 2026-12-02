"""Verify fleet report evidence, saved revisions, and archived access."""

from contextlib import closing
import json
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from PIL import Image
from pypdf import PdfReader

from archive import Archive
from source import ArchiveError
from test_naval import add_naval_fixture, make_game_file


class FleetReportTest(unittest.TestCase):
    def setUp(self):
        temporary = TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.path = Path(temporary.name)
        self.source = self.path / "aurora.db"
        make_game_file(self.source)
        add_naval_fixture(self.source)
        self.original = self.source.read_bytes()
        self.archive = Archive(self.path / "archive")
        self.archive.setup({"databasePath": str(self.source), "gameId": 8, "raceId": 123})
        self.request = {"fleetId": "fleet:41"}

    def exported(self, report, kind, request=None):
        asset = next(item for item in report["files"] if item["kind"] == kind)
        result = self.archive.fleetReportFile((self.request if request is None else request) | {"fileId": asset["id"]})
        return Path(result["path"])

    def test_offline_report_captures_selected_fleet_and_exports_both_formats(self):
        initial = self.archive.fleetReport(self.request)
        self.assertTrue(initial["canGenerate"])
        self.assertFalse(initial["reports"])
        generation = self.archive.generateFleetReport(self.request)
        saved = generation["reports"][0]
        self.assertEqual(saved["id"], generation["latestReportId"])
        self.assertEqual(saved["provider"], "local")
        document = json.loads(self.exported(saved, "json").read_text(encoding="utf-8"))
        evidence = document["evidence"]
        self.assertEqual(document["archiveIdentity"], {"gameId": 8, "raceId": 123, "fleetId": "fleet:41"})
        self.assertEqual(evidence["systemName"], "Neighbour")
        self.assertEqual(evidence["commandPath"], ["Fixture High Command", "Fixture Survey Bureau"])
        self.assertEqual(evidence["metrics"]["crewCount"], 155)
        self.assertEqual([(item["className"], item["count"]) for item in evidence["composition"]],
                         [("Fixture Pathfinder class", 2)])
        self.assertEqual([item["name"] for item in evidence["roster"]], ["Fixture Explorer", "Fixture Pathfinder"])
        self.assertEqual([item["sequence"] for item in evidence["movementOrders"]], [2, 7])
        self.assertTrue(evidence["standingOrders"][1]["ignored"])
        self.assertEqual(evidence["formationOrders"][0]["destination"], "Fixture Support Fleet")
        scene = document["sections"][-1]
        self.assertEqual((scene["title"], scene["kind"]), ("Dramatised reconstruction", "fiction"))
        self.assertEqual(len(scene["paragraphs"]), 3)
        self.assertIn("Standard Transit", scene["paragraphs"][0])
        self.assertIn("Fixture Captain", scene["paragraphs"][1])
        self.assertIn("movement still ahead", scene["paragraphs"][-1])
        self.assertNotIn("break in the shared plot", " ".join(document["sections"][0]["paragraphs"]))
        pdf = PdfReader(self.exported(saved, "pdf"))
        readable_pdf = "\n".join(page.extract_text() for page in pdf.pages)
        for expected in ("Fixture Survey Fleet", "Fleet composition", "Standard Transit", "Geological Survey",
                         "Fixture Pathfinder class", "Standing and conditional orders", "Formation orders"):
            self.assertIn(expected, readable_pdf)
        self.assertEqual(self.source.read_bytes(), self.original)

    def test_archived_fleet_reports_keep_revision_management_and_scope(self):
        initial = self.archive.generateFleetReport(self.request)["reports"][0]
        with self.assertRaises(ArchiveError) as unapproved:
            self.archive.generateFleetReport(self.request)
        self.assertEqual(unapproved.exception.code, "regeneration_confirmation_required")
        archived_file = self.exported(initial, "json")
        original = archived_file.read_bytes()
        report_request = self.request | {"reportId": initial["id"]}
        with self.assertRaises(ArchiveError) as wrong_scope:
            self.exported(initial, "json", {"fleetId": "subfleet:41"})
        self.assertEqual(wrong_scope.exception.code, "file_unavailable")
        with closing(sqlite3.connect(self.source)) as source, source:
            source.execute("DELETE FROM FCT_Fleet WHERE FleetID = 41")
        self.archive.sync({})
        self.assertFalse(self.archive.fleetReport(self.request)["canGenerate"])
        with self.assertRaises(ArchiveError) as removed_fleet:
            self.archive.generateFleetReport(self.request | {"confirmRegeneration": True})
        self.assertEqual(removed_fleet.exception.code, "fleet_unavailable")
        renamed = self.archive.renameFleetReport(report_request | {"title": "Fleet briefing"})
        self.assertEqual(renamed["reports"][0]["title"], "Fleet briefing")
        self.assertEqual({asset["name"] for asset in renamed["reports"][0]["files"]}, {"Fleet briefing.pdf", "Fleet briefing.json"})
        self.assertEqual(self.exported(initial, "json").read_bytes(), original)
        search = self.archive.search({"query": "Fleet briefing"})
        matches = [item for group in search["groups"] if group["id"] == "reports" for item in group["items"]]
        self.assertIn({"kind": "fleet-report", "fleetId": "fleet:41", "reportId": initial["id"]},
                      [item["action"] for item in matches])
        with self.assertRaises(ArchiveError) as undeleted:
            self.archive.deleteFleetReport(report_request)
        self.assertEqual(undeleted.exception.code, "deletion_confirmation_required")
        gone = self.archive.deleteFleetReport(report_request | {"confirmDeletion": True})
        self.assertEqual(gone["reports"], [])
        self.assertFalse(archived_file.exists())

    def test_hosted_assessment_and_illustrated_revision_preserve_historical_evidence(self):
        hosted = {"text": "The archive places the fleet in Neighbour.\n\nThe queue next calls for a standard transit.",
                  "model": "gpt-5-mini", "request_id": "request", "response_id": "response"}
        with patch("fleet_reports.dossier.provider_model", return_value="gpt-5-mini"), \
                patch("fleet_story._text_response", return_value=hosted) as service:
            initial = self.archive.generateFleetReport(self.request | {
                "provider": "openai", "reportTheme": "formation", "reportStyle": "command-brief",
            })["reports"][0]
        facts, instructions = service.call_args.args
        self.assertEqual(facts["name"], "Fixture Survey Fleet")
        self.assertNotIn("roster", facts)
        self.assertNotIn("fleet:41", json.dumps(facts))
        self.assertIn("conditional orders are not active missions", instructions)
        self.assertIn("recorded formation orders", instructions)
        self.assertIn("Write for a commander", instructions)
        source_report = json.loads(self.exported(initial, "json").read_text(encoding="utf-8"))
        self.assertEqual(initial["model"], "gpt-5-mini")
        self.assertEqual(service.call_count, 1)
        self.assertEqual(source_report["provenance"]["fiction"]["method"], "local")
        self.assertIn("Fixture Support Fleet", source_report["sections"][-1]["paragraphs"][0])

        image = self.path / "Fleet.png"
        Image.new("RGB", (100, 100), "purple").save(image)
        gallery = self.archive.importRecordArtwork({"targetKind": "fleet", "targetId": "fleet:41", "filePath": str(image)})
        art = gallery["artwork"][0]["id"]
        with closing(sqlite3.connect(self.source)) as source, source:
            source.execute("DELETE FROM FCT_Fleet WHERE FleetID = 41")
        self.archive.sync({})
        with patch("fleet_story._text_response") as service:
            illustrated = self.archive.generateFleetReport(self.request | {
                "sourceReportId": initial["id"], "artworkId": art, "confirmRegeneration": True,
            })["reports"][0]
        service.assert_not_called()
        revision = json.loads(self.exported(illustrated, "json").read_text(encoding="utf-8"))
        self.assertEqual(revision["artworkSourceReportId"], initial["id"])
        self.assertEqual(revision["artworkId"], art)
        self.assertEqual(revision["sections"], source_report["sections"])
        self.assertEqual(revision["evidence"], source_report["evidence"])
        self.assertEqual(revision["reportTheme"], "formation")
        self.assertEqual(revision["reportStyle"], "command-brief")
        self.assertNotEqual(revision["reportIdentifier"], source_report["reportIdentifier"])
        self.assertGreater(len(PdfReader(self.exported(illustrated, "pdf")).pages),
                           len(PdfReader(self.exported(initial, "pdf")).pages))
        picture_in_report = self.exported(illustrated, "pdf").read_bytes()
        self.archive.deleteRecordArtwork({"targetKind": "fleet", "targetId": "fleet:41", "fileId": art, "confirm": True})
        self.assertEqual(self.exported(illustrated, "pdf").read_bytes(), picture_in_report)


if __name__ == "__main__":
    unittest.main()
