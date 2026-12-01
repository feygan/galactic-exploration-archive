"""Scope offline terraforming and its optional reports to the active archive."""

import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from archive import Archive
from source import ArchiveError
from test_archive import make_game_file
from test_terraforming_story import PLAN


class TerraformingIntegrationTests(unittest.TestCase):
    def setUp(self):
        temporary = TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        folder = Path(temporary.name)
        self.source = folder / "fixture.db"
        make_game_file(self.source)
        self.original = self.source.read_bytes()
        self.archive = Archive(folder / "archive")
        self.archive.setup({"databasePath": str(self.source), "gameId": 8, "raceId": 123})
        self.request = {"bodyId": 100, "targetCost": 0, "targetHydro": 30}

    def test_calculator_projects_only_scoped_scenario_without_writing(self):
        before = self.archive.file.read_bytes()
        manifest = self.archive.terraforming({"bodyId": 100})
        self.assertEqual(manifest["body"]["bodyId"], 100)
        self.assertTrue(any(item["bodyId"] == 100 for item in manifest["bodies"]))
        with patch("terraforming_plan.plan", return_value=PLAN) as solver, patch("terraforming_story._text_response") as hosted:
            result = self.archive.calculateTerraforming(self.request | {"provider": "openai", "fiction": "ignored"})
        hosted.assert_not_called()
        self.assertEqual(result["scenario"], self.request)
        self.assertEqual(solver.call_args.args[2], self.request)
        self.assertEqual(self.archive.file.read_bytes(), before)
        self.assertEqual(self.source.read_bytes(), self.original)
        with self.assertRaises(ArchiveError):
            self.archive.calculateTerraforming(self.request | {"bodyId": 999_999})

    def test_offline_engineering_report_is_opt_in_and_editable(self):
        with patch("terraforming_plan.plan", return_value=PLAN) as solver, patch("terraforming_story._text_response") as hosted:
            with self.assertRaises(ArchiveError) as error:
                self.archive.createTerraformingReport(self.request | {"loreEnabled": "true", "provider": "openai"})
            self.assertEqual(error.exception.code, "input_invalid")
            solver.assert_not_called()
            result = self.archive.createTerraformingReport(self.request | {"loreEnabled": True, "voice": "scientist"})
        hosted.assert_not_called()
        scope = {"bodyId": result["bodyId"]}
        report_id = result["savedReportId"]
        report = next(item for item in self.archive.dossier(scope)["reports"] if item["id"] == report_id)
        self.assertEqual(report["provider"], "local")
        self.assertFalse(report["baselineAvailable"])
        file = next(item for item in report["files"] if item["kind"] == "json")
        document = json.loads(Path(self.archive.dossierFile(scope | {"fileId": file["id"]})["path"]).read_bytes())
        self.assertEqual(document["terraformingPlan"], PLAN)
        self.assertEqual(document["voice"], "scientist")
        self.assertEqual(sum(len(part["paragraphs"]) for part in document["sections"] if part["kind"] == "fiction"), 6)
        draft = self.archive.reportEditor(scope | {"reportKind": "survey", "reportId": report_id})["draft"]
        revised = self.archive.saveManualReport(scope | draft | {
            "reportKind": "survey", "sourceReportId": report_id, "title": "Edited engineering plan",
        })
        self.assertNotEqual(revised["savedReportId"], report_id)
        self.assertIn(report_id, {item["id"] for item in revised["reports"]})
        self.assertEqual(self.source.read_bytes(), self.original)
