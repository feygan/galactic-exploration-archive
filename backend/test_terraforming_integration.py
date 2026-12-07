"""Scope offline terraforming and its optional reports to the active archive."""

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
from test_terraforming_data import add_terraforming_fixture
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
        scenario = self.request | {"targetTemperatureC": 16, "orbitMode": "midpoint", "loreEnabled": False,
                                   "constructionTurnDays": 30, "operatingColonyId": 42}
        with patch("terraforming_plan.plan", return_value=PLAN) as solver, patch("terraforming_story._text_response") as hosted:
            result = self.archive.calculateTerraforming(scenario | {"provider": "openai", "fiction": "ignored"})
        hosted.assert_not_called()
        self.assertEqual(result["scenario"], scenario)
        self.assertEqual(solver.call_args.args[2], scenario)
        self.assertEqual(self.archive.file.read_bytes(), before)
        self.assertEqual(self.source.read_bytes(), self.original)
        with self.assertRaises(ArchiveError):
            self.archive.calculateTerraforming(self.request | {"bodyId": 999_999})

    def test_body_choices_keep_current_costs_and_uninhabitable_status(self):
        add_terraforming_fixture(self.source)
        with closing(sqlite3.connect(self.source)) as db, db:
            db.executescript("""
                ALTER TABLE FCT_SystemBody ADD COLUMN BodyTypeID INTEGER;
                ALTER TABLE FCT_SystemBody ADD COLUMN Gravity REAL;
                ALTER TABLE FCT_SystemBody ADD COLUMN HydroExt REAL;
                ALTER TABLE FCT_SystemBody ADD COLUMN Radius REAL;
                UPDATE FCT_Species SET GravDev = 0.8 WHERE GameID = 8 AND SpeciesID = 2;
                UPDATE FCT_Population SET LastColonyCost = 1.7
                    WHERE GameID = 8 AND RaceID = 123 AND PopulationID = 11;
                UPDATE FCT_Population SET SystemBodyID = 105, SpeciesID = 2, LastColonyCost = -1
                    WHERE GameID = 8 AND RaceID = 123 AND PopulationID = 12;
                UPDATE FCT_SystemBody SET Gravity = 1, BodyTypeId = 2, HydroExt = 40, Radius = 6370,
                    AtmosPress = 0.8, SurfaceTemp = 287 WHERE SystemBodyID = 100;
                UPDATE FCT_SystemBody SET Gravity = 1, BodyTypeId = 8, HydroExt = 10, Radius = 1700,
                    AtmosPress = 0.8, SurfaceTemp = 287, BaseTemp = 265 WHERE SystemBodyID = 101;
                INSERT INTO FCT_SystemBody (GameID, SystemID, SystemBodyID, BodyClass, BodyTypeID, Gravity,
                    HydroExt, AtmosPress, SurfaceTemp, BaseTemp, Radius, FixedBody)
                    VALUES (8, 1, 103, 1, 4, NULL, NULL, NULL, NULL, NULL, NULL, 0),
                           (8, 1, 104, 1, 2, NULL, NULL, NULL, NULL, NULL, NULL, 0),
                           (8, 1, 105, 3, 1, 0.02, 5, 0.8, 287, 265, 80, 0),
                           (8, 1, 106, 1, 2, 0.15, 0, 0.8, 287, 265, 300, 0),
                           (8, 1, 107, 1, 2, 1, 70, 20, 287, 265, 1000, 0),
                           (8, 1, 108, 1, 2, 2, 70, 0.8, 287, 265, 1100, 0),
                           (8, 1, 109, 1, 2, 1, 70, 0.8, 287, 265, 1100, 1),
                           (8, 1, 110, 1, 5, NULL, NULL, NULL, NULL, NULL, NULL, 0);
                INSERT INTO DIM_Gases (GasID, Name, Symbol) VALUES (7, 'Nitrogen', 'N2');
                INSERT INTO FCT_AtmosphericGas VALUES (8, 100, 10, 0.2, 25, 0), (8, 100, 7, 0.6, 75, 0),
                    (8, 101, 10, 0.2, 25, 0), (8, 101, 7, 0.6, 75, 0),
                    (8, 105, 10, 0.2, 25, 0), (8, 105, 7, 0.6, 75, 0),
                    (8, 106, 10, 0.2, 25, 0), (8, 106, 7, 0.6, 75, 0),
                    (8, 107, 10, 0.2, 1, 0), (8, 107, 7, 19.8, 99, 0);
            """)
        source_bytes = self.source.read_bytes()
        self.archive.sync({})
        result = self.archive.terraforming({"bodyId": 105})
        bodies = {row["bodyId"]: row for row in result["bodies"]}
        expected_costs = {100: 0, 101: 0.8, 105: 1.2, 106: 1.6, 107: 4}
        for body_id, cost in expected_costs.items():
            self.assertEqual(bodies[body_id]["colonyCost"], cost)
            self.assertEqual(bodies[body_id]["colonyCostStatus"], "estimated")
        self.assertIsNone(bodies[104]["colonyCost"])
        self.assertEqual(bodies[104]["colonyCostStatus"], "unavailable")
        self.assertEqual(bodies[100]["recordedColonyCost"], 1.7)
        warmed = self.archive.terraforming({"bodyId": 100})["body"]
        self.assertEqual(warmed["colonyCost"], 0)
        self.assertEqual(warmed["recordedColonyCost"], 1.7)
        self.assertEqual(result["body"]["colonyCostStatus"], "estimated")
        self.assertEqual(result["body"]["colonyCost"], 1.2)
        self.assertEqual(result["body"]["colonyCostSuffix"], "LG")
        self.assertEqual(bodies[106]["colonyCostSuffix"], "LGR")
        self.assertTrue(bodies[106]["terraformable"])
        self.assertFalse(result["body"]["terraformable"])
        self.assertIn("below 0.1 g", result["body"]["terraformingReason"])
        uninhabitable = [row for row in bodies.values() if row["colonyCostStatus"] == "not-colonisable"]
        self.assertEqual({row["bodyId"] for row in uninhabitable}, {103, 108, 109, 110})
        self.assertTrue(all(row["colonyCostReason"] for row in uninhabitable))
        self.assertEqual(self.source.read_bytes(), source_bytes)

    def test_current_cost_falls_back_to_saved_colony_cost_with_incomplete_body_data(self):
        add_terraforming_fixture(self.source)
        self.archive.sync({})
        result = self.archive.terraforming({"bodyId": 100})
        for body in (result["body"], next(row for row in result["bodies"] if row["bodyId"] == 100)):
            self.assertEqual(body["colonyCost"], 2)
            self.assertEqual(body["recordedColonyCost"], 2)
            self.assertEqual(body["colonyCostStatus"], "known")

    def test_offline_engineering_report_is_opt_in_and_editable(self):
        with patch("terraforming_plan.plan", return_value=PLAN) as solver, patch("terraforming_story._text_response") as hosted:
            with self.assertRaises(ArchiveError) as error:
                self.archive.createTerraformingReport(self.request | {"loreEnabled": "true", "provider": "openai"})
            self.assertEqual(error.exception.code, "input_invalid")
            solver.assert_not_called()
            scenario = self.request | {"loreEnabled": True, "constructionTurnDays": 30, "operatingColonyId": 42}
            result = self.archive.createTerraformingReport(scenario | {"voice": "scientist"})
        hosted.assert_not_called()
        scope = {"bodyId": result["bodyId"]}
        report_id = result["savedReportId"]
        report = next(item for item in self.archive.dossier(scope)["reports"] if item["id"] == report_id)
        self.assertEqual(report["provider"], "local")
        self.assertFalse(report["baselineAvailable"])
        file = next(item for item in report["files"] if item["kind"] == "json")
        document = json.loads(Path(self.archive.dossierFile(scope | {"fileId": file["id"]})["path"]).read_bytes())
        self.assertEqual(document["terraformingPlan"], PLAN)
        self.assertEqual(document["terraformingScenario"], scenario)
        self.assertEqual(document["voice"], "scientist")
        scene = [part for part in document["sections"] if part["kind"] == "fiction"]
        self.assertEqual(scene, document["sections"][-1:])
        self.assertEqual(scene[0]["title"], "Dramatised reconstruction")
        self.assertIn("water", " ".join(scene[0]["paragraphs"]).lower())
        draft = self.archive.reportEditor(scope | {"reportKind": "survey", "reportId": report_id})["draft"]
        revised = self.archive.saveManualReport(scope | draft | {
            "reportKind": "survey", "sourceReportId": report_id, "title": "Edited engineering plan",
        })
        self.assertNotEqual(revised["savedReportId"], report_id)
        self.assertIn(report_id, {item["id"] for item in revised["reports"]})
        self.assertEqual(self.source.read_bytes(), self.original)
