"""Exercise sector ranking, appointments and shared posting safeguards."""

import copy
import unittest
from unittest.mock import patch

import academy_service
import governor_service
import sector_governor
from source import ArchiveError
from test_governor_service import admin, colony, record_for


def sector_record(*administrators):
    record = record_for(*administrators)
    campaign = record["campaign"]
    colonies = campaign["colonyDirectory"]["records"]
    colonies["12"] = colony(12, "Shipyard", "shipbuilding", population=1000)
    colonies["13"] = colony(13, "Deep Mine", "extraction")
    campaign["sectorDirectory"] = {"version": 1, "available": True, "records": {
        "20": {"sectorId": 20, "name": "Frontier Sector", "requirement": 6, "incumbentId": 90,
               "currentGovernor": {"commanderId": 90, "name": "Native Governor"},
               "headquarters": colonies["12"], "colonies": [colonies[key] for key in ("10", "11", "13")]},
        "21": {"sectorId": 21, "name": "Second Sector", "requirement": 2, "colonies": [colonies["12"]]},
    }}
    return record


class SectorGovernorTest(unittest.TestCase):
    request = {"sectorId": 20}

    def test_member_colonies_drive_the_default_and_governor_bonuses_show_sector_effect(self):
        record = sector_record(admin(1, [("Mining", 28)], rating=6), admin(2, [("Shipbuilding", 30)], rating=6),
                               admin(3, [("Mining", 30)], rating=5), admin(90, rating=6))
        view = sector_governor.selection(record, self.request)
        self.assertEqual(view["requirement"], 6)
        self.assertEqual(view["effectivePriority"], "Mining and Production")
        self.assertEqual(view["settings"]["method"], "council")
        self.assertEqual(view["currentGovernor"]["commanderId"], 90)
        self.assertEqual([item["commanderId"] for item in view["candidates"]], [1, 2])
        self.assertEqual(view["candidates"][0]["bonuses"], [{"name": "Mining", "value": 28, "unit": "%", "sectorValue": 7}])
        self.assertEqual(view["candidates"][1]["bonuses"], [])
        manual = sector_governor.selection(record, self.request | {"priority": "shipbuilding"})
        self.assertEqual(manual["candidates"][0]["commanderId"], 2)

    def test_sector_record_keeps_native_data_and_blocks_double_bookings(self):
        record = sector_record(admin(1, rating=6), admin(2, posting=11, rating=6),
                               admin(3, posting=11, protected="Governor of one of the three largest governed colonies", rating=6),
                               admin(4, rating=6), admin(5, rating=6))
        governor_service.appoint(record, {"colonyId": 10, "commanderId": 4})
        record["campaign"]["academyDirectory"] = {"records": {"40": {}}}
        record["settings"]["academyProfiles"] = {"40": {"appointment": {"commanderId": 5, "name": "Administrator 5"}}}
        before = copy.deepcopy(record["campaign"])
        view = sector_governor.selection(record, self.request)
        self.assertEqual([item["commanderId"] for item in view["candidates"]], [1])
        view = sector_governor.appoint(record, self.request | {"commanderId": 2, "allowTransfers": True})
        self.assertEqual(view["appointment"]["sourceColony"], {"colonyId": 11, "name": "Industrial"})
        self.assertIn("handover", view["appointment"]["narrative"])
        self.assertEqual(view["appointment"], sector_governor.appointment_for(record, 20))
        self.assertEqual(record["campaign"], before)
        second = sector_governor.selection(record, {"sectorId": 21, "allowTransfers": True})
        self.assertEqual([item["commanderId"] for item in second["candidates"]], [1])
        colony_view = governor_service.selection(record, {"colonyId": 10, "allowTransfers": True})
        self.assertNotIn(2, [item["commanderId"] for item in colony_view["candidates"]])
        academy = {"colonyId": 40, "installationCount": 2}
        snapshot = {"records": {"40": academy}, "candidates": {
            "2": {"branch": "administrator", "assigned": True, "qualification": 6},
        }}
        with patch.object(academy_service, "directory", return_value=snapshot):
            self.assertEqual(academy_service.simulate(record, academy, {"academyType": "civic"}), (None, 0))

    def test_insufficient_evidence_and_uninhabited_sector(self):
        record = sector_record(admin(1, rating=6))
        sector = record["campaign"]["sectorDirectory"]["records"]["20"]
        for member in sector["colonies"]:
            member["populationMillions"] = 0
        view = sector_governor.selection(record, self.request)
        self.assertNotIn("election", [item["id"] for item in view["options"]["methods"]])
        sector["requirement"] = None
        self.assertEqual(sector_governor.selection(record, self.request)["status"], "unavailable")
        with self.assertRaises(ArchiveError):
            sector_governor.appoint(record, self.request)
        record["campaign"]["sectorDirectory"] = {"version": 1, "available": False, "records": {}}
        self.assertEqual(sector_governor.selection(record, self.request)["status"], "unavailable")
        del record["campaign"]["sectorDirectory"]
        self.assertEqual(sector_governor.selection(record, self.request)["status"], "needs-sync")


if __name__ == "__main__":
    unittest.main()
