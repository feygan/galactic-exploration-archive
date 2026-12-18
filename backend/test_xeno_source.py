"""Only synthetic Aurora inputs. No live save or external services."""

from contextlib import closing
import json
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
import unittest

from archive import Archive
from source import open_snapshot
from test_archive import make_game_file
from xeno_source import snapshot


def rows(item, title):
    return next((s["rows"] for s in item["sections"] if s["title"] == title), [])


class XenologyImportTest(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.path = Path(directory.name) / "sample.db"
        make_game_file(self.path)
        self.execute("""
            ALTER TABLE FCT_Race ADD COLUMN RaceStartingLevel INTEGER;
            ALTER TABLE FCT_Race ADD COLUMN SpecialNPRID INTEGER;
            ALTER TABLE FCT_Race ADD COLUMN FlagPic TEXT;
            UPDATE FCT_Race SET RaceName='Secret dynasty', RaceStartingLevel=4,
                SpecialNPRID=2, FlagPic='flag01.bmp' WHERE RaceID=456;
            INSERT INTO FCT_Race VALUES (8, 888, 'Secret empire', 1, 0, 1, 'hidden.bmp');
            CREATE TABLE FCT_AlienRace (GameID, ViewRaceID, AlienRaceID, AlienRaceName, FirstDetected,
                CommStatus, CommEstablished, ContactStatus, DiplomaticPoints, TradeTreaty, PortraitShown);
            INSERT INTO FCT_AlienRace VALUES
                (8, 123, 456, 'Home Aliens #1', 86400, 1, 0, 1, 4, 0, 0),
                (9, 123, 456, 'Another campaign', 0, 2, 0, 0, 18, 1, 1),
                (8, 456, 123, 'Secret opinion', 0, 1, 0, 3, 88881, 1, 1),
                (8, 456, 888, 'Secret contact', 0, 2, 0, 3, 88885, 1, 1);
            CREATE TABLE FCT_Species (GameID, SpeciesID, SpeciesName, RacePic, SpecialNPRID, BreatheID,
                Oxygen, OxyDev, Gravity, GravDev, Temperature, TempDev, PressMax, DerivedSpeciesID);
            INSERT INTO FCT_Species VALUES
                (8, 4, 'Home folk', 'local.bmp', 0, 10, 0.2, 0.1, 1, 0.9, 295, 21, 4, 0),
                (8, 5, 'Rin', 'Alien007.png', 2, 3, 0.1, 0.02, 1, 0.3, 123.15, 20, 2.5, 0),
                (8, 6, 'Secret biology', 'hidden.png', 0, 15, 1, 1, 1, 1, 218, 2, 3, 0),
                (9, 5, 'Secret branch', 'hidden.bmp', 6, 15, 1, 1, 1, 1, 218, 2, 3, 0);
            CREATE TABLE FCT_KnownSpecies (GameID, ViewRaceID, SpeciesID, Status);
            INSERT INTO FCT_KnownSpecies VALUES (8, 456, 6, 2), (9, 123, 5, 2);
            CREATE TABLE FCT_AlienRaceSpecies (GameID, DetectRaceID, AlienRaceID, SpeciesID);
            INSERT INTO FCT_AlienRaceSpecies VALUES (8, 123, 456, 5), (8, 456, 123, 6);
            CREATE TABLE FCT_Population (GameID, RaceID, PopulationID, SystemID, SystemBodyID,
                PopName, Population, Capital, SpeciesID);
            INSERT INTO FCT_Population VALUES
                (8, 123, 1000, 1, 100, 'Bay', 36, 1, 4),
                (8, 456, 1001, 1, 101, 'Secret colony', 66666, 1, 5);
        """)

    def execute(self, sql):
        with closing(sqlite3.connect(self.path)) as conn:
            conn.executescript(sql)

    def read(self):
        with open_snapshot(str(self.path)) as reader:
            campaign = reader.read_campaign(8, 123)
            return snapshot(reader, campaign)

    def test_unknown_does_not_open_physical_joins(self):
        before = self.path.read_bytes()
        entries = self.read()
        self.assertEqual(before, self.path.read_bytes())
        self.assertEqual(set(entries), {"race:456"})
        entry = entries["race:456"]
        self.assertEqual(entry["classification"], "unknown")
        self.assertEqual(entry["name"], "Home Aliens #1")
        self.assertEqual(entry["timeline"][0]["date"], "2050-01-02")
        self.assertEqual(entry["flagFile"], "flag01.bmp")
        serialized = json.dumps(entries)
        for text in ("8888", "Secret", "Alien007", "Rin", "Another campaign", "swarm"):
            self.assertNotIn(text, serialized)
        self.assertIn("They grant: Granted", serialized)
        self.assertNotIn("portraitFile", entry)
        self.assertFalse(entry["observations"]["tracksAvailable"])
        self.assertEqual(entry["observations"]["ships"], [])

    def test_new_evidence_only_arrives_on_manual_sync(self):
        archive = Archive(self.path.parent / "fresh-archive")
        archive.setup({"databasePath": str(self.path), "gameId": 8, "raceId": 123})
        self.assertEqual(archive.xenology({})["entries"][0]["classification"], "unknown")
        self.execute("""
            UPDATE FCT_AlienRace SET AlienRaceName='Star Swarm', PortraitShown=1 WHERE GameID=8 AND ViewRaceID=123;
            INSERT INTO FCT_KnownSpecies VALUES (8,123,5,1);
            UPDATE FCT_Game SET GameTime=345600;
        """)
        self.assertEqual(len(archive.xenology({})["entries"]), 1)
        archive.sync({})
        entries = {e["id"]: e for e in archive.xenology({})["entries"]}
        self.assertEqual(entries["race:456"]["classification"], "swarm")
        self.assertEqual(entries["species:5"]["links"], ["race:456"])
        self.assertIn("Home Aliens #1", json.dumps(entries["race:456"]["timeline"]))
        self.assertNotIn("Secret", json.dumps(entries))

    def test_biological_knowledge_is_independent_of_contact_and_portrait(self):
        self.execute("INSERT INTO FCT_KnownSpecies VALUES (8,123,5,0)")
        entries = self.read()
        self.assertEqual(entries["race:456"]["links"], ["species:5"])
        self.assertEqual(rows(entries["species:5"], "Biology")[0]["status"], "Unknown")
        self.assertNotIn("Alien007", json.dumps(entries))
        self.execute("UPDATE FCT_AlienRace SET PortraitShown=1 WHERE GameID=8 AND ViewRaceID=123")
        entries = self.read()
        self.assertEqual(entries["race:456"]["classification"], "swarm")
        self.assertEqual(entries["race:456"]["portraitFile"], "Alien007.png")
        self.assertNotIn("Methane", json.dumps(entries))
        self.execute("""
            UPDATE FCT_KnownSpecies SET Status=1 WHERE GameID=8 AND ViewRaceID=123;
            UPDATE FCT_Species SET RacePic='../bad.bmp' WHERE SpeciesID=5;
        """)
        entries = self.read()
        total = json.dumps(entries)
        self.assertIn("Methane", total)
        self.assertIn("-170 to -130", total)
        self.assertIn("0.7 to 1.3 G", total)
        self.assertNotIn("bad.bmp", total)

    def test_revealed_portrait_does_not_grant_species_or_rename_captor(self):
        self.execute("""
            UPDATE FCT_AlienRace SET PortraitShown=1 WHERE GameID=8 AND ViewRaceID=123;
            UPDATE FCT_Race SET SpecialNPRID=0 WHERE RaceID=456;
        """)
        entries = self.read()
        self.assertEqual(set(entries), {"race:456"})
        self.assertEqual(entries["race:456"]["portraitFile"], "Alien007.png")
        self.assertNotIn("Rin", json.dumps(entries))
        self.execute("INSERT INTO FCT_KnownSpecies VALUES (8,123,5,0)")
        self.assertEqual(self.read()["race:456"]["classification"], "unknown")
        self.execute("""
            INSERT INTO FCT_KnownSpecies VALUES (8,123,6,0);
            INSERT INTO FCT_AlienRaceSpecies VALUES (8,123,456,6);
        """)
        entries = self.read()
        self.assertNotIn("portraitFile", entries["race:456"])
        self.assertEqual(entries["race:456"]["links"], ["species:5", "species:6"])

    def test_first_contact_system_requires_a_unique_corresponding_log_event(self):
        self.execute("""
            INSERT INTO DIM_EventType VALUES (147,'New Alien Race');
            INSERT INTO FCT_GameLog VALUES (8,123,0,86400,2,147,'New alien race in Home',1,0),
                (8,123,1,86400,3,147,'Secret',2,0);
        """)
        sightings = rows(self.read()["race:456"], "Identity and contact")
        first = next(row for row in sightings if row["label"] == "First contact system")
        self.assertEqual((first["status"], first["systemId"]), ("Suspected", 1))
        self.execute("INSERT INTO FCT_GameLog VALUES (8,123,0,86400,4,147,'Another contact',2,0)")
        self.assertNotIn("First contact system", json.dumps(self.read()))

    def test_recognised_levels_primary_and_derived_species_and_lost_colonies(self):
        self.execute("""
            UPDATE FCT_AlienRace SET AlienRaceName='Horizon Republic', CommStatus=2, PortraitShown=1,
                CommEstablished=172800 WHERE GameID=8 AND ViewRaceID=123;
            UPDATE FCT_Race SET SpecialNPRID=0 WHERE RaceID=456;
            UPDATE FCT_AlienRaceSpecies SET SpeciesID=4 WHERE GameID=8 AND DetectRaceID=123;
            INSERT INTO FCT_Species VALUES (8, 7, 'Dawn folk', 'dawn.bmp', 0, 10, .15, .1, 1, .7, 295, 20, 4, 4);
            INSERT INTO FCT_Population VALUES (8, 123, 1002, 1, 101, 'Coast', 4, 0, 7);
            INSERT INTO FCT_GameLog VALUES (8,123,0,200,2,889,'A lost colony was found at Coast.',1,1002);
            INSERT INTO FCT_GameLog VALUES (8,123,0,100000,3,55,'Translated a message from Horizon Republic.',1,0);
            INSERT INTO FCT_GameLog VALUES (8,123,1,100001,4,55,'Secret message from Horizon Republic.',1,0);
        """)
        entries = self.read()
        self.assertEqual(entries["species:7"]["classification"], "derived")
        self.assertEqual(entries["race:lost-1002"]["links"], ["species:7"])
        self.assertEqual(entries["species:7"]["links"], ["species:4"])
        self.assertEqual(entries["race:456"]["links"], ["species:4"])
        self.assertEqual(entries["race:456"]["timeline"][-1]["date"], "2050-01-03")
        self.assertIn("Translated a message", json.dumps(entries))
        self.assertNotIn("Secret", json.dumps(entries))
        for level, expected in ((0, "major"), (2, "industrial"), (3, "preindustrial"), (4, "minor")):
            self.execute(f"UPDATE FCT_Race SET RaceStartingLevel={level} WHERE RaceID=456")
            self.assertEqual(self.read()["race:456"]["classification"], expected)
        for code, expected in enumerate(("precursor", "swarm", "invader", "rakhas", "raider", "ancient", "other"), 1):
            self.execute(f"UPDATE FCT_Race SET SpecialNPRID={code} WHERE RaceID=456")
            self.assertEqual(self.read()["race:456"]["classification"], expected)

    def test_colony_strict_thresholds_and_archival_status(self):
        self.execute("""
            CREATE TABLE FCT_AlienPopulation (GameID, ViewingRaceID, AlienRaceID, PopulationID, PopulationName,
                AlienPopulationIntelligencePoints, MaxIntelligence, PopulationAmount, Factories, Refineries, ResearchFacilities);
            INSERT INTO FCT_AlienPopulation VALUES
                (8,123,456,1001,'Harbour',200,300,7.35,3,5,76),
                (8,456,456,1001,'Secret',600,600,600,600,600,600);
            CREATE TABLE FCT_AlienSystem (GameID, DetectRaceID, AlienRaceID, SystemID);
            INSERT INTO FCT_AlienSystem VALUES (8,123,456,1), (8,123,456,3), (8,456,456,2);
            CREATE TABLE FCT_AlienRaceSystemStatus (GameID, ViewingRaceID, AlienRaceID, SystemID, ProtectionStatusID);
            INSERT INTO FCT_AlienRaceSystemStatus VALUES (8,123,456,1,3);
        """)
        entry = self.read()["race:456"]
        locations = rows(entry, "Recorded systems")
        self.assertEqual(len(locations), 1)
        self.assertEqual(locations[0]["systemId"], 1)
        self.assertIn("urgent departure", locations[0]["value"])
        values = rows(entry, "Observed colonies")
        self.assertIn("7.35", values[1]["value"])
        self.assertEqual(values[1]["status"], "Observed")
        self.assertEqual(values[2]["status"], "Outdated")
        self.assertEqual(values[2]["bodyId"], 101)
        # Peak intelligence is not a current measurement. A known colony
        # alone does not make the foreign world's survey data available.
        self.assertEqual(entry["observations"]["colonies"],
                         [{"name": "Harbour", "id": 1001, "systemId": 1, "population": 7.35}])
        for text in ("Secret", "66,666", "Refineries", "Research facilities"):
            self.assertNotIn(text, json.dumps(entry))
        self.execute("UPDATE FCT_AlienPopulation SET AlienPopulationIntelligencePoints=500.01")
        self.assertIn("Research facilities: 76", json.dumps(self.read()))
        self.execute("""
            ALTER TABLE FCT_AlienPopulation ADD COLUMN Spaceport;
            ALTER TABLE FCT_AlienPopulation ADD COLUMN Mines;
            UPDATE FCT_AlienPopulation SET PopulationAmount=0, Mines=0, Spaceport=0;
            INSERT INTO FCT_SystemBodySurveys VALUES (8,123,101);
        """)
        colony = self.read()["race:456"]["observations"]["colonies"][0]
        self.assertIs(colony["spaceport"], False)
        self.assertEqual((colony["bodyId"], colony["population"], colony["mines"]), (101, 0, 0))
        self.assertEqual((colony["research"], colony["factories"]), (76, 3))
        self.assertNotIn("installations", colony)
        self.execute("UPDATE FCT_AlienPopulation SET AlienPopulationIntelligencePoints=100")
        self.assertEqual(set(self.read()["race:456"]["observations"]["colonies"][0]),
                         {"id", "name", "systemId", "bodyId"})

    def test_separate_live_tracks_remembered_hulls_classes_and_tech(self):
        self.execute("""
            CREATE TABLE FCT_AlienShip (GameID,ViewRaceID,AlienRaceID,ShipID,AlienClassID,Name,LastContactTime,
                LastSysID,Speed,Destroyed,Salvaged);
            INSERT INTO FCT_AlienShip VALUES
                (8,123,456,22,90,'Lily',173000,2,2070,0,0),
                (8,123,456,23,90,'Rose',160000,1,0,1,1),
                (8,456,456,24,90,'Secret ship',259200,3,0,1,0);
            CREATE TABLE FCT_Contacts (GameID,DetectRaceID,ContactRaceID,ContactID,ContactType,LastUpdate,SystemID,ContactName);
            INSERT INTO FCT_Contacts VALUES (8,123,456,1,1,259200,1,'Oak'),(8,123,456,1,1,259200,1,'Oak'),
                (8,123,456,1,4,259200,1,'Oak planet'),(8,123,456,1,1,259100,2,'Expired'),
                (8,123,456,44,1,259200,3,'Secret system'),(9,123,456,1,4,259200,1,'Secret game');
            CREATE TABLE FCT_AlienClass (GameID,ViewRaceID,AlienRaceID,AlienClassID,ClassName,TCS,EngineType,ShipCount);
            INSERT INTO FCT_AlienClass VALUES (8,123,456,90,'Petal',100,2,2),(8,456,123,91,'Secret class',80,1,8);
            CREATE TABLE FCT_AlienClassTech (GameID,AlienClassID,TechID);
            CREATE TABLE FCT_TechSystem (GameID,TechSystemID,Name);
            INSERT INTO FCT_AlienClassTech VALUES (8,90,34),(8,91,35);
            INSERT INTO FCT_TechSystem VALUES (0,34,'Logistics'),(8,35,'Secret tech'),(9,34,'Secret cross-game tech');
            CREATE TABLE FCT_AlienGroundUnitClass (GameID,ViewRaceID,AlienRaceID,Name,Hits);
            INSERT INTO FCT_AlienGroundUnitClass VALUES (8,123,456,'Pathfinders',5);
            CREATE TABLE FCT_AlienRaceSensor (GameID,ViewingRaceID,AlienRaceID,Name,IntelligencePoints);
            INSERT INTO FCT_AlienRaceSensor VALUES (8,123,456,'Secret sensor',100),(8,123,456,'Beacon',101);
        """)
        entry = self.read()["race:456"]
        self.assertEqual(len(rows(entry, "Current contacts")), 2)
        self.assertEqual(len(rows(entry, "Known ships")), 2)
        self.assertEqual(rows(entry, "Known ships")[0]["status"], "Outdated")
        self.assertIn("salvaged", rows(entry, "Known ships")[1]["value"])
        self.assertIn("5,000 t", rows(entry, "Observed classes")[0]["value"])
        data = json.dumps(entry)
        self.assertIn("Commercial: 5,000 t", data)
        for text in ("Pathfinders", "Beacon", "Logistics", "Commercial", "Petal"):
            self.assertIn(text, data)
        for text in ("Secret", "Expired", "shipID"):
            self.assertNotIn(text, data)
        observations = entry["observations"]
        self.assertTrue(observations["tracksAvailable"])
        self.assertEqual(observations["technologies"], ["Logistics"])
        self.assertEqual(observations["classes"][0]["tons"], 5000)
        self.assertIsNone(observations["classes"][0]["speed"])
        self.assertEqual([t["id"] for t in observations["tracks"]], [1])
        self.assertEqual([(s["classId"], s["last"], s["current"], s["destroyed"]) for s in observations["ships"]],
                         [(90, 173000, False, False), (90, 160000, False, True)])

    def test_each_class_card_has_its_own_observed_evidence_and_stable_identity(self):
        self.execute("""
            CREATE TABLE FCT_AlienClass (GameID,ViewRaceID,AlienRaceID,AlienClassID,ClassName,Notes,Summary,
                FirstDetected,MaxSpeed,TCS,ArmourStrength,ShieldStrength,ActiveJammerStrength,ActualClassID);
            INSERT INTO FCT_AlienClass VALUES
                (8,123,456,90,'Petal','Blue markings','Two visible turrets',86400,1500,100,4,50,3,99981),
                (8,123,456,91,'Petal',NULL,'No Class Summary Available',100,0,0,0,0,0,99982),
                (8,456,123,92,'Secret class',NULL,NULL,0,0,0,0,0,0,99983),
                (9,123,456,90,'Secret campaign',NULL,NULL,0,0,0,0,0,0,99984);
            CREATE TABLE FCT_AlienShip (GameID,ViewRaceID,AlienRaceID,ShipID,AlienClassID,Name,LastContactTime,
                LastSysID,FirstDetected,Destroyed,Salvaged,ShieldDamage);
            INSERT INTO FCT_AlienShip VALUES
                (8,123,456,13,90,'Lily',259200,2,172800,0,0,1.25),
                (8,123,456,14,91,'Rose',160000,1,120000,1,1,0),
                (8,456,456,15,90,'Secret ship',259200,1,120000,0,0,0),
                (8,123,123,16,90,'Secret observer',259200,1,120000,0,0,0);
            CREATE TABLE FCT_AlienClassTech (GameID,AlienClassID,TechID);
            CREATE TABLE FCT_TechSystem (GameID,TechSystemID,Name);
            INSERT INTO FCT_AlienClassTech VALUES (8,90,7),(8,91,8),(8,92,9),(9,90,9);
            INSERT INTO FCT_TechSystem VALUES (0,7,'Drive'),(8,8,'Laser'),(8,9,'Secret tech');
            CREATE TABLE FCT_AlienClassWeapon (GameID,AlienClassID,WeaponID,Amount,Range,ROF,LastFired);
            INSERT INTO FCT_AlienClassWeapon VALUES (8,90,99985,3,150000,12,77771),(9,90,99986,1,99987,4,77772);
            CREATE TABLE FCT_AlienClassSensor (GameID,AlienClassID,AlienSensorID);
            INSERT INTO FCT_AlienClassSensor VALUES (8,90,10),(8,90,10),(8,91,11),(9,90,12);
            CREATE TABLE FCT_AlienRaceSensor (GameID,ViewingRaceID,AlienRaceID,AlienSensorID,Name,
                IntelligencePoints,Range,Resolution,ActualSensor);
            INSERT INTO FCT_AlienRaceSensor VALUES
                (8,123,456,10,'Beacon',101,180000,20,99988),(8,123,456,11,'Secret sensor',100,99989,0,99990),
                (8,456,456,10,'Secret view',101,0,0,0),(8,123,456,12,'Other sensor',120,0,0,0);
            CREATE TABLE FCT_AlienGroundUnitClass (GameID,ViewRaceID,AlienRaceID,AlienGroundUnitClassID,
                Name,Hits,Penetrated,Destroyed,WeaponsKnown,ActualUnitClassID);
            INSERT INTO FCT_AlienGroundUnitClass VALUES
                (8,123,456,90,'Petal',25,20,0,1,99991),(9,123,456,90,'Secret class',9,0,0,0,99992),
                (8,456,456,91,'Secret infantry',0,0,0,0,99993);
        """)
        before = self.path.read_bytes()
        entry = self.read()["race:456"]
        self.assertEqual(self.path.read_bytes(), before)
        cards = {card["id"]: card for card in entry["classCards"]}
        ship, other, ground = "ship-class:456:90", "ship-class:456:91", "ground-class:456:90"
        self.assertEqual(set(cards), {ship, other, ground})
        self.assertTrue(all(c["parentId"] == entry["id"] and c["name"] == "Petal" for c in cards.values()))
        self.assertEqual([r["cardId"] for r in rows(entry, "Observed classes")], [ship, ship, ship, other])
        self.assertEqual(rows(entry, "Ground observations")[0]["cardId"], ground)
        for text in ("Secret", "9998", "9999", "7777", "No Class Summary Available"):
            self.assertNotIn(text, json.dumps(entry))
        for text in ("Blue markings", "Two visible turrets", "Lily", "1.25", "Drive", "Shield strength",
                     "150,000", "180,000", "Resolution", "Beacon", "Active sensor jammer"):
            self.assertIn(text, json.dumps(cards[ship]))
            self.assertNotIn(text, json.dumps(cards[other]))
        self.assertEqual(len(rows(cards[ship], "Sensor observations")), 1)
        self.assertEqual([e["date"] for e in cards[ship]["timeline"]], ["2050-01-02", "2050-01-03", "2050-01-04"])
        for text in ("Laser", "Rose", "salvaged"):
            self.assertIn(text, json.dumps(cards[other]))
            self.assertNotIn(text, json.dumps(cards[ship]))
        self.assertNotIn("Other sensor", json.dumps(cards))
        self.assertEqual({r["label"]: r["value"] for r in rows(cards[ground], "Ground observations")},
                         {"Hits": "25", "Penetrations": "20", "Units lost": "0", "Weapons known": "Yes"})
        self.assertEqual(cards[ground]["timeline"], [])
        self.execute("UPDATE FCT_AlienClass SET ClassName='Dahlia' WHERE AlienClassID=90")
        renamed = {c["id"]: c for c in self.read()["race:456"]["classCards"]}
        self.assertEqual(renamed[ship]["name"], "Dahlia")
        self.assertEqual(set(renamed), set(cards))

    def test_missing_ids_repeated_names_and_ambiguous_equipment_links(self):
        self.execute("""
            CREATE TABLE FCT_AlienGroundUnitClass (GameID,ViewRaceID,AlienRaceID,Name,Hits);
            INSERT INTO FCT_AlienGroundUnitClass VALUES
                (8,123,456,'Rangers',5),(8,123,456,'Rangers',11),(8,123,456,NULL,NULL);
            CREATE TABLE FCT_AlienClass (GameID,ViewRaceID,AlienRaceID,AlienClassID,ClassName);
            INSERT INTO FCT_AlienClass VALUES
                (8,123,456,90,'First'),(8,456,123,90,'Secret'),(8,123,456,0,''),(8,123,456,NULL,'');
            CREATE TABLE FCT_AlienClassWeapon (GameID,AlienClassID,Amount);
            INSERT INTO FCT_AlienClassWeapon VALUES (8,90,50),(8,0,51);
            CREATE TABLE FCT_AlienShip (GameID,ViewRaceID,AlienRaceID,ShipID,AlienClassID,Name);
            INSERT INTO FCT_AlienShip VALUES (8,123,456,1,90,'Rose'),(8,123,456,2,0,'Lily');
        """)
        entry = self.read()["race:456"]
        cards = {c["id"]: c for c in entry["classCards"]}
        self.assertEqual(len(cards), 6)
        self.assertEqual(set(cards), {r["cardId"] for section in ("Observed classes", "Ground observations")
                                     for r in rows(entry, section)})
        self.assertTrue(all(c["name"] and c["sections"] for c in cards.values()))
        self.assertNotIn("Weapon observations", json.dumps(cards))
        self.assertIn("Rose", json.dumps(cards["ship-class:456:90"]))
        self.assertNotIn("Lily", json.dumps(cards))
        self.execute("UPDATE FCT_AlienGroundUnitClass SET Hits=Hits+1")
        self.assertEqual(set(cards), {c["id"] for c in self.read()["race:456"]["classCards"]})

    def test_current_site_requires_unique_surveyed_coordinate_match(self):
        self.execute("""
            ALTER TABLE FCT_SystemBody ADD COLUMN Xcor;
            ALTER TABLE FCT_SystemBody ADD COLUMN Ycor;
            UPDATE FCT_SystemBody SET Xcor=20,Ycor=30 WHERE SystemBodyID=100;
            UPDATE FCT_SystemBody SET Xcor=20,Ycor=31 WHERE SystemBodyID=101;
            CREATE TABLE FCT_AlienClass (GameID, ViewRaceID, AlienRaceID, AlienClassID, ClassName,
                                        TCS, MaxSpeed, EngineType, DiplomaticShip);
            INSERT INTO FCT_AlienClass VALUES (8,123,456,11,'Orchid',22.5,740,2,1);
            CREATE TABLE FCT_AlienShip (GameID,ViewRaceID,AlienRaceID,ShipID,AlienClassID,Name,LastContactTime,
                LastSysID,Speed,FirstDetected,Destroyed,LastX,LastY);
            INSERT INTO FCT_AlienShip VALUES
                (8,123,456,20,11,'Blue',259200,1,400,1500,0,20,30),
                (8,123,456,21,11,'Red',259199,1,600,720,0,20,30),
                (8,123,456,22,11,'Yellow',259200,1,0,30,0,20,31),
                (8,123,456,23,11,'Unknown location',259200,3,800,2,0,20,30),
                (8,123,456,24,11,'Future',259300,1,900,3,0,20,30);
            CREATE TABLE FCT_Contacts (GameID, DetectRaceID, ContactRaceID, ContactID, ContactType, LastUpdate,
                SystemID, ContactName, CreationTime, Reestablished, Xcor, Ycor, Speed);
            INSERT INTO FCT_Contacts VALUES
                (8,123,456,20,1,259200,1,'Blue',100,1500,20,30,400),
                (8,123,456,20,1,259200,1,'Blue',1600,0,20,30,400),
                (8,123,456,20,4,259200,1,'Population',50,0,20,30,0),
                (8,123,456,21,1,259199,1,'Red',2000,0,20,30,600),
                (8,123,456,22,1,259200,1,'Yellow',80,0,20,31,0),
                (8,123,456,25,1,259200,1,'Other',900,0,20,30.01,100),
                (8,123,456,26,1,259200,1,'Contradiction',800,0,20,30,200),
                (8,123,456,26,1,259200,2,'Contradiction',300,0,20,30,100);
        """)
        obs = self.read()["race:456"]["observations"]
        self.assertEqual(obs["classes"], [{"id": 11, "name": "Orchid", "tons": 1125, "speed": 740,
                                           "group": "Commercial", "diplomatic": True}])
        ships = {s["id"]: s for s in obs["ships"]}
        self.assertEqual(set(ships), {20, 21, 22})
        self.assertEqual(ships[20]["bodyId"], 100)
        self.assertEqual((ships[20]["first"], ships[20]["last"], ships[20]["current"]), (1500, 259200, True))
        self.assertNotIn("bodyId", ships[21])
        self.assertNotIn("bodyId", ships[22])
        tracks = {t["id"]: t for t in obs["tracks"]}
        self.assertEqual(set(tracks), {20, 22, 25})
        self.assertEqual(len(obs["tracks"]), 3)
        self.assertEqual((tracks[20]["since"], tracks[20]["bodyId"], tracks[20]["speed"]), (1500, 100, 400))
        self.assertNotIn("bodyId", tracks[22])
        self.assertNotIn("bodyId", tracks[25])
        self.assertIsNone(tracks[22]["speed"])
        self.execute("UPDATE FCT_Contacts SET Xcor=25 WHERE ContactID=20 AND ContactType=1")
        disagreement = self.read()["race:456"]["observations"]
        self.assertNotIn("bodyId", json.dumps(disagreement))
        self.execute("UPDATE FCT_Contacts SET Xcor=20 WHERE ContactID=20 AND ContactType=1")
        self.execute("""
            INSERT INTO FCT_Contacts VALUES (8,123,456,20,1,259200,2,'Blue',200,0,20,30,400);
            UPDATE FCT_Contacts SET SystemID=2 WHERE ContactID=22;
        """)
        conflicting = self.read()["race:456"]["observations"]
        self.assertTrue(all(not h["current"] and "bodyId" not in h for h in conflicting["ships"]))
        self.assertEqual([t["id"] for t in conflicting["tracks"]], [25])
        self.execute("DELETE FROM FCT_Contacts WHERE SystemID=2")
        self.execute("UPDATE FCT_SystemBody SET Ycor=30 WHERE SystemBodyID=101")
        self.assertNotIn("bodyId", json.dumps(self.read()["race:456"]["observations"]))

    def test_only_attributed_visible_activities_survive_as_dated_samples(self):
        self.execute("""
            INSERT INTO FCT_GameLog VALUES
                (8,123,0,100,1,55,'Home Aliens #1 emerged from an Aether gate.',1,0),
                (8,123,0,100,2,55,'Home Aliens #1 emerged from an Aether gate.',1,0),
                (8,123,0,110,3,55,'Home Aliens #1 raided our colony.',1,0),
                (8,123,0,200,4,55,'Home Aliens #1 departed through an Aether gate.',1,0),
                (8,123,0,250,5,55,'Home Aliens #1 raided our colony.',1,0),
                (8,123,0,280,6,55,'Home Aliens #1 attacked our colony.',3,0),
                (8,123,1,290,7,55,'Home Aliens #1 attacked our colony.',1,0),
                (8,456,0,300,8,55,'Home Aliens #1 attacked our colony.',1,0),
                (8,123,0,300000,9,55,'Home Aliens #1 attacked our colony.',1,0);
        """)
        events = self.read()["race:456"]["observations"]["events"]
        self.assertEqual(sorted(events, key=lambda item: item["time"]), [
            {"time": 100, "systemId": 1, "type": "Gate transit", "direction": "arrival"},
            {"time": 110, "systemId": 1, "type": "Raid"},
            {"time": 200, "systemId": 1, "type": "Gate transit", "direction": "departure"},
            {"time": 250, "systemId": 1, "type": "Raid"},
        ])

    def test_missing_optional_tables_do_not_block_sync(self):
        self.execute("DROP TABLE FCT_AlienRace; DROP TABLE FCT_KnownSpecies; DROP TABLE FCT_Population;")
        self.assertEqual(self.read(), {})
