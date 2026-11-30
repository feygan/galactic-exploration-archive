"""Verify ship evidence against a save with independent hull and design records."""

from contextlib import closing
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
import unittest

from archive import Archive
from ship_data import ship_detail
from source import ArchiveError
from test_archive import make_game_file
from test_naval import add_naval_fixture


def add_ship_details_fixture(path):
    with closing(sqlite3.connect(path)) as db:
        db.executescript("""
            ALTER TABLE FCT_Ship ADD COLUMN CurrentShieldStrength INTEGER;
            ALTER TABLE FCT_Ship ADD COLUMN CrewMorale REAL;
            ALTER TABLE FCT_Ship ADD COLUMN Constructed REAL;
            ALTER TABLE FCT_Ship ADD COLUMN LastOverhaul REAL;
            ALTER TABLE FCT_Ship ADD COLUMN HullNumber INTEGER;
            ALTER TABLE FCT_Ship ADD COLUMN ShipNotes TEXT;
            ALTER TABLE FCT_ShipClass ADD COLUMN Size REAL;
            ALTER TABLE FCT_ShipClass ADD COLUMN Crew INTEGER;
            ALTER TABLE FCT_ShipClass ADD COLUMN EnginePower REAL;
            ALTER TABLE FCT_ShipClass ADD COLUMN FuelEfficiency REAL;
            ALTER TABLE FCT_ShipClass ADD COLUMN MaxSpeed INTEGER;
            ALTER TABLE FCT_ShipClass ADD COLUMN ShieldStrength INTEGER;
            ALTER TABLE FCT_ShipClass ADD COLUMN ArmourThickness INTEGER;
            ALTER TABLE FCT_ShipClass ADD COLUMN ArmourWidth INTEGER;
            ALTER TABLE FCT_ShipClass ADD COLUMN PlannedDeployment REAL;
            ALTER TABLE FCT_ShipClass ADD COLUMN JumpDistance INTEGER;
            ALTER TABLE FCT_ShipClass ADD COLUMN JumpRating INTEGER;
            ALTER TABLE FCT_ShipClass ADD COLUMN Notes TEXT;
            CREATE TABLE DIM_ComponentType (
                ComponentTypeID INTEGER, TypeDescription TEXT, RatingDescription TEXT, ClassDisplayOrder INTEGER
            );
            CREATE TABLE FCT_ClassComponent (
                GameID INTEGER, ClassID INTEGER, ComponentID INTEGER, NumComponent REAL
            );
            CREATE TABLE FCT_ShipDesignComponents (
                GameID INTEGER, SDComponentID INTEGER, Name TEXT, ComponentTypeID INTEGER,
                Size REAL, Crew INTEGER, Cost REAL, ComponentValue REAL, HTK REAL,
                ShippingLineSystem INTEGER, Prototype INTEGER, FuelEfficiency REAL
            );
            CREATE TABLE FCT_ArmourDamage (GameID INTEGER, ShipID INTEGER, ArmourColumn INTEGER, Damage INTEGER);
            CREATE TABLE FCT_DamagedComponent (GameID INTEGER, ShipID INTEGER, ComponentID INTEGER, Number INTEGER);
            CREATE TABLE FCT_DamageControlQueue (GameID INTEGER, ShipID INTEGER, ComponentID INTEGER, RepairOrder INTEGER);
            INSERT INTO DIM_ComponentType VALUES
                (1, 'Engine', 'Engine Power', 1500), (3, 'Fuel Storage', 'Litres of Fuel', 3100);
            INSERT INTO FCT_ClassComponent VALUES (8, 61, 501, 3), (8, 61, 502, 2), (9, 61, 504, 20);
            INSERT INTO FCT_ShipDesignComponents VALUES
                (8, 501, 'Fixture Survey Drive', 1, 40, 20, 65, 250, 6, 0, 0, 0.04),
                (0, 502, 'Fixture Stock Fuel Tank', 3, 1, 0, 5, 50000, 1, 0, 0, 0),
                (9, 504, 'Other campaign engine', 1, 13, 15, 11, 180, 5, 0, 0, 0.05);
            INSERT INTO FCT_ArmourDamage VALUES
                (8, 31, 20, 2), (8, 31, 3, 1), (8, 32, 14, 0), (9, 31, 1, 300), (8, 34, 1, 800);
            INSERT INTO FCT_DamagedComponent VALUES (8, 31, 501, 1), (9, 31, 501, 8), (8, 34, 501, 9);
            INSERT INTO FCT_DamageControlQueue VALUES (8, 31, 501, 2), (8, 31, 502, 1), (9, 31, 502, 3);
            UPDATE FCT_ShipClass SET Size=100, Crew=80, EnginePower=750, FuelEfficiency=0.04, MaxSpeed=4000,
                ShieldStrength=12, ArmourThickness=3, ArmourWidth=10, PlannedDeployment=24, JumpDistance=50,
                JumpRating=3, Notes='Survey fit' WHERE GameID=8 AND RaceID=123 AND ShipClassID=61;
            UPDATE FCT_Ship SET CurrentShieldStrength=4, CrewMorale=0.825, Constructed=86400, LastOverhaul=172800,
                HullNumber=1, ShipNotes='Seals inspected' WHERE GameID=8 AND RaceID=123 AND ShipID=31;
            UPDATE FCT_Ship SET CurrentShieldStrength=12, CrewMorale=1, Constructed=86400, LastOverhaul=0,
                HullNumber=2 WHERE GameID=8 AND RaceID=123 AND ShipID=32;
        """)


class ShipDataTest(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        folder = Path(directory.name)
        self.db = folder / "AuroraDB.db"
        make_game_file(self.db)
        add_naval_fixture(self.db)
        self.archive = Archive(folder / "archive")
        self.setup_request = {"databasePath": str(self.db), "gameId": 8, "raceId": 123}

    def detail(self, ship_id):
        _revision, record = self.archive.read_previous()
        return ship_detail(record, {"shipId": ship_id})

    def test_one_class_design_and_independent_hull_conditions(self):
        add_ship_details_fixture(self.db)
        before = self.db.read_bytes()
        self.archive.setup(self.setup_request)
        self.assertEqual(self.db.read_bytes(), before)
        damaged, clear = self.detail(31), self.detail(32)
        self.assertEqual(damaged["design"], clear["design"])
        self.assertEqual(damaged["design"]["classId"], 61)
        self.assertEqual(damaged["design"]["tonnage"], 5000)
        self.assertEqual(damaged["design"]["sizeHullSpaces"], 100)
        self.assertEqual(damaged["design"]["designCrew"], 80)
        self.assertEqual(damaged["design"]["jumpDistanceKm"], 50000)
        self.assertEqual(damaged["design"]["fullPowerRangeKm"], 48000000000)
        self.assertTrue(damaged["design"]["commercial"])
        self.assertEqual(damaged["components"], clear["components"])
        custom, stock = damaged["components"]
        self.assertEqual((custom["name"], custom["type"], custom["count"], custom["custom"]),
                         ("Fixture Survey Drive", "Engine", 3, True))
        self.assertEqual((custom["sizeTons"], custom["rating"], custom["ratingLabel"]), (2000, 250, "Engine Power"))
        self.assertFalse(stock["custom"])
        hull = damaged["ship"]
        self.assertEqual((hull["currentCrew"], hull["fuelLitres"], hull["currentShields"]), (75, 80000, 4))
        self.assertAlmostEqual(hull["moralePercent"], 82.5)
        self.assertEqual(hull["fleetId"], "subfleet:41")
        self.assertEqual(hull["damage"]["status"], "recorded")
        self.assertEqual(hull["damage"]["armourColumns"], 2)
        self.assertEqual(hull["damage"]["armourDamage"], 3)
        self.assertEqual(hull["damage"]["armourDamageByColumn"][0], {"column": 3, "damage": 1})
        self.assertEqual(hull["damage"]["components"], [{"name": "Fixture Survey Drive", "count": 1, "componentId": 501}])
        self.assertEqual([row["sequence"] for row in hull["damage"]["repairQueue"]], [1, 2])
        self.assertEqual(clear["ship"]["damage"]["status"], "clear")
        self.assertEqual(clear["ship"]["currentCrew"], 80)

    def test_duplicate_class_names_use_each_hulls_class_id(self):
        add_ship_details_fixture(self.db)
        with closing(sqlite3.connect(self.db)) as db, db:
            db.executescript("""
                INSERT INTO FCT_ShipClass (GameID, RaceID, ShipClassID, ClassName, Size)
                    VALUES (8, 123, 65, 'Fixture Pathfinder class', 200);
                UPDATE FCT_Ship SET ShipClassID=65 WHERE GameID=8 AND RaceID=123 AND ShipID=32;
            """)
        self.archive.setup(self.setup_request)
        first, second = self.detail(31), self.detail(32)
        self.assertEqual(first["ship"]["className"], second["ship"]["className"])
        self.assertEqual((first["design"]["classId"], first["design"]["tonnage"]), (61, 5000))
        self.assertEqual((second["design"]["classId"], second["design"]["tonnage"]), (65, 10000))
        self.assertEqual(second["components"], [])

    def test_sync_refreshes_damage_and_preserves_visibility(self):
        self.archive.setup(self.setup_request)
        self.assertEqual(self.detail(31)["ship"]["damage"]["status"], "unavailable")
        add_ship_details_fixture(self.db)
        self.assertEqual(self.detail(31)["ship"]["damage"]["status"], "unavailable")
        before = self.db.read_bytes()
        self.archive.sync({})
        self.assertEqual(self.db.read_bytes(), before)
        self.assertEqual(self.detail(31)["ship"]["damage"]["status"], "recorded")
        for ship_id in (True, 0, 33, 34, 35, 36):
            with self.assertRaises(ArchiveError):
                self.detail(ship_id)
        self.archive.settings({"naval": {"showCivilianShipping": True}})
        self.assertEqual(self.detail(36)["ship"]["name"], "Fixture Civilian Freighter")
        with self.archive.connect(write=True) as conn:
            revision, record = self.archive.read_record(conn)
            record["campaign"].pop("shipDetails")
            self.archive.save_record(conn, revision, record)
        self.assertEqual(self.detail(31)["status"], "syncRequired")


if __name__ == "__main__":
    unittest.main()
