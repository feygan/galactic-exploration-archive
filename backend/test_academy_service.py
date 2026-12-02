"""Exercise academy settings and selection against synthetic campaign data."""

import tempfile
import unittest

from archive import Archive
from source import ArchiveError


def academy(colony_id, name):
    return {
        "colonyId": colony_id, "colonyName": name, "bodyName": name, "systemName": "Sol",
        "installationCount": 2, "scienceRequirement": 10, "auroraName": "Original Academy",
        "auroraCommandant": {"commanderId": 90, "name": "Aurora Incumbent"},
    }


def commander(ident, branch, qualification, *, assigned=True, protected=None, status="active"):
    evidence = {"commanderId": ident, "branch": branch, "qualification": qualification,
                "assigned": assigned, "protected": protected}
    person = {"commanderId": ident, "name": f"Candidate {ident}", "branch": branch, "status": status,
              "assignment": "Test posting" if assigned else "Unassigned", "rank": "Test rank",
              "careerStartDate": "2190-01-01", "skills": [], "medals": []}
    return str(ident), evidence, person


class AcademyServiceTest(unittest.TestCase):
    def setUp(self):
        root = tempfile.TemporaryDirectory()
        self.addCleanup(root.cleanup)
        self.archive = Archive(root.name)
        people = [
            commander(1, "naval", 3),
            commander(2, "naval", 5, protected="First naval tier"),
            commander(3, "naval", 5, protected="Second naval tier"),
            commander(4, "naval", 5, assigned=False),
            commander(5, "naval", 5, status="retired"),
            commander(6, "naval", 1),
            commander(7, "scientist", 10),
            commander(8, "scientist", 9),
            commander(9, "administrator", 4, protected="Sector governor"),
            commander(10, "administrator", 4, protected="One of the three largest governed colonies"),
            commander(11, "administrator", 2),
            commander(90, "naval", 8, protected="Academy commandant"),
        ]
        self.write({
            "settings": {},
            "campaign": {
                "gameDate": "2200-02-10",
                "academyDirectory": {"version": 1, "available": True,
                                     "records": {"20": academy(20, "Mars"), "21": academy(21, "Luna")},
                                     "candidates": {key: evidence for key, evidence, _ in people}},
                "commanderDirectory": {"records": {key: person for key, _, person in people}},
            },
        })

    def write(self, record):
        with self.archive.connect(write=True) as conn:
            revision, _ = self.archive.read_record(conn)
            self.archive.save_record(conn, revision, record)

    def appoint(self, colony_id, kind):
        return self.archive.updateAcademy({"colonyId": colony_id, "academyType": kind, "action": "appoint"})

    def test_selected_specialty_and_protections(self):
        for kind, identifier in (("military", 1), ("science", 7), ("civic", 11)):
            with self.subTest(kind=kind):
                result = self.appoint(20, kind)
                self.assertEqual(result["candidateCount"], 1)
                appointment = result["profile"]["appointment"]
                self.assertEqual(appointment["commanderId"], identifier)
                self.assertEqual(appointment["date"], "2200-02-10")
                self.assertIn("Original Academy", appointment["narrative"])
        listing = self.archive.academyProfiles({})
        self.assertNotIn("candidates", listing["directory"])
        self.assertEqual(listing["directory"]["records"]["20"]["auroraCommandant"]["commanderId"], 90)
        self.assertEqual(listing["profiles"]["20"]["appointment"]["commanderId"], 11)
        self.assertEqual(self.archive.read_previous()[1]["campaign"]["commanderDirectory"]["records"]["11"]["assignment"],
                         "Test posting")

    def test_simulated_incumbent_is_not_double_booked(self):
        self.appoint(20, "military")
        result = self.appoint(21, "military")
        self.assertEqual(result["candidateCount"], 0)
        self.assertIsNone(result["profile"]["appointment"])
        self.assertEqual(self.archive.academyProfiles({})["profiles"]["20"]["appointment"]["commanderId"], 1)

    def test_local_name_and_profile_are_persisted(self):
        new = self.archive.updateAcademy({"colonyId": 20, "action": "name", "academyType": "science",
                                         "factors": {"source": "local", "character": "heritage", "format": "institute"}})
        stem, ending = new["profile"]["name"].rsplit(" Science ", 1)
        self.assertIn(stem, ("Mars", "Sol", "Olympus Mons", "Valles Marineris", "Utopia Planitia"))
        self.assertEqual(ending, "Institute")
        self.assertEqual(self.archive.academyProfiles({})["profiles"]["20"], new["profile"])
        with self.assertRaises(ArchiveError):
            self.archive.updateAcademy({"colonyId": 20, "action": "save", "academyType": "ground"})

    def test_older_archive_requires_sync(self):
        _, record = self.archive.read_previous()
        del record["campaign"]["academyDirectory"]
        self.write(record)
        self.assertFalse(self.archive.academyProfiles({})["directory"]["available"])
        with self.assertRaises(ArchiveError):
            self.appoint(20, "military")
