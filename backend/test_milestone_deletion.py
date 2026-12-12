"""Only a confirmed player milestone can be removed through the History API."""

from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from archive import Archive
from source import ArchiveError
from test_archive import make_game_file


class MilestoneDeleteTest(unittest.TestCase):
    def test_only_remove_the_confirmed_player_milestone(self):
        with TemporaryDirectory() as folder:
            source = Path(folder) / "campaign.db"
            make_game_file(source)
            original = source.read_bytes()
            archive = Archive(Path(folder) / "archive")
            archive.setup({"databasePath": str(source), "gameId": 8, "raceId": 123})
            before = archive.history({})
            snapshot = before["snapshots"][0]["id"]
            saved_map = archive.historyMap({"snapshotId": snapshot})
            created = archive.createMilestone({"title": "First expedition", "snapshotId": snapshot})
            selected = next(item for item in created["milestones"] if item["provenance"] == "manual")
            archive.createMilestone({"title": "Second expedition", "snapshotId": snapshot})
            discovery = next(item for item in before["milestones"] if item["kind"] == "discovery")
            removal = {"milestoneId": selected["id"], "confirmDeletion": True}
            for invalid in ({"confirmDeletion": "true"}, {"confirmDeletion": False}, {"milestoneId": snapshot},
                            {"milestoneId": discovery["id"]}, {"milestoneId": "0" * 32}, {"milestoneId": []}):
                with self.subTest(invalid=invalid), self.assertRaises(ArchiveError):
                    archive.deleteMilestone(removal | invalid)
            self.assertEqual(archive.deleteMilestone(removal), {"removed": True})
            with self.assertRaises(ArchiveError):
                archive.deleteMilestone(removal)
            current = archive.history({"pagination": {"tab": "milestones", "page": 0}})
            self.assertEqual([item["title"] for item in current["items"] if item["provenance"] == "manual"],
                             ["Second expedition"])
            self.assertIn(discovery, archive.history({})["milestones"])
            self.assertEqual(archive.historyMap({"snapshotId": snapshot}), saved_map)
            self.assertEqual(source.read_bytes(), original)
