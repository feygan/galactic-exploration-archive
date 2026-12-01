"""Verify calculated artwork, album ownership and the hosted artwork boundary."""

from io import BytesIO
from pathlib import Path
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
