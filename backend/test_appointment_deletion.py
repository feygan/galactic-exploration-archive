"""Removing a local choice releases its reservation without altering the synced record."""

import copy
from tempfile import TemporaryDirectory
import unittest

from archive import Archive
from source import ArchiveError
from test_academy_service import academy, commander
from test_governor_service import admin
from test_sector_governor import sector_record


class AppointmentDeletionTest(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.archive = Archive(folder.name)
        record = sector_record(admin(1, rating=6), admin(2, rating=6), admin(90, posting=10, rating=6))
        key, evidence, person = commander(7, "naval", 3)
        record["campaign"]["commanderDirectory"]["records"][key] = person
        record["campaign"]["academyDirectory"] = {
            "version": 1, "available": True,
            "records": {"10": academy(10, "Mars"), "11": academy(11, "Luna")},
            "candidates": {key: evidence},
        }
        self.snapshot = copy.deepcopy(record["campaign"])
        with self.archive.connect(write=True) as conn:
            revision, _ = self.archive.read_record(conn)
            self.archive.save_record(conn, revision, record)

    def check_confirmation(self, method, request):
        before = self.archive.read_previous()
        for key, value, code in (("confirmDeletion", 1, "deletion_confirmation_required"),
                                 ("expected", "A previous selection", "outcome_changed")):
            with self.assertRaises(ArchiveError) as raised:
                method(request | {key: value})
            self.assertEqual(raised.exception.code, code)
            self.assertEqual(self.archive.read_previous(), before)

    def test_academy_name_and_commandant_are_independent(self):
        update = self.archive.updateAcademy
        profile = update({"colonyId": 10, "action": "name", "academyType": "military"})["profile"]
        self.assertNotEqual(profile["name"], "Original Academy")
        appointment = update({"colonyId": 10, "action": "appoint"})["profile"]["appointment"]
        second = {"colonyId": 11, "action": "appoint", "academyType": "military"}
        self.assertEqual(update(second)["candidateCount"], 0)
        clear = {"colonyId": 10, "action": "deleteName", "expected": profile["name"], "confirmDeletion": True}
        self.check_confirmation(update, clear)
        restored = update(clear)["profile"]
        self.assertEqual(restored["name"], "Original Academy")
        self.assertEqual(restored["appointment"], appointment)
        clear.update(action="deleteAppointment", expected=appointment)
        self.check_confirmation(update, clear)
        self.assertIsNone(update(clear)["profile"]["appointment"])
        self.assertEqual(update(second)["candidateCount"], 1)
        _, record = self.archive.read_previous()
        self.assertNotIn("name", record["settings"]["academyProfiles"]["10"])
        self.assertEqual(self.snapshot, record["campaign"])

    def test_governor_deletion_is_scoped_and_releases_shortlist(self):
        colony = self.archive.appointGovernor({"colonyId": 10, "commanderId": 1})["appointment"]
        sector = self.archive.appointSectorGovernor({"sectorId": 20})["appointment"]
        self.assertEqual(sector["commanderId"], 2)
        self.assertEqual(self.archive.governorSelection({"colonyId": 11})["candidates"], [])
        clear = {"action": "deleteAppointment", "confirmDeletion": True, "expected": colony}
        for method, identity, saved in (
            (self.archive.appointGovernor, {"colonyId": 10}, colony),
            (self.archive.appointSectorGovernor, {"sectorId": 20}, sector),
        ):
            request = clear | identity | {"expected": saved}
            self.check_confirmation(method, request)
            result = method(request)
            self.assertIsNone(result["appointment"])
            self.assertEqual(result["currentGovernor"]["commanderId"], 90)
            with self.assertRaises(ArchiveError):
                method(request)
            people = self.archive.governorSelection({"colonyId": 11})["candidates"]
            self.assertIn(saved["commanderId"], {person["commanderId"] for person in people})
        self.assertEqual(self.snapshot, self.archive.read_previous()[1]["campaign"])


if __name__ == "__main__":
    unittest.main()
