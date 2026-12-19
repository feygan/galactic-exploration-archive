"""Reproducible scores and safeguards on synthetic, observer-facing records."""
from copy import deepcopy
import json
import unittest

from test_xeno_assessment import contact, row
from test_xeno_profiles import DAY, design, vessel
import xeno_assessment
import xeno_encounters
import xeno_reports
import xeno_signals
from xenology import CLASSES


def card(key, title, *facts, kind="ship-class"):
    return dict(id=key, parentId="contact", kind=kind, name="Model " + key,
                sections=[dict(title=title, rows=list(facts))])


class RevisionTests(unittest.TestCase):
    def setUp(self):
        self.contact = contact({}) | {"id": "contact", "links": [], "observations": {}}
        self.body = {"name": "Tower", "surveyed": True, "bodyId": 11, "systemId": 1}
        self.campaign = {"systems": {"1": {"name": "East"}, "2": {"name": "West"}},
                         "startYear": 2050, "bodies": {"11": self.body}, "xenology": {"contact": self.contact}}

    def assess(self, **kw):
        ctx = xeno_assessment.context(self.campaign)
        review = xeno_assessment.assess(self.contact, CLASSES, ctx, **kw)
        self.scores = {}
        for profile in review["profiles"]:
            groups = profile["categories"]
            self.assertEqual([g["label"] for g in groups], list(xeno_signals.CATEGORIES))
            for field in ("support", "against"):
                self.assertCountEqual([v for g in groups for v in g[field]], profile[field])
            for group in groups:
                self.assertEqual(group["score"], sum(int(s.split()[0]) for s in group["support"] + group["against"]))
            self.assertEqual(sum(g["score"] for g in groups), profile["score"])
            self.scores[profile["code"]] = profile["score"]
        self.assertEqual(len(self.scores), 7)
        return review

    def ground(self, *names):
        self.contact["sections"] = [{"title": "Ground observations", "rows": [row(n) for n in names]}]

    def test_site_and_formation_are_independent_and_do_not_confirm(self):
        self.body.update(ruins={"name": "Shelter"}, constructs=[{}])
        self.contact["_observed"] = {"sites": {"11": {"visits": 2, "first": DAY, "last": 2 * DAY}}}
        self.assertEqual(self.assess()["status"], "Unidentified")
        self.contact["classCards"] = [card("g", "Ground observations", row("Hits", "8"), kind="ground-class")]
        self.assertEqual(self.assess()["status"], "Suspected")
        self.assertEqual(self.scores["ancient"], -6)
        self.ground("Centurions", "Praetorian Combat Mech", "Decurion AA Mech")
        before = self.assess()
        self.assertEqual((before["candidate"], before["status"], self.scores["precursor"]),
                         ("precursor", "Probable", 24))
        self.contact["classCards"].append(card("g2", "Ground observations", row("Units lost", "2,540"),
                                               kind="ground-class"))
        self.assertEqual(self.assess(), before)
        self.assertEqual(self.assess(assigned="major")["status"], "Player confirmed")
        self.contact["_observed"].clear()
        self.assertEqual(self.assess()["status"], "Unidentified")

    def test_rakhas_require_separate_designations_and_measured_absence(self):
        self.ground("Rakhas Warband Battlewagon")
        self.assertEqual(self.assess()["status"], "Suspected")
        self.assertEqual(self.scores["rakhas"], 10)
        self.ground("Not a Warband or Battlewagon", "Unknown battlewagon", "Warband")
        self.assertEqual(self.assess()["status"], "Unidentified")
        self.ground("Warband", "Battlewagons")
        self.assertEqual(self.assess()["candidate"], "rakhas")
        for r in self.contact["sections"][0]["rows"]:
            r["cardId"] = "same class"
        self.assertEqual(self.assess()["status"], "Unidentified")
        self.ground("Infantry")
        obs = self.contact["observations"]
        obs["colonies"] = [{"population": 0}]
        self.assertEqual(self.assess()["status"], "Unidentified")
        obs["colonies"][0]["installations"] = 0
        self.assertEqual(self.assess()["candidate"], "rakhas")
        obs["ships"] = [dict(current=False, destroyed=True, systemId=1)]
        self.assertEqual(self.assess()["status"], "Unidentified")
        self.assertEqual(self.scores["rakhas"], -10)

    def test_dormant_installations_need_the_correct_body(self):
        self.body["constructs"] = [{}]
        site = dict(bodyId=12, systemId=1, installations=5, population=0)
        self.contact["observations"]["colonies"] = [site]
        self.assertEqual(self.assess()["status"], "Unidentified")
        site["bodyId"] = 11
        self.assertEqual(self.assess()["candidate"], "ancient")
        self.assertEqual(self.scores["ancient"], 19)
        self.body["surveyed"] = False
        self.assertEqual(self.assess()["status"], "Unidentified")

    def test_shield_measurements_and_actual_fire_are_capped(self):
        ship = card("one", "Combat observations", row("Shield strength", "9"),
                    row("Missile defence", "Observed in formation"))
        self.contact["classCards"] = [ship, ship, dict(ship, name="Stale", stale=True)]
        self.assess()
        self.assertEqual(self.scores["raider"], 0)
        self.assertEqual(self.scores["ancient"], 0)
        ship["sections"][0]["rows"].append(row("Total energy point defence shots", "400"))
        self.contact["classCards"] += [dict(ship, id=i, name=i) for i in ("Two", "Three")]
        self.assess()
        self.assertEqual((self.scores["swarm"], self.scores["raider"], self.scores["ancient"]), (-8, -8, -12))

    def test_biology_requires_all_revealed_values_and_one_direct_link(self):
        self.contact["links"] = ["species:10"]
        for expected, readings in xeno_signals._TOLERANCES.items():
            facts = ["Breathing gas", "Breathing gas partial pressure", "Temperature", "Gravity",
                     "Maximum atmospheric pressure"]
            data = [row(k, v, status="Confirmed") for k, v in zip(facts, ("Oxygen", *readings))]
            self.campaign["xenology"]["species:10"] = dict(kind="species", classification="species",
                                                         sections=[dict(title="Biology", rows=data)])
            self.assertEqual(self.assess()["candidate"], expected)
            data[-1]["status"] = "Unknown"
            self.assertEqual(self.assess()["status"], "Unidentified")
        data[-1]["status"] = "Confirmed"
        self.contact["links"].append("species:12")
        self.assertEqual(self.assess()["status"], "Unidentified")
        self.contact["links"].pop()
        self.campaign["xenoOwnSpecies"] = ["species:10"]
        self.assertEqual(self.assess()["status"], "Unidentified")

    def test_arrival_waves_and_gate_raids_are_local_and_attributed(self):
        first = dict(type="Rift transit", systemId=1, time=DAY, day="2050-01-02", direction="arrival")
        events = [first, dict(first, time=2 * DAY, day="2050-01-03")]
        self.contact["_observed"] = {"events": events}
        self.assertEqual(self.assess()["candidate"], "invader")
        self.assertEqual((self.scores["invader"], self.scores["raider"]), (36, -12))
        events[1]["systemId"] = 2
        self.assess()
        self.assertEqual(self.scores["invader"], 32)
        events[0]["type"] = "Gate transit"
        events[1]["type"] = "Raid"
        self.assertEqual(self.assess()["candidate"], "raider")
        self.assertEqual((self.scores["raider"], self.scores["invader"]), (36, -12))
        events[1]["systemId"] = 1
        self.assess()
        self.assertEqual(self.scores["raider"], 40)
        self.contact["observations"]["ambiguous"] = True
        self.assertEqual(self.assess()["status"], "Unidentified")

    def test_separate_worlds_cannot_supply_a_swarm_group(self):
        self.body["minerals"] = [{"amount": 1000}]
        self.campaign["bodies"]["10"] = dict(self.body, bodyId=10, name="Harbour", minerals=[])
        classes = [design(i, size, 5000) for i, size in enumerate([500, 500, 9000, 800], 1)]
        for day, count in [(1, 1), (32, 3)]:
            old = deepcopy(self.contact)
            ships = [vessel(i) for i in range(1, count + 1)] + [dict(vessel(4), bodyId=11)]
            self.contact["observations"] = dict(ships=ships, classes=classes)
            self.campaign["gameTime"] = day * DAY
            xeno_encounters.record(self.contact, old, self.campaign)
        self.assertEqual(self.assess()["status"], "Unidentified")
        self.assertEqual(self.scores["swarm"], 11)

    def test_treaty_requires_both_sides_and_snapshot_filters_internal_keys(self):
        grant = row("Trade", "We grant: Granted · They grant: None")
        self.contact["sections"] = [dict(title="Treaty rights", rows=[grant])]
        self.assertEqual(self.assess()["status"], "Unidentified")
        grant["value"] = "We grant: Granted · They grant: Granted"
        result = self.assess()
        self.assertEqual(result["candidate"], "conventional")
        self.assertEqual(self.scores["conventional"], 18)
        result["profiles"][0]["categories"][0]["debug"] = "INTERNAL"
        snapshot = xeno_reports._snapshot({"assessment": result})
        self.assertNotIn("INTERNAL", json.dumps(snapshot))
        self.assertEqual(len(snapshot["assessment"]["profiles"][0]["categories"]), 6)
