"""Dominant terrain choices use the eligible family and the calculated endpoint."""

from copy import deepcopy
import unittest

from terrain_forecast import terrain_options
from terraforming_plan import Climate, State, plan
from test_terraforming_plan import atmosphere, snapshot, world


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
