"""Exercise deliberate changes to local origins without touching Aurora."""

from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from archive import Archive
from commander_origins import synchronise, update_origin
from source import ArchiveError
from test_archive import make_game_file
from test_commander_data import add_personnel
from test_commander_origins import colony, commander, snapshot
from test_naval import add_naval_fixture


class CommanderOriginEdits(unittest.TestCase):
    def setUp(self):
        self.person = commander(11, "Morgan Tan") | {"status": "active", "graduationWorld": "Earth"}
        self.worlds = [colony(1, "Orchid", 1, 4), colony(2, "Venus", 1, 1),
                       colony(3, "Too late", 2, 500), colony(4, "Empty", 1, 0)]
        self.record = {"campaign": snapshot([self.person], self.worlds)}
        synchronise(self.record, self.record["campaign"])
        self.delete = {"commanderId": 11, "action": "delete", "confirmDeletion": True}
        self.regenerate = self.delete | {"action": "regenerate"}

    def test_new_home_uses_another_eligible_world_and_survives_sync(self):
        old = self.person["origin"]
        update_origin(self.record, self.regenerate)
        new = self.person["origin"]
        self.assertEqual({old["world"], new["world"]}, {"Orchid", "Venus"})
        self.assertIn(new["world"], new["biography"])
        fresh = {key: value for key, value in self.person.items() if key != "origin"}
        synchronise(self.record, snapshot([fresh], self.worlds), previous=self.record["campaign"])
        self.assertEqual(new, fresh["origin"])

    def test_recycled_id_does_not_inherit_the_earlier_opt_out(self):
        update_origin(self.record, self.delete)
        fresh = commander(11, "Another Person") | {"status": "active"}
        synchronise(self.record, snapshot([fresh], self.worlds), previous=self.record["campaign"])
        self.assertIn("origin", fresh)
        self.assertNotIn("originDeleted", fresh)

    def test_rejects_unconfirmed_wrong_identity_inactive_and_invalid_actions(self):
        original = deepcopy(self.record)
        for changes in ({"confirmDeletion": "true"}, {"commanderId": "11"}, {"commanderId": 22}, {"action": "edit"}):
            with self.assertRaises(ArchiveError):
                update_origin(self.record, self.delete | changes)
            self.assertEqual(self.record, original)
        for status in ("retired", "deceased"):
            self.person["status"] = status
            with self.assertRaises(ArchiveError):
                update_origin(self.record, self.delete)

    def test_no_eligible_home_keeps_prior_origin(self):
        self.record["campaign"]["colonyDirectory"]["records"] = {}
        original = deepcopy(self.record)
        with self.assertRaises(ArchiveError):
            update_origin(self.record, self.regenerate)
        self.assertEqual(self.record, original)

    def test_delete_sync_and_regenerate_through_archive(self):
        with TemporaryDirectory() as folder:
            source = Path(folder) / "test.db"
            make_game_file(source)
            add_naval_fixture(source)
            add_personnel(source)
            original = source.read_bytes()
            archive = Archive(Path(folder) / "archive")
            archive.setup({"databasePath": str(source), "gameId": 8, "raceId": 123})
            request = {"commanderId": 57}
            before = archive.commander(request)["commander"]
            report = archive.generateCommanderReport(request)["reports"][0]
            after = archive.updateCommanderOrigin(self.delete | request)["commander"]
            self.assertNotIn("origin", after)
            self.assertTrue(after["originDeleted"])
            for field in ("graduationWorld", "education", "homeworld", "timeline", "traits", "medals"):
                self.assertEqual(before.get(field), after.get(field))
            archive.sync({})
            self.assertNotIn("origin", archive.commander(request)["commander"])
            with self.assertRaises(ArchiveError):
                archive.updateCommanderOrigin(self.delete | request)
            restored = archive.updateCommanderOrigin(self.regenerate | request)["commander"]
            self.assertNotIn("originDeleted", restored)
            self.assertEqual(before["origin"]["bodyId"], restored["origin"]["bodyId"])
            self.assertNotEqual(before["origin"]["biography"], restored["origin"]["biography"])
            archive.sync({})
            self.assertEqual(archive.commander(request)["commander"]["origin"], restored["origin"])
            self.assertEqual(archive.commanderReport(request)["reports"][0], report)
            self.assertEqual(original, source.read_bytes())
