"""Regression checks for governor eligibility from an Aurora save."""

from contextlib import closing
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
import unittest

from archive import Archive
from test_archive import make_game_file
from test_commander_data import add_personnel
from test_naval import add_naval_fixture


class GovernorDirectoryTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        root = Path(temp.name)
        self.save = root / "game.db"
        self.archive = Archive(root / "archive")
        make_game_file(self.save)
        add_naval_fixture(self.save)
        add_personnel(self.save)
        with closing(sqlite3.connect(self.save)) as conn:
            conn.executescript("""
                ALTER TABLE FCT_Population ADD COLUMN AutoAssign INTEGER DEFAULT 0;
                ALTER TABLE FCT_Commander ADD COLUMN GameTimeAssigned REAL;
                ALTER TABLE FCT_Commander ADD COLUMN Prisoner INTEGER DEFAULT 0;
                ALTER TABLE FCT_Commander ADD COLUMN LifepodID INTEGER DEFAULT 0;
                CREATE TABLE FCT_PopulationInstallations (GameID INTEGER, PopID INTEGER,
                    PlanetaryInstallationID INTEGER, Amount REAL);
                CREATE TABLE DIM_PlanetaryInstallation (PlanetaryInstallationID INTEGER,
                    Name TEXT, ThermalSignature REAL);
                CREATE TABLE FCT_Shipyard (GameID INTEGER, RaceID INTEGER, ShipyardID INTEGER,
                    PopulationID INTEGER, ParentShipID INTEGER, SYType INTEGER, Slipways REAL, Capacity REAL);
                UPDATE FCT_Population SET Population = 600 WHERE GameID = 8 AND RaceID = 123;
                INSERT INTO FCT_Population (GameID,RaceID,PopulationID,PopName,SystemID,SystemBodyID,
                    Population,AutoAssign) VALUES
                    (8,123,13,'Industrial',1,101,1200,1), (8,123,14,'Capital',1,101,8000,0),
                    (8,123,15,'Transfer source',1,101,5,0), (8,123,16,'Empty outpost',1,101,0,2),
                    (8,123,17,'Incomplete installation evidence',1,101,300,0),
                    (8,123,18,'Contested post',1,101,100,0);
                INSERT INTO DIM_PlanetaryInstallation VALUES (101, 'Mine', 100);
                INSERT INTO FCT_PopulationInstallations VALUES
                    (8,11,101,3), (8,17,500,1), (9,11,101,1000), (8,12,101,1000);
                INSERT INTO FCT_Shipyard VALUES
                    (8,123,201,11,0,1,2,10000), (8,123,202,11,999,1,10,1000000),
                    (8,456,203,11,0,1,10,1000000), (9,123,204,11,0,1,10,1000000),
                    (8,123,205,13,0,2,2,10000);
                INSERT INTO FCT_Commander (GameID,RaceID,CommanderID,CommandType,CommandID,Name,
                    CommanderType,GameTimeAssigned,Prisoner,LifepodID,RetireStatus) VALUES
                    (8,123,70,0,0,'Available administrator',2,NULL,0,0,0),
                    (8,123,71,3,11,'First governor',2,86400,0,0,0),
                    (8,123,72,3,13,'Second governor',2,86400,0,0,0),
                    (8,123,73,3,14,'Capital governor',2,86400,0,0,0),
                    (8,123,74,3,15,'Transferable governor',2,86400,0,0,0),
                    (8,123,75,0,0,'Captured administrator',2,NULL,1,0,0),
                    (8,123,76,0,0,'Adrift administrator',2,NULL,0,9,0),
                    (8,123,77,0,0,'Retired administrator',2,NULL,0,0,1),
                    (8,123,78,17,16,'Existing commandant',2,86400,0,0,0),
                    (8,123,79,3,18,'Conflicting appointment',2,86400,0,0,0),
                    (8,123,80,3,18,'Other conflicting appointment',2,86400,0,0,0),
                    (8,123,81,0,0,'Ambiguous qualification',2,NULL,0,0,0),
                    (8,123,82,0,0,'Ambiguous commander ID',2,NULL,0,0,0),
                    (8,456,82,0,0,'Foreign commander with same ID',2,NULL,0,0,0),
                    (8,456,83,0,0,'Other race administrator',2,NULL,0,0,0),
                    (9,123,84,0,0,'Other campaign administrator',2,NULL,0,0,0);
                INSERT INTO FCT_CommanderBonuses VALUES
                    (8,70,25,1.9999), (8,71,25,8), (8,72,25,8), (8,73,25,8), (8,74,25,6),
                    (8,75,25,8), (8,76,25,8), (8,77,25,8), (8,78,25,8), (8,79,25,8),
                    (8,80,25,8), (8,81,25,8), (8,81,25,6), (8,82,25,8), (8,83,25,8), (9,84,25,8);
            """)
        self.request = {"databasePath": str(self.save), "gameId": 8, "raceId": 123}

    def directory(self):
        _, record = self.archive.read_previous()
        return record["campaign"]["governorDirectory"]

    def test_exact_requirement_only_uses_owned_ground_facilities(self):
        before = self.save.read_bytes()
        self.archive.setup(self.request)
        directory = self.directory()
        self.assertTrue(directory["available"])
        sites = directory["colonies"]
        self.assertNotIn("12", sites)
        self.assertEqual([sites[str(key)]["requirement"] for key in (11, 13, 14, 16, 17)], [1, 2, 5, 0, None])
        self.assertEqual(sites["13"]["assignmentMode"], "automatic")
        self.assertIsNotNone(sites["16"]["blocked"])
        self.assertEqual(sites["11"]["incumbentId"], 71)
        self.assertEqual(self.save.read_bytes(), before)

        with closing(sqlite3.connect(self.save)) as conn, conn:
            conn.execute("UPDATE FCT_PopulationInstallations SET Amount=3.01 WHERE GameID=8 AND PopID=11")
        after = self.save.read_bytes()
        self.archive.sync({})
        self.assertEqual(self.directory()["colonies"]["11"]["requirement"], 2)
        self.assertEqual(self.save.read_bytes(), after)

    def test_only_valid_active_administrators_and_protected_posts(self):
        self.archive.setup(self.request)
        directory = self.directory()
        candidates = directory["candidates"]
        self.assertEqual(set(candidates), {"57", "70", "71", "72", "73", "74", "78"})
        self.assertEqual(candidates["70"]["qualification"], 1.9999)
        self.assertFalse(candidates["70"]["assigned"])
        self.assertIsNone(candidates["70"]["protected"])
        for key in ("57", "71", "72", "73", "78"):
            self.assertTrue(candidates[key]["protected"])
        self.assertEqual(candidates["74"]["colonyId"], 15)
        self.assertTrue(candidates["74"]["assigned"])
        self.assertIsNone(candidates["74"]["protected"])
        self.assertEqual(candidates["74"]["assignedDate"], "2050-01-02")
        self.assertIsNone(directory["colonies"]["18"]["incumbentId"])
        self.assertIsNotNone(directory["colonies"]["18"]["blocked"])

    def test_missing_yard_coverage_leaves_requirement_unknown(self):
        with closing(sqlite3.connect(self.save)) as conn, conn:
            conn.execute("DROP TABLE FCT_Shipyard")
        self.archive.setup(self.request)
        self.assertIsNone(self.directory()["colonies"]["11"]["requirement"])

    def test_governor_selection_applies_saved_requirements_and_transfer_policy(self):
        self.archive.setup(self.request)
        original = self.save.read_bytes()
        request = {"colonyId": 11}
        shortlist = self.archive.governorSelection(request)
        self.assertEqual(shortlist["status"], "ready")
        self.assertEqual([item["commanderId"] for item in shortlist["candidates"]], [70])
        self.assertEqual(shortlist["currentGovernor"]["commanderId"], 71)
        too_large = self.archive.governorSelection({"colonyId": 13})
        self.assertEqual(too_large["candidates"], [])

        transfers = self.archive.governorSelection(request | {"allowTransfers": True})
        self.assertEqual({item["commanderId"] for item in transfers["candidates"]}, {70, 74})
        result = self.archive.appointGovernor(request | {"allowTransfers": True, "commanderId": 74})
        self.assertEqual(result["appointment"]["sourceColony"]["colonyId"], 15)
        self.assertEqual(result["currentGovernor"]["commanderId"], 71)
        self.assertEqual(self.save.read_bytes(), original)
