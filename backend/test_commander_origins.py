"""Cover timeline limits, missing evidence, and persistent lore for new rosters."""

import unittest

from commander_origins import inhabited_colonies, possible_origins, synchronise


def commander(key, name, start="2140-01-01"):
    return {"commanderId": key, "name": name, "branch": "administrator", "careerStartDate": start}


def colony(key, world, system, population, roles=()):
    return {
        "colonyId": key, "bodyId": key + 100, "bodyName": world, "systemId": system, "systemName": f"Sector {system}",
        "populationMillions": population, "typeEvidence": [{"roles": list(roles)}],
    }


def snapshot(people, colonies, day="2150-01-01"):
    return {
        "gameId": 1, "identity": {"raceId": 2}, "gameDate": day,
        "commanderDirectory": {"records": {str(person["commanderId"]): person for person in people}},
        "colonyDirectory": {"records": {str(site["colonyId"]): site for site in colonies}},
        "systems": {
            "1": {"gameDate": "2100-01-01", "discoveredTime": 0},
            "2": {"gameDate": "2149-01-01", "discoveredTime": 10},
        },
    }


class CommanderOriginTests(unittest.TestCase):
    def test_prefers_early_habitation_and_limits_large_colony_weight(self):
        person = commander(11, "Morgan Tan") | {"graduationAge": 25}
        small = colony(1, "Gannet", 1, 1)
        large = colony(2, "Marsh", 1, 9000)
        archive = snapshot([person], [small, large])
        observed = {"1": {"observedOn": "2135-04-04"}, "2": {"observedOn": "2136-01-01"}}
        options = list(possible_origins(archive, inhabited_colonies(archive), observed, person))
        self.assertEqual([row[2] for row in options], ["inhabited-in-childhood", "inhabited-before-service"])
        self.assertLess(options[1][1] / options[0][1], 5)

    def test_excludes_empty_unknown_and_later_discovered_worlds(self):
        person = commander(11, "Morgan Tan") | {"graduationAge": 25, "traits": ["Delegates easily"]}
        earlier = colony(3, "Puck", 1, 4, ("extraction",))
        campaign = snapshot([person], [
            colony(1, "Empty", 1, 0), colony(2, "Unknown", 1, None),
            earlier, colony(4, "Late", 2, 1000000),
        ])
        synchronise({}, campaign, previous=snapshot([], [earlier], "2125-01-01"))
        self.assertEqual(person["origin"]["world"], "Puck")
        self.assertIn("Ore shipments", person["origin"]["biography"])
        self.assertIn("delegating responsibility", person["origin"]["biography"])

    def test_backfill_waits_for_a_populated_world_and_stays_stable(self):
        record = {}
        first = commander(11, "Morgan Tan")
        unobserved = snapshot([first], [])
        synchronise(record, unobserved)
        self.assertNotIn("origin", first)
        known = colony(6, "Wetland", 1, 3)
        second = snapshot([first], [known])
        synchronise(record, second, previous=unobserved)
        replacement_site = colony(7, "Sky", 1, 90)
        new_arrival = commander(12, "Reid Ng")
        next_posting = commander(11, "Morgan Tan") | {"assigned": True, "assignment": "Mining governor"}
        third = snapshot([new_arrival, next_posting], [replacement_site])
        synchronise(record, third, previous=second)
        self.assertEqual(next_posting["origin"]["world"], "Wetland")
        self.assertIn("Mining governor", next_posting["origin"]["biography"])
        self.assertEqual(new_arrival["origin"]["world"], "Sky")

    def test_reused_personnel_id_does_not_inherit_the_removed_persons_origin(self):
        record = {}
        prior = snapshot([commander(7, "First Commander")], [colony(1, "Wetland", 1, 10)])
        synchronise(record, prior)
        replacement = commander(7, "Another Commander")
        current = snapshot([replacement], [colony(3, "Marsh", 1, 4)])
        synchronise(record, current, previous=prior)
        self.assertEqual(replacement["origin"]["world"], "Marsh")

    def test_name_correction_with_known_history_preserves_origin(self):
        record = {}
        known = {"educationColonyId": 7, "timeline": [
            {"date": "2145-01-01", "description": "Awarded for restoring the port at Wetland"},
        ]}
        old_name = commander(12, "Reid Ng") | known
        prior = snapshot([old_name], [colony(1, "Wetland", 1, 10)])
        synchronise(record, prior)
        new_name = commander(12, "Reed Ng") | known
        current = snapshot([new_name], [colony(3, "Marsh", 1, 4)])
        synchronise(record, current, previous=prior)
        self.assertEqual(new_name["origin"]["world"], "Wetland")
