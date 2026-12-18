"""Exercise classification changes against the same worker methods used by Electron."""
from contextlib import closing
import json
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from PIL import Image

from archive import Archive
import science_history
from source import ArchiveError
from test_archive import make_game_file
from test_science_history import known, world
import xenology


class XenologyTest(unittest.TestCase):
    def setUp(self):
        self.tmp = TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.source = self.root / "game.db"
        make_game_file(self.source)
        self.sql("""
            ALTER TABLE FCT_Race ADD COLUMN RaceStartingLevel INTEGER;
            ALTER TABLE FCT_Race ADD COLUMN SpecialNPRID INTEGER;
            UPDATE FCT_Race SET RaceStartingLevel=0, SpecialNPRID=0 WHERE RaceID=456;
            CREATE TABLE FCT_AlienRace (GameID, ViewRaceID, AlienRaceID, AlienRaceName, FirstDetected,
                CommStatus, CommEstablished, ContactStatus, DiplomaticPoints, TradeTreaty, PortraitShown);
            INSERT INTO FCT_AlienRace VALUES (8,123,456,'Three Pines',300,2,1000,1,37,1,1);
            CREATE TABLE FCT_Species (GameID, SpeciesID, SpeciesName, RacePic, BreatheID, Temperature, TempDev);
            INSERT INTO FCT_Species VALUES (8,5,'Rin','Alien007.png',3,123.15,20);
            CREATE TABLE FCT_KnownSpecies (GameID, ViewRaceID, SpeciesID, Status);
            INSERT INTO FCT_KnownSpecies VALUES (8,123,5,1);
            CREATE TABLE FCT_AlienRaceSpecies (GameID, DetectRaceID, AlienRaceID, SpeciesID);
            INSERT INTO FCT_AlienRaceSpecies VALUES (8,123,456,5);
        """)
        (self.root / "Races").mkdir()
        Image.new("RGB", (32, 32), "navy").save(self.root / "Races" / "Alien007.png")
        self.app = Archive(self.root / "local")
        self.app.setup({"databasePath": str(self.source), "gameId": 8, "raceId": 123})
        self.race = "race:456"
        self.species = "species:5"

    def sql(self, statements):
        with closing(sqlite3.connect(self.source)) as source:
            source.executescript(statements)

    def get(self, key):
        return next(e for e in self.app.xenology({})["entries"] if e["id"] == key)

    def apply(self, key, action, **more):
        return self.app.updateXenology({"entryId": key, "version": self.get(key)["version"], "action": action, **more})

    def change(self, key, code):
        probe = self.apply(key, "preview", classification=code)
        return self.apply(key, "assign" if code else "restore", token=probe["token"], classification=code)

    def test_player_lineage_does_not_hide_foreign_residents_or_user_entries(self):
        self.sql("""
            ALTER TABLE FCT_Species ADD COLUMN DerivedSpeciesID;
            INSERT INTO FCT_Species (GameID, SpeciesID, SpeciesName, DerivedSpeciesID) VALUES
                (8,1,'Central',0),(8,2,'Mountain',1),(8,3,'Island',2),(8,4,'Coastal',0);
            CREATE TABLE FCT_Population (GameID, RaceID, PopulationID, SystemID, SystemBodyID,
                PopName, Population, Capital, SpeciesID, GenModSpeciesID);
            INSERT INTO FCT_Population VALUES
                (8,123,10,1,100,'Origin',30,1,1,4),
                (8,123,11,1,101,'North',5,0,2,0),
                (8,123,12,1,100,'East',3,0,3,0),
                (8,123,13,1,100,'South',7,0,4,0),
                (8,123,14,1,101,'West',1,0,5,0),
                (8,456,15,1,100,'Elsewhere',1,1,5,0);
        """)
        self.app.sync({})
        result = self.app.updateXenology({"action": "create", "name": "Central", "classification": "species"})
        self.assertEqual({row["id"] for row in result["entries"]}, {self.race, self.species, result["entryId"]})
        self.assertEqual(self.get(self.species)["links"], [self.race])
        with self.app.connect() as conn:
            record = self.app.read_record(conn)[1]
            campaign = record["campaign"]
            self.assertEqual(len(campaign.pop("xenoOwnSpecies")), 4)
            # An older snapshot can establish ancestry from a unique capital
            # and its settlement records, but has no modification target.
            self.assertEqual(xenology._own_species(campaign), {"species:1", "species:2", "species:3"})
        self.sql("DELETE FROM FCT_Population WHERE RaceID=123 AND SpeciesID<>5")
        self.app.sync({})
        self.assertEqual({e["id"] for e in self.app.xenology({})["entries"]},
                         {self.race, self.species, result["entryId"]})

    def test_class_identity_history_and_report_routes_across_sync(self):
        self.sql("""
            CREATE TABLE FCT_AlienClass (GameID, ViewRaceID, AlienRaceID, AlienClassID, ClassName, MaxSpeed);
            INSERT INTO FCT_AlienClass VALUES (8,123,456,18,'Magpie',7000),(8,123,456,19,'Magpie',1500);
            CREATE TABLE FCT_AlienGroundUnitClass (GameID, ViewRaceID, AlienRaceID,
                AlienGroundUnitClassID, Name, Hits);
            INSERT INTO FCT_AlienGroundUnitClass VALUES (8,123,456,18,'Magpie',5);
        """)
        self.app.sync({})
        ship, ground = "ship-class:456:18", "ground-class:456:18"

        def cards():
            return {card["id"]: card for card in self.app.xenology({})["cards"]}

        start = cards()
        self.assertEqual(set(start), {ship, ground, "ship-class:456:19"})
        self.assertNotIn("classCards", self.get(self.race))
        with self.assertRaises(ArchiveError):
            self.app.updateXenology({"action": "rename", "name": "Changed", "entryId": ship,
                                     "version": start[ship]["version"]})
        ref = {"entryId": ship}
        saved = self.app.saveXenoReport(ref | {"provider": "local", "reportType": "Ship class dossier"})
        report_id = saved["reports"][0]["id"]
        self.assertFalse(self.app.xenoReports({"entryId": ground})["reports"])
        sections = {g["id"]: g["items"] for g in self.app.search({"query": "Magpie"})["groups"]}
        self.assertIn({"kind": "xenology", "entryId": ship, "reportId": report_id},
                      [r["action"] for r in sections["reports"]])
        self.assertTrue(set(start) <= {r["action"]["entryId"] for r in sections["xenology"]})
        self.sql("UPDATE FCT_AlienGroundUnitClass SET Hits=15")
        self.app.sync({})
        self.assertEqual(cards()[ship]["version"], start[ship]["version"])
        self.assertNotEqual(cards()[ground]["version"], start[ground]["version"])
        self.assertFalse(self.app.xenoReports(ref)["reports"][0]["review"])
        preview = self.apply(self.race, "preview", classification="swarm")
        self.assertIn("Linked reports · 1", " ".join(preview["summary"]))
        self.change(self.race, "swarm")
        self.assertTrue(self.app.xenoReports(ref)["reports"][0]["review"])
        self.assertIn("Star Swarm", json.dumps(cards()[ship]["sections"]))
        self.sql("DELETE FROM FCT_AlienClass WHERE AlienClassID=18")
        self.app.sync({})
        self.app.sync({})
        self.assertTrue(cards()[ship]["stale"])
        self.assertIn(ship, [r["cardId"] for s in self.get(self.race)["sections"]
                             if s["title"] == "Earlier class observations" for r in s["rows"]])
        self.sql("INSERT INTO FCT_AlienClass VALUES (8,123,456,18,'Kestrel',7400)")
        self.app.sync({})
        card = cards()[ship]
        self.assertFalse(card["stale"])
        self.assertEqual(card["name"], "Kestrel")
        self.assertEqual(sum("absent" in e["text"] for e in card["timeline"]), 1)
        self.assertTrue(any("Magpie" in e["text"] and e["kind"] == "archive" for e in card["timeline"]))
        self.assertEqual(self.app.xenoReports(ref)["reports"][0]["id"], report_id)
        self.sql("DELETE FROM FCT_AlienRace")
        self.app.sync({})
        self.assertTrue(all(c["stale"] for c in cards().values()))
        self.assertEqual(self.app.xenoReports(ref)["reports"][0]["id"], report_id)

    def test_reassignment_rebuilds_inverse_links_and_preserves_snapshots(self):
        before = self.source.read_bytes()
        initial = self.get(self.race)
        self.assertTrue(initial["portrait"].startswith("data:image/jpeg;base64,"))
        self.assertEqual(initial["links"], [self.species])
        self.apply(self.race, "saveLore", topic="Government and law", text="The ancient assembly of Vo.")
        report = self.app.saveXenoReport({"entryId": self.race, "provider": "local", "reportType": "First contact report"})
        saved = report["reports"][0]
        ref = {"entryId": self.race, "fileId": next(f["id"] for f in saved["files"] if f["kind"] == "json")}
        snapshot = Path(self.app.xenoFile(ref)["path"]).read_bytes()
        preview = self.apply(self.race, "preview", classification="swarm")
        self.assertIn("Remove link · Rin", preview["summary"])
        self.assertEqual(self.get(self.race)["classification"], "major")
        with self.assertRaises(ArchiveError):
            self.apply(self.race, "assign", token=preview["token"], classification="rakhas")
        self.apply(self.race, "assign", token=preview["token"], classification="swarm")
        self.app.sync({})
        self.assertEqual([], self.get(self.species)["links"])
        result = self.get(self.race)
        self.assertEqual(result["links"], [])
        self.assertNotIn("portrait", result)
        self.assertEqual(result["classification"], "swarm")
        self.assertIn("Hive consciousness", result["topics"])
        self.assertTrue(result["lore"]["Government and law"]["review"])
        with self.app.connect() as conn:
            entry = xenology.detail(conn, self.app.read_record(conn)[1], self.race)
        self.assertFalse(entry["lore"])
        self.assertNotIn("Diplomacy", [s["title"] for s in entry["sections"]])
        self.assertTrue(self.app.xenoReports({"entryId": self.race})["reports"][0]["review"])
        self.assertEqual(snapshot, Path(self.app.xenoFile(ref)["path"]).read_bytes())
        self.change(self.race, "")
        self.assertEqual(self.get(self.species)["links"], [self.race])
        self.assertEqual(initial["portrait"], self.get(self.race)["portrait"])
        self.assertFalse(self.get(self.race)["lore"]["Government and law"]["review"])
        self.assertEqual(before, self.source.read_bytes())
        groups = {g["id"]: g["items"] for g in self.app.search({"query": "Three Pines"})["groups"]}
        self.assertEqual(groups["reports"][0]["action"]["reportId"], saved["id"])
        self.assertTrue(groups["xenology"])

    def test_explicit_link_exclusions_custom_entities_and_validation(self):
        r = self.app.updateXenology({"action": "create", "name": "Halo", "classification": "custom",
                                      "customLabel": "Vacuum-dwelling colony"})
        key = r["entryId"]
        self.assertEqual(self.get(key)["classificationLabel"], "Vacuum-dwelling colony")
        self.apply(key, "link", targetId=self.race)
        self.apply(self.species, "unlink", targetId=self.race)
        self.app.sync({})
        self.app.updateXenology({"action": "check"})
        self.assertEqual(self.get(self.race)["links"], [key])
        self.assertEqual(self.get(key)["links"], [self.race])
        for bad in [key, "race:321", None]:
            with self.assertRaises(ArchiveError):
                self.apply(key, "link", targetId=bad)
        with self.assertRaises(ArchiveError):
            self.apply(key, "remove")
        self.apply(key, "remove", confirmDeletion=True)
        self.assertFalse(self.get(self.race)["links"])
        with self.assertRaises(ArchiveError):
            self.apply(self.race, "remove", confirmDeletion=True)

    def test_regeneration_inheritance_and_stale_edits(self):
        topic = self.get(self.species)["topics"][0]
        def generate():
            entry = self.get(self.species)
            self.app.generateXenoLore({"entryId": self.species, "topic": topic, "version": entry["version"]})
            return self.get(self.species)["lore"][topic]["text"]
        self.assertNotEqual(generate(), generate())
        version = self.get(self.race)["version"]
        self.apply(self.species, "saveLore", topic=topic, text="Amphibious relatives on Orin.")
        with self.assertRaises(ArchiveError):
            self.app.updateXenology({"action": "rename", "entryId": self.race, "version": version, "name": "Too late"})
        with self.app.connect() as conn:
            detail = xenology.detail(conn, self.app.read_record(conn)[1], self.race)
        self.assertIn("Orin", detail["related"][0]["lore"][topic]["text"])
        self.assertIn("Methane", json.dumps(detail["related"][0]["biology"]))
        self.apply(self.species, "deleteLore", topic=topic, confirmDeletion=True)
        self.assertNotIn(topic, self.get(self.species)["lore"])
        with patch("xeno_creative.generate_lore", side_effect=RuntimeError):
            with self.assertRaises(RuntimeError):
                generate()
        self.assertNotIn(topic, self.get(self.species)["lore"])

    def test_false_positive_and_stale_records(self):
        self.change(self.race, "swarm")
        self.sql("UPDATE FCT_Race SET SpecialNPRID=4 WHERE RaceID=456")
        self.app.sync({})
        self.assertIn("Rakhas", self.get(self.race)["conflict"])
        self.assertEqual(self.get(self.race)["classification"], "swarm")
        self.assertIn("Review classification", json.dumps(self.app.notifications({})))
        self.sql("DELETE FROM FCT_AlienRace")
        self.app.sync({})
        self.assertTrue(self.get(self.race)["stale"])
        self.assertTrue(all(r["status"] == "Outdated" for s in self.get(self.race)["sections"] for r in s["rows"]))

    def test_science_assignment_drives_archaeological_links(self):
        with self.app.connect(write=True) as conn:
            revision, record = self.app.read_record(conn)
            a = world(100, "First", known(2))
            a["constructs"] = [{"constructId": 40, "status": "dormant", "researchField": "SECRET"}]
            b = world(101, "Second", known(3, 10) | {"civilisation": "Sia"})
            record["campaign"]["bodies"] = {"100": a, "101": b}
            science_history.sync_science(conn, record)
            self.app.save_record(conn, revision, record)
        science = self.app.science({})
        first, second = sorted(science["ruins"], key=lambda row: row["bodyId"])
        key = "ruin:" + first["civilisationKey"]
        self.change(self.race, "ancient")
        self.assertIn(key, self.get(self.race)["links"])
        self.assertNotIn("SECRET", json.dumps(self.get(key)))
        self.app.updateScience({"action": "assign", "siteKey": first["siteKey"],
                                "civilisationKey": second["civilisationKey"]})
        self.assertNotIn(key, self.get(self.race)["links"])
        self.assertFalse(self.get(key)["sections"][0]["rows"])
        other = self.get("ruin:" + second["civilisationKey"])
        self.assertEqual(sum("bodyId" in r for r in other["sections"][0]["rows"]), 3)

    def test_directory_escape_not_used_for_portrait(self):
        self.assertIsNone(xenology._picture(self.root, "Races", "../Races/Alien007.png"))
        self.assertIsNone(xenology._picture(self.root, "Races", "C:\\other.png"))
