"""Exercise sector imports against the native Aurora database boundary."""

from contextlib import closing
import json
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
import unittest

from archive import Archive
from sector_data import sector, sectors
from test_archive import make_game_file
from test_commander_data import add_personnel
from test_naval import add_naval_fixture


class SectorDataTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        root = Path(temp.name)
        self.save = root / "input.db"
        self.archive = Archive(root / "archive")
        make_game_file(self.save)
        add_naval_fixture(self.save)
        add_personnel(self.save)
        self.update_save("""
            UPDATE FCT_Population SET Population = 850 WHERE GameID = 8 AND RaceID = 123 AND PopulationID = 11;
            INSERT INTO FCT_Population (GameID,RaceID,PopulationID,PopName,SystemID,SystemBodyID,Population)
                VALUES (8,123,20,'Listening Post',2,0,0), (8,456,21,'Hidden island',1,100,1000.02),
                    (8,123,22,'Undiscovered habitat',3,102,7500),(9,123,31,'Other campaign colony',1,100,9000);
            INSERT INTO FCT_SectorCommand VALUES (8,123,2,'Detached HQ',11), (9,123,3,'Other campaign sector',31);
            CREATE TABLE FCT_PopulationInstallations (GameID INTEGER, PopID INTEGER,
                PlanetaryInstallationID INTEGER, Amount REAL);
            CREATE TABLE DIM_PlanetaryInstallation (PlanetaryInstallationID INTEGER, Name TEXT, ThermalSignature REAL);
            INSERT INTO DIM_PlanetaryInstallation VALUES (1,'Mine',100), (2,'Deep Space Tracking Station',1);
            INSERT INTO FCT_PopulationInstallations VALUES (8,11,1,1), (8,20,2,1), (9,11,1,1000);
            CREATE TABLE FCT_Shipyard (GameID INTEGER, RaceID INTEGER, ShipyardID INTEGER,
                PopulationID INTEGER, ParentShipID INTEGER, SYType INTEGER, Slipways REAL, Capacity REAL);
            INSERT INTO FCT_Shipyard VALUES (8,123,51,11,0,1,1,10000), (8,123,52,11,31,1,10,1000000);
            CREATE TABLE FCT_ShipCargo (GameID INTEGER, ShipID INTEGER, Amount REAL);
            UPDATE DIM_CommanderBonusType SET Description = 'Mining' WHERE BonusID = 1;
        """)

    def update_save(self, script):
        with closing(sqlite3.connect(self.save)) as conn:
            conn.executescript(script)

    def sync(self):
        _, previous = self.archive.read_previous()
        before = self.save.read_bytes()
        if previous is None:
            self.archive.setup({"databasePath": str(self.save), "gameId": 8, "raceId": 123})
        else:
            self.archive.sync({})
        self.assertEqual(self.save.read_bytes(), before)
        return self.archive.read_previous()[1]

    def test_sector_geography_and_governor_are_scoped_to_the_selected_empire(self):
        synced = self.sync()
        result = sectors(synced, {})
        self.assertEqual(result["status"], "ready")
        self.assertEqual([item["name"] for item in result["sectors"]], ["Detached HQ", "Home Sector"])
        home = sector(synced, {"sectorId": 1})["sector"]
        self.assertEqual(home["systemCount"], 2)
        self.assertEqual(home["colonyCount"], 2)
        self.assertEqual(home["inhabitedColonyCount"], 1)
        self.assertEqual(home["populationMillions"], 850)
        self.assertEqual([row["colonyId"] for row in home["colonies"]], [11, 20])
        self.assertEqual(home["headquarters"]["colonyId"], 11)
        self.assertEqual(home["currentGovernor"]["commanderId"], 57)
        self.assertEqual(home["currentGovernor"]["administrationRating"], 8)
        self.assertEqual(home["currentGovernor"]["bonuses"],
                         [{"name": "Mining", "value": 25.0, "unit": "%", "effectiveValue": 6.25}])
        self.assertIn({"role": "extraction", "label": "mineral extraction", "colonyCount": 1}, home["roles"])
        self.assertEqual(home["requirement"], 3)
        self.assertIsNone(home["blocked"])
        detached = sector(synced, {"sectorId": 2})["sector"]
        self.assertEqual((detached["headquarters"]["colonyId"], detached["systemCount"], detached["requirement"]),
                         (11, 0, 2))
        encoded = json.dumps(synced["campaign"]["sectorDirectory"])
        self.assertNotIn("Hidden island", encoded)
        self.assertNotIn("Undiscovered habitat", encoded)
        self.assertNotIn("NPC Sector", encoded)
        self.assertEqual(self.archive.colony({"colonyId": 11})["colony"]["sectorId"], 1)
        self.assertIn({"kind": "sector", "sectorId": 1, "label": "Home Sector"},
                      self.archive.commander({"commanderId": 57})["commander"]["links"])

    def test_requirement_respects_npr_offset_cargo_ambiguity_and_maximum(self):
        self.update_save("UPDATE FCT_Population SET Population = 1000.01 WHERE PopulationID = 21;")
        lookup = {"sectorId": 1}
        home = sector(self.sync(), lookup)["sector"]
        self.assertEqual(home["requirement"], 2)
        self.update_save("INSERT INTO FCT_ShipCargo VALUES (8,31,1);")
        home = sector(self.sync(), lookup)["sector"]
        self.assertIsNone(home["requirement"])
        self.assertIn("administration requirement", home["blocked"])
        self.update_save("UPDATE FCT_Population SET Population = 4500 WHERE PopulationID = 11; DROP TABLE FCT_ShipCargo;")
        home = sector(self.sync(), lookup)["sector"]
        self.assertEqual(home["requirement"], 6)
        self.assertIsNone(home["blocked"])

    def test_unknown_membership_and_conflicting_occupants_are_reported(self):
        self.update_save("""
            INSERT INTO FCT_RaceSysSurvey (GameID,RaceID,SystemID,SectorID) VALUES (8,123,3,1);
            INSERT INTO FCT_Commander (GameID,RaceID,CommanderID,CommandType,CommandID,Name,CommanderType)
                VALUES (8,123,90,4,1,'Second administrator',2);
        """)
        home = sector(self.sync(), {"sectorId": 1})["sector"]
        self.assertFalse(home["coverage"]["membership"])
        self.assertFalse(home["coverage"]["governor"])
        self.assertIsNone(home["systemCount"])
        self.assertIsNone(home["requirement"])
        self.assertIsNone(home["currentGovernor"])
        self.assertIn("governor assignment", home["blocked"])

    def test_unsynced_and_unsupported_saves_are_distinct(self):
        synced = self.sync()
        del synced["campaign"]["sectorDirectory"]
        self.assertEqual(sectors(synced, {})["status"], "syncRequired")
        self.update_save("DROP TABLE FCT_SectorCommand;")
        self.assertEqual(sectors(self.sync(), {})["status"], "unavailable")
