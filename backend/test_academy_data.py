"""Verify academy discovery and appointment evidence against a scoped save."""

from contextlib import closing
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
import unittest

from archive import Archive
from test_archive import make_game_file
from test_commander_data import add_personnel
from test_naval import add_naval_fixture


class AcademyDirectoryTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        folder = Path(temp.name)
        self.save = folder / "fixture.db"
        self.archive = Archive(folder / "archive")
        make_game_file(self.save)
        add_naval_fixture(self.save)
        add_personnel(self.save)
        with closing(sqlite3.connect(self.save)) as db:
            db.executescript("""
                ALTER TABLE FCT_Game ADD COLUMN LimitedLabs INTEGER DEFAULT 0;
                ALTER TABLE FCT_Commander ADD COLUMN Prisoner INTEGER DEFAULT 0;
                ALTER TABLE FCT_Commander ADD COLUMN LifepodID INTEGER DEFAULT 0;
                CREATE TABLE FCT_PopulationInstallations (GameID INTEGER, PopID INTEGER,
                    PlanetaryInstallationID INTEGER, Amount REAL);
                CREATE TABLE DIM_PlanetaryInstallation (PlanetaryInstallationID INTEGER,
                    Name TEXT, AcademyValue INTEGER);
                CREATE TABLE FCT_ResearchProject (GameID INTEGER, RaceID INTEGER, ProjectID INTEGER);
                INSERT INTO DIM_PlanetaryInstallation VALUES
                    (14, 'Military Academy', 1), (110, 'Training Institute', 1), (2, 'Naval Headquarters', 0);
                INSERT INTO FCT_Population (GameID, RaceID, PopulationID, PopName, SystemID, SystemBodyID, Population)
                    VALUES (8,123,13,'Second colony',1,101,4), (8,123,14,'Third colony',1,101,3),
                    (8,123,15,'Small colony',1,101,1), (8,123,16,'Academy outpost',1,101,0),
                    (9,123,17,'Other campaign',1,101,9000);
                INSERT INTO FCT_PopulationInstallations VALUES
                    (8,11,14,2), (8,16,110,1), (8,13,2,50), (8,14,14,0), (8,12,14,40), (9,17,14,40);
                INSERT INTO FCT_NavalAdminCommand (GameID, RaceID, NavalAdminCommandID, ParentAdminCommandID,
                    AdminCommandName) VALUES (8,123,25,22,'Subordinate naval command'),
                    (8,123,26,23,'Orphan naval command');
                INSERT INTO FCT_ResearchProject VALUES (8,123,101), (8,456,102), (9,123,103);
                INSERT INTO FCT_Commander (GameID,RaceID,CommanderID,CommandType,CommandID,Name,RankID,
                    CommanderType,Prisoner,LifepodID) VALUES
                    (8,123,62,12,22,'Tier two naval officer',1,0,0,0),
                    (8,123,63,12,25,'Tier three naval officer',2,0,0,0),
                    (8,123,64,12,26,'Orphan naval officer',1,0,0,0),
                    (8,123,70,3,11,'Largest world governor',0,2,0,0),
                    (8,123,71,3,13,'Second world governor',0,2,0,0),
                    (8,123,72,3,14,'Third world governor',0,2,0,0),
                    (8,123,73,3,15,'Small world governor',0,2,0,0),
                    (8,123,80,7,101,'Assigned scientist',0,3,0,0),
                    (8,123,81,0,0,'Unassigned scientist',0,3,0,0),
                    (8,123,82,7,102,'Unresolved scientist',0,3,0,0),
                    (8,123,83,17,16,'Existing commandant',0,3,0,0),
                    (8,123,84,7,101,'Captive scientist',0,3,1,0),
                    (8,123,85,7,101,'Adrift scientist',0,3,0,5);
                INSERT INTO FCT_CommanderBonuses VALUES
                    (8,73,25,6), (8,80,27,9), (9,80,27,100), (8,81,27,30), (8,82,27,45), (8,83,27,20);
            """)
        self.request = {"databasePath": str(self.save), "gameId": 8, "raceId": 123}

    def directory(self):
        _, record = self.archive.read_previous()
        return record["campaign"]["academyDirectory"]

    def test_setup_imports_own_sites_and_incumbents_from_an_unchanged_save(self):
        original = self.save.read_bytes()
        self.archive.setup(self.request)
        self.assertEqual(self.save.read_bytes(), original)
        directory = self.directory()
        self.assertTrue(directory["available"])
        self.assertEqual(set(directory["records"]), {"11", "16"})
        main = directory["records"]["11"]
        self.assertEqual((main["auroraName"], main["installationCount"], main["scienceRequirement"]),
                         ("Fixture Academy", 2, 10))
        self.assertIsNone(main["auroraCommandant"])
        outpost = directory["records"]["16"]
        self.assertEqual(outpost["populationMillions"], 0)
        self.assertEqual(outpost["auroraCommandant"], {"name": "Existing commandant", "commanderId": 83})

    def test_evidence_protects_leadership_and_requires_a_resolved_active_post(self):
        self.archive.setup(self.request)
        pool = self.directory()["candidates"]
        self.assertEqual((pool["52"]["protected"], pool["62"]["protected"]),
                         ("Naval administration tier 1", "Naval administration tier 2"))
        self.assertTrue(pool["63"]["assigned"])
        self.assertEqual(pool["63"]["qualification"], 2)
        self.assertIsNone(pool["63"]["protected"])
        self.assertIsNotNone(pool["64"]["protected"])
        self.assertEqual(pool["57"]["protected"], "Sector governor")
        for identity in ("70", "71", "72", "83"):
            self.assertIsNotNone(pool[identity]["protected"])
        self.assertEqual(pool["73"]["qualification"], 6)
        self.assertIsNone(pool["73"]["protected"])
        self.assertEqual((pool["80"]["branch"], pool["80"]["qualification"]), ("scientist", 9))
        self.assertTrue(pool["80"]["assigned"])
        for identity in ("81", "82"):
            self.assertFalse(pool[identity]["assigned"])
        for identity in ("55", "56", "58", "61", "84", "85"):
            self.assertNotIn(identity, pool)

    def test_sync_updates_science_requirement_for_limited_labs(self):
        self.archive.setup(self.request)
        with closing(sqlite3.connect(self.save)) as db, db:
            db.execute("UPDATE FCT_Game SET LimitedLabs = 1 WHERE GameID = 8")
        updated = self.save.read_bytes()
        self.archive.sync({})
        self.assertEqual(self.directory()["records"]["11"]["scienceRequirement"], 2)
        self.assertEqual(self.save.read_bytes(), updated)


if __name__ == "__main__":
    unittest.main()
