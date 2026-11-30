"""Regression coverage for Aurora's naval sync and player-visible hierarchy."""

from contextlib import closing
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
import unittest

from archive import Archive
from source import ArchiveError
from test_archive import make_game_file


def add_naval_fixture(path):
    with closing(sqlite3.connect(path)) as db:
        db.executescript("""
            CREATE TABLE FCT_Population (GameID INTEGER, RaceID INTEGER, PopulationID INTEGER,
                PopName TEXT, SystemID INTEGER);
            CREATE TABLE FCT_NavalAdminCommand (GameID INTEGER, RaceID INTEGER, NavalAdminCommandID INTEGER,
                ParentAdminCommandID INTEGER, AdminCommandName TEXT, PopulationID INTEGER, ShipID INTEGER,
                AdminCommandTypeID INTEGER, MinimumRankPriority INTEGER, CommandPriority INTEGER, AutoAssign INTEGER,
                BonusOne INTEGER, BonusTwo INTEGER, BonusThree INTEGER);
            CREATE TABLE DIM_NavalAdminCommandType (CommandTypeID INTEGER, Description TEXT, Abbrev TEXT);
            CREATE TABLE DIM_CommanderBonusType (BonusID INTEGER, Description TEXT);
            CREATE TABLE FCT_Fleet (GameID INTEGER, RaceID INTEGER, FleetID INTEGER, FleetName TEXT,
                ParentCommandID INTEGER, SystemID INTEGER, Speed INTEGER, OrbitBodyID INTEGER,
                AssignedPopulationID INTEGER, TFTraining INTEGER, CycleMoves INTEGER, IgnoreStanding INTEGER,
                IgnoreConditional INTEGER, AnchorFleetID INTEGER, AnchorFleetDistance REAL,
                AnchorFleetBearingOffset INTEGER, SpecificThreatID INTEGER, GuardNearestHostileContact INTEGER,
                GuardNearestKnownWarship INTEGER, UseAnchorDestination INTEGER);
            CREATE TABLE FCT_SubFleets (GameID INTEGER, RaceID INTEGER, SubFleetID INTEGER, ParentFleetID INTEGER,
                ParentSubFleetID INTEGER, SubFleetName TEXT, AnchorFleetID INTEGER, AnchorFleetDistance REAL,
                AnchorFleetBearingOffset INTEGER, GuardNearestKnownWarship INTEGER);
            CREATE TABLE FCT_Ship (GameID INTEGER, RaceID INTEGER, ShipID INTEGER, ShipName TEXT, FleetID INTEGER,
                SubFleetID INTEGER, ShipClassID INTEGER, Destroyed INTEGER, Fuel REAL, CurrentMaintSupplies REAL,
                CurrentCrew INTEGER);
            CREATE TABLE FCT_ShipClass (GameID INTEGER, RaceID INTEGER, ShipClassID INTEGER, ClassName TEXT,
                FuelCapacity REAL, MaintSupplies REAL, CargoCapacity REAL, Cost REAL);
            CREATE TABLE FCT_Ranks (GameID INTEGER, RaceID INTEGER, RankID INTEGER, RankType INTEGER,
                RankName TEXT, RankAbbrev TEXT, Priority INTEGER);
            CREATE TABLE FCT_Commander (GameID INTEGER, RaceID INTEGER, CommanderID INTEGER,
                CommandType INTEGER, CommandID INTEGER, Name TEXT, RankID INTEGER, Seniority INTEGER,
                Deceased INTEGER, RetireStatus INTEGER);
            CREATE TABLE FCT_MoveOrders (GameID INTEGER, RaceID INTEGER, MoveOrderID INTEGER, FleetID INTEGER,
                MoveOrder INTEGER, MoveActionID INTEGER, Description TEXT, Arrived INTEGER, OrderDelayRemaining INTEGER);
            CREATE TABLE DIM_MoveAction (MoveActionID INTEGER, Description TEXT);
            CREATE TABLE FCT_FleetStandingOrder (GameID INTEGER, FleetID INTEGER, StandingOrderID INTEGER, Priority INTEGER);
            CREATE TABLE FCT_FleetConditionalOrder (GameID INTEGER, FleetID INTEGER, ConditionalOrderID INTEGER,
                Priority INTEGER, ConditionID INTEGER, CreateFWP INTEGER);
            CREATE TABLE DIM_StandingOrders (OrderID INTEGER, Description TEXT);
            CREATE TABLE DIM_Condition (ConditionID INTEGER, Description TEXT);
            INSERT INTO DIM_NavalAdminCommandType VALUES (0, 'General', 'GEN'), (2, 'Survey', 'SRV');
            INSERT INTO DIM_CommanderBonusType VALUES (1, 'Survey');
            INSERT INTO FCT_Population VALUES (8, 123, 11, 'Home Headquarters', 1), (8, 456, 12, 'NPC Headquarters', 3);
            INSERT INTO FCT_NavalAdminCommand VALUES
                (8, 123, 21, 0, 'Fixture High Command', 11, 0, 0, 1, 1, 1, 0, 0, 0),
                (8, 123, 22, 21, 'Fixture Survey Bureau', 0, 31, 2, 2, 3, 0, 1, 0, 0),
                (8, 456, 23, 0, 'NPC Command', 12, 0, 0, 1, 1, 0, 0, 0, 0),
                (9, 123, 24, 0, 'Foreign Campaign Command', 11, 0, 0, 1, 1, 0, 0, 0, 0);
            INSERT INTO FCT_Fleet VALUES
                (8, 123, 41, 'Fixture Survey Fleet', 22, 2, 1800, 0, 0, 0, 0, 0, 1, 42, 500, 30, 0, 0, 0, 1),
                (8, 123, 42, 'Fixture Support Fleet', 21, 1, 1200, 100, 11, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0),
                (8, 123, 44, 'Fixture Unassigned Fleet', 23, 3, 1, 0, 12, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0),
                (8, 456, 43, 'NPC Fleet', 23, 3, 3000, 0, 12, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0),
                (9, 123, 45, 'Foreign Campaign Fleet', 24, 2, 900, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0);
            INSERT INTO FCT_SubFleets VALUES
                (8, 123, 41, 41, 0, 'Fixture Subfleet', 42, 700, 45, 1),
                (8, 123, 42, 41, 41, 'Fixture Nested Subfleet', 0, 0, 0, 0),
                (8, 456, 43, 41, 0, 'NPC Subfleet', 0, 0, 0, 0),
                (8, 123, 100, 43, 0, 'Orphan Subfleet', 0, 0, 0, 0);
            INSERT INTO FCT_ShipClass VALUES
                (8, 123, 61, 'Fixture Pathfinder class', 100000, 10, 500, 700),
                (8, 456, 62, 'NPC Class', 120000, 20, 750, 2400);
            INSERT INTO FCT_Ship VALUES
                (8, 123, 31, 'Fixture Explorer', 41, 41, 61, 0, 80000, 9, 75),
                (8, 123, 32, 'Fixture Pathfinder', 41, 42, 61, 0, 90000, 10, 80),
                (8, 123, 33, 'Destroyed Fixture Ship', 41, 0, 61, 1, 0, 0, 0),
                (8, 456, 34, 'NPC Ship', 41, 0, 62, 0, 120000, 20, 149),
                (9, 123, 35, 'Foreign Campaign Ship', 41, 0, 61, 0, 120000, 20, 149);
            INSERT INTO FCT_Ranks VALUES
                (8, 123, 1, 0, 'Admiral', 'ADM', 1),
                (8, 123, 2, 0, 'Captain', 'CAPT', 2),
                (8, 123, 3, 0, 'Commander', 'CDR', 3),
                (8, 456, 4, 0, 'NPC Rank', 'NPR', 1);
            INSERT INTO FCT_Commander VALUES
                (8, 123, 52, 12, 21, 'Fixture Admiral', 1, 1, 0, 0),
                (8, 123, 53, 1, 31, 'Fixture Captain', 2, 10, 0, 0),
                (8, 123, 54, 1, 32, 'Fixture Commander', 3, 2, 0, 0),
                (8, 123, 55, 1, 31, 'Retired Fixture Admiral', 1, 1, 0, 1),
                (8, 456, 56, 1, 31, 'NPC Commander', 4, 1, 0, 0);
            INSERT INTO DIM_MoveAction VALUES (1, 'Standard Transit'), (9, 'Geological Survey');
            INSERT INTO FCT_MoveOrders VALUES
                (8, 123, 71, 41, 7, 9, 'Destination Moon: Geological Survey', 1, 0),
                (8, 123, 72, 41, 2, 1, 'JP1: Neighbour (S): Standard Transit', 0, 10800),
                (8, 456, 73, 41, 1, 9, 'NPC Move Order', 0, 0),
                (9, 123, 74, 41, 1, 9, 'Foreign Campaign Move Order', 0, 0);
            INSERT INTO DIM_StandingOrders VALUES (11, 'Refuel'), (12, 'Return to Colony');
            INSERT INTO DIM_Condition VALUES (3, 'Fuel at 10% or less');
            INSERT INTO FCT_FleetStandingOrder VALUES (8, 41, 11, 1), (8, 43, 11, 1), (9, 41, 12, 1);
            INSERT INTO FCT_FleetConditionalOrder VALUES (8, 41, 12, 2, 3, 1), (9, 41, 12, 1, 3, 0);
        """)


class NavalTest(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        folder = Path(temp.name)
        self.save = folder / "aurora.db"
        make_game_file(self.save)
        self.archive = Archive(folder / "archive")
        self.request = {"databasePath": str(self.save), "gameId": 8, "raceId": 123}

    def test_sync_imports_hierarchies_and_orders_for_one_player_and_game(self):
        add_naval_fixture(self.save)
        original = self.save.read_bytes()
        self.archive.setup(self.request)
        overview = self.archive.naval({})
        self.assertEqual(overview["status"], "ready")
        commands = {command["commandId"]: command for command in overview["commands"]}
        self.assertEqual(set(commands), {21, 22})
        self.assertEqual(commands[21]["locationName"], "Home Headquarters")
        self.assertEqual(commands[21]["commanderName"], "Fixture Admiral")
        self.assertEqual(commands[22]["parentCommandId"], 21)
        self.assertEqual(commands[22]["locationName"], "Fixture Explorer")
        self.assertEqual(commands[22]["rankName"], "Captain")
        self.assertEqual(commands[22]["assignmentBonuses"], ["Survey"])
        fleets = {fleet["fleetId"]: fleet for fleet in overview["fleets"]}
        self.assertEqual(set(fleets), {"fleet:41", "fleet:42", "fleet:44", "subfleet:41", "subfleet:42"})
        self.assertIsNone(fleets["fleet:44"]["commandId"])
        self.assertIsNone(fleets["fleet:44"]["systemId"])
        self.assertIsNone(fleets["fleet:44"]["locationName"])
        self.assertEqual(fleets["subfleet:41"]["parentFleetId"], "fleet:41")
        self.assertEqual(fleets["subfleet:42"]["parentFleetId"], "subfleet:41")
        self.assertEqual(fleets["subfleet:41"]["shipCount"], 1)

        detail = self.archive.naval({"fleetId": "fleet:41"})
        self.assertEqual(detail["fleet"]["commanderName"], "Fixture Captain")
        self.assertEqual(detail["fleet"]["crewCount"], 155)
        self.assertEqual(detail["fleet"]["fuelCapacityLitres"], 200000)
        self.assertEqual(detail["fleet"]["speedKmS"], 1800)
        self.assertEqual([entry["shipId"] for entry in detail["roster"]], [31, 32])
        self.assertEqual([entry["sequence"] for entry in detail["movementOrders"]], [2, 7])
        self.assertEqual(detail["movementOrders"][0]["destination"], "JP1: Neighbour (S)")
        self.assertEqual(detail["movementOrders"][1]["action"], "Geological Survey")
        self.assertEqual([entry["action"] for entry in detail["standingOrders"]], ["Refuel", "Return to Colony"])
        self.assertTrue(detail["standingOrders"][1]["conditional"])
        self.assertFalse(detail["standingOrders"][0]["ignored"])
        self.assertTrue(detail["standingOrders"][1]["ignored"])
        self.assertIn("Fuel at 10% or less", detail["standingOrders"][1]["details"])
        self.assertEqual(detail["formationOrders"][0]["destination"], "Fixture Support Fleet")
        self.assertIn("500 km from anchor", detail["formationOrders"][0]["details"])
        subfleet = self.archive.naval({"fleetId": "subfleet:41"})
        self.assertEqual([entry["shipId"] for entry in subfleet["roster"]], [31])
        self.assertTrue(subfleet["movementAndStandingInherited"])
        self.assertEqual(subfleet["movementOrders"], detail["movementOrders"])
        self.assertIn("Guard nearest known warship", subfleet["formationOrders"][0]["details"])
        self.assertEqual(self.save.read_bytes(), original)

    def test_orders_stay_cached_until_sync_and_removed_fleets_do_not_persist(self):
        add_naval_fixture(self.save)
        self.archive.setup(self.request)
        baseline = self.archive.naval({"fleetId": "fleet:41"})
        with closing(sqlite3.connect(self.save)) as db:
            db.executescript("DELETE FROM FCT_MoveOrders WHERE MoveOrderID = 72; DELETE FROM FCT_Fleet WHERE FleetID = 42;")
        self.assertEqual(self.archive.naval({"fleetId": "fleet:41"}), baseline)
        self.archive.sync({})
        detail = self.archive.naval({"fleetId": "fleet:41"})
        self.assertEqual([entry["sequence"] for entry in detail["movementOrders"]], [7])
        self.assertIsNone(detail["formationOrders"][0]["destination"])
        with self.assertRaises(ArchiveError) as error:
            self.archive.naval({"fleetId": "fleet:42"})
        self.assertEqual(error.exception.code, "selection_invalid")

    def test_older_archive_asks_to_sync_and_missing_naval_tables_only_affect_naval(self):
        self.archive.setup(self.request)
        self.assertEqual(self.archive.naval({})["status"], "unavailable")
        with self.archive.connect(write=True) as conn:
            revision, record = self.archive.read_record(conn)
            record["campaign"].pop("naval")
            self.archive.save_record(conn, revision, record)
        self.assertEqual(self.archive.naval({})["status"], "syncRequired")
        add_naval_fixture(self.save)
        self.archive.sync({})
        self.assertEqual(self.archive.naval({})["status"], "ready")

    def test_command_and_subfleet_cycles_leave_a_visible_path_to_each_member(self):
        add_naval_fixture(self.save)
        with closing(sqlite3.connect(self.save)) as db:
            db.executescript("""
                UPDATE FCT_NavalAdminCommand SET ParentAdminCommandID = 22 WHERE NavalAdminCommandID = 21;
                UPDATE FCT_SubFleets SET ParentSubFleetID = 42 WHERE SubFleetID = 41;
            """)
        self.archive.setup(self.request)
        overview = self.archive.naval({})
        self.assertTrue(any(command["parentCommandId"] is None for command in overview["commands"]))
        self.assertTrue(any(fleet["fleetKind"] == "subfleet" and fleet["parentFleetId"] == "fleet:41"
                            for fleet in overview["fleets"]))
