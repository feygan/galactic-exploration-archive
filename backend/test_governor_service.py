"""Exercise colony fit, eligibility and local governor appointments."""

import copy
import unittest
from unittest.mock import patch

import governor_service
from source import ArchiveError


def colony(identity, title, role, *, population=50):
    return {
        "colonyId": identity, "name": title, "bodyId": identity + 100,
        "populationMillions": population, "type": f"{title} colony",
        "facilities": [{"name": role, "amount": 5, "roles": [role]}],
        "shipyards": [],
    }


def admin(identity, skills=(), *, traits=(), posting=None, protected=None, rating=4):
    return {
        "commanderId": identity, "name": f"Administrator {identity}", "status": "active",
        "branch": "administrator", "assignment": f"Governor of colony {posting}" if posting else "Unassigned",
        "careerStartDate": "2200-01-01", "traits": list(traits),
        "skills": [{"name": name, "value": value, "unit": "%"} for name, value in skills],
    }, {
        "commanderId": identity, "qualification": rating, "assigned": posting is not None,
        "colonyId": posting, "protected": protected,
    }


def record_for(*administrators):
    target = colony(10, "Mining", "extraction")
    other = colony(11, "Industrial", "manufacturing")
    people = {}
    candidates = {}
    for person, post in administrators:
        key = str(person["commanderId"])
        people[key], candidates[key] = person, post
    return {"settings": {}, "campaign": {
        "gameDate": "2220-01-01",
        "colonyDirectory": {"records": {"10": target, "11": other}},
        "commanderDirectory": {"records": people},
        "governorDirectory": {"version": 1, "available": True, "colonies": {
            "10": {"requirement": 3, "incumbentId": 90},
            "11": {"requirement": 3, "incumbentId": None},
        }, "candidates": candidates},
    }}


class GovernorServiceTest(unittest.TestCase):
    request = {"colonyId": 10}

    def test_mining_bonus_outweighs_irrelevant_specialty_and_respects_override(self):
        record = record_for(admin(1, [("Mining", 20)]),
                            admin(2, [("Research Bonus", 25), ("Production", 20)]))
        before = copy.deepcopy(record)
        view = governor_service.selection(record, self.request)
        self.assertEqual(view["effectivePriority"], "Mining")
        self.assertEqual([item["commanderId"] for item in view["candidates"]], [1, 2])
        self.assertIn("+20% Mining", view["candidates"][0]["reasons"][0])
        self.assertEqual(view["candidates"][1]["bonuses"], [])
        self.assertEqual(before, record)
        view = governor_service.selection(record, self.request | {"priority": "industry"})
        self.assertEqual(view["candidates"][0]["commanderId"], 2)
        self.assertEqual(view["effectivePriority"], "Industry")

    def test_transfers_require_opt_in_and_protection_is_always_enforced(self):
        record = record_for(admin(1, [("Mining", 20)]), admin(2, [("Mining", 25)], posting=11),
                            admin(3, posting=11, protected="Sector governor"), admin(4, rating=2),
                            admin(90, posting=10))
        safe = governor_service.selection(record, self.request)
        self.assertEqual([item["commanderId"] for item in safe["candidates"]], [1])
        self.assertEqual(safe["currentGovernor"]["commanderId"], 90)
        transfers = governor_service.selection(record, self.request | {"allowTransfers": True})
        self.assertEqual({item["commanderId"] for item in transfers["candidates"]}, {1, 2})
        transferee = next(item for item in transfers["candidates"] if item["commanderId"] == 2)
        self.assertEqual(transferee["sourceColony"], {"colonyId": 11, "name": "Industrial"})
        self.assertGreater(transferee["factors"]["transferCost"], 0)

    def test_manual_simulated_and_aurora_incumbent_are_distinct(self):
        record = record_for(admin(1, [("Mining", 20)]), admin(2, [("Research Bonus", 25)]), admin(90, posting=10))
        native = copy.deepcopy(record["campaign"])
        with patch("governor_service.random.choices", side_effect=lambda pool, **_: [pool[0]]) as draw:
            simulated = governor_service.appoint(record, self.request)["appointment"]
        self.assertEqual([item["commanderId"] for item in draw.call_args.args[0]], [1])
        self.assertEqual(simulated["choice"], "simulated")
        self.assertIn("the mining cooperatives", simulated["narrative"].lower())
        manual = governor_service.appoint(record, self.request | {"commanderId": 2, "method": "council"})["appointment"]
        self.assertEqual(manual["choice"], "manual")
        self.assertIn("council", manual["narrative"])
        self.assertEqual(governor_service.appointment_for(record, 10), manual)
        self.assertEqual(native, record["campaign"])
        with self.assertRaises(ArchiveError):
            governor_service.appoint(record, self.request | {"commanderId": 999})
        self.assertEqual(governor_service.appointment_for(record, 10), manual)

    def test_traits_are_contextual_and_limited_to_five_points(self):
        record = record_for(admin(1, traits=["Vegetarian", "Superstitious"]),
                            admin(2, traits=["Delegates easily", "Organised", "Cautious"]))
        colony_record = record["campaign"]["colonyDirectory"]["records"]["10"]
        colony_record["facilities"].append({"name": "Factory", "amount": 5, "roles": ["manufacturing", "logistics"]})
        colony_record["unrest"] = 5
        rows = {item["commanderId"]: item for item in governor_service.selection(record, self.request)["candidates"]}
        self.assertEqual(rows[1]["factors"]["traits"], 0)
        self.assertEqual(rows[2]["factors"]["traits"], 5)
        self.assertIn("Delegates easily", {item["name"] for item in rows[2]["traitsInSelection"]})
        story = governor_service.appoint(record, self.request | {"commanderId": 1})["appointment"]["narrative"]
        self.assertIn("good-luck ritual", story)

    def test_roots_distinguish_recorded_postings_from_archive_homeworld(self):
        record = record_for(admin(1), admin(2), admin(3))
        people = record["campaign"]["commanderDirectory"]["records"]
        people["1"]["origin"] = {"colonyId": 10, "bodyId": 110, "world": "Mining"}
        people["2"]["timeline"] = [{"description": "Assigned to Mining."}]
        people["3"]["homeworld"] = "Mining"
        rows = {item["commanderId"]: item for item in governor_service.selection(record, self.request)["candidates"]}
        self.assertGreater(rows[2]["factors"]["localRoots"], rows[1]["factors"]["localRoots"])
        self.assertGreater(rows[1]["factors"]["localRoots"], rows[3]["factors"]["localRoots"])
        self.assertTrue(any("Archive lore" in reason for reason in rows[1]["reasons"]))

    def test_mineral_pressure_enables_economic_transition(self):
        record = record_for(admin(1, [("Mining", 20)]), admin(2, [("Production", 30), ("Logistics", 30)]))
        record["campaign"]["bodies"] = {"110": {"surveyed": True, "minerals": [{"amount": 0}]}}
        view = governor_service.selection(record, self.request)
        self.assertEqual(view["effectivePriority"], "Economic transition")
        self.assertEqual(view["candidates"][0]["commanderId"], 2)
        self.assertTrue(view["pressures"])

    def test_lore_reservations_and_unknown_native_requirements(self):
        record = record_for(admin(1), admin(2))
        governor_service.appoint(record, self.request | {"commanderId": 1})
        record["campaign"]["academyDirectory"] = {"records": {"99": {}}}
        record["settings"]["academyProfiles"] = {"99": {"appointment": {"commanderId": 2, "name": "Administrator 2"}}}
        self.assertEqual(governor_service.selection(record, {"colonyId": 11})["candidates"], [])
        self.assertEqual(governor_service.reserved_governor_ids(record), {1})
        record["campaign"]["governorDirectory"]["colonies"]["10"]["requirement"] = None
        self.assertEqual(governor_service.selection(record, self.request)["status"], "unavailable")
        del record["campaign"]["governorDirectory"]
        self.assertEqual(governor_service.selection(record, self.request)["status"], "needs-sync")

    def test_uninhabited_site_does_not_have_popular_election(self):
        record = record_for(admin(1))
        record["campaign"]["colonyDirectory"]["records"]["10"]["populationMillions"] = 0
        view = governor_service.selection(record, self.request)
        self.assertEqual(view["settings"]["method"], "council")
        self.assertNotIn("election", [item["id"] for item in view["options"]["methods"]])


if __name__ == "__main__":
    unittest.main()
