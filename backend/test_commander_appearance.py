"""Verify the portrait-only appearance selection for fictional personnel."""

import unittest

from commander_appearance import FEMALE_NAMES, MALE_NAMES, appearance


class CommanderAppearanceTests(unittest.TestCase):
    def test_uses_clear_given_name_cues_without_reading_surname(self):
        self.assertFalse(MALE_NAMES & FEMALE_NAMES)
        cases = {
            "Governor Alice James": "female",
            "Lt. Cmdr. Daniel Grace": "male",
            "Vice Admiral María Vega": "female",
            "João-Miguel d'Ávila": "male",
            "Anne‑Marie Joseph": "female",
            "Keiko Tanaka": "female",
            "أحمد حسن": "male",
            "Анастасия Иванова": "female",
        }
        for name, presentation in cases.items():
            with self.subTest(name=name):
                self.assertEqual(appearance(name, (8, 123, 14)), {"presentation": presentation, "basis": "name"})

    def test_ambiguous_unfamiliar_and_initial_only_names_get_same_scoped_choice(self):
        scope = (8, 123, 14)
        unknown = appearance("Zyrel Kest", scope)
        self.assertEqual(unknown["basis"], "fallback")
        for name in ("Alex James", "Jordan Emily", "Sasha", "Haruka", "Commander A. James", "Juan-María", "", None):
            with self.subTest(name=name):
                self.assertEqual(appearance(name, scope), unknown)

    def test_fallback_spreads_across_commander_ids_and_includes_campaign_scope(self):
        for sample in (((8, 123, commander) for commander in range(1, 257)),
                       ((game, 123, 14) for game in range(1, 257)),
                       ((8, race, 14) for race in range(1, 257))):
            choices = [appearance("Zyrel Kest", scope)["presentation"] for scope in sample]
            self.assertEqual(set(choices), {"male", "female"})
            self.assertGreater(choices.count("male"), 96)
            self.assertLess(choices.count("male"), 160)


if __name__ == "__main__":
    unittest.main()
