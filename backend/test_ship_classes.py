"""Exercise design catalogue, scoped visual standards, and class report revisions."""

from contextlib import closing
import json
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from archive import Archive
from source import ArchiveError
from test_archive import make_game_file
from test_naval import add_naval_fixture
from test_ship_data import add_ship_details_fixture


class ShipClassTest(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.folder = Path(temp.name)
        self.source = self.folder / 'save.db'
        make_game_file(self.source)
        add_naval_fixture(self.source)
        add_ship_details_fixture(self.source)
        with closing(sqlite3.connect(self.source)) as db:
            db.executescript("""
                ALTER TABLE FCT_ShipClass ADD COLUMN ClassShippingLineID INTEGER DEFAULT 0;
                ALTER TABLE FCT_ShipClass ADD COLUMN Obsolete INTEGER DEFAULT 0;
                INSERT INTO FCT_ShipClass (GameID, RaceID, ShipClassID, ClassName, ClassShippingLineID, Commercial, Obsolete)
                    VALUES (8, 123, 63, 'Fixture Pathfinder class', 0, 1, 1),
                           (8, 123, 64, 'Shipping line design', 81, 1, 0),
                           (9, 123, 65, 'Other campaign design', 0, 0, 0);
                INSERT INTO FCT_ClassComponent VALUES (8, 63, 501, 1);
            """)
        self.archive = Archive(self.folder / 'archive')
        self.archive.setup({"databasePath": str(self.source), "gameId": 8, "raceId": 123})

    def import_art(self, subject, name, colour):
        from PIL import Image

        path = self.folder / (name + '.png')
        Image.new('RGB', (12, 8), colour).save(path)
        [image] = self.archive.importRecordArtwork(subject | {"filePath": str(path)})["artwork"]
        return image, path.read_bytes()

    def test_catalogue_includes_unused_owned_designs_with_fittings(self):
        self.assertEqual(self.archive.shipClasses({})["status"], "ready")
        entries = {row["classId"]: row for row in self.archive.shipClasses({})["classes"]}
        self.assertEqual(set(entries), {61, 63})
        self.assertTrue(entries[61]["commercial"])
        self.assertEqual(entries[61]["activeHullCount"], 2)
        self.assertTrue(entries[63]["obsolete"])
        self.assertEqual(entries[63]["activeHullCount"], 0)
        self.assertEqual([row["shipId"] for row in self.archive.shipClass({"classId": 61})["hulls"]], [31, 32])
        design = self.archive.shipClass({"classId": 63})
        self.assertEqual(design["components"][0]["name"], "Fixture Survey Drive")
        with self.assertRaises(ArchiveError):
            self.archive.shipClass({"classId": 64})
        self.archive.settings({"naval": {"showCivilianShipping": True}})
        self.assertIn(64, [row["classId"] for row in self.archive.shipClasses({})["classes"]])

    def test_class_standard_reuses_exact_design_across_sister_hulls_and_fleet(self):
        source = {"targetKind": "ship", "targetId": 31}
        sister = {"targetKind": "ship", "targetId": 32}
        family = {"targetKind": "ship-class", "targetId": 61}
        other = {"targetKind": "ship-class", "targetId": 63}
        fleet = {"targetKind": "fleet", "targetId": "fleet:41"}
        image, content = self.import_art(source, 'named-hull', 'red')
        normal, _ = self.import_art(sister, 'other-hull', 'blue')
        other_image, _ = self.import_art(other, 'same-class-name', 'green')
        self.archive.setShipClassStandard(other | {"fileId": other_image["id"], "enabled": True})
        selected = self.archive.setShipClassStandard(source | {"fileId": image["id"], "enabled": True})
        self.assertEqual(selected["classStandardArtworkId"], image["id"])
        standard = selected["classStandard"]
        self.assertNotEqual(standard["id"], image["id"])
        self.assertEqual(standard["classId"], 61)
        self.assertEqual(self.archive.shipClass({"classId": 61})["classStandard"]["id"], standard["id"])
        self.assertEqual(self.archive.shipClass({"classId": 63})["classStandard"]["id"], other_image["id"])
        gallery = self.archive.recordArtwork(sister)
        self.assertIsNone(gallery["classStandardArtworkId"])
        self.assertEqual(gallery["classStandard"]["id"], standard["id"])
        self.assertEqual(gallery["artwork"][0]["id"], normal["id"])
        [reference] = self.archive.recordArtwork(fleet)["classReferences"]
        self.assertEqual((reference["targetKind"], reference["targetId"], reference["artworkId"]),
                         ("ship-class", 61, standard["id"]))
        self.archive.setShipClassStandard(sister | {"fileId": normal["id"], "enabled": False})
        self.assertEqual(self.archive.recordArtwork(family)["classStandardArtworkId"], standard["id"])
        self.archive.setShipClassStandard(source | {"fileId": image["id"], "enabled": False})
        off = self.archive.recordArtwork(family)
        self.assertIsNone(off["classStandard"])
        self.assertEqual(off["artwork"][0]["id"], standard["id"])
        self.archive.setShipClassStandard(source | {"fileId": image["id"], "enabled": True})
        self.archive.deleteRecordArtwork(source | {"fileId": image["id"], "confirm": True})
        exported = self.archive.recordArtworkFile(family | {"fileId": standard["id"]})
        self.assertEqual(Path(exported["path"]).read_bytes(), content)
        self.assertEqual(len(self.archive.recordArtwork(family)["artwork"]), 1)
        [ship_report] = self.archive.generateShipReport({"shipId": 32, "artworkId": standard["id"]})["reports"]
        self.assertEqual(ship_report["artworkId"], standard["id"])
        self.archive.deleteRecordArtwork(family | {"fileId": standard["id"], "confirm": True})
        self.assertIsNone(self.archive.recordArtwork(sister)["classStandard"])

    def test_directory_removal_survives_sync_and_keeps_class_artwork_and_report(self):
        source_before = self.source.read_bytes()
        scope = {"classId": 63}
        subject = {"targetKind": "ship-class", "targetId": 63}
        [report] = self.archive.generateShipClassReport(scope)["reports"]
        image, content = self.import_art(subject, "archive-proof", "purple")
        for choice in ({"classId": 64, "removed": True}, {"classId": 65, "removed": True}, scope | {"removed": 1}):
            with self.assertRaises(ArchiveError):
                self.archive.setShipClassRemoved(choice)

        self.assertTrue(self.archive.setShipClassRemoved(scope | {"removed": True})["removed"])
        self.archive.sync({})
        self.assertEqual(self.source.read_bytes(), source_before)
        listed = self.archive.shipClasses({})
        self.assertTrue(listed["hasRemoved"])
        self.assertEqual([item["classId"] for item in listed["classes"]], [61])
        expanded = self.archive.shipClasses({"showRemoved": True})
        self.assertEqual({item["classId"]: item["removed"] for item in expanded["classes"]}, {61: False, 63: True})
        self.assertTrue(self.archive.shipClass(scope)["removed"])
        [retained] = self.archive.shipClassReport(scope)["reports"]
        self.assertEqual(retained["id"], report["id"])
        exported = self.archive.recordArtworkFile(subject | {"fileId": image["id"]})
        self.assertEqual(Path(exported["path"]).read_bytes(), content)

        self.assertFalse(self.archive.setShipClassRemoved(scope | {"removed": False})["removed"])
        listed = self.archive.shipClasses({})
        self.assertEqual({item["classId"] for item in listed["classes"]}, {61, 63})
        self.assertFalse(listed["hasRemoved"])

    def test_report_revisions_preserve_design_and_fittings_after_class_leaves_save(self):
        target = {"classId": 63}
        [revision] = self.archive.generateShipClassReport(target | {
            "reportTheme": "campaign-technology", "reportStyle": "catalogue-entry",
        })["reports"]
        self.assertEqual(revision["reportTheme"], "campaign-technology")
        self.assertEqual(revision["reportStyle"], "catalogue-entry")
        request = target | {"reportId": revision["id"]}
        exported = {asset["kind"]: asset for asset in revision["files"]}
        evidence = self.archive.shipClassReportFile(target | {"fileId": exported["json"]["id"]})
        self.assertIn("Fixture Survey Drive", Path(evidence["path"]).read_text(encoding="utf-8"))
        self.assertTrue(Path(self.archive.shipClassReportFile(target | {"fileId": exported["pdf"]["id"]})["path"])
                        .read_bytes().startswith(b"%PDF"))
        with self.assertRaises(ArchiveError):
            self.archive.shipClassReportFile({"classId": 61, "fileId": exported["json"]["id"]})
        with closing(sqlite3.connect(self.source)) as db, db:
            db.execute("DELETE FROM FCT_ShipClass WHERE GameID = 8 AND RaceID = 123 AND ShipClassID = 63")
        self.archive.sync({})
        self.assertNotIn(63, [item["classId"] for item in self.archive.shipClasses({"showRemoved": True})["classes"]])
        self.assertFalse(self.archive.shipClassReport(target)["canGenerate"])
        renamed = self.archive.renameShipClassReport(request | {"title": "Historic design"})
        self.assertEqual(renamed["reports"][0]["title"], "Historic design")
        self.assertEqual(self.archive.deleteShipClassReport(request | {"confirmDeletion": True})["reports"], [])

    def test_class_role_choices_are_report_focus_instead_of_recorded_design(self):
        target = {"classId": 63}
        manifest = self.archive.shipClassReport(target)
        self.assertEqual([group["id"] for group in manifest["navalRoleGroups"]], ["military", "logistics", "science"])
        scene = [
            "The workshop borrowed a set of gloves before trying to reach the Fixture Survey Drive.",
            "The designer asked the people wearing the gloves to mark exactly where their wrists caught.",
            "On the next test the apprentice could reach the drive without handing the job back.",
        ]
        response = {"text": json.dumps({"account": ["The class records one campaign-designed engine."],
                                        "reconstruction": scene}), "model": "gpt-5-mini"}
        request = {"provider": "openai", "navalRoles": {"logistics": "jump-point-stabiliser"}}
        with patch("ship_class_reports.dossier.provider_model", return_value="gpt-5-mini"), \
                patch("ship_class_story._text_response", return_value=response) as service:
            [report] = self.archive.generateShipClassReport(target | request)["reports"]
        self.assertEqual(report["navalRoles"]["logistics"], "jump-point-stabiliser")
        focus_label = report["navalRoleLabels"]["logistics"]
        self.assertIn(focus_label, service.call_args.args[1])
        self.assertEqual([fitting["name"] for fitting in service.call_args.args[0]["fittedSystems"]], ["Fixture Survey Drive"])
        json_id = next(asset["id"] for asset in report["files"] if asset["kind"] == "json")
        exported = self.archive.shipClassReportFile(target | {"fileId": json_id})
        document = json.loads(Path(exported["path"]).read_text(encoding="utf-8"))
        self.assertEqual(document["navalRoleLabels"], {"logistics": focus_label})
        self.assertEqual([fitting["name"] for fitting in document["evidence"]["components"]], ["Fixture Survey Drive"])
        self.assertEqual(service.call_count, 1)
        self.assertEqual(document["provenance"]["fiction"]["method"], "openai")
        self.assertEqual(document["sections"][0]["paragraphs"], ["The class records one campaign-designed engine."])
        self.assertEqual(document["sections"][-1]["kind"], "fiction")
        self.assertEqual(document["sections"][-1]["paragraphs"], scene)


if __name__ == '__main__':
    unittest.main()
