"""Cover independent artwork and report ship-type controls."""

import unittest

import naval_art_roles as roles
from source import ArchiveError


class NavalArtRoleTests(unittest.TestCase):
    def test_catalogue_has_twenty_types_and_an_na_option_per_division(self):
        groups = roles.manifest()["navalRoleGroups"]
        self.assertEqual([group["label"] for group in groups], ["Military", "Logistics", "Science"])
        used = set()
        for group in groups:
            with self.subTest(group=group["id"]):
                options = group["options"]
                self.assertEqual(len(options), 21)
                self.assertEqual(options[0], {"id": "none", "label": "N/A"})
                for option in options[1:]:
                    self.assertNotIn(option["id"], used)
                    used.add(option["id"])

    def test_defaults_leave_artwork_and_report_directions_unchanged(self):
        selected = roles.selection({})
        self.assertEqual(selected, {"military": "none", "logistics": "none", "science": "none"})
        self.assertEqual(roles.selection({"navalRoles": None}), selected)
        self.assertEqual(roles.labels(selected), {})
        self.assertEqual(roles.report_focus(selected), {})
        self.assertEqual(roles.direction(selected, "artwork"), "")
        self.assertEqual(roles.direction(selected, "report"), "")

    def test_multiple_categories_offer_distinct_directions(self):
        selected = roles.selection({"navalRoles": {"logistics": "jump-point-stabiliser", "science": "gravitational-survey"}})
        self.assertEqual(selected["military"], "none")
        self.assertEqual(roles.labels(selected), {"logistics": "Jump-point stabiliser", "science": "Gravitational survey ship"})
        self.assertIn("open stabilisation aperture", roles.direction(selected, "artwork"))
        self.assertIn("away from the drive mass", roles.direction(selected, "artwork"))
        self.assertIn("any exact class image authoritative", roles.direction(selected, "artwork"))
        self.assertIn("the fitted jump-point stabilisation module", roles.direction(selected, "report"))
        self.assertIn("only supported capabilities", roles.direction(selected, "report"))
        self.assertIn("recorded gravitational survey instrumentation", roles.report_focus(selected)["science"])
        self.assertNotIn("Military", roles.direction(selected, "report"))

    def test_rejects_options_from_another_group_or_invalid_values(self):
        for invalid in ([], "freighter", {"industry": "freighter"}, {"military": "freighter"},
                        {"science": []}, {"science": None}, {"logistics": "unknown"}):
            with self.subTest(invalid=invalid), self.assertRaises(ArchiveError) as context:
                roles.selection({"navalRoles": invalid})
            self.assertEqual(context.exception.code, "input_invalid")
