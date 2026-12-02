"""Exercise ship reports through Sync, artwork attachment, and archived access."""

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
from test_archive import make_game_file
from test_naval import add_naval_fixture
from test_ship_data import add_ship_details_fixture


class ShipReportTest(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.path = Path(directory.name)
        self.source = self.path / "AuroraDB.db"
        make_game_file(self.source)
        add_naval_fixture(self.source)
        add_ship_details_fixture(self.source)
        self.original = self.source.read_bytes()
        self.archive = Archive(self.path / "archive")
        self.archive.setup({"databasePath": str(self.source), "gameId": 8, "raceId": 123})

    def exported(self, report, kind, ship_id=31):
        asset = next(item for item in report["files"] if item["kind"] == kind)
        return Path(self.archive.shipReportFile({"shipId": ship_id, "fileId": asset["id"]})["path"])

    def test_damaged_and_clear_sister_ships_keep_one_design_and_separate_hull_evidence(self):
        report = self.archive.generateShipReport({"shipId": 31})["reports"][0]
        sister = self.archive.generateShipReport({"shipId": 32})["reports"][0]
        document = json.loads(self.exported(report, "json").read_text(encoding="utf-8"))
        second = json.loads(self.exported(sister, "json", 32).read_text(encoding="utf-8"))
        self.assertEqual(document["archiveIdentity"], {"gameId": 8, "raceId": 123, "shipId": 31})
        evidence, sister_evidence = document["evidence"], second["evidence"]
        self.assertEqual(evidence["design"], sister_evidence["design"])
        self.assertEqual(evidence["design"]["designCrew"], 80)
        self.assertEqual(evidence["design"]["fuelCapacityLitres"], 100000)
        self.assertEqual(evidence["condition"]["currentCrew"], 75)
        self.assertEqual(evidence["condition"]["fuelLitres"], 80000)
        self.assertEqual(evidence["condition"]["damage"]["components"], [{"name": "Fixture Survey Drive", "count": 1}])
        self.assertEqual(evidence["condition"]["damage"]["armourDamage"], 3)
        self.assertEqual(sister_evidence["condition"]["damage"]["status"], "clear")
        self.assertEqual([(row["name"], row["count"]) for row in evidence["majorComponents"]], [("Fixture Survey Drive", 3)])
        scene, sister_scene = document["sections"][-1], second["sections"][-1]
        self.assertEqual((scene["kind"], sister_scene["kind"]), ("fiction", "fiction"))
        self.assertIn("damaged Fixture Survey Drive", scene["paragraphs"][0])
        self.assertIn("Fixture Stock Fuel Tank", scene["paragraphs"][1])
        self.assertIn("junior observer", sister_scene["paragraphs"][0])
        self.assertNotIn("apprentice", " ".join(document["sections"][0]["paragraphs"]))
        readable_pdf = "\n".join(page.extract_text() for page in PdfReader(self.exported(report, "pdf")).pages)
        for expected in ("Fixture Explorer", "Class design", "5,000 t", "Campaign-designed components", "Fixture Survey Drive",
                         "Individual ship condition", "Damage and repair queue", "2 damaged columns", "3 recorded damage points"):
            self.assertIn(expected, readable_pdf)
        self.assertEqual(self.source.read_bytes(), self.original)

    def test_offline_ship_choices_change_focus_and_format_without_changing_evidence(self):
        target = {"shipId": 31}
        manifest = self.archive.shipReport(target)
        self.assertGreaterEqual(len(manifest["reportThemes"]), 10)
        self.assertGreaterEqual(len(manifest["reportStyles"]), 10)
        with self.assertRaises(ArchiveError) as invalid:
            self.archive.generateShipReport(target | {"reportStyle": {"id": "watch-log"}})
        self.assertEqual(invalid.exception.code, "input_invalid")
        initial = self.archive.generateShipReport(target)["reports"][0]
        alternate = self.archive.generateShipReport(target | {
            "reportTheme": "maintenance-readiness", "reportStyle": "watch-log", "confirmRegeneration": True,
        })["reports"][0]
        self.assertEqual(alternate["reportTheme"], "maintenance-readiness")
        self.assertEqual(alternate["reportStyle"], "watch-log")
        first = json.loads(self.exported(initial, "json").read_text(encoding="utf-8"))
        second = json.loads(self.exported(alternate, "json").read_text(encoding="utf-8"))
        self.assertEqual(first["evidence"], second["evidence"])
        self.assertIn("Recorded watch entry", second["sections"][0]["title"])
        self.assertEqual(second["sections"][1]["title"], "Damage and repair queue")
        self.assertNotEqual(first["sections"][0]["paragraphs"], second["sections"][0]["paragraphs"])

    def test_ship_role_choices_frame_review_and_preserve_recorded_evidence(self):
        target = {"shipId": 31}
        groups = self.archive.shipReport(target)["navalRoleGroups"]
        self.assertEqual([group["id"] for group in groups], ["military", "logistics", "science"])
        for group in groups:
            self.assertEqual(len(group["options"]), 21)
            self.assertEqual(group["options"][0], {"id": "none", "label": "N/A"})
        with self.assertRaises(ArchiveError) as invalid:
            self.archive.generateShipReport(target | {"navalRoles": {"military": "freighter"}})
        self.assertEqual(invalid.exception.code, "input_invalid")
        initial = self.archive.generateShipReport(target)["reports"][0]
        selected_roles = {"military": "none", "logistics": "freighter", "science": "geological-survey"}
        revised = self.archive.generateShipReport(target | {
            "navalRoles": selected_roles, "confirmRegeneration": True,
        })["reports"][0]
        original = json.loads(self.exported(initial, "json").read_text(encoding="utf-8"))
        document = json.loads(self.exported(revised, "json").read_text(encoding="utf-8"))
        self.assertEqual(document["evidence"], original["evidence"])
        self.assertEqual(revised["navalRoles"], selected_roles)
        self.assertEqual(document["navalRoleLabels"], revised["navalRoleLabels"])
        self.assertEqual(set(revised["navalRoleLabels"]), {"logistics", "science"})
        review = next(part for part in document["sections"] if part["title"].startswith("Logistics review"))
        self.assertTrue(any("Cargo capacity" in line for line in review["paragraphs"]))
        readable_pdf = "\n".join(page.extract_text() for page in PdfReader(self.exported(revised, "pdf")).pages)
        self.assertIn("Logistics review", readable_pdf)
        self.assertIn("Science review", readable_pdf)

    def test_archived_ship_accepts_illustration_and_preserves_historical_evidence(self):
        request = {"shipId": 31}
        reply = {"text": "The vessel has three named engine units.\n\nThe report records damage to one unit.",
                 "model": "gpt-5-mini", "request_id": "request", "response_id": "response"}
        with patch("ship_reports.dossier.provider_model", return_value="gpt-5-mini"), \
                patch("ship_story._text_response", return_value=reply) as service:
            initial = self.archive.generateShipReport(request | {
                "provider": "openai", "navalRoles": {"military": "fleet-carrier"},
            })["reports"][0]
        prompt = service.call_args.args[0]
        self.assertEqual(prompt["name"], "Fixture Explorer")
        self.assertEqual(prompt["majorComponents"][0]["count"], 3)
        self.assertNotIn("components", prompt)
        self.assertEqual(prompt["fittedSystems"][0]["name"], "Fixture Survey Drive")
        self.assertIn(initial["navalRoleLabels"]["military"], service.call_args.args[1])
        self.assertIn("recorded design and hull evidence", service.call_args.args[1])
        original = json.loads(self.exported(initial, "json").read_text(encoding="utf-8"))
        self.assertEqual(initial["model"], "gpt-5-mini")
        with self.assertRaises(ArchiveError) as wrong_scope:
            self.exported(initial, "json", 32)
        self.assertEqual(wrong_scope.exception.code, "file_unavailable")

        picture = self.path / "Ship.png"
        Image.new("RGB", (100, 100), "purple").save(picture)
        gallery = self.archive.importRecordArtwork({"targetKind": "ship", "targetId": 31, "filePath": str(picture)})
        picture_id = gallery["artwork"][0]["id"]
        with closing(sqlite3.connect(self.source)) as db, db:
            db.execute("DELETE FROM FCT_Ship WHERE GameID=8 AND RaceID=123 AND ShipID=31")
        self.archive.sync({})
        self.assertFalse(self.archive.shipReport(request)["canGenerate"])
        with patch("ship_story._text_response") as service:
            illustrated = self.archive.generateShipReport(request | {
                "sourceReportId": initial["id"], "artworkId": picture_id, "confirmRegeneration": True,
                "navalRoles": {"science": "gravitational-survey"},
            })["reports"][0]
        service.assert_not_called()
        revision = json.loads(self.exported(illustrated, "json").read_text(encoding="utf-8"))
        self.assertEqual(revision["evidence"], original["evidence"])
        self.assertEqual(revision["sections"], original["sections"])
        self.assertEqual(revision["navalRoles"], original["navalRoles"])
        self.assertEqual(revision["navalRoleLabels"], original["navalRoleLabels"])
        self.assertEqual(revision["artworkSourceReportId"], initial["id"])
        self.assertEqual(revision["artworkId"], picture_id)
        self.assertGreater(len(PdfReader(self.exported(illustrated, "pdf")).pages),
                           len(PdfReader(self.exported(initial, "pdf")).pages))

        target = request | {"reportId": illustrated["id"]}
        renamed = self.archive.renameShipReport(target | {"title": "Explorer service record"})["reports"][0]
        self.assertEqual(renamed["title"], "Explorer service record")
        self.assertEqual({file["name"] for file in renamed["files"]}, {"Explorer service record.json", "Explorer service record.pdf"})
        groups = self.archive.search({"query": "Explorer service record"})["groups"]
        self.assertIn({"kind": "ship-report", "shipId": 31, "reportId": illustrated["id"]},
                      [item["action"] for group in groups for item in group["items"]])
        artefact = self.exported(illustrated, "pdf")
        self.archive.deleteShipReport(target | {"confirmDeletion": True})
        self.assertFalse(artefact.exists())
        final = self.archive.deleteShipReport({"shipId": 31, "reportId": initial["id"], "confirmDeletion": True})
        self.assertEqual(final["reports"], [])

    def test_sister_ship_report_can_use_its_exact_class_standard(self):
        picture = self.path / "Standard.png"
        Image.new("RGB", (100, 100), "purple").save(picture)
        selection = {"targetKind": "ship", "targetId": 31}
        gallery = self.archive.importRecordArtwork(selection | {"filePath": str(picture)})
        own_id = gallery["artwork"][0]["id"]
        standard = self.archive.setShipClassStandard(selection | {"fileId": own_id, "enabled": True})["classStandard"]

        sister = {"shipId": 32}
        self.assertEqual(self.archive.shipReport(sister)["artwork"][0]["id"], standard["id"])
        with self.assertRaises(ArchiveError) as wrong_scope:
            self.archive.generateShipReport(sister | {"artworkId": own_id})
        self.assertEqual(wrong_scope.exception.code, "file_unavailable")
        report = self.archive.generateShipReport(sister | {"artworkId": standard["id"]})["reports"][0]
        self.assertEqual(report["artworkId"], standard["id"])
        self.assertEqual(self.archive.shipReport(sister)["reports"][0]["artworkId"], standard["id"])


if __name__ == "__main__":
    unittest.main()
