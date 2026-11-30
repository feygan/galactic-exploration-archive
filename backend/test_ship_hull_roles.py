"""Check that appearance follows the role and the exact fitted systems."""

import json
import unittest

from ship_hull_roles import hull_design


def component(name, kind, count=1, size=50):
    return {"name": name, "type": kind, "count": count, "sizeTons": size}


def evidence(hull_type, *fittings, class_id=7):
    return {
        "name": "Test hull", "classId": class_id, "className": "Test class",
        "design": {"hullType": hull_type}, "components": list(fittings),
        "majorComponents": [fitting for fitting in fittings if fitting["type"] == "Engine"],
    }


class ShipHullRoleTest(unittest.TestCase):
    def test_logistics_and_exploration_roles_produce_distinct_shapes(self):
        drive = component("Custom campaign drive", "Engine", 6, 1250)
        models = (
            ("Fuel Harvester", component("Sorium Harvester", "Sorium Harvester", 35, 2250),
             "fuel-harvester", "collection mouth"),
            ("Survey Ship", component("Geological Survey Sensors", "Survey - Geological", 2, 250),
             "survey", "sensor forebody"),
            ("Construction Ship", component("Jump Point Stabilisation Module", "Jump Point Stabilisation", 1, 32000),
             "construction", "stabilisation aperture"),
            ("Freighter", component("Cargo Hold - Large", "Transport - Cargo", 1, 85000),
             "freighter", "cargo volume"),
        )
        results = []
        for hull_type, fitting, role, cue in models:
            with self.subTest(hull_type=hull_type):
                result = hull_design(evidence(hull_type, drive, fitting))
                self.assertEqual(result["role"], role)
                self.assertIn(cue, result["geometry"])
                self.assertEqual(result["fittings"][0]["name"], fitting["name"])
                self.assertEqual(result["fittings"][0]["count"], fitting["count"])
                self.assertEqual(result["fittings"][1]["name"], drive["name"])
                self.assertEqual(json.loads(json.dumps(result)), result)
                results.append(result["geometry"])
        self.assertEqual(len(set(results)), len(models))

    def test_recorded_fittings_can_refine_a_class_and_sparse_types_still_meaningful(self):
        civilian = hull_design(evidence("Construction Ship", component("Bridge", "Command and Control")))
        self.assertIn("working gap", civilian["geometry"])
        self.assertNotIn("stabilisation aperture", civilian["geometry"])
        carrier = hull_design(evidence("Carrier", component("Geological Survey Sensors", "Survey - Geological")))
        self.assertEqual(carrier["role"], "carrier")
        self.assertIn("flight volume", carrier["geometry"])
        transport = evidence("Transport")
        transport["design"]["troopCapacity"] = 600
        self.assertEqual(hull_design(transport)["role"], "troop-transport")
        unclassified = hull_design({"name": "Lance", "design": {"hullType": "Unknown"}})
        self.assertEqual(unclassified["role"], "unclassified")
        self.assertIn("equipment unspecified", unclassified["geometry"])
        self.assertEqual(unclassified["fittings"], [])

    def test_class_layout_survives_hull_name_and_condition_changes(self):
        design = evidence("Survey Ship", component("Gravitational Survey Sensors", "Survey - Gravitational", 2))
        sister_hull = {**design, "name": "Different hull", "condition": {"damage": {"armourDamage": 20}}}
        different_class = {**design, "classId": design["classId"] + 1}
        self.assertEqual(hull_design(design), hull_design(sister_hull))
        self.assertNotEqual(hull_design(design)["classVariation"], hull_design(different_class)["classVariation"])


if __name__ == "__main__":
    unittest.main()
