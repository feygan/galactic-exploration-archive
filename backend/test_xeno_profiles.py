"""Small simulated series exercise the complete, observer-only comparison."""
from copy import deepcopy
import json
import unittest

import xeno_assessment
import xeno_encounters
import xeno_profiles
from xenology import CLASSES


DAY = xeno_encounters.DAY


def contact(key="test", code="unknown", **observations):
    return {"id": key, "name": "Contact " + key, "kind": "race", "classification": code,
            "sections": [], "observations": {"tracksAvailable": True, **observations}}


def track(i=1, sid=1, **extra):
    return {"id": i, "systemId": sid, "name": f"Blue {i}", **extra}


def vessel(i):
    return track(i, current=True, classId=i, first=1, last=DAY, bodyId=10)


def design(i, tons, speed):
    return {"id": i, "tons": tons, "speed": speed, "group": "Military"}


class ProfileTests(unittest.TestCase):
    def setUp(self):
        self.game = {"gameTime": DAY, "startYear": 2050,
                     "systems": {"1": {"name": "Home"}, "2": {"name": "Outer"}},
                     "bodies": {"10": {"bodyId": 10, "systemId": 1, "name": "Moon", "surveyed": True}},
                     "xenology": {}}
        self.source = None

    def update(self, day, **observations):
        self.game["gameTime"] = day * DAY
        item = contact(**observations)
        xeno_encounters.record(item, self.source, self.game)
        self.source = item
        self.game["xenology"][item["id"]] = item
        return xeno_encounters.visible(item, self.game)

    def assess(self, decisions=None):
        ctx = xeno_assessment.context(self.game, decisions)
        result = xeno_assessment.assess(self.source, CLASSES, ctx)
        self.assertEqual({p["code"] for p in result["profiles"]}, set(xeno_profiles.TYPES))
        for p in result["profiles"]:
            self.assertEqual(p["score"], sum(int(t.split()[0]) for t in p["support"] + p["against"]))
        return result

    def test_one_hull_across_sensors_episode_gap_and_movement(self):
        initial = {"tracks": [track(), track()], "ships": [vessel(1)]}
        first = self.update(1, **initial)
        self.assertEqual(first, self.update(1, **initial))
        self.assertEqual(first["count"], 1)
        self.assertIn("Peak visible ships 1", str(first))
        self.assertEqual(1, self.update(3, tracks=[track(speed=500)])["count"])
        lost = self.update(4)
        self.assertIn("Departure unverified", str(lost))
        self.assertEqual(lost, self.update(5))
        self.assertEqual(2, self.update(6, tracks=[track()])["count"])
        moved = self.update(10, tracks=[track(sid=2, speed=570)])
        self.assertEqual((moved["count"], moved["systems"]), (3, ["Home", "Outer"]))
        self.assertIn("Previous sighting in Home", str(moved))
        self.assertEqual(self.assess()["status"], "Unidentified")
        self.assertNotIn("systemId", json.dumps(moved))

    def test_unknown_measurements_do_not_become_zero_or_new_settlements(self):
        unknown = {"id": 2, "name": "Station"}
        first = self.update(1, colonies=[unknown])
        self.assertEqual(first, self.update(2, colonies=[unknown]))
        self.assertFalse(self.assess()["candidate"])
        self.update(3, colonies=[unknown | {"population": 3}])
        self.assertNotIn("growth", self.source["_observed"])
        self.update(4, colonies=[unknown | {"population": 4.5}])
        result = self.assess()
        self.assertEqual(result["candidate"], "conventional")
        self.assertEqual(result["status"], "Probable")
        self.assertIn("NPR starting level", str(result["limits"]))

    def test_confirmed_comparisons_and_provenance(self):
        self.update(1, classes=[design(1, 100, 6000), design(2, 800, 3400)], technologies=["One", "Two"])
        other = contact("Grey", classes=[design(4, 104, 6040), design(5, 790, 3200)], technologies=["One", "Two"])
        self.game["xenology"]["Grey"] = other
        self.assertFalse(self.assess()["candidate"])
        manual = self.assess({"Grey": {"classification": "swarm"}})
        self.assertIn("Player confirmed", str(manual["references"]))
        self.assertEqual(manual["candidate"], "swarm")
        self.assertEqual(manual["profiles"][0]["score"], 8)
        other["classification"] = "swarm"
        auto = self.assess()
        self.assertIn("Aurora confirmed", str(auto["references"]))
        self.assertGreater(auto["profiles"][0]["score"], manual["profiles"][0]["score"])
        self.assertEqual(self.assess({"Grey": {"classification": "unknown"}})["status"], "Unidentified")
        other["observations"]["classes"].pop()
        self.assertFalse(self.assess()["candidate"])  # Technology alone cannot identify a species.
        other["observations"]["classes"].append(design(6, 815, 3360))
        self.game["xenology"]["Second"] = dict(deepcopy(other), id="Second", classification="raider")
        self.assertFalse(self.assess()["candidate"])

    def test_disjoint_class_comparison(self):
        def samples(*sizes):
            return {("Military", size, 6000) for size in sizes}
        self.assertFalse(xeno_profiles._comparable(samples(10, 12), samples(11, 100)))
        self.assertTrue(xeno_profiles._comparable(samples(10, 12), samples(11, 12)))

    def test_nameless_physical_pattern_is_weak_and_cannot_imply_extraction(self):
        self.game["bodies"]["10"]["minerals"] = [{"amount": 3500}]
        classes = [design(1, 100, 6000), design(2, 100, 6000), design(3, 2000, 1600)]
        self.update(1, ships=[vessel(1)], classes=classes)
        self.update(32, ships=[vessel(1), vessel(2), vessel(3)], classes=classes)
        result = self.assess()
        self.assertEqual((result["candidate"], result["status"]), ("swarm", "Suspected"))
        self.assertEqual(len(result["reasons"]), 1)
        self.assertIn("convoy", str(result["reasons"]))
        del self.game["bodies"]["10"]["minerals"]
        self.assertFalse(self.assess()["candidate"])

    def test_repeated_site_coincidence_and_survey_limits(self):
        self.update(1, tracks=[track(bodyId=10)])
        self.update(32, tracks=[track(bodyId=10)])
        body = self.game["bodies"]["10"]
        self.assertFalse(self.assess()["candidate"])
        body["constructs"] = [{}]
        self.assertEqual(self.assess()["candidate"], "ancient")
        body.pop("constructs")
        body["ruins"] = {"name": "Settlement"}
        self.assertEqual(self.assess()["candidate"], "precursor")
        body["surveyed"] = False
        self.assertFalse(self.assess()["candidate"])

    def test_log_rollover_and_duplicate_transits(self):
        arrival = {"type": "Gate transit", "direction": "arrival", "time": DAY, "systemId": 1}
        self.update(1, events=[arrival, arrival | {"bodyId": 10}])
        self.assertEqual(1, len(self.source["_observed"]["events"]))
        self.update(5, events=[arrival | {"direction": "departure", "time": 5 * DAY}])
        self.assertIn("arrival and departure", str(self.assess()["reasons"]))
        self.update(6, events=[])
        self.assertEqual(self.assess()["candidate"], "raider")
        self.assertEqual(self.assess()["status"], "Probable")
        self.update(7, ambiguous=True)
        self.assertFalse(self.assess()["candidate"])

    def test_no_scoring_from_hidden_ids_or_unconfirmed_leads(self):
        self.update(1, tracks=[track()])
        before = self.assess()
        self.source.update({"SpecialNPRID": 2, "notes": "Star Swarm", "lore": {"reason": "Star Swarm"}})
        self.assertEqual(self.assess(), before)
        self.source["observations"]["events"] = [{"type": "Rift transit", "time": DAY}]
        self.update(2, events=self.source["observations"]["events"])
        result = self.assess()
        self.assertEqual(result["candidate"], "invader")
        self.assertFalse(result["references"])
