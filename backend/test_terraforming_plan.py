"""Offline planning regressions for saved environmental and colony evidence."""

from copy import deepcopy
import unittest

from source import ArchiveError
from terraforming_plan import plan


def gas(gas_id, name, *, warming=False, cooling=False, cutoff=-200):
    return {
        "gasId": gas_id, "name": name, "freezingPointC": cutoff, "greenhouse": warming,
        "antiGreenhouse": cooling, "toxicity": {"10": {"rating": 0, "cutoffPercent": None}},
    }


SPECIES = {
    "speciesId": 1, "name": "Fixture settlers", "breathingGasId": 10, "breathingTargetAtm": 0.2,
    "breathingToleranceAtm": 0.1, "maxPressureAtm": 4, "temperatureC": 14,
    "temperatureToleranceC": 24, "gravityG": 1, "gravityToleranceG": 0.7, "populationDensityModifier": 1.5,
}
GASES = [
    gas(5, "Water Vapour", cutoff=-28), gas(7, "Nitrogen"), gas(10, "Oxygen"),
    gas(12, "Argon"), gas(2, "Helium"), gas(20, "Aestusium", warming=True, cutoff=-272),
    gas(22, "Frigusium", cooling=True, cutoff=-272),
]
COLONY = {
    "colonyId": 31, "speciesId": 1, "bodyId": 99, "groundUnits": 100, "groundEffectiveUnits": 100,
    "orbitalUnits": 5, "orbitalEffectiveUnits": None, "orbitalEstimatedUnits": 3,
    "infrastructure": 300, "lowGravityInfrastructure": 20, "colonyCost": 2,
    "gasId": 5, "action": "add", "targetAtm": 0,
}


def atmosphere(items):
    return {"gases": [{"gasId": key, "partialPressureAtm": amount, "frozenOut": False}
                      for key, amount in items.items()]}


def world():
    return {
        "bodyId": 99, "bodyType": "Terrestrial", "radiusKm": 6378, "gravityEarth": 1,
        "surfaceTemperatureC": -52, "baseTemperatureC": -57, "albedo": 1, "dustLevel": 0,
        "atmospherePressureAtm": 0.2, "hydrospherePercent": 0, "hydrosphereType": "None",
        "atmosphere": atmosphere({7: 0.2}), "tidallyLocked": False,
    }


def snapshot():
    return deepcopy({
        "available": True, "gases": GASES, "species": SPECIES, "colonies": {"31": COLONY},
        "gameSpeed": 1, "rateAtmPerUnitYear": 0.00025, "gameDate": "2254-01-01", "colonizationSkill": 1,
    })


class TerraformingPlanTest(unittest.TestCase):
    def test_frozen_world_can_reach_exact_cost_goal_using_automatic_water(self):
        body, inputs = world(), snapshot()
        result = plan(body, inputs, {"targetCost": 0})
        self.assertEqual(result["status"], "ready", result["details"])
        self.assertEqual(result["target"], {"colonyCost": 0, "hydroPercent": 20, "hydroAutomatic": True,
                                            "preference": "fastest"})
        self.assertEqual(result["projected"]["colonyCost"], 0)
        self.assertAlmostEqual(result["projected"]["hydroPercent"], 20, delta=0.1)
        self.assertEqual(result["current"]["recordedColonyCost"], 2)
        self.assertAlmostEqual(result["effectiveRateAtmPerYear"], 103 * 0.00025, delta=0.0001)
        self.assertEqual(result["orders"][0]["gas"], "Water Vapour")
        water = next(step for step in result["steps"] if step["gas"] == "Water Vapour")
        self.assertEqual(water["targetAtm"], 0)
        self.assertIn("switchWaterVapourAtm", water)
        self.assertEqual(len(result["alternatives"]), 3)
        self.assertTrue(result["steps"][-1]["finishDate"].startswith("22"))
        self.assertEqual(plan(body, inputs, {"targetCost": 0}), result)
        self.assertEqual(body, world())
        self.assertEqual(inputs, snapshot())

    def test_incompatible_water_and_gravity_targets_are_explained(self):
        water = plan(world(), snapshot(), {"targetCost": 0, "targetHydro": 10})
        self.assertEqual(water["status"], "unreachable")
        self.assertIn("Water coverage", water["details"])
        low_gravity = plan(world() | {"gravityEarth": 0.2}, snapshot(), {"targetCost": 0, "targetHydro": 30})
        self.assertEqual(low_gravity["status"], "unreachable")
        self.assertIn("Low gravity", low_gravity["details"])
        blocked = plan(world() | {"gravityEarth": 0.08}, snapshot(), {"targetHydro": 30})
        self.assertEqual(blocked["steps"], [])
        self.assertIn("0.1 g", blocked["details"])

    def test_high_water_is_preserved_without_an_explicit_target_and_capacity_has_a_ceiling(self):
        body = world() | {"surfaceTemperatureC": 14, "baseTemperatureC": -7.3, "hydrospherePercent": 90,
                          "hydrosphereType": "Liquid", "atmospherePressureAtm": 0.8,
                          "atmosphere": atmosphere({7: 0.6, 10: 0.2})}
        result = plan(body, snapshot(), {"targetCost": 0})
        self.assertEqual(result["status"], "ready")
        self.assertEqual(result["years"], 0)
        self.assertEqual(result["target"]["hydroPercent"], 90)
        self.assertAlmostEqual(result["current"]["populationCapacityMillions"], 7200, delta=5)
        self.assertEqual(result["current"]["populationCapacityMillions"], result["current"]["supportedPopulationMillions"])

    def test_distinctive_route_can_add_buffer_to_already_habitable_world(self):
        body = world() | {"surfaceTemperatureC": 14, "baseTemperatureC": -7.3, "hydrospherePercent": 25,
                          "hydrosphereType": "Liquid", "atmospherePressureAtm": 0.8,
                          "atmosphere": atmosphere({7: 0.6, 10: 0.2})}
        result = plan(body, snapshot(), {"targetCost": 0, "atmospherePreference": "distinctive"})
        self.assertEqual(result["status"], "ready")
        self.assertTrue(result["steps"], result["details"])
        noble = {entry["name"] for entry in result["projected"]["gases"]}
        self.assertTrue(noble & {"Helium", "Argon"})

    def test_missing_saved_data_and_zero_capacity_are_distinct(self):
        incomplete = plan(world(), {}, {})
        self.assertEqual(incomplete["status"], "unavailable")
        self.assertIn("Sync", incomplete["details"])
        empty = snapshot() | {"colonies": {}}
        self.assertIn("capacity", plan(world(), empty, {})["details"])
        forecast = plan(world(), empty, {"installations": 100})
        self.assertEqual(forecast["status"], "ready")
        self.assertTrue(forecast["steps"])
        with self.assertRaises(ArchiveError):
            plan(world(), snapshot(), {"targetHydro": float("nan")})


if __name__ == "__main__":
    unittest.main()
