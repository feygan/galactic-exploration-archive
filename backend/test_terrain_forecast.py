"""Dominant terrain choices use the eligible family and the calculated endpoint."""

from copy import deepcopy
import unittest

from terrain_forecast import terrain_options
from terraforming_plan import Climate, State, plan
from test_terraforming_plan import atmosphere, snapshot, water_dosing_fixture, world


def terrain(identity, label, family=1, **requirements):
    defaults = {"BaseTerrainType": family, "MinimumHydro": 0, "MaximumHydro": 100, "MinimumOxygen": 0,
                "MinimumTemperature": -273, "MaximumTemperature": 100000, "MinTempRange": 0,
                "MinimumTectonics": 0, "MaximumTectonics": 6, "AtmosphereRequired": 1, "FrozenGas": 0,
                "AtmosphericGas": 0}
    return {"id": identity, "name": label, "eligibility": defaults | requirements}


class TerrainForecastTests(unittest.TestCase):
    def setUp(self):
        self.gases = {10: 0.025, 7: 0.975}
        # 278 K: the planner displays 4.85 C; Aurora's catalogue compares against 5.
        self.body = world() | {"dominantTerrainId": 1, "dominantTerrain": "Barren", "tectonicActivityCode": 3,
                               "surfaceTemperatureC": 4.85, "baseTemperatureC": -22, "bodyClass": 1,
                               "orbitalPeriodHours": 8766, "hydrospherePercent": 20, "atmospherePressureAtm": 1,
                               "atmosphere": atmosphere(self.gases)}
        self.base = terrain(1, "Barren", AtmosphereRequired=3)
        self.forest = terrain(4, "Temperate Forest", MinimumOxygen=0.025, MinimumHydro=20, MinimumTemperature=5)
        self.inputs = snapshot()
        self.catalogue = {"gasRules": True, "terrains": [self.base, self.forest, terrain(8, "Forested Mountain", 3)]}

    def choices(self):
        climate = Climate(self.body, self.inputs, {})
        result = terrain_options(climate, State(self.gases, self.body["hydrospherePercent"]), self.catalogue, measured=True)
        return [row["label"] for row in result["options"]]

    def test_boundary_and_family_for_actual_oxygen_regardless_of_species(self):
        self.inputs["species"]["breathingGasId"] = 7
        self.assertEqual(self.choices(), ["Temperate Forest"])
        self.gases[10] -= 0.000001
        self.assertEqual(self.choices(), ["Barren"])
        self.gases[10] = 0.025
        self.body["hydrospherePercent"] = 19.999
        self.assertEqual(self.choices(), ["Barren"])

    def test_guidance_separates_settings_achieved_conditions_and_orbital_limits(self):
        self.body.update(apoapsisBaseTemperatureC=-75, periapsisBaseTemperatureC=40)
        result = terrain_options(Climate(self.body, self.inputs, {}), State(self.gases, 20), self.catalogue,
                                 measured=True, targets={"hydroPercent": 24, "temperatureC": 6})
        forest, = result["options"]
        guide = forest["guidance"]
        settings = {item["label"]: item["value"] for item in guide["settings"]}
        self.assertEqual(settings["Target water coverage (%)"], "24%")
        self.assertEqual(settings["Ideal final temperature (°C)"], "6 °C")
        checks = {item["label"]: item for item in guide["checks"]}
        self.assertEqual(checks["Water coverage"]["forecast"], "20%")
        self.assertIn("5 °C", checks["Temperature"]["forecast"])
        self.assertEqual(checks["Oxygen partial pressure"]["forecast"], "0.025 atm")
        self.assertEqual(checks["Total atmospheric pressure"]["forecast"], "1 atm")
        self.assertIn("Plastic", checks["Fixed geology"]["forecast"])
        self.assertIn("planning position", guide["orbit"])

    def test_alternative_water_target_reduces_competition_and_is_not_a_draw_trigger(self):
        self.catalogue["terrains"].append(terrain(6, "Meadow", MaximumHydro=45))
        climate = Climate(self.body, self.inputs, {})
        result = terrain_options(climate, State(self.gases, 35), self.catalogue, measured=True)
        guide = next(row["guidance"] for row in result["options"] if row["id"] == self.forest["id"])
        alternative = next(row for row in guide["settings"] if row["label"] == "Alternative water target")
        suggested_water = float(alternative["value"].rstrip("%"))
        after = terrain_options(climate, State(self.gases, suggested_water), self.catalogue, measured=True)
        self.assertEqual([row["id"] for row in after["options"]], [self.forest["id"]])
        self.assertIn("recalculat", alternative["detail"].lower())
        self.assertIn("competitors alone", guide["trigger"])
        self.assertIn("current terrain can", guide["trigger"].lower())

    def test_missing_terrain_evidence_has_different_next_step_from_fixed_geology(self):
        def checked(catalogue):
            return terrain_options(Climate(self.body, self.inputs, {}), State(self.gases, 20), catalogue, measured=True)

        missing = checked(None)
        self.assertFalse(missing["options"])
        self.assertIn("catalogue", missing["reason"])
        self.assertIn("Sync", missing["action"])
        self.base["eligibility"]["MaximumTectonics"] = self.forest["eligibility"]["MaximumTectonics"] = 2
        fixed = checked(self.catalogue)
        self.assertFalse(fixed["options"])
        self.assertIn("tectonic", fixed["reason"])
        self.assertIn("another body", fixed["action"])

    def test_water_without_cutoff_offers_timed_stop_and_recalculation_restores_choices(self):
        body, inputs = water_dosing_fixture()
        body.update({key: self.body[key] for key in ("bodyClass", "orbitalPeriodHours", "dominantTerrainId",
                                                     "dominantTerrain", "tectonicActivityCode")})
        inputs.update(rateAtmPerUnitYear=0.00004, terrainCatalogue=self.catalogue)
        controls = {"targetCost": 10, "targetHydro": 30, "constructionTurnDays": 30}
        blocked = plan(body, inputs, controls)
        self.assertFalse(blocked["terrain"]["options"])
        self.assertIn("pressure cutoff", blocked["terrain"]["reason"])
        self.assertIn("Enable lore", blocked["terrain"]["action"])
        self.assertIn("Calculate plan", blocked["terrain"]["action"])
        opened = plan(body, inputs, controls | {"loreEnabled": True})
        self.assertTrue(opened["terrain"]["options"])
        timed = next(step for step in opened["steps"] if step.get("waterOrderMode") == "fleet-message")
        self.assertGreater(timed["fleetMessage"]["delaySeconds"], 0)

    def test_pressure_categories_and_frozen_gas_identity(self):
        self.gases = {7: 0.004999, 10: 0.25}
        self.body.update(atmosphere=atmosphere(self.gases), atmospherePressureAtm=0.004999)
        self.body["atmosphere"]["gases"][1]["frozenOut"] = True
        self.catalogue["terrains"] = [self.base, terrain(2, "Airless", AtmosphereRequired=0),
                                      terrain(3, "Ice ridge", FrozenGas=10, AtmosphereRequired=2),
                                      terrain(6, "Gas plain", AtmosphericGas=10)]
        self.assertEqual(self.choices(), ["Airless", "Barren", "Ice ridge"])
        self.gases[7] = self.body["atmospherePressureAtm"] = 0.005
        self.assertEqual(self.choices(), ["Ice ridge"])

    def test_short_moon_year_uses_parent_apsides(self):
        self.body.update(bodyClass=2, orbitalPeriodHours=610, parentOrbitalPeriodHours=8766,
                         apoapsisBaseTemperatureC=-70, periapsisBaseTemperatureC=10)
        self.catalogue["terrains"].append(terrain(5, "Seasonal plain", MinTempRange=30))
        self.assertEqual(self.choices(), ["Seasonal plain"])
        self.catalogue["gasRules"] = False  # Legacy moon seasons use just the parent year.
        self.assertEqual(self.choices(), ["Temperate Forest"])
        self.catalogue["gasRules"] = True
        self.body["orbitalPeriodHours"] = 4380
        self.assertEqual(self.choices(), ["Temperate Forest"])
        self.body["parentOrbitalPeriodHours"] = 4379
        self.assertEqual(self.choices(), ["Seasonal plain"])
        self.body.pop("apoapsisBaseTemperatureC")
        self.assertEqual(self.choices(), [])

    def test_legacy_pressure_gate_and_missing_rules(self):
        self.body["atmospherePressureAtm"] = 11
        self.assertEqual(self.choices(), ["Temperate Forest"])
        self.catalogue["gasRules"] = False
        self.assertEqual(self.choices(), ["Barren"])
        self.catalogue["gasRules"] = None
        self.assertEqual(self.choices(), [])
        self.catalogue["gasRules"] = True
        self.forest["eligibility"]["MinimumOxygen"] = None
        self.assertEqual(self.choices(), [])

    def test_chosen_plan_uses_achieved_environment_and_preserves_orders(self):
        cold = world() | {key: self.body[key] for key in ("bodyClass", "orbitalPeriodHours", "dominantTerrain",
                                                         "dominantTerrainId", "tectonicActivityCode")}
        controls = {"targetTemperatureC": 14, "targetHydro": 35}
        baseline = plan(cold, self.inputs, controls)
        self.inputs["terrainCatalogue"] = self.catalogue
        result = plan(cold, self.inputs, controls)
        self.assertEqual([row["label"] for row in result["terrain"]["options"]], ["Temperate Forest"])
        self.assertTrue(result["terrain"]["options"][0]["description"])
        self.assertEqual(result["steps"], baseline["steps"])
        self.assertEqual(result["projected"], baseline["projected"])
        self.assertIn("Sync", baseline["terrain"]["reason"])
        untouched = deepcopy(cold)
        unavailable = plan(cold, self.inputs | {"available": False}, controls)
        self.assertEqual(unavailable["terrain"]["options"], [])
        self.assertEqual(cold, untouched)
