"""Regression coverage for notification cycles, archival and type preferences."""

from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from archive import Archive
import notifications
from source import ArchiveError
from test_archive import make_game_file


class NotificationTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        root = Path(temp.name)
        source = root / "source.db"
        make_game_file(source)
        self.data = root / "archive"
        self.archive = Archive(self.data)
        self.archive.setup({"databasePath": str(source), "gameId": 8, "raceId": 123})
        self.archive.settings({"notifications": {"syncResults": False}})
        self.archive.sync({})

    def add(self, kind, key, action=None):
        with self.archive.connect(write=True) as conn:
            notifications.add(conn, kind, key, key, key=key, action=action)

    def test_successful_sync_separates_cycles_even_at_same_wall_clock_time(self):
        with patch("notifications.utc_now", return_value="2000-01-01T00:00:00.000Z"):
            self.add("report-complete", "earlier", {"kind": "event-report", "label": "Open report"})
            self.assertEqual(self.archive.state({})["unreadNotifications"], 1)
            self.archive.sync({})
            self.add("report-complete", "earlier")
            self.add("report-complete", "later")
        current = self.archive.notifications({})
        archived = self.archive.notifications({"view": "archived"})
        self.assertEqual([item["title"] for item in current["items"]], ["later"])
        earlier = next(item for item in archived["items"] if item["title"] == "earlier")
        self.assertEqual(earlier["action"]["label"], "Open report")
        self.assertEqual(current["unreadCount"], archived["unreadCount"])
        self.archive.notificationAction({"action": "markAllRead", "view": "archived"})
        self.assertEqual(self.archive.state({})["unreadNotifications"], 1)
        self.assertEqual(self.archive.notifications({"view": "archived", "unreadOnly": True})["items"], [])

    def test_dismiss_and_mute_are_distinct_and_mutes_survive_reopening(self):
        self.add("report-complete", "first")
        self.add("report-complete", "second")
        self.add("database-error", "unrelated")
        first = next(item for item in self.archive.notifications({})["items"] if item["title"] == "first")
        result = self.archive.notificationAction({"action": "dismiss", "id": first["id"]})
        self.assertEqual({item["title"] for item in result["items"]}, {"second", "unrelated"})
        self.assertEqual(result["mutedTypes"], [])
        result = self.archive.notificationAction({"action": "muteType", "type": "report-complete"})
        self.assertEqual([item["title"] for item in result["items"]], ["unrelated"])
        self.archive = Archive(self.data)
        self.add("report-complete", "muted event")
        archived = self.archive.notifications({"view": "archived"})
        self.assertEqual(archived["mutedTypes"], [{"type": "report-complete", "label": "Report completions"}])
        titles = {item["title"] for item in archived["items"]}
        self.assertTrue({"first", "second"}.issubset(titles))
        self.assertNotIn("muted event", titles)
        self.archive.notificationAction({"action": "unmuteType", "type": "report-complete"})
        self.add("report-complete", "resumed")
        result = self.archive.notifications({})
        self.assertEqual({item["title"] for item in result["items"]}, {"resumed", "unrelated"})
        self.assertEqual(result["mutedTypes"], [])
        with self.assertRaises(ArchiveError):
            self.archive.notificationAction({"action": "muteType", "type": "unknown"})

    def test_legacy_rows_use_last_sync_and_migrate_on_write(self):
        with self.archive.connect(write=True) as conn:
            conn.execute("DROP TABLE IF EXISTS archive_notifications")
            conn.execute("""CREATE TABLE archive_notifications (
                id TEXT PRIMARY KEY, kind TEXT NOT NULL, severity TEXT NOT NULL, title TEXT NOT NULL,
                message TEXT NOT NULL, action TEXT, created_at TEXT NOT NULL, read INTEGER NOT NULL DEFAULT 0,
                dismissed INTEGER NOT NULL DEFAULT 0
            )""")
            conn.executemany("""INSERT INTO archive_notifications (id, kind, severity, title, message, created_at)
                VALUES (?, 'report-complete', 'info', ?, 'message', ?)
            """, [("a" * 64, "old", "2000-01-01T00:00:00.000Z"), ("b" * 64, "new", "3000-01-01T00:00:00.000Z")])
        self.assertEqual([item["title"] for item in self.archive.notifications({})["items"]], ["new"])
        self.assertEqual([item["title"] for item in self.archive.notifications({"view": "archived"})["items"]], ["old"])
        self.add("report-complete", "post-upgrade")
        self.assertEqual(self.archive.state({})["unreadNotifications"], 2)
        self.archive.sync({})
        self.assertEqual(self.archive.notifications({})["items"], [])
        self.assertEqual({item["title"] for item in self.archive.notifications({"view": "archived"})["items"]},
                         {"old", "new", "post-upgrade"})

    def test_archived_paging_and_deleted_report_keeps_card_without_action(self):
        with self.archive.connect(write=True) as conn:
            for index in range(notifications.PAGE_SIZE + 1):
                notifications.add(conn, "report-complete", "Report", str(index), key=index,
                                  action={"kind": "event-report", "label": "Open report"})
            notifications.dismiss_report(conn, 0)
        deleted = next(item for item in self.archive.notifications({"view": "archived"})["items"]
                       if item["message"] == "0")
        self.assertEqual(deleted["message"], "0")
        self.assertIsNone(deleted["action"])
        self.archive.sync({})
        options = {"view": "archived", "unreadOnly": True}
        first = self.archive.notifications(options)
        next_page = self.archive.notifications(options | {"page": 2})
        self.assertTrue(first["hasMore"])
        self.assertEqual(len(first["items"]), notifications.PAGE_SIZE)
        self.assertTrue(next_page["items"])
        self.assertFalse({item["id"] for item in first["items"]} & {item["id"] for item in next_page["items"]})


if __name__ == "__main__":
    unittest.main()
