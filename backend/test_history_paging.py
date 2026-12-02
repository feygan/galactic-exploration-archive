"""Regression coverage for bounded Historical Archive responses."""

from contextlib import closing
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
import unittest

from archive import Archive
from source import ArchiveError
from test_archive import make_game_file


class HistoryPagingTest(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        folder = Path(directory.name)
        source = folder / "fixture.db"
        make_game_file(source)
        with closing(sqlite3.connect(source)) as game, game:
            game.execute("INSERT INTO DIM_EventType VALUES (501, 'Fixture operation')")
            game.executemany("INSERT INTO FCT_GameLog VALUES (8, 123, 0, ?, ?, 501, ?, 1, 0)", [
                (43200 + index * 2400, index + 10, f"Fixture event {index}") for index in range(61)
            ])
        self.archive = Archive(folder / "archive")
        self.archive.setup({"databasePath": str(source), "gameId": 8, "raceId": 123})

    def page(self, tab="timeline", page=0, focus=None, **criteria):
        return self.archive.history(criteria | {"pagination": {"tab": tab, "page": page, "focusEventId": focus}})

    def test_exact_type_pages_are_bounded_ordered_and_support_deep_links(self):
        category = {"category": "aurora:501"}
        legacy = self.archive.history(category)
        expected = [item["id"] for item in legacy["timeline"]]
        self.assertEqual(len(expected), 61)
        self.assertTrue(legacy["snapshots"])

        first = self.page(**category)
        self.assertEqual(first["pagination"], {"page": 0, "pageSize": 24, "tab": "timeline", "total": 61})
        self.assertEqual([item["id"] for item in first["items"]], expected[:24])
        self.assertTrue(all(item["typeLabel"] == "Fixture operation" and "evidence" not in item
                            for item in first["items"]))
        self.assertFalse(first["snapshots"])

        older = self.page(page=1, **category)
        self.assertEqual([item["id"] for item in older["items"]], expected[24:48])
        last = self.page(page=99, **category)
        self.assertEqual(last["pagination"]["page"], 2)
        self.assertEqual([item["id"] for item in last["items"]], expected[48:])

        focused = self.page(focus=expected[55], **category)
        self.assertEqual(focused, last)
        filtered = self.page(focus=expected[55], startDate="2050-01-03", **category)
        self.assertTrue(filtered["items"])
        self.assertNotIn(expected[55], {item["id"] for item in filtered["items"]})
        self.assertLess(filtered["pagination"]["total"], 61)

    def test_journal_and_milestones_keep_legacy_content_and_map_links(self):
        category = {"category": "aurora:501"}
        first = self.page(**category)["items"][0]
        self.archive.eventAction({"eventId": first["id"], "action": "saveToJournal"})
        journal = self.page(tab="journal", **category)
        self.assertEqual([item["id"] for item in journal["items"]], [first["id"]])
        self.assertEqual(journal["items"][0]["journalReason"], "saved")

        milestones = self.page(tab="milestones")
        self.assertTrue(milestones["items"])
        self.assertTrue(all(item["kind"] == "discovery" and item["reportCount"] >= 0
                            for item in milestones["items"]))
        [snapshot] = milestones["snapshots"]
        self.assertEqual(self.archive.createMilestone({
            "title": "New chart", "snapshotId": snapshot["id"], "returnHistory": False,
        }), {"created": True})
        [created] = [item for item in self.page(tab="milestones")["items"] if item["provenance"] == "manual"]
        self.assertEqual(created["snapshotId"], snapshot["id"])
        self.assertEqual(created["title"], "New chart")
        self.assertTrue(self.page(tab="milestones", focus=created["id"])["items"])

    def test_paging_options_are_validated(self):
        for options in (None, {"tab": [], "page": 0}, {"tab": "timeline", "page": False},
                        {"tab": "timeline", "page": 0, "focusEventId": ""}):
            with self.subTest(options=options), self.assertRaises(ArchiveError):
                self.archive.history({"pagination": options})
