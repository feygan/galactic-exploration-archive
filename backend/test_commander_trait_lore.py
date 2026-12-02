from copy import deepcopy
import unittest

from commander_trait_lore import lore_entries


class CommanderTraitLoreTests(unittest.TestCase):
    campaign = {"gameId": 3, "identity": {"raceId": 12}}

    def test_vignettes_use_recorded_traits_and_visible_posting(self):
        person = {
            "commanderId": 110, "name": "Morgan Tan", "branch": "naval", "assigned": True,
            "education": "Gale Academy", "traits": ["Vegetarian", "Superstitious", "Delegates easily"],
        }
        links = [{"kind": "ship", "label": "Resolute"}]
        before = deepcopy(person)
        result = lore_entries(self.campaign, person, links)
        self.assertEqual(result, lore_entries(self.campaign, person, links))
        self.assertEqual(person, before)
        self.assertEqual([entry["trait"] for entry in result], person["traits"])
        self.assertTrue(all("Morgan Tan" in entry["narrative"] for entry in result))
        self.assertTrue(all(any(place in entry["narrative"] for place in ("Resolute", "Gale Academy")) for entry in result))
        self.assertTrue(any("Resolute" in entry["narrative"] for entry in result))
        self.assertGreater(len({entry["narrative"].split(", Morgan Tan")[0] for entry in result}), 1)
        self.assertNotEqual(result[0]["narrative"], result[1]["narrative"])
        self.assertTrue(any(word in result[0]["narrative"] for word in ("stew", "greens", "meat-free", "mushrooms")))

    def test_personal_details_and_custom_traits_are_supported(self):
        person = {
            "commanderId": 14, "name": "Ren Costa", "branch": "scientist",
            "origin": {"world": "Fairhaven"}, "traits": ["Paints miniature trees"],
        }
        result, = lore_entries(self.campaign, person, [])
        self.assertEqual(result["trait"], "Paints miniature trees")
        for word in ("Ren Costa", "Fairhaven", "Paints miniature trees"):
            self.assertIn(word, result["narrative"])

    def test_repeated_trait_has_stable_variation_across_commanders(self):
        person = {"name": "K. Stern", "branch": "administrator", "traits": ["Superstitious"]}
        narratives = {
            lore_entries(self.campaign, person | {"commanderId": identity}, [])[0]["narrative"]
            for identity in range(1, 17)
        }
        self.assertGreater(len(narratives), 2)

    def test_older_record_without_traits_has_no_lore(self):
        self.assertEqual(lore_entries(self.campaign, {"commanderId": 3, "name": "A. Novak"}, []), [])
