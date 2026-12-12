"""Synthetic first surveys. Exhaust the actual percentile range without flaky tests."""

import json
import unittest
from unittest.mock import patch

from survey_ecology import assess_native, biosphere_paragraphs
from survey_report import validate_baseline


def world(gas, temperature, coverage=0, **overrides):
    return {
        "surfaceTemperatureC": temperature, "atmospherePressureAtm": 1,
        "hydrospherePercent": coverage, "stellarFluxEarth": 1, "systemAgeGyr": 5,
        "gases": [{"name": gas, "percentage": 20}, {"name": "Nitrogen", "partialPressureAtm": 0.8}],
        **overrides,
    }


def surveys(observations):
    with patch("survey_ecology.randbelow", side_effect=range(100)):
        return [assess_native(observations, "2306-02-02", world_key=(1, 2, 3, 4, 5)) for _ in range(100)]


def profiles(observations):
    return [item["ecologicalBaseline"]["biosphere"] for item in surveys(observations)
            if item["nativeStatus"] == "native-life"]


class BiosphereTest(unittest.TestCase):
    def test_four_chemistries_have_broad_but_not_unconditional_support(self):
        for gas, temperature, coverage in (
            ("Oxygen", 15, 70), ("Methane", -160, 0),
            ("Ammonia", -50, 0), ("Sulphur dioxide", -40, 0),
        ):
            with self.subTest(gas=gas):
                living = profiles(world(gas, temperature, coverage))
                self.assertGreater(len(living), 80)
                self.assertLess(len(living), 100)
                self.assertEqual({p["chemistry"] for p in living}, {gas})
                self.assertGreaterEqual(len({p["complexity"] for p in living}), 5)
                self.assertGreater(len({p["organisms"][0]["name"] for p in living}), 25)

    def test_food_web_has_persistent_names_sizes_and_relationships(self):
        small, large, roles = False, False, set()
        for baseline in surveys(world("Methane", -160)):
            self.assertTrue(validate_baseline(baseline))
            paragraphs = biosphere_paragraphs(baseline)
            self.assertEqual(paragraphs, biosphere_paragraphs(json.loads(json.dumps(baseline))))
            if baseline["nativeStatus"] != "native-life":
                self.assertEqual(paragraphs, [])
                continue
            profile = baseline["ecologicalBaseline"]["biosphere"]
            organisms = profile["organisms"]
            self.assertIn(profile["naturalHistory"], paragraphs)
            self.assertEqual(len({item["name"] for item in organisms}), len(organisms))
            seen = []
            for animal in organisms:
                roles.add(animal["role"])
                if seen:
                    self.assertTrue(any(name in animal["behaviour"] for name in seen))
                seen.append(animal["name"])
                scale, unit = animal["size"].split()
                self.assertGreater(float(scale), 0)
                small |= unit == "micrometres"
                large |= unit == "m" and float(scale) >= 20
                self.assertTrue(any(animal["appearance"] in line for line in paragraphs))
        self.assertTrue(small and large)
        self.assertTrue({"Producer", "Grazer", "Predator", "Scavenger", "Decomposer", "Parasite",
                         "Symbiont", "Apex predator"} <= roles)

    def test_chemistry_respects_frozen_gas_and_water_hazards(self):
        self.assertEqual({p["chemistry"] for p in profiles(world("Sulfur Dioxide", -40))}, {"Sulphur dioxide"})
        for gas, phase in (("Ammonia", "Liquid"), ("Sulphur dioxide", "Ice sheet")):
            results = profiles(world(gas, -35, 65, hydrosphereType=phase))
            self.assertNotIn(gas, {p["chemistry"] for p in results})
        methane = world("Methane", -160)
        methane["gases"][0]["frozenOut"] = True
        frozen = profiles(methane)
        self.assertGreater(len(frozen), 0)
        self.assertLess(len(frozen), len(profiles(world("Methane", -160))))
        for p in frozen:
            self.assertIn("trapped solvent", p["naturalHistory"])
            self.assertNotIn("lake", p["habitat"])

    def test_vacuum_requires_a_refuge_and_an_ice_moon_can_be_complex(self):
        bare = world("Nitrogen", -135, atmospherePressureAtm=0, gases=[])
        self.assertEqual(profiles(bare), [])
        moon = bare | {"hydrosphereType": "Ice sheet", "hydrospherePercent": 100, "isMoon": True}
        living = profiles(moon)
        self.assertGreater(len(living), 45)
        self.assertLess(len(living), 80)
        self.assertTrue(any(len(p["organisms"]) >= 6 for p in living))
        for p in living:
            self.assertIn("ice", p["habitat"])
            self.assertNotIn("starlight", str(p))
        self.assertEqual(profiles(world("Sulphur dioxide", 430)), [])

    def test_no_roll_for_missing_readings_or_giants_and_no_invented_legacy_life(self):
        for override in ({"atmospherePressureAtm": None}, {"surfaceTemperatureC": None},
                         {"gaseousBody": True}, {"bodyType": "Superjovian"}):
            with patch("survey_ecology.randbelow") as roll:
                baseline = assess_native(world("Oxygen", 15, 60, **override), None)
                roll.assert_not_called()
                self.assertEqual(baseline["nativeStatus"], "undetermined")
        for legacy in ({}, {"biosphere": None}, {"biosphere": {"organisms": [1, {}]}}):
            self.assertEqual(biosphere_paragraphs({"nativeStatus": "native-life", "ecologicalBaseline": legacy}), [])

    def test_age_limits_animal_complexity_and_world_identity_separates_parallel_evolution(self):
        young = world("Oxygen", 18, 70, systemAgeGyr=0.15)
        self.assertTrue(all(len(p["organisms"]) <= 3 for p in profiles(young)))
        with patch("survey_ecology.randbelow", return_value=12) as roll:
            records = [assess_native(young, None, world_key=(1, 2, 3, 4, i)) for i in (1, 2, 1)]
            self.assertEqual(roll.call_count, 3)
            self.assertEqual(records[0], records[2])
            self.assertNotEqual(records[0], records[1])
