"""Forecast a hypothetical ground workforce without altering recorded colony capacity."""

from contextlib import closing
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
import unittest

from archive import Archive
from source import ArchiveError
from terraforming_plan import capacity, plan
from test_archive import make_game_file
from test_terraforming_data import add_terraforming_fixture
from test_terraforming_plan import SECONDS_PER_YEAR, snapshot, world


class PlannedGroundFacilitiesTests(unittest.TestCase):
    def test_imported_output_uses_standard_facilities_and_preserves_saved_equipment(self):
        with TemporaryDirectory() as folder:
            source = Path(folder) / "AuroraDB.db"
            make_game_file(source)
            add_terraforming_fixture(source)
            with closing(sqlite3.connect(source)) as db, db:
                db.executescript("""
                    ALTER TABLE FCT_SystemBody ADD COLUMN Radius REAL;
                    ALTER TABLE FCT_SystemBody ADD COLUMN Gravity REAL;
                    ALTER TABLE FCT_SystemBody ADD COLUMN HydroExt REAL;
                    UPDATE FCT_SystemBody SET Radius=6378, Gravity=1, HydroExt=30 WHERE SystemBodyID=100;
                    UPDATE FCT_Population SET Efficiency=0 WHERE PopulationID=11;
                """)
            original = source.read_bytes()
            archive = Archive(Path(folder) / "archive")
            archive.setup({"databasePath": str(source), "gameId": 8, "raceId": 123})
            saved = archive.terraforming({"bodyId": 100})["capacity"]
            self.assertEqual(saved["groundEffectiveUnits"], 0)
            result = archive.calculateTerraforming({"bodyId": 100, "plannedGroundFacilities": 20})
            self.assertEqual(result["scenario"]["plannedGroundFacilities"], 20)
            forecast = result["plan"]["capacity"]
            self.assertAlmostEqual(forecast["groundEffectiveUnits"], 20 * 1.5 * 1.25 * 1.05 * 0.5 * 0.8 * 0.75)
            self.assertFalse(forecast["groundEstimate"])
            self.assertEqual(forecast["orbitalRateAtmPerYear"], saved["orbitalRateAtmPerYear"])
            self.assertEqual(forecast["colonies"], saved["colonies"])
            self.assertEqual(forecast["syncedRateAtmPerYear"], saved["rate"])
            self.assertEqual(archive.terraforming({"bodyId": 100})["capacity"], saved)
            self.assertEqual(source.read_bytes(), original)

    def test_zero_replaces_only_the_operating_colonys_ground_output(self):
        data = snapshot()
        data["colonies"]["32"] = data["colonies"]["31"] | {
            "colonyId": 32, "groundEffectiveUnits": 50, "orbitalEffectiveUnits": 9, "orbitalUnits": 9,
        }
        selected = {"operatingColonyId": 32}
        recorded = capacity(world(), data, selected)
        forecast = capacity(world(), data, selected | {"plannedGroundFacilities": 0})
        self.assertEqual(forecast["groundEffectiveUnits"], 0)
        self.assertEqual(forecast["orbitalEffectiveUnits"], 9)
        self.assertEqual(forecast["rate"], recorded["orbitalRateAtmPerYear"])
        self.assertEqual(forecast["colonies"], recorded["colonies"])

    def test_uncolonised_body_scales_rates_and_fleet_alarms(self):
        data = snapshot() | {"colonies": {}, "standardGroundFacilityWeight": 1, "sectorGovernorModifiers": {"7": 1.1}}
        body = world() | {"systemId": 7, "radiationLevel": 5000}
        self.assertEqual(plan(body, data, {})["capacity"]["rate"], 0)
        slow, fast = [plan(body, data, {"plannedGroundFacilities": count, "loreEnabled": True})
                      for count in (100, 250)]
        for forecast, units in ((slow, 55), (fast, 137.5)):
            self.assertTrue(forecast["reached"])
            value = forecast["capacity"]
            self.assertTrue(value["groundEstimate"])
            self.assertAlmostEqual(value["groundEffectiveUnits"], units)
            self.assertEqual(value["syncedRateAtmPerYear"], 0)
            self.assertTrue(any("future colony" in note for note in value["planningAssumptions"]))
            water = next(step for step in forecast["steps"] if step.get("fleetMessage"))
            self.assertAlmostEqual(water["fleetMessage"]["delaySeconds"],
                                   water["waterTransferAtm"] * SECONDS_PER_YEAR / value["rate"], delta=8)
        self.assertLess(fast["years"], slow["years"])

    def test_missing_weight_and_modifiers_blank_and_invalid(self):
        data = snapshot()
        for empty in ("", None):
            self.assertEqual(plan(world(), data, {"plannedGroundFacilities": empty}), plan(world(), data, {}))
        for invalid in (-1, 0.5, True, "4", 2**53, float("nan")):
            with self.subTest(invalid=invalid), self.assertRaises(ArchiveError):
                plan(world(), data, {"plannedGroundFacilities": invalid})
        estimate = plan(world(), data, {"plannedGroundFacilities": 25})["capacity"]
        self.assertTrue(estimate["groundEstimate"])
        self.assertTrue(any("one terraforming unit" in note for note in estimate["planningAssumptions"]))
        self.assertTrue(any("radiation" in note for note in estimate["planningAssumptions"]))

    def test_zero_output_recovery_is_possible_for_the_current_site(self):
        data = snapshot()
        data["colonies"]["31"].update(orbitalUnits=0, orbitalEffectiveUnits=0)
        terrain = plan(world(), data, {"plannedGroundFacilities": 0})["terrain"]
        self.assertIn("clear", terrain["action"].lower())
        self.assertIn("Planned ground facilities", terrain["action"])
        future = snapshot() | {"colonies": {}}
        self.assertIn("Planned ground facilities", plan(world(), future, {})["terrain"]["action"])
        blocked = plan(world() | {"radiationLevel": 10000}, future, {"plannedGroundFacilities": 100})
        self.assertIn("modifiers", blocked["terrain"]["action"])
        self.assertNotIn("positive count", blocked["terrain"]["action"])
