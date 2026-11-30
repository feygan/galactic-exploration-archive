"""Fleet and subfleet artwork lifecycle, scope and report evidence."""

from base64 import b64encode
from contextlib import closing
from email import policy
from email.parser import BytesParser
from io import BytesIO
import json
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock, patch

from archive import Archive
from franchise_styles import ship_geometry
from source import ArchiveError
from test_ai_provider import FakeTransport
from test_archive import make_game_file
from test_naval import add_naval_fixture


class FleetArtworkTest(unittest.TestCase):
    def setUp(self):
        try:
            from PIL import Image
        except ImportError:
            self.skipTest("Artwork runtime dependency unavailable")
        scratch = TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        folder = Path(scratch.name)
        self.source = folder / "source.db"
        make_game_file(self.source)
        add_naval_fixture(self.source)
        self.archive = Archive(folder / "archive")
        self.archive.setup({"databasePath": str(self.source), "gameId": 8, "raceId": 123})
        self.fleet = {"targetKind": "fleet", "targetId": "fleet:41"}
        self.subfleet = {"targetKind": "fleet", "targetId": "subfleet:41"}
        image = BytesIO()
        Image.new("RGB", (11, 7), "#466580").save(image, format="PNG")
        self.illustration = folder / "sky.png"
        self.illustration.write_bytes(image.getvalue())

    def test_fleet_artwork_management_keeps_fleet_and_subfleet_separate(self):
        save = self.source.read_bytes()
        with patch("ai_provider.generate_artwork") as provider:
            gallery = self.archive.importRecordArtwork(self.fleet | {"filePath": str(self.illustration)})
            provider.assert_not_called()
        [image] = gallery["artwork"]
        self.assertEqual(gallery["targetId"], "fleet:41")
        self.assertEqual(gallery["defaultStyle"], "fleet-formation")
        self.assertEqual(self.archive.recordArtwork(self.subfleet)["artwork"], [])
        file = {"fileId": image["id"]}
        path = self.archive.recordArtworkFile(self.fleet | file)["path"]
        self.assertEqual(Path(path).read_bytes(), self.illustration.read_bytes())
        for operation in (self.archive.recordArtworkFile, self.archive.renameRecordArtwork, self.archive.deleteRecordArtwork):
            with self.assertRaises(ArchiveError) as failure:
                operation(self.subfleet | file | {"title": "Crossed scope", "confirm": True})
            self.assertEqual(failure.exception.code, "file_unavailable")
        renamed = self.archive.renameRecordArtwork(self.fleet | file | {"title": "Survey assembly"})
        self.assertEqual(renamed["artwork"][0]["name"], "Survey assembly.png")
        self.assertEqual(self.archive.deleteRecordArtwork(self.fleet | file | {"confirm": True})["artwork"], [])
        self.assertEqual(self.source.read_bytes(), save)

    def test_revision_artwork_keeps_verified_roster_and_orders_after_sync(self):
        fleet_id = {"fleetId": self.fleet["targetId"]}
        old_report = self.archive.generateFleetReport(fleet_id)["reports"][0]
        subfleet_report = self.archive.generateFleetReport({"fleetId": self.subfleet["targetId"]})["reports"][0]
        request = self.fleet | {"sourceReportId": old_report["id"], "style": "long-lens-record", "theme": "frontier-patrol"}
        initial = self.archive.recordArtworkPrompt(request)["prompt"]
        self.assertIn("Fixture Pathfinder class", initial)
        self.assertIn("Standard Transit", initial)
        self.assertIn("Geological Survey", initial)
        self.assertIn("compressed-perspective", initial)
        self.assertIn("rugged visual texture", initial)
        self.assertNotIn("NPC Ship", initial)
        with self.assertRaises(ArchiveError) as failure:
            self.archive.recordArtworkPrompt(request | {"sourceReportId": subfleet_report["id"]})
        self.assertEqual(failure.exception.code, "report_unavailable")

        with closing(sqlite3.connect(self.source)) as db:
            db.executescript("DELETE FROM FCT_MoveOrders WHERE MoveOrderID = 72; DELETE FROM FCT_Fleet WHERE FleetID = 41")
        self.archive.sync({})
        self.assertEqual(self.archive.recordArtwork(request)["sourceReport"]["id"], old_report["id"])
        self.assertEqual(self.archive.recordArtworkPrompt(request)["prompt"], initial)
        provider_response = {"image_bytes": self.illustration.read_bytes(), "provider": "openai", "model": "fixture-image"}
        with patch("dossier.provider_model", return_value="fixture-image"), patch(
            "ai_provider.generate_artwork", return_value=provider_response,
        ) as provider:
            direction = "Use low sidelight for the formation."
            result = self.archive.generateRecordArtwork(request | {"prompt": direction})
            self.assertIn(initial, provider.call_args.args[0])
            self.assertIn(direction, provider.call_args.args[0])
        self.assertEqual(result["artwork"][0]["settings"]["sourceReportId"], old_report["id"])
        self.assertEqual(result["artwork"][0]["settings"]["theme"], "frontier-patrol")

    def test_artwork_remains_manageable_after_absent_fleets_last_report_is_removed(self):
        fleet_id = {"fleetId": self.fleet["targetId"]}
        [report] = self.archive.generateFleetReport(fleet_id)["reports"]
        [image] = self.archive.importRecordArtwork(self.fleet | {"filePath": str(self.illustration)})["artwork"]
        with closing(sqlite3.connect(self.source)) as db:
            db.executescript("DELETE FROM FCT_Fleet WHERE FleetID = 41")
        self.archive.sync({})
        self.archive.deleteFleetReport(fleet_id | {"reportId": report["id"], "confirmDeletion": True})
        album = self.archive.recordArtwork(self.fleet)
        self.assertEqual(album["title"], "Fixture Survey Fleet")
        self.assertFalse(album["canPrepareArtwork"])
        self.assertFalse(album["currentSnapshot"])
        with self.assertRaises(ArchiveError) as failure:
            self.archive.recordArtworkPrompt(self.fleet)
        self.assertEqual(failure.exception.code, "report_unavailable")

        artwork_file = self.fleet | {"fileId": image["id"]}
        updated = self.archive.renameRecordArtwork(artwork_file | {"title": "Archived assembly"})["artwork"]
        self.assertEqual(updated[0]["name"], "Archived assembly.png")
        self.assertEqual(self.archive.deleteRecordArtwork(artwork_file | {"confirm": True})["artwork"], [])

    def test_class_references_send_the_exact_selected_images_in_order(self):
        from PIL import Image

        with closing(sqlite3.connect(self.source)) as db:
            db.executescript("""
                INSERT INTO FCT_HullDescription VALUES (2, 'Freighter', 'FT');
                INSERT INTO FCT_ShipClass (GameID, RaceID, ShipClassID, ClassName, HullDescriptionID) VALUES
                    (8, 123, 65, 'Fixture Pathfinder class', 1), (8, 123, 66, 'Fixture Freight class', 2);
                UPDATE FCT_Ship SET ShipClassID = 65 WHERE ShipID = 32;
                INSERT INTO FCT_Ship (GameID, RaceID, ShipID, ShipName, FleetID, ShipClassID) VALUES
                    (8, 123, 38, 'Same Class Another Fleet', 42, 61), (8, 123, 39, 'Unillustrated Hull', 41, 66);
            """)
        self.archive.sync({})
        images = {}
        for ship_id, filename, colour in ((31, "pathfinder", "#ac2200"), (38, "sister", "#0033ae"), (32, "refit", "#00bb30")):
            path = self.illustration.with_name(filename + ".png")
            Image.new("RGB", (11, 7), colour).save(path)
            album = self.archive.importRecordArtwork({"targetKind": "ship", "targetId": ship_id, "filePath": str(path)})
            images[ship_id] = (album["artwork"][0]["id"], path.read_bytes())
        saved = self.archive.generateFleetReport({"fleetId": "fleet:41"})["reports"][0]
        request = self.fleet | {"sourceReportId": saved["id"], "referenceArtworkIds": {"61": images[31][0]},
                                "visualStyle": "star-trek"}
        album = self.archive.recordArtwork(request)
        self.assertEqual(album["classReferencesSourceReportId"], saved["id"])
        by_class = {row["classId"]: row for row in album["classReferences"]}
        self.assertEqual(by_class[61]["className"], by_class[65]["className"])
        self.assertEqual({row["shipId"] for row in by_class[61]["candidates"]}, {31, 38})
        self.assertEqual(by_class[61]["artworkId"], images[31][0])
        self.assertEqual(by_class[65]["artworkId"], images[32][0])
        self.assertIsNone(by_class[66]["artworkId"])
        with self.assertRaisesRegex(ArchiveError, "exact class"):
            self.archive.recordArtworkPrompt(request | {"referenceArtworkIds": {"61": images[32][0]}})
        prepared = self.archive.recordArtworkPrompt(request)["prompt"]
        self.assertIn(ship_geometry("star-trek"), prepared)
        self.assertIn("Design hulls only for classes without input images", prepared)
        self.assertIn("cargo volume", prepared)
        self.assertNotIn("sensor forebody", prepared)
        self.assertLessEqual(len(prepared), 4000)

        transport = FakeTransport({"data": [{"b64_json": b64encode(self.illustration.read_bytes()).decode("ascii")}]})
        with patch("dossier.provider_model", return_value="gpt-image-1.5"), patch("ai_provider._api_key", return_value="fixture"), patch(
            "ai_provider.build_opener", return_value=Mock(open=transport),
        ):
            created = self.archive.generateRecordArtwork(request | {"prompt": "Show the formation above the moon."})
        [(http_request, _timeout)] = transport.calls
        self.assertTrue(http_request.full_url.endswith("/images/edits"))
        payload = BytesParser(policy=policy.default).parsebytes(
            f"Content-Type: {http_request.get_header('Content-type')}\r\n\r\n".encode("ascii") + http_request.data,
        )
        parts = list(payload.iter_parts())
        files = [part for part in parts if part.get_param("name", header="Content-Disposition") == "image[]"]
        values = {part.get_param("name", header="Content-Disposition"): part.get_payload(decode=True)
                  for part in parts if part not in files}
        references = created["artwork"][0]["settings"]["classReferences"]
        order = sorted((row for row in references if row["artworkId"]), key=lambda row: row["inputImage"])
        self.assertEqual([file.get_payload(decode=True) for file in files], [images[row["shipId"]][1] for row in order])
        self.assertEqual(values["input_fidelity"], b"high")
        self.assertIn(b'"class":"Fixture Freight class","vessels":1,"input image":null', values["prompt"])
        mapping = f'"class":"Fixture Pathfinder class","vessels":1,"input image":{by_class[61]["inputImage"]},"class ID":61'
        self.assertIn(mapping.encode("ascii"), values["prompt"])
        self.assertIn(b"takes precedence over any request to redesign a hull", values["prompt"])
        self.assertIn(prepared.encode("utf-8"), values["prompt"])

    def test_legacy_reference_requires_matching_hull_and_unambiguous_class(self):
        [image] = self.archive.importRecordArtwork({"targetKind": "ship", "targetId": 31,
                                                    "filePath": str(self.illustration)})["artwork"]
        with self.archive.connect(write=True) as db:
            row = db.execute("SELECT details FROM record_artwork WHERE id = ?", (image["id"],)).fetchone()
            details = json.loads(row["details"])
            details["shipArtworkTarget"].pop("classId")
            db.execute("UPDATE record_artwork SET details = ? WHERE id = ?", (json.dumps(details), image["id"]))
        [reference] = self.archive.recordArtwork(self.fleet)["classReferences"]
        self.assertEqual(reference["artworkId"], image["id"])
        self.assertTrue(reference["legacy"])
        prepared = self.archive.recordArtworkPrompt(self.fleet | {"visualStyle": "star-trek"})["prompt"]
        self.assertNotIn(ship_geometry("star-trek"), prepared)
        self.assertNotIn("new hull concepts", prepared)
        with closing(sqlite3.connect(self.source)) as db:
            db.executescript("""
                INSERT INTO FCT_ShipClass (GameID, RaceID, ShipClassID, ClassName) VALUES
                    (8, 123, 65, 'Fixture Pathfinder class');
                UPDATE FCT_Ship SET ShipClassID = 65 WHERE ShipID = 32;
            """)
        self.archive.sync({})
        self.assertTrue(all(row["artworkId"] is None for row in self.archive.recordArtwork(self.fleet)["classReferences"]))
