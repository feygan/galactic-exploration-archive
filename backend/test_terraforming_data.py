"""Read-only and civilisation-scoped terraforming inputs."""

from contextlib import closing
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
import unittest

from source import open_snapshot
from test_archive import make_game_file


def add_terraforming_fixture(path):
    with closing(sqlite3.connect(path)) as db, db:
        db.executescript("""
          ALTER TABLE FCT_Game ADD COLUMN TerraformingSpeed REAL;
          ALTER TABLE FCT_Game ADD COLUMN MinConstructionPeriod INTEGER;
          ALTER TABLE FCT_Race ADD COLUMN TerraformingRate REAL;
          ALTER TABLE FCT_Race ADD COLUMN ColonizationSkill REAL;
          UPDATE FCT_Game SET TerraformingSpeed = 75, MinConstructionPeriod = 432000;
          UPDATE FCT_Race SET TerraformingRate = 0.00048, ColonizationSkill = 0.8 WHERE RaceID = 123;
          UPDATE FCT_Race SET TerraformingRate = 0.003, ColonizationSkill = 1 WHERE RaceID = 456;
          ALTER TABLE FCT_RaceSysSurvey ADD COLUMN SectorID INTEGER;
          UPDATE FCT_RaceSysSurvey SET SectorID = 7 WHERE RaceID = 123 AND SystemID = 1;
          ALTER TABLE FCT_SystemBody ADD COLUMN RadiationLevel REAL;
          ALTER TABLE FCT_SystemBody ADD COLUMN AtmosPress REAL;
          ALTER TABLE FCT_SystemBody ADD COLUMN FixedBody INTEGER;
          ALTER TABLE FCT_SystemBody ADD COLUMN SurfaceTemp REAL;
          ALTER TABLE FCT_SystemBody ADD COLUMN BaseTemp REAL;
          ALTER TABLE FCT_SystemBody ADD COLUMN Xcor REAL;
          ALTER TABLE FCT_SystemBody ADD COLUMN Ycor REAL;
          UPDATE FCT_SystemBody SET RadiationLevel = 5000, AtmosPress = 0.4, FixedBody = 0, SurfaceTemp = 280,
            BaseTemp = 255, Xcor = 500, Ycor = 200 WHERE SystemBodyID = 100;
          CREATE TABLE FCT_Species (GameID INTEGER, SpeciesID INTEGER, SpeciesName TEXT, DerivedSpeciesID INTEGER,
            BreatheID INTEGER, Oxygen REAL, OxyDev REAL, PressMax REAL, Temperature REAL, TempDev REAL,
            Gravity REAL, GravDev REAL, PopulationDensityModifier REAL);
          INSERT INTO FCT_Species VALUES
            (8,2,'Baseline fixture',0,10,0.2,0.1,4,287,24,1,0.9,1.5),
            (8,3,'Derived fixture',2,10,0.18,0.08,5,280,30,0.7,0.6,1.7),
            (8,4,'Foreign fixture',0,3,0.2,0.1,4,190,20,0.7,0.6,1.0),
            (9,2,'Other campaign fixture',0,4,0.2,0.1,4,240,20,0.7,0.6,1.0);
          CREATE TABLE FCT_Population (GameID INTEGER, RaceID INTEGER, PopulationID INTEGER, PopName TEXT,
            SystemID INTEGER, SystemBodyID INTEGER, Population REAL, SpeciesID INTEGER, Capital INTEGER,
            TerraformingGasID INTEGER, TerraformStatus INTEGER, MaxAtm REAL, Efficiency REAL,
            UnrestPoints REAL, PoliticalStatus INTEGER, LastColonyCost REAL);
          INSERT INTO FCT_Population VALUES
            (8,123,11,'Capital colony',1,100,20,2,1,13,0,0,0.8,20,1,2),
            (8,123,12,'Derived colony',1,101,40,3,0,0,1,0,1,0,1,3),
            (8,456,13,'Foreign colony',1,100,900,4,1,4,1,0.8,1,0,1,0);
          CREATE TABLE FCT_PopulationInstallations (GameID INTEGER, PopID INTEGER, PlanetaryInstallationID INTEGER, Amount REAL);
          INSERT INTO FCT_PopulationInstallations VALUES (8,11,6,10.5),(8,11,8,2),(8,13,6,200),(9,11,6,100);
          CREATE TABLE DIM_PlanetaryInstallation (PlanetaryInstallationID INTEGER, Name TEXT, TerraformValue REAL,
            Workers REAL, InfrastructureValue REAL, LGInfrastructureValue REAL);
          INSERT INTO DIM_PlanetaryInstallation VALUES
            (6,'Terraforming Installation',1.5,0.125,0,0),(8,'Hybrid Installation',0.5,0.2,2,1);
          CREATE TABLE FCT_Commander (GameID INTEGER, RaceID INTEGER, CommanderID INTEGER, CommandType INTEGER,
            CommandID INTEGER, Deceased INTEGER, RetireStatus INTEGER);
          INSERT INTO FCT_Commander VALUES (8,123,1,3,11,0,0),(8,123,2,4,7,0,0),(8,123,3,1,44,0,0),
            (8,456,4,3,11,0,0),(8,123,5,3,11,0,1);
          CREATE TABLE FCT_CommanderBonuses (GameID INTEGER, CommanderID INTEGER, BonusID INTEGER, BonusValue REAL);
          INSERT INTO FCT_CommanderBonuses VALUES (8,1,9,1.25),(8,2,9,1.2),(8,3,9,1.2),(8,4,9,4),(8,5,9,5);
          CREATE TABLE DIM_CommanderBonusType (BonusID INTEGER, Description TEXT);
          INSERT INTO DIM_CommanderBonusType VALUES (9,'Terraforming');
          CREATE TABLE DIM_PopPoliticalStatus (StatusID INTEGER, StatusName TEXT, ProductionMod REAL);
          INSERT INTO DIM_PopPoliticalStatus VALUES (1,'Fixture status',0.75);
          CREATE TABLE FCT_SectorCommand (GameID INTEGER, RaceID INTEGER, SectorCommandID INTEGER, SectorName TEXT);
          INSERT INTO FCT_SectorCommand VALUES (8,123,7,'Fixture sector');
          CREATE TABLE FCT_Fleet (GameID INTEGER, RaceID INTEGER, FleetID INTEGER, AssignedPopulationID INTEGER,
            OrbitBodyID INTEGER, Xcor REAL, Ycor REAL, ParentCommandID INTEGER);
          INSERT INTO FCT_Fleet VALUES (8,123,7,11,100,500,200,0),(8,456,8,11,100,500,200,0),(8,123,9,11,100,600,200,0);
          CREATE TABLE FCT_Ship (GameID INTEGER, RaceID INTEGER, FleetID INTEGER, ShipClassID INTEGER, ShipID INTEGER,
            Destroyed INTEGER, CurrentCrew INTEGER);
          INSERT INTO FCT_Ship VALUES (8,123,7,1,44,0,50),(8,123,7,1,45,1,100),
            (8,456,8,1,46,0,100),(8,123,9,1,47,0,100);
          CREATE TABLE FCT_ShipClass (GameID INTEGER, RaceID INTEGER, ShipClassID INTEGER, Terraformers INTEGER, Crew INTEGER);
          INSERT INTO FCT_ShipClass VALUES (8,123,1,4,100),(8,456,1,10,100);
          CREATE TABLE FCT_DamagedComponent (GameID INTEGER, ShipID INTEGER, ComponentID INTEGER, Number INTEGER);
          INSERT INTO FCT_DamagedComponent VALUES (8,44,90,1),(8,44,91,1),(9,44,90,2);
          CREATE TABLE FCT_ShipDesignComponents (GameID INTEGER, SDComponentID INTEGER, ComponentTypeID INTEGER);
          INSERT INTO FCT_ShipDesignComponents VALUES (0,90,33),(0,91,12);
          CREATE TABLE FCT_TechSystem (GameID INTEGER, RaceID INTEGER, TechSystemID INTEGER, Name TEXT,
            TechTypeID INTEGER, AdditionalInfo REAL);
          INSERT INTO FCT_TechSystem VALUES (0,0,11,'Terraforming fixture',57,0.00048),(0,0,12,'Future rate fixture',57,0.003);
          CREATE TABLE FCT_RaceTech (GameID INTEGER, RaceID INTEGER, TechID INTEGER);
          INSERT INTO FCT_RaceTech VALUES (8,123,11),(8,456,12),(9,123,12);
          CREATE TABLE DIM_Gases (GasID INTEGER, Name TEXT, Symbol TEXT, GHGas INTEGER, AntiGHGas INTEGER,
            BoilingPoint REAL, FreezingPoint REAL, BreathableGas INTEGER, LiquidWaterPossible TEXT, IceHydrospherePossible INTEGER,
            DangerousOxygen INTEGER, DangerousPPMOxygen REAL);
          INSERT INTO DIM_Gases VALUES
            (0,'None','',0,0,0,0,0,'FALSE',0,0,0),
            (10,'Oxygen','O2',0,0,90,54,1,'TRUE',1,0,0),(13,'Carbon dioxide','CO2',1,0,195,195,0,'true',1,2,5000);
          CREATE TABLE FCT_AtmosphericGas (GameID INTEGER, SystemBodyID INTEGER, AtmosGasID INTEGER,
            GasAtm REAL, AtmosGasPercentage REAL, FrozenOut INTEGER);
          INSERT INTO FCT_AtmosphericGas VALUES (8,100,13,0.1,25,1),(9,100,10,1,100,0);
        """)


class TerraformingSyncTests(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.path = Path(directory.name) / "fixture.db"
        make_game_file(self.path)

    def campaign(self):
        original = self.path.read_bytes()
        with open_snapshot(str(self.path)) as source:
            campaign = source.read_campaign(8, 123)
        self.assertEqual(self.path.read_bytes(), original)
        return campaign

    def test_projects_saved_units_and_owned_assets(self):
        add_terraforming_fixture(self.path)
        campaign = self.campaign()
        inputs = campaign["terraforming"]
        self.assertTrue(inputs["available"])
        self.assertEqual(inputs["rateAtmPerUnitYear"], 0.00048)
        self.assertEqual(inputs["gameSpeed"], 0.75)
        self.assertEqual(inputs["gameSpeedPercent"], 75)
        self.assertEqual(inputs["constructionCycleSeconds"], 432000)
        self.assertEqual(inputs["colonizationSkill"], 0.8)
        self.assertEqual(inputs["species"]["speciesId"], 2)
        self.assertEqual(inputs["speciesSource"], "capital colony")
        self.assertEqual(inputs["speciesById"]["3"]["derivedFromSpeciesId"], 2)
        self.assertEqual([tech["techId"] for tech in inputs["researchedRates"]], [11])
        self.assertEqual(set(inputs["colonies"]), {"11", "12"})
        self.assertEqual(set(inputs["speciesById"]), {"2", "3"})
        active = inputs["colonies"]["11"]
        self.assertEqual((active["gasId"], active["action"], active["targetAtm"]), (13, "remove", 0))
        self.assertEqual((active["groundUnits"], active["infrastructure"]), (16, 4))
        self.assertNotIn("lowGravityInfrastructure", active)
        self.assertAlmostEqual(active["groundEffectiveUnits"], 16 * 1.25 * 1.05 * 0.8 * 0.5 * 0.8 * 0.75)
        self.assertEqual((active["orbitalUnits"], active["orbitalWorkingUnits"]), (4, 3))
        self.assertAlmostEqual(active["orbitalEffectiveUnits"], 1.8)
        idle = inputs["colonies"]["12"]
        self.assertEqual((idle["gasId"], idle["groundUnits"], idle["orbitalUnits"]), (None, 0, 0))
        gas = inputs["gases"][1]
        self.assertEqual(gas["gasId"], 13)
        self.assertTrue(gas["liquidWaterPossible"])
        self.assertEqual(gas["toxicity"]["10"], {"rating": 2, "ppm": 5000, "cutoffPercent": 0.5})
        self.assertEqual(campaign["bodies"]["100"]["atmosphere"]["gases"], [
            {"gasId": 13, "name": "Carbon dioxide", "symbol": "CO2", "percentage": 25.0,
             "partialPressureAtm": 0.1, "frozenOut": True},
        ])

    def test_sync_keeps_unchosen_terrain_and_detects_catalogue_generation(self):
        with closing(sqlite3.connect(self.path)) as db, db:
            db.executescript("""
                CREATE TABLE DIM_PlanetaryTerrain (TerrainID INTEGER, Name TEXT, BaseTerrainType INTEGER);
                INSERT INTO DIM_PlanetaryTerrain VALUES (1,'Barren',1),(32,'Grassland',1);
                ALTER TABLE FCT_SystemBody ADD COLUMN DominantTerrain INTEGER;
                UPDATE FCT_SystemBody SET DominantTerrain=1;
            """)
        legacy = self.campaign()["terraforming"]["terrainCatalogue"]
        self.assertFalse(legacy["gasRules"])
        self.assertEqual({row["name"] for row in legacy["terrains"]}, {"Grassland", "Barren"})
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute("ALTER TABLE DIM_PlanetaryTerrain ADD COLUMN AtmosphericGas INTEGER")
        self.assertIsNone(self.campaign()["terraforming"]["terrainCatalogue"]["gasRules"])
        with closing(sqlite3.connect(self.path)) as db, db:
            db.executescript("""
                ALTER TABLE DIM_PlanetaryTerrain ADD COLUMN FrozenGas INTEGER;
                ALTER TABLE DIM_PlanetaryTerrain ADD COLUMN AtmosphereRequired INTEGER;
                UPDATE DIM_PlanetaryTerrain SET FrozenGas=0, AtmosphericGas=0, AtmosphereRequired=0;
            """)
        modern = self.campaign()["terraforming"]["terrainCatalogue"]
        self.assertTrue(modern["gasRules"])
        self.assertEqual(modern["terrains"][0]["eligibility"]["AtmosphereRequired"], 0)

    def test_missing_tables_are_not_treated_as_zero_capacity(self):
        inputs = self.campaign()["terraforming"]
        self.assertFalse(inputs["available"])
        self.assertIsNone(inputs["rateAtmPerUnitYear"])
        self.assertIsNone(inputs["gameSpeed"])
        self.assertIsNone(inputs["species"])
        self.assertIsNone(inputs["gases"])
        self.assertEqual(inputs["colonies"], {})

    def test_projects_leaders_staffing_and_actual_construction_timing(self):
        add_terraforming_fixture(self.path)
        with closing(sqlite3.connect(self.path)) as db, db:
            db.executescript("""
                ALTER TABLE FCT_Commander ADD COLUMN Name TEXT;
                UPDATE FCT_Commander SET Name = 'Planetary fixture' WHERE CommanderID = 1;
                UPDATE FCT_Commander SET Name = 'Sector fixture' WHERE CommanderID = 2;
                UPDATE FCT_Commander SET Name = 'Captain fixture' WHERE CommanderID = 3;
                CREATE TABLE FCT_Shipyard (GameID, RaceID, ShipyardID, PopulationID, ParentShipID, SYType, Slipways, Capacity);
                INSERT INTO FCT_Shipyard VALUES (8,123,1,11,0,1,2,4000), (8,123,2,11,0,2,1,10000),
                    (8,123,3,11,50,1,2,100000), (8,456,4,11,0,1,2,100000);
                ALTER TABLE FCT_Game ADD COLUMN LastGrowthTime REAL;
                UPDATE FCT_Game SET GameTime = 5529600, LastGrowthTime = 5184000 WHERE GameID = 8;
                CREATE TABLE FCT_Increments (GameID INTEGER, GameTime REAL, Length INTEGER);
                INSERT INTO FCT_Increments VALUES (8,0,2592000), (8,2592000,2592000), (8,5184000,345600),
                    (9,0,5529600);
            """)
        inputs = self.campaign()["terraforming"]
        self.assertEqual(inputs["recentIncrementSeconds"], 345600)
        self.assertEqual(inputs["actualConstructionTurnSeconds"], 2592000)
        self.assertEqual(inputs["constructionElapsedSeconds"], 345600)
        colony = inputs["colonies"]["11"]
        self.assertEqual(colony["name"], "Capital colony")
        self.assertEqual(colony["governor"]["name"], "Planetary fixture")
        self.assertEqual(colony["sectorGovernor"]["name"], "Sector fixture")
        self.assertAlmostEqual(colony["sectorGovernorModifier"], 1.05)
        self.assertEqual(colony["orbitalShips"][0]["commander"]["name"], "Captain fixture")
        self.assertAlmostEqual(colony["groundFacilityCount"], 12.5)
        self.assertAlmostEqual(colony["workforce"]["installationDemandMillions"], 1.7125)
        self.assertAlmostEqual(colony["workforce"]["shipyardDemandMillions"], 2.25)
        self.assertAlmostEqual(colony["workforce"]["availableMillions"], 3.17)
        self.assertAlmostEqual(colony["workforce"]["terraformingStaffedMillions"], 1.37)
        self.assertAlmostEqual(colony["groundInstallations"][0]["staffedWorkersMillions"], 1.05)

    def test_models_naval_admin_chain_and_next_cycle_fleet_assignment(self):
        add_terraforming_fixture(self.path)
        with closing(sqlite3.connect(self.path)) as db, db:
            db.executescript("""
                ALTER TABLE FCT_Commander ADD COLUMN Name TEXT;
                ALTER TABLE FCT_Commander ADD COLUMN RankID INTEGER;
                UPDATE FCT_Commander SET RankID = 103 WHERE CommanderID = 3;
                INSERT INTO FCT_Commander VALUES (8,123,6,12,1007,0,0,'Local command',102),
                    (8,123,7,12,1008,0,0,'Parent command',101);
                INSERT INTO FCT_CommanderBonuses VALUES (8,6,9,1.4), (8,7,9,1.8);
                CREATE TABLE FCT_Ranks (GameID, RaceID, RankID, RankType, Priority);
                INSERT INTO FCT_Ranks VALUES (8,123,101,0,8), (8,123,102,0,9), (8,123,103,0,10);
                CREATE TABLE FCT_NavalAdminCommand (GameID, RaceID, NavalAdminCommandID, ParentAdminCommandID,
                    AdminCommandName, PopulationID, ShipID, AdminCommandTypeID, MinimumRankPriority);
                INSERT INTO FCT_NavalAdminCommand VALUES (8,123,1007,1008,'Child command',11,0,6,10),
                    (8,123,1008,0,'Root command',11,0,6,10);
                CREATE TABLE DIM_NavalAdminCommandType (CommandTypeID, Industrial, Radius);
                INSERT INTO DIM_NavalAdminCommandType VALUES (6,0.25,1);
                ALTER TABLE FCT_Fleet ADD COLUMN SystemID INTEGER DEFAULT 1;
                UPDATE FCT_Fleet SET ParentCommandID = 1007 WHERE FleetID = 7;
                INSERT INTO FCT_Fleet VALUES (8,123,20,0,100,500,200,0,1);
                INSERT INTO FCT_Ship VALUES (8,123,20,1,51,0,100);
            """)
        colony = self.campaign()["terraforming"]["colonies"]["11"]
        active, eligible = colony["orbitalShips"]
        self.assertEqual((active["shipId"], active["assignment"], active["damagedModules"]), (44, "assigned", 1))
        self.assertEqual((eligible["shipId"], eligible["assignment"]), (51, "eligible"))
        self.assertEqual([entry["status"] for entry in active["navalAdminCommands"]], ["applied", "applied"])
        self.assertEqual([entry["requiredRankPriority"] for entry in active["navalAdminCommands"]], [9, 8])
        self.assertAlmostEqual(active["navalAdminModifier"], 1.1 * 1.2)
        self.assertAlmostEqual(eligible["navalAdminModifier"], 1.2)
        self.assertAlmostEqual(colony["orbitalEffectiveUnits"], 1.8 * 1.1 * 1.2 + 4 * 1.2)

    def test_explicit_race_species_takes_precedence_when_present(self):
        add_terraforming_fixture(self.path)
        with closing(sqlite3.connect(self.path)) as db, db:
            db.executescript("""
                ALTER TABLE FCT_Race ADD COLUMN PrimarySpeciesID INTEGER;
                UPDATE FCT_Race SET PrimarySpeciesID = 3 WHERE RaceID = 123;
            """)
        inputs = self.campaign()["terraforming"]
        self.assertEqual(inputs["species"]["speciesId"], 3)
        self.assertEqual(inputs["speciesSource"], "civilisation")

    def test_moon_uses_parent_stellar_orbit_and_period(self):
        with closing(sqlite3.connect(self.path)) as db, db:
            db.executescript("""
                CREATE TABLE FCT_Star (GameID INTEGER, SystemID INTEGER, StarID INTEGER, Luminosity REAL);
                INSERT INTO FCT_Star VALUES (8, 1, 41, 1);
                ALTER TABLE FCT_SystemBody ADD COLUMN StarID INTEGER;
                ALTER TABLE FCT_SystemBody ADD COLUMN ParentBodyID INTEGER;
                ALTER TABLE FCT_SystemBody ADD COLUMN OrbitalDistance REAL;
                ALTER TABLE FCT_SystemBody ADD COLUMN Eccentricity REAL;
                ALTER TABLE FCT_SystemBody ADD COLUMN Year REAL;
                UPDATE FCT_SystemBody SET StarID = 41, OrbitalDistance = 2, Eccentricity = 0.5,
                    Year = 26280 WHERE SystemBodyID = 100;
                UPDATE FCT_SystemBody SET StarID = 41, OrbitalDistance = 340000, Eccentricity = 0.012,
                    Year = 640, ParentBodyID = 100 WHERE SystemBodyID = 101;
            """)
        bodies = self.campaign()["bodies"]
        orbit = {"periapsisAu": 1, "apoapsisAu": 3, "starLuminositySolar": 1, "periodYears": 3}
        self.assertEqual(bodies["100"]["orbitalTemperatureContext"], orbit)
        self.assertEqual(bodies["101"]["orbitalTemperatureContext"], orbit)
        self.assertGreater(bodies["101"]["periapsisBaseTemperatureC"], bodies["101"]["apoapsisBaseTemperatureC"])
