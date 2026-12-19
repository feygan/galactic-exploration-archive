"""Synthetic, observer-visible equipment comparisons across contacts."""

from copy import deepcopy
import unittest

import xeno_assessment
import xeno_comparison as comparison
from xenology import CLASSES


def section(title, *pairs):
    return {"title": title, "rows": [{"label": k, "value": v, "status": "Observed"} for k, v in pairs]}


def ship(*sections, tons="11,250", speed=None):
    profile = [("Group", "Military"), ("Observed signature", tons + " t")]
    if speed:
        profile.append(("Fastest observed", speed + " km/s"))
    return {"kind": "ship-class", "name": "Generic", "sections": [section("Class profile", *profile), *sections]}


def contact(key, kind, *cards):
    return {"id": key, "name": key, "kind": "race", "classification": kind, "observations": {}, "sections": [],
            "classCards": [deepcopy(c) | {"parentId": key, "id": key + str(i)} for i, c in enumerate(cards)]}


def evaluate(source, *references, decisions=None):
    def readings(entry):
        return entry.get("signatures", ())
    campaign = {"xenology": {c["id"]: c for c in [source, *references]}}
    library = comparison.references(campaign, decisions or {}, {}, readings)
    votes = []
    notes = comparison.compare(source, readings, library, lambda *args: votes.append(args))
    return votes, notes


WEAPON = section("Weapon observations", ("Weapon", "Count: 3 · Range (km): 150,000 · Observed interval (s): 12"))
SENSOR = section("Sensor observations", ("A", "101 intelligence points · Range (km): 180,000 · Resolution: 20"))
SHIELD = section("Combat observations", ("Shield strength", "72"))
THERMAL = section("Class profile", ("Thermal signature", "1,000"))
JAMMERS = section("Combat observations", ("Active sensor jammer", "3"), ("Missile jammer", "2"))


class EquipmentComparison(unittest.TestCase):
    def test_profile_rebuild_after_reassignment_uses_one_class_comparison(self):
        source = contact("Blue", "unknown", ship(WEAPON, SENSOR))
        reference = contact("Red", "unknown", ship(WEAPON, SENSOR))
        campaign = {"xenology": {"Blue": source, "Red": reference}}

        def assess(decisions):
            context = xeno_assessment.context(campaign, decisions)
            return xeno_assessment.assess(source, CLASSES, context)

        initial = assess({})
        self.assertEqual(initial["status"], "Unidentified")
        revised = assess({"Red": {"classification": "precursor"}})
        self.assertEqual((revised["candidate"], revised["status"]), ("precursor", "Suspected"))
        self.assertEqual(len(revised["reasons"]), 1)
        profile = revised["profiles"][0]
        self.assertEqual(profile["score"], 6)
        self.assertEqual([c["label"] for c in profile["categories"] if c["score"]], ["Ships and technology"])
        self.assertEqual(assess({}), initial)

    def test_match_same_class_with_provenance_and_one_vote(self):
        example = ship(WEAPON, SENSOR, speed="6,000")
        source = contact("Observed", "unknown", example, example)
        other = contact("Alpha", "swarm", example)
        other["classCards"][0]["sections"][2]["rows"][0].update(
            label="Different sensor designation", value="170 intelligence points · Range (km): 180,000 · Resolution: 20")
        another = contact("Bravo", "swarm", example)
        for item in (source, other, another):
            item["signatures"] = [("Military", "11,250 t", "6,000 km/s")]
            item["observations"]["technologies"] = ["One", "Two"]
        votes, reasons = evaluate(source, other, another)
        self.assertEqual(votes, [("swarm", "comparison", reasons[0], 20, True)])
        for cue in ("Aurora confirmed", "weapons", "sensors"):
            self.assertIn(cue, reasons[0])
        votes, reasons = evaluate(source, other, decisions={"Alpha": {"classification": "invader"}})
        self.assertEqual(votes, [("invader", "comparison", reasons[0], 10, True)])
        self.assertIn("Player confirmed", reasons[0])
        self.assertFalse(evaluate(source, other, decisions={"Alpha": {"classification": "unknown"}})[0])

    def test_shared_unknown_or_self_reference_does_not_identify(self):
        design = ship(SENSOR, WEAPON)
        subject = contact("Blue", "swarm", design)
        other = contact("Pink", "unknown", design)
        other["assessment"] = {"status": "Highly probable", "candidate": "swarm"}
        self.assertFalse(evaluate(subject, other)[0])
        known = contact("Red", "raider", design)
        votes, notes = evaluate(subject, other, known)
        self.assertEqual(votes, [("raider", "comparison", notes[0], 12, True)])
        votes, notes = evaluate(subject, known, contact("Grey", "major", design))
        self.assertEqual(votes, [])
        self.assertIn("Several identities", notes[0])

    def test_equipment_cannot_be_pooled_across_classes_or_unreleased_rows(self):
        reference = contact("Red", "swarm", ship(WEAPON, SENSOR, speed="4,000"))
        partial = section("Weapon observations", ("Weapon", "Range (km): 150,000"),
                          ("Weapon", "Observed interval (s): 12"))
        hidden = deepcopy(WEAPON)
        hidden["rows"][0]["status"] = "Unknown"
        for cards in ((ship(WEAPON), ship(SENSOR)), (ship(SENSOR, partial),), (ship(hidden, SENSOR),),
                      (ship(WEAPON, SENSOR) | {"stale": True},), (ship(WEAPON, SENSOR, speed="6,000"),),
                      (ship(WEAPON, SENSOR, tons="19,000"),), (ship(WEAPON, SENSOR, tons="0"),)):
            with self.subTest(cards=cards):
                self.assertFalse(evaluate(contact("Observed", "unknown", *cards), reference)[0])
        source = contact("Observed", "unknown", ship(WEAPON, SENSOR))
        source["classCards"][0]["parentId"] = "Red"
        self.assertFalse(evaluate(source, reference)[0])

    def test_multiple_jammers_are_one_family_damage_and_losses_never_identify(self):
        counters = section("Combat observations", ("Maximum armour penetration", "4"),
                           ("Total energy point defence shots", "89"), ("Average recorded damage", "27"))
        ground = {"kind": "ground-class", "name": "Artillery", "sections": [
            section("Ground observations", ("Units lost", "17"), ("Weapons known", "Yes"))]}
        for readings, allowed in (((JAMMERS, SHIELD, counters), False), ((THERMAL, JAMMERS, SHIELD), True)):
            source = contact("Blue", "unknown", ground, ship(*readings))
            reference = contact("Green", "npr", ground, ship(*readings, tons="11,300"))
            votes, reasons = evaluate(source, reference)
            self.assertEqual(bool(votes), allowed)
            if allowed:
                self.assertEqual(votes[0][0], "conventional")
                self.assertIn("thermal signature", reasons[0])
                self.assertIn("jamming", reasons[0])
                self.assertIn("shields", reasons[0])

    def test_related_roles_and_fleet_behaviour_are_only_context(self):
        cards = [{"kind": "ground-class", "name": name, "sections": []}
                 for name in ("Mechanised infantry", "Combat mech", "Construction vehicle")]
        source, ref = contact("Blue", "unknown", *cards), contact("Grey", "precursor", *cards)
        for item in source, ref:
            item["_observed"] = {"mixed": True, "live": {"1": {"mix": {"Military": 3, "Commercial": 1}}}}
        self.assertEqual(evaluate(source, ref), ([], []))
        for item in source, ref:
            item["observations"]["technologies"] = ["One", "Two"]
        votes, notes = evaluate(source, ref)
        self.assertEqual(votes, [("precursor", "comparison", notes[0], 5, False)])
        for cue in ("no extra points", "ground roles", "mixed ship groups", "proportions"):
            self.assertIn(cue, notes[0])
