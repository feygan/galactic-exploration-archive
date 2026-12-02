"""Offline planning regressions for saved environmental and colony evidence."""

from copy import deepcopy
import unittest

from source import ArchiveError
from terraforming_plan import Climate, SECONDS_PER_YEAR, State, body_colony_cost, plan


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


def eccentric_world():
    return world() | {"eccentricity": 0.55, "orbitalTemperatureContext": {
        "periapsisAu": 0.45, "apoapsisAu": 1.55, "starLuminositySolar": 1, "periodYears": 1,
    }}


class TerraformingPlanTest(unittest.TestCase):
    def test_frozen_world_uses_timed_water_dose_to_reach_exact_cost_goal(self):
        body, inputs = world(), snapshot()
        result = plan(body, inputs, {"targetCost": 0})
        self.assertEqual(result["status"], "ready", result["details"])
        self.assertEqual(result["target"], {"colonyCost": 0, "hydroPercent": 20, "hydroAutomatic": True,
                                            "temperatureC": None, "orbitMode": "whole-orbit", "preference": "fastest"})
        self.assertEqual(result["projected"]["colonyCost"], 0)
        self.assertAlmostEqual(result["projected"]["hydroPercent"], 20, delta=0.1)
        self.assertEqual(result["current"]["recordedColonyCost"], 2)
        self.assertAlmostEqual(result["effectiveRateAtmPerYear"], 103 * 0.00025, delta=0.0001)
        self.assertEqual(result["orders"][0]["gas"], "Water Vapour")
        water = next(step for step in result["steps"] if step["gas"] == "Water Vapour")
        self.assertEqual(water["targetAtm"], 0)
        self.assertEqual(water["waterOrderMode"], "fleet-message")
        self.assertLess(water["switchWaterVapourAtm"], 0.002)
        water_mass = water["switchHydroPercent"] * 0.025 + water["switchWaterVapourAtm"]
        self.assertAlmostEqual(water["waterTransferAtm"], water_mass, places=5)
        self.assertGreater(water["waterTransferAtm"], 0.5)
        delay = water["waterTransferAtm"] / result["effectiveRateAtmPerYear"] * SECONDS_PER_YEAR
        self.assertAlmostEqual(water["fleetMessage"]["delaySeconds"], delay, delta=8)
        self.assertEqual(water["fleetMessage"]["etaDate"], water["finishDate"])
        self.assertIn("Body #99", water["fleetMessage"]["message"])
        self.assertIn("Next order: Add", water["fleetMessage"]["message"])
        self.assertEqual(len(result["alternatives"]), 3)
        self.assertTrue(result["steps"][-1]["finishDate"].startswith("22"))
        self.assertEqual(plan(body, inputs, {"targetCost": 0}), result)
        self.assertEqual(body, world())
        self.assertEqual(inputs, snapshot())

    def test_hot_world_uses_absolute_atm_before_cooling_to_target_hydro(self):
        body = world() | {"surfaceTemperatureC": 123.85, "baseTemperatureC": 82.19, "eccentricity": 0,
                          "atmospherePressureAtm": 1.17, "atmosphere": atmosphere({7: 0.6, 10: 0.2, 5: 0.37})}
        result = plan(body, snapshot(), {"targetCost": 0, "targetHydro": 30, "targetTemperatureC": 17})
        self.assertTrue(result["reached"], result["details"])
        self.assertAlmostEqual(result["projected"]["hydroPercent"], 30, delta=0.1)
        water, cooling = result["steps"][:2]
        self.assertEqual(water["gas"], "Water Vapour")
        self.assertEqual(cooling["gas"], "Frigusium")
        self.assertEqual(water["waterOrderMode"], "automatic-pressure")
        self.assertNotIn("fleetMessage", water)
        self.assertAlmostEqual(water["targetAtm"], 0.754, delta=0.005)
        self.assertGreater(water["switchWaterVapourAtm"], water["targetAtm"])
        self.assertAlmostEqual(water["waterTransferAtm"], water["switchWaterVapourAtm"] - 0.37, places=7)
        self.assertEqual(water["switchHydroPercent"], 0)

    def test_hot_pressure_target_accounts_for_existing_surface_stock(self):
        body = world() | {"surfaceTemperatureC": 130, "baseTemperatureC": 105, "eccentricity": 0}
        climate = Climate(body, snapshot(), {"installations": None, "orbitalModules": None})
        stage = State({7: 0.6, 10: 0.2, 5: 0.2}, 20)
        cutoff, duration = climate.hot_water_order(stage, 0.75)
        self.assertGreater(duration, 0)
        self.assertGreater(stage.hydro, 0)
        self.assertLess(cutoff, climate.water_mass(stage))
        self.assertGreater(stage.gases[5], cutoff)
        self.assertAlmostEqual(climate.water_mass(stage), 0.75, delta=0.001)

    def test_hot_at_one_orbit_point_does_not_promise_automatic_water_stop(self):
        body = eccentric_world() | {"surfaceTemperatureC": 125, "baseTemperatureC": 100}
        climate = Climate(body, snapshot(), {"installations": None, "orbitalModules": None})
        stage = State({7: 0.6, 10: 0.2, 5: 0.2}, 0)
        self.assertIsNone(climate.hot_water_order(stage, 0.75, measured_start=True))
        self.assertEqual(climate.water_mass(stage), 0.2)

    def test_incompatible_water_and_gravity_targets_are_explained(self):
        water = plan(world(), snapshot(), {"targetCost": 0, "targetHydro": 10})
        self.assertEqual(water["status"], "unreachable")
        self.assertIn("Water coverage", water["details"])
        low_gravity = plan(world() | {"gravityEarth": 0.2}, snapshot(), {"targetCost": 0, "targetHydro": 30})
        self.assertEqual(low_gravity["status"], "unreachable")
        self.assertIn("Low gravity", low_gravity["details"])
        self.assertEqual(low_gravity["targetAssessment"]["zeroColonyCost"], {
            "reached": False, "bestModelled": 1, "limitingFactor": "Low gravity",
        })
        blocked = plan(world() | {"gravityEarth": 0.08}, snapshot(), {"targetHydro": 30})
        self.assertEqual(blocked["steps"], [])
        self.assertIn("0.1 g", blocked["details"])

    def test_low_gravity_uses_ordinary_infrastructure_at_double_requirement(self):
        inputs = snapshot()
        inputs["species"]["populationDensityModifier"] = 1
        inputs["colonies"]["31"].update(infrastructure=1000, lowGravityInfrastructure=0)
        result = plan(world() | {"gravityEarth": 0.2}, inputs, {"targetCost": 1, "targetHydro": 30})
        self.assertTrue(result["reached"], result["details"])
        self.assertEqual(result["projected"]["colonyCost"], 1)
        self.assertEqual(result["projected"]["supportedPopulationMillions"], 5)

    def test_ideal_temperature_and_water_targets_work_together(self):
        request = {"targetCost": 0, "targetHydro": 30, "targetTemperatureC": 17.5}
        result = plan(world(), snapshot(), request)
        self.assertTrue(result["reached"], result["details"])
        self.assertAlmostEqual(result["projected"]["temperatureC"], 17.5, delta=0.1)
        self.assertTrue(result["targetAssessment"]["temperature"]["reached"])
        impossible = plan(world(), snapshot(), request | {"targetTemperatureC": 1000})
        self.assertFalse(impossible["reached"])
        self.assertFalse(impossible["targetAssessment"]["temperature"]["reached"])
        self.assertEqual(impossible["projected"]["colonyCost"], 0)
        self.assertIn("ideal 1000", impossible["details"])

    def test_orbit_points_match_distances_and_keep_local_and_peak_costs_distinct(self):
        request = {"targetCost": 0, "targetHydro": 30, "targetTemperatureC": 17.5}
        outcomes = {}
        for mode, distance in (("periapsis", 0.45), ("midpoint", 1), ("apoapsis", 1.55)):
            result = plan(eccentric_world(), snapshot(), request | {"orbitMode": mode})
            self.assertTrue(result["reached"], result["details"])
            self.assertEqual(result["orbit"]["distanceAu"], distance)
            self.assertEqual(result["projected"]["colonyCost"], 0)
            self.assertGreater(result["projected"]["wholeOrbitColonyCost"], 0)
            self.assertAlmostEqual(result["projected"]["pointTemperatureC"], 17.5, delta=0.1)
            outcomes[mode] = result
        compromise = plan(eccentric_world(), snapshot(), request | {"orbitMode": "best-habitability"})
        self.assertFalse(compromise["reached"])
        self.assertTrue(0.45 < compromise["orbit"]["distanceAu"] < 1.55)
        self.assertEqual(compromise["projected"]["colonyCost"], 0)
        self.assertLess(compromise["projected"]["wholeOrbitColonyCost"],
                        min(value["projected"]["wholeOrbitColonyCost"] for value in outcomes.values()))
        self.assertEqual(compromise["targetAssessment"]["colonyCost"]["scope"], "whole-orbit")
        self.assertEqual(compromise["targetAssessment"]["colonyCost"]["limitingFactor"], "Temperature")

    def test_already_acceptable_point_forecasts_weather_at_that_point(self):
        body = eccentric_world() | {"surfaceTemperatureC": 14, "baseTemperatureC": -7.3, "hydrospherePercent": 30,
                                    "hydrosphereType": "Liquid", "atmospherePressureAtm": 0.8,
                                    "atmosphere": atmosphere({7: 0.6, 10: 0.2})}
        result = plan(body, snapshot(), {"orbitMode": "midpoint"})
        self.assertTrue(result["reached"], result["details"])
        self.assertEqual(result["steps"], [])
        self.assertEqual(result["current"]["temperatureC"], 14)
        self.assertNotEqual(result["projected"]["temperatureC"], 14)
        self.assertEqual(result["projected"]["temperatureC"], result["projected"]["pointTemperatureC"])

    def test_missing_orbit_data_and_hard_limit_are_explained(self):
        missing = plan(world(), snapshot(), {"orbitMode": "apoapsis"})
        self.assertEqual(missing["status"], "unavailable")
        self.assertFalse(missing["orbit"]["available"])
        self.assertIn("orbital data", missing["details"])
        giant = plan({"bodyType": "Gas giant"}, {}, {"orbitMode": "apoapsis"})
        self.assertEqual(giant["status"], "unreachable")
        self.assertIn("no colonisable surface", giant["details"])
        beyond_gravity = plan({"gravityEarth": 2}, snapshot(), {})
        self.assertIn("exceeds the species maximum", beyond_gravity["details"])

    def test_body_list_cost_uses_saved_readings_without_terraforming_capacity(self):
        body = world()
        result = body_colony_cost(body, {"species": SPECIES, "gases": GASES})
        self.assertTrue(result["terraformable"])
        self.assertEqual(result["colonyCost"], 2)
        self.assertFalse(body_colony_cost(body | {"gravityEarth": 0.08}, {})["terraformable"])
        self.assertIsNone(body_colony_cost(body | {"atmosphere": None}, snapshot())["colonyCost"])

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
        with self.assertRaises(ArchiveError):
            plan(world(), snapshot(), {"targetTemperatureC": float("inf")})
        with self.assertRaises(ArchiveError):
            plan(world(), snapshot(), {"orbitMode": "inclination"})


if __name__ == "__main__":
    unittest.main()
