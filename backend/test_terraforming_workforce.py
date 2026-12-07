"""Check how many additional ark residents can staff a colony's actual industry."""

from contextlib import closing
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
from unittest import TestCase

from archive import Archive
from test_archive import make_game_file
from test_terraforming_data import add_terraforming_fixture
from terraforming_workforce import orbital_staffing


def staffing(surface, orbital, colony_cost, *, demand, terraform=2, ground=4):
    workforce = {"demandMillions": demand, "terraformingDemandMillions": terraform}
    return orbital_staffing(surface, orbital, colony_cost, workforce, ground)


class TerraformingWorkforceTests(TestCase):
    def test_arrivals_also_create_service_jobs_and_share_existing_industrial_demand(self):
        # At 25.6m residents services use 40%; at 62.5m they use 50%.
        before = staffing(20, 5.6, 2, demand=28.25)
        self.assertEqual(before["status"], "ready")
        self.assertAlmostEqual(before["agricultureMillions"], 3)
        self.assertAlmostEqual(before["servicesMillions"], 10.24)
        self.assertAlmostEqual(before["industryAvailableMillions"], 12.36)
        self.assertAlmostEqual(before["industryShortfallMillions"], 15.89)
        self.assertAlmostEqual(before["additionalOrbitalPopulationMillions"], 36.9)
        after = staffing(20, 42.5, 2, demand=28.25)
        self.assertEqual(after["status"], "full")
        self.assertAlmostEqual(after["servicesMillions"], 31.25)
        self.assertEqual(after["additionalOrbitalPopulationMillions"], 0)

    def test_service_cap_and_rounding_supply_the_first_whole_person_that_closes_the_gap(self):
        # Services are capped at 70%, so 300m orbital residents supply 90m workers.
        before = staffing(0, 300, None, demand=90.000001)
        self.assertEqual(before["agricultureMillions"], 0)
        self.assertEqual(before["servicesMillions"], 210)
        self.assertAlmostEqual(before["additionalOrbitalPopulationMillions"], 0.000004)
        self.assertEqual(staffing(0, 300.000003, None, demand=90.000001)["status"], "ready")
        self.assertEqual(staffing(0, 300.000004, None, demand=90.000001)["status"], "full")

    def test_service_jobs_cannot_exceed_residents_left_after_environmental_support(self):
        before = staffing(19, 1, 25, demand=4)
        self.assertEqual(before["agricultureMillions"], 19)
        self.assertEqual(before["servicesMillions"], 1)
        self.assertEqual(before["industryAvailableMillions"], 0)
        self.assertGreater(before["additionalOrbitalPopulationMillions"], 4)

    def test_distinguishes_unknown_inputs_unstaffed_and_no_facilities(self):
        missing = staffing(20, None, 2, demand=28.25)
        self.assertEqual(missing["status"], "unknown")
        self.assertIsNone(missing["additionalOrbitalPopulationMillions"])
        self.assertIsNone(missing["industryAvailableMillions"])
        self.assertEqual(missing["industryDemandMillions"], 28.25)
        missing_yards = staffing(20, 5.6, 2, demand=None)
        self.assertEqual(missing_yards["status"], "unknown")
        self.assertAlmostEqual(missing_yards["industryAvailableMillions"], 12.36)
        self.assertIsNone(missing_yards["additionalOrbitalPopulationMillions"])
        surplus = staffing(20, 5.6, 2, demand=10)
        self.assertEqual(surplus["status"], "full")
        self.assertAlmostEqual(surplus["industrySpareMillions"], 2.36)
        self.assertEqual(staffing(20, 0, 2, demand=50, ground=0, terraform=0)["status"], "no-terraformers")


def add_ark_workforce_fixture(path):
    """Two colonies, a damaged inhabited ark, and several ineligible passenger loads."""
    with closing(sqlite3.connect(path)) as db, db:
        db.executescript("""
            ALTER TABLE FCT_Fleet ADD COLUMN SystemID INTEGER DEFAULT 1;
            ALTER TABLE FCT_Fleet ADD COLUMN CivilianFunction INTEGER DEFAULT 0;
            ALTER TABLE FCT_ShipClass ADD COLUMN ArkShip INTEGER DEFAULT 1;
            ALTER TABLE FCT_ShipDesignComponents ADD COLUMN SpecialFunction INTEGER DEFAULT 0;
            ALTER TABLE FCT_ShipDesignComponents ADD COLUMN ComponentValue REAL DEFAULT 0;
            UPDATE FCT_SystemBody SET Xcor=650, Ycor=200 WHERE GameID=8 AND SystemBodyID=101;
            INSERT INTO FCT_ShipDesignComponents
                (GameID, SDComponentID, ComponentTypeID, SpecialFunction, ComponentValue)
                VALUES (0, 201, 17, 7, 200000), (0, 202, 17, 0, 10000000);
            CREATE TABLE FCT_ClassComponent (GameID, ClassID, ComponentID, NumComponent);
            INSERT INTO FCT_ClassComponent VALUES (8,1,201,30), (8,2,202,4);
            INSERT INTO FCT_DamagedComponent VALUES (8,44,201,2);
            INSERT INTO FCT_ShipClass VALUES (8,123,2,0,10,0);
            INSERT INTO FCT_Fleet (GameID,RaceID,FleetID,AssignedPopulationID,OrbitBodyID,
                Xcor,Ycor,ParentCommandID,SystemID,CivilianFunction) VALUES
                (8,123,20,11,100,500,200,0,1,0), (8,123,21,11,100,500,200,0,1,1),
                (8,123,22,0,0,500,200,0,2,0);
            INSERT INTO FCT_Ship VALUES (8,123,20,1,55,0,100), (8,123,21,1,56,0,100),
                (8,123,22,1,57,0,100), (8,123,7,2,58,0,10);
            CREATE TABLE FCT_MoveOrders (GameID, RaceID, FleetID, MoveOrderID);
            INSERT INTO FCT_MoveOrders VALUES (8,123,20,8);
            CREATE TABLE FCT_ShipCargo (GameID, ShipID, CargoTypeID, Amount, SpeciesID);
            INSERT INTO FCT_ShipCargo VALUES
                (8,44,1,3500000,2), (8,44,1,3500000,3), (8,44,3,900000,2),
                (8,45,1,8000000,2), (8,46,1,8000000,2), (8,47,1,8000000,2),
                (8,55,1,8000000,2), (8,56,1,8000000,2), (8,57,1,8000000,2),
                (8,58,1,8000000,2), (9,44,1,8000000,2);
            DELETE FROM FCT_PopulationInstallations WHERE GameID=8 AND PopID=11;
            INSERT INTO DIM_PlanetaryInstallation VALUES (7, 'Mine', 0, 1, 0, 0);
            INSERT INTO FCT_PopulationInstallations VALUES (8,11,6,16), (8,11,7,17.5);
            CREATE TABLE FCT_Shipyard (GameID, RaceID, ShipyardID, PopulationID, ParentShipID,
                SYType, Slipways, Capacity);
            INSERT INTO FCT_Shipyard VALUES (8,123,1,11,0,2,1,250000), (8,123,2,11,0,4,1,10000);
        """)


class TerraformingWorkforceSyncTests(TestCase):
    def test_sync_distinguishes_credited_ark_residents_from_other_passengers(self):
        with TemporaryDirectory() as directory:
            path = Path(directory) / "Aurora.db"
            make_game_file(path)
            add_terraforming_fixture(path)
            archive = Archive(Path(directory) / "archive")
            archive.setup({"databasePath": str(path), "gameId": 8, "raceId": 123})

            def workforce(body_id):
                capacity = archive.terraforming({"bodyId": body_id})["capacity"]
                return capacity["colonies"][0]["workforce"]["orbitalStaffing"]

            self.assertEqual(workforce(100)["status"], "unknown")
            add_ark_workforce_fixture(path)
            saved = path.read_bytes()
            archive.sync({})
            self.assertEqual(path.read_bytes(), saved)
            actual = workforce(100)
            self.assertEqual(actual["orbitalPopulationMillions"], 5.6)
            self.assertAlmostEqual(actual["industryDemandMillions"], 28.25)
            self.assertAlmostEqual(actual["industryShortfallMillions"], 15.89)
            self.assertAlmostEqual(actual["additionalOrbitalPopulationMillions"], 36.9)
            self.assertEqual(workforce(101)["orbitalPopulationMillions"], 0)

            # Additional colonists and berths bring industrial staffing up to the
            # exact target after Aurora saves. The snapshot changes on next Sync.
            with closing(sqlite3.connect(path)) as db, db:
                db.execute("UPDATE FCT_ClassComponent SET NumComponent=220 WHERE ClassID=1")
                db.execute("UPDATE FCT_ShipCargo SET Amount=39000000 WHERE GameID=8 AND ShipID=44 AND SpeciesID=2 AND CargoTypeID=1")
            self.assertEqual(workforce(100), actual)
            updated = path.read_bytes()
            archive.sync({})
            full = workforce(100)
            self.assertAlmostEqual(full["orbitalPopulationMillions"], 42.5)
            self.assertEqual(full["status"], "full")
            self.assertEqual(full["additionalOrbitalPopulationMillions"], 0)
            self.assertEqual(path.read_bytes(), updated)
