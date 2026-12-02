"""Exercise the Cartography and Government overview reads on a synced fixture."""

import json
import unittest

from group_overviews import overview
from source import ArchiveError
import test_sector_data


def section(result, title):
    return next(section for section in result["sections"] if section["title"] == title)


def counts(result):
    return {item["label"]: item["value"] for item in result["metrics"]}


class GroupOverviewTests(unittest.TestCase):
    def setUp(self):
        fixture = test_sector_data.SectorDataTests()
        fixture.setUp()
        self.addCleanup(fixture.doCleanups)
        self.fixture = fixture
        self.record = fixture.sync()

    def cartography(self):
        return overview(self.record, {"group": "cartography"})

    def government(self):
        return overview(self.record, {"group": "government"})

    def test_cartography_preserves_scope_and_counts_reciprocal_links_once(self):
        self.fixture.update_save("INSERT INTO FCT_RaceJumpPointSurvey VALUES (8,123,20,1,1);")
        self.record = self.fixture.sync()
        result = self.cartography()
        self.assertEqual(counts(result), {"Discovered systems": 2, "Recorded bodies": 2,
                                          "Geological surveys": 1, "Explored connections": 1})
        self.assertEqual(section(result, "Latest discoveries")["items"][0]["target"],
                         {"kind": "system", "systemId": 2})
        self.assertEqual(section(result, "Jump frontier")["items"][0]["target"],
                         {"kind": "system", "systemId": 1})
        self.assertEqual(len(section(result, "Route ledger")["items"]), 2)
        self.assertNotIn("Hidden", json.dumps(result))

    def test_cartography_handles_unknown_surveys_dated_and_undated_systems(self):
        campaign = self.record["campaign"]
        campaign["systems"]["0"] = {"systemId": 0, "name": "Unnamed chart", "gameDate": None}
        campaign["bodies"]["101"]["surveyed"] = None
        campaign["coverage"]["jumps"] = False
        result = self.cartography()
        self.assertIsNone(counts(result)["Geological surveys"])
        self.assertIsNone(counts(result)["Explored connections"])
        self.assertFalse(section(result, "Survey queue")["items"])
        self.assertIn("Survey status is incomplete", section(result, "Survey queue")["description"])
        self.assertEqual(section(result, "Latest discoveries")["items"][-1], {
            "label": "Unnamed chart", "detail": "Discovery date unavailable · 0 recorded bodies",
            "target": {"kind": "system", "systemId": 0},
        })
        self.assertFalse(section(result, "Jump frontier")["items"])

    def test_government_counts_own_charted_sites_and_links_native_posts(self):
        result = self.government()
        self.assertEqual(counts(result), {"Sectors": 2, "Inhabited colonies": 1,
                                          "Surface population (millions)": 850, "Active commanders": 6})
        self.assertEqual(section(result, "Sector administrations")["items"][0]["target"],
                         {"kind": "sector", "sectorId": 1})
        self.assertEqual(section(result, "Major settlements")["items"][0]["target"],
                         {"kind": "colony", "colonyId": 11})
        self.assertEqual(section(result, "Civil posts")["items"][0]["target"],
                         {"kind": "commander", "commanderId": 57})
        self.assertEqual(section(result, "Civil posts")["items"][1]["target"],
                         {"kind": "sector", "sectorId": 2})
        for name in ("Hidden island", "Undiscovered habitat", "Other campaign colony", "NPC Sector"):
            self.assertNotIn(name, json.dumps(result))

    def test_government_honours_hidden_colonies_and_missing_coverage(self):
        self.fixture.archive.setColonyRemoved({"colonyId": 11, "removed": True})
        self.record = self.fixture.archive.read_previous()[1]
        self.assertFalse(section(self.government(), "Major settlements")["items"])
        self.assertEqual(counts(self.government())["Inhabited colonies"], 1)
        campaign = self.record["campaign"]
        campaign["colonyDirectory"]["records"]["20"]["populationMillions"] = None
        campaign["sectorDirectory"]["available"] = False
        del campaign["commanderDirectory"]
        result = self.government()
        self.assertTrue(all(value is None for value in counts(result).values()))
        self.assertFalse(section(result, "Sector administrations")["items"])
        self.assertIn("sync the Archive", result["briefing"][2]["text"])

    def test_read_only_validation_and_approved_civilisation_name(self):
        before = self.fixture.save.read_bytes()
        snapshot = self.fixture.archive.file.read_bytes()
        self.record["settings"]["branding"]["name"] = "Named Directorate"
        original = json.dumps(self.record)
        self.assertEqual(self.government()["civilisation"], "Named Directorate")
        self.assertEqual(self.cartography()["civilisation"], "Named Directorate")
        with self.assertRaises(ArchiveError):
            overview(self.record, {"group": "unknown"})
        self.assertEqual(json.dumps(self.record), original)
        self.assertEqual(self.fixture.archive.file.read_bytes(), snapshot)
        self.assertEqual(self.fixture.save.read_bytes(), before)
