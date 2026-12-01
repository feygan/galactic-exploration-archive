"""Verify calculated artwork, album ownership and the hosted artwork boundary."""

from contextlib import closing
from io import BytesIO
import json
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from PIL import Image

from archive import Archive
import franchise_styles
from source import ArchiveError
from test_archive import make_game_file


class TerraformingArtworkTest(unittest.TestCase):
    def setUp(self):
        temporary = TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        workspace = Path(temporary.name)
        self.source = workspace / "fixture.db"
        make_game_file(self.source)
        with closing(sqlite3.connect(self.source)) as game:
            game.executescript("""
                CREATE TABLE FCT_Star (GameID, SystemID, StarID, ComponentNumber, Luminosity);
                INSERT INTO FCT_Star VALUES (8, 1, 501, 1, 1.0);
                ALTER TABLE FCT_SystemBody ADD COLUMN StarID INTEGER;
                UPDATE FCT_SystemBody SET StarID = 501 WHERE SystemID = 1;
            """)
        self.save_bytes = self.source.read_bytes()
        self.archive = Archive(workspace / "archive")
        self.archive.setup({"databasePath": str(self.source), "gameId": 8, "raceId": 123})
        with self.archive.connect(write=True) as conn:
            revision, record = self.archive.read_record(conn)
            record["campaign"]["terraforming"] = {"available": True}
            self.archive.save_record(conn, revision, record)
        self.scenario = {"bodyId": 100, "targetCost": 0, "targetHydro": 35, "atmospherePreference": "preserve-native"}
        self.target = {"targetKind": "terraforming", "targetId": 100, "scenario": self.scenario}
        self.estimate = {
            "bodyId": 100, "bodyName": "Fixture world", "gameDate": "2050-01-01", "scenario": self.scenario,
            "plan": {
                "status": "ready", "reached": True,
                "current": {"temperatureC": -60, "hydroPercent": 7, "hydrosphereType": "Ice sheet",
                            "atmosphereAtm": 0.1, "colonyCost": 3, "gases": []},
                "projected": {"temperatureC": 11, "hydroPercent": 35, "hydrosphereType": "Liquid",
                              "atmosphereAtm": 1, "colonyCost": 0, "gases": []},
            },
        }
        self.picture = workspace / "survey-reference.png"
        png = BytesIO()
        Image.new("RGB", (8, 4), "#3c556d").save(png, format="PNG")
        self.picture.write_bytes(png.getvalue())

    def test_prompt_recalculates_the_scoped_plan_without_a_provider_call(self):
        album = self.archive.recordArtwork(self.target)
        self.assertTrue(album["canPrepareArtwork"])
        self.assertEqual(album["visualStyles"], franchise_styles.manifest("colony")["visualStyles"])
        self.assertIn("matched-comparison", {entry["id"] for entry in album["styles"]})
        self.assertIn("aether-engineering", {entry["id"] for entry in album["themes"]})
        with patch("terraforming.calculate", return_value=self.estimate) as calculate, \
                patch("ai_provider.generate_artwork") as provider:
            brief = self.archive.recordArtworkPrompt(self.target | {
                "visualStyle": "space-1999", "style": "matched-comparison", "theme": "aether-engineering",
            })
            calculate.assert_called_once()
            self.assertEqual(calculate.call_args.args[1], self.scenario)
            provider.assert_not_called()
        prompt = brief["prompt"]
        self.assertIn("Visual style: Space: 1999", prompt)
        self.assertIn("same viewpoint", prompt)
        self.assertIn("Trans-Newtonian engineering", prompt)
        self.assertIn('"temperatureC": -60', prompt)
        self.assertIn('"surface water coverage (%)": 35', prompt)
        self.assertIn('"hydrosphere phase": "Liquid"', prompt)
        self.assertIn('"targets reached by this forecast": true', prompt)
        self.assertNotIn(str(self.source), prompt)
        self.assertLessEqual(len(prompt), 4000)
        mismatched = self.target | {"scenario": self.scenario | {"bodyId": 101}}
        self.assertFalse(self.archive.recordArtwork(mismatched)["canPrepareArtwork"])
        with self.assertRaises(ArchiveError) as error:
            self.archive.recordArtworkPrompt(mismatched)
        self.assertEqual(error.exception.code, "plan_unavailable")

    def test_generation_saves_choices_and_same_world_reference(self):
        world_gallery = self.archive.importArtwork({"bodyId": 100, "filePath": str(self.picture)})
        reference = world_gallery["artwork"][0]
        other_gallery = self.archive.importArtwork({"bodyId": 101, "filePath": str(self.picture)})
        self.assertNotEqual(reference["id"], other_gallery["artwork"][0]["id"])
        response = {"image_bytes": self.picture.read_bytes(), "provider": "openai", "model": "test-image"}
        with patch("terraforming.calculate", return_value=self.estimate), \
                patch("dossier.provider_model", return_value="test-image"), \
                patch("ai_provider.generate_artwork", return_value=response) as provider:
            album = self.archive.generateRecordArtwork(self.target | {
                "visualStyle": "the-expanse", "style": "terraforming-works",
                "theme": "working-frontier", "prompt": "Use a view from a low gantry.",
            })
            self.assertIn("Use a view from a low gantry.", provider.call_args.args[0])
            self.assertIn("Apply projected atmosphere and water changes", provider.call_args.args[0])
            self.assertEqual(provider.call_args.kwargs["references"], ((self.picture.read_bytes(), "image/png"),))
        [saved] = album["artwork"]
        self.assertEqual(saved["settings"]["terraformingScenario"], self.scenario)
        self.assertEqual(saved["settings"]["terraformingGameDate"], album["gameDate"])
        self.assertEqual(saved["settings"]["bodyArtworkReference"]["artworkId"], reference["id"])
        self.assertEqual(saved["settings"]["visualStyleLabel"], "The Expanse")
        self.assertEqual(saved["settings"]["themeLabel"], "Working frontier")
        self.assertEqual(saved["settings"]["styleLabel"], "Terraforming works")
        file = self.archive.recordArtworkFile(self.target | {"fileId": saved["id"]})
        self.assertEqual(Path(file["path"]).read_bytes(), self.picture.read_bytes())
        with self.assertRaises(ArchiveError) as cross_body:
            self.archive.recordArtworkFile(self.target | {"targetId": 101, "fileId": saved["id"]})
        self.assertEqual(cross_body.exception.code, "file_unavailable")
        renamed = self.archive.renameRecordArtwork(self.target | {"fileId": saved["id"], "title": "First thaw"})
        self.assertEqual(renamed["artwork"][0]["title"], "First thaw")
        removed = self.archive.deleteRecordArtwork(self.target | {"fileId": saved["id"], "confirm": True})
        self.assertEqual(removed["artwork"], [])
        self.assertEqual(self.source.read_bytes(), self.save_bytes)

    def test_dossier_retains_the_temperature_and_orbital_basis_of_artwork(self):
        scenario = self.scenario | {"targetTemperatureC": 12, "orbitMode": "apoapsis"}
        orbital_target = self.target | {"scenario": scenario}
        album = self.archive.importRecordArtwork(orbital_target | {"filePath": str(self.picture)})
        [archived] = album["artwork"]
        self.assertEqual(archived["settings"]["terraformingScenario"], scenario)
        self.assertEqual(archived["settings"]["terraformingOrbit"]["label"], "Farthest point")
        orbit = {"mode": "apoapsis", "label": "Farthest point", "selectedPosition": "Apoapsis", "distanceAu": 1.47}
        preview = self.estimate | {"scenario": scenario, "plan": self.estimate["plan"] | {"orbit": orbit}}
        reply = {"image_bytes": self.picture.read_bytes(), "provider": "openai", "model": "test-image"}
        with patch("terraforming.calculate", return_value=preview), \
                patch("dossier.provider_model", return_value="test-image"), \
                patch("ai_provider.generate_artwork", return_value=reply) as provider:
            prompt = self.archive.recordArtworkPrompt(orbital_target)["prompt"]
            updated = self.archive.generateRecordArtwork(orbital_target | {"confirmRegeneration": True, "prompt": prompt})
            self.assertIn('"selectedPosition": "Apoapsis"', provider.call_args.args[0])
        generated = next(item for item in updated["artwork"] if item["id"] != archived["id"])
        self.assertEqual(generated["settings"]["terraformingOrbit"], orbit)
        dossier_art = {item["id"]: item for item in self.archive.dossier({"bodyId": 100})["artwork"]}
        self.assertEqual(dossier_art[generated["id"]]["settings"]["terraformingScenario"], scenario)

    def test_dossier_keeps_each_plan_image_and_its_shared_artwork_controls(self):
        body = {"bodyId": 100}
        [survey] = self.archive.importArtwork(body | {"filePath": str(self.picture)})["artwork"]
        [first] = self.archive.importRecordArtwork(self.target | {"filePath": str(self.picture)})["artwork"]
        next_target = self.target | {"scenario": self.scenario | {"targetHydro": 65}}
        next_album = self.archive.importRecordArtwork(next_target | {"filePath": str(self.picture)})
        second = next(row for row in next_album["artwork"] if row["id"] != first["id"])
        self.archive.sync({})
        manifest = self.archive.dossier(body)
        images = {item["id"]: item for item in manifest["artwork"]}
        self.assertEqual(set(images), {first["id"], second["id"], survey["id"]})
        self.assertNotIn("sourceKind", images[survey["id"]])
        for image, water in ((first, 35), (second, 65)):
            archived = images[image["id"]]
            self.assertEqual(archived["sourceKind"], "terraforming")
            self.assertEqual(archived["settings"]["terraformingGameDate"], next_album["gameDate"])
            self.assertEqual(archived["settings"]["terraformingScenario"]["targetHydro"], water)
        self.assertEqual(self.archive.dossier({"bodyId": 101})["artwork"], [])

        file = {"fileId": first["id"]}
        with self.assertRaises(ArchiveError) as cross_body:
            self.archive.dossierFile(file | {"bodyId": 101})
        self.assertEqual(cross_body.exception.code, "file_unavailable")
        self.assertEqual(Path(self.archive.dossierFile(body | file)["path"]).read_bytes(), self.picture.read_bytes())
        self.archive.renameArtwork(body | file | {"title": "First plan"})
        archived_gallery = self.archive.recordArtwork({"targetKind": "terraforming", "targetId": 100})
        self.assertFalse(archived_gallery["canPrepareArtwork"])
        self.assertEqual(next(item["title"] for item in archived_gallery["artwork"] if item["id"] == first["id"]),
                         "First plan")

        report = self.archive.generateDossier(body | {"artworkId": first["id"]})["reports"][0]
        json_id = next(item["id"] for item in report["files"] if item["kind"] == "json")
        report_file = self.archive.dossierFile(body | {"fileId": json_id})
        document = json.loads(Path(report_file["path"]).read_bytes())
        self.assertEqual(document["artworkId"], first["id"])
        self.assertEqual(document["artworkScope"], "terraforming")

        remaining = self.archive.deleteArtwork(body | file | {"confirm": True})
        self.assertEqual({item["id"] for item in remaining["artwork"]}, {survey["id"], second["id"]})
        self.assertEqual([item["id"] for item in self.archive.recordArtwork(self.target)["artwork"]], [second["id"]])
        self.assertEqual(self.source.read_bytes(), self.save_bytes)
