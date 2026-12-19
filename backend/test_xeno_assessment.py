"""Observer-only deductions and their lifetime through Sync and manual review."""

from contextlib import closing
import json
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
import unittest

from archive import Archive
from test_archive import make_game_file
from xenology import CLASSES
import xeno_assessment as intel


def row(label, value="", **extra):
    return {"label": label, "value": value, "status": "Observed", **extra}


def contact(sections, code="unknown", name="Aliens #17"):
    return {"kind": "race", "name": name, "classification": code,
            "sections": [{"title": title, "rows": rows} for title, rows in sections.items()]}


def grade(sections, *, campaign=None, **options):
    context = intel.context(campaign or {"systems": {"1": {"name": "Home"}, "2": {"name": "New"}}})
    return intel.assess(contact(sections), CLASSES, context, **options)


class AssessmentRules(unittest.TestCase):
    def test_single_lead_for_each_special(self):
        for designation, code in (("Hive Ship", "swarm"), ("Tomb Ship", "precursor"),
                                  ("Aether Raiders", "raider"), ("Ancient Harvester", "ancient"),
                                  ("Rift Fleet", "invader"), ("Rakhas", "rakhas")):
            with self.subTest(designation):
                result = grade({"Observed classes": [row(designation)]})
                self.assertEqual((result["status"], result["candidate"]), ("Suspected", code))
                self.assertIn(designation, result["reasons"][0])
        self.assertEqual(grade({"Ground observations": [row("Warband"), row("Battlewagons")]})["candidate"],
                         "rakhas")

    def test_no_votes_from_repetition_notes_outdated_data_or_stance(self):
        clues = {"Observed classes": [row("Queen"), row("Hive · Notes", "Star Swarm"),
                                      row("Anti-Precursor"), row("Ancient Mariner"), row("Raider")],
                 "Current contacts": [row("Hive Ship", "Explosion · Home")],
                 "Known ships": [row("Swarm Worker", status="Outdated")],
                 "Known technology": [row("Aether Gate Prevention")],
                 "Diplomacy": [row("Our stance", "Hostile")],
                 "Identity and contact": [row("Communication", "Impossible")]}
        self.assertEqual(grade(clues)["status"], "Unidentified")
        clues["Observed classes"] += [row("Hive Ship"), row("Hive Ship · Summary", "HIVE SHIP")]
        clues["Known ships"] = [row("Swarm Worker")] * 5
        self.assertEqual(grade(clues)["status"], "Probable")
        del clues["Identity and contact"]
        self.assertEqual(grade(clues)["status"], "Suspected")
        clues["Observed classes"] += [row("Hive Ship · Summary", "Living hull")]
        clues["Known technology"] = [row("Living hull")]
        self.assertEqual(grade(clues)["status"], "Probable")
        clues["Encounter evidence"] = [row("Attack", "2052-03-09")]
        self.assertEqual(grade(clues)["status"], "Highly probable")
        clues["Diplomacy"] = [row("Our stance", "Friendly")]
        self.assertEqual(grade(clues)["status"], "Suspected")

    def test_distinct_systems_with_attributed_hostilities_and_a_design_signal(self):
        systems = {str(i): {"name": f"System {i}"} for i in range(1, 4)}
        facts = {"Identity and contact": [row("Communication", "Impossible")],
                 "Encounter evidence": [row("Attack", "2052-03-09")],
                 "Current contacts": [row("Blue", "Ship · Here", systemId=i) for i in (1, 2, 3)],
                 "Known technology": [row("Bio-energy")]}
        result = grade(facts, campaign={"systems": systems})
        self.assertEqual((result["status"], result["candidate"]), ("Highly probable", "swarm"))
        del facts["Known technology"]
        self.assertEqual(grade(facts, campaign={"systems": systems})["status"], "Unidentified")

    def test_ties_contradiction_and_fading_contact(self):
        facts = {"Observed classes": [row("Swarm Worker"), row("Eldar")]}
        a = grade(facts)
        self.assertEqual(a["status"], "Unidentified")
        self.assertFalse(a["candidate"])
        self.assertEqual(set(a["alternatives"]), {"Star Swarm", "Aether Raiders"})
        facts["Known technology"] = [row("Bio-energy")]
        a = grade(facts)
        self.assertEqual(a["status"], "Suspected")
        self.assertEqual(a["alternatives"], ["Aether Raiders"])
        self.assertEqual(grade(facts, stale=True)["status"], "Unidentified")
        self.assertEqual(grade(facts, manual=True, assigned="swarm", custom="Spectres")["label"], "Star Swarm")
        self.assertEqual(grade(facts, manual=True, assigned="custom", custom="Spectres")["label"], "Spectres")
        self.assertEqual(grade(facts, assigned="unknown")["status"], "Unidentified")

    def test_location_supports_a_lead_but_does_not_identify_owners(self):
        campaign = {"systems": {"1": {"name": "Home"}},
                    "bodies": {"1": {"systemId": 1, "ruins": {"name": "Rin"}, "constructs": [{}]}}}
        clues = {"Current contacts": [row("Blue", "Ship · Home", systemId=1)]}
        self.assertEqual(grade(clues, campaign=campaign)["status"], "Unidentified")
        clues["Observed classes"] = [row("Tomb Ship")]
        self.assertEqual(grade(clues, campaign=campaign)["status"], "Probable")
        del clues["Observed classes"]
        clues["Observed colonies"] = [row("Rin", "Population (millions): 0 · Installations: 12", systemId=1)]
        # Even an empty installation in the same system cannot locate the
        # colony on the construct body without an observed body match.
        self.assertEqual(grade(clues, campaign=campaign)["status"], "Unidentified")
        clues["Observed colonies"][0]["status"] = "Outdated"
        self.assertEqual(grade(clues, campaign=campaign)["status"], "Unidentified")

    def test_confirmations_take_priority(self):
        for code in ("major", "industrial", "preindustrial", "minor", "npr", "player",
                     "ancient", "swarm", "rakhas", "precursor", "invader", "raider", "lost-colony"):
            item = contact({"Observed classes": [row("Hive Ship")]}, code)
            result = intel.assess(item, CLASSES, intel.context({"systems": {}}))
            self.assertEqual((result["status"], result["candidate"]), ("Confirmed", code))


class AssessmentSync(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        root = Path(folder.name)
        self.source = root / "fixture.db"
        make_game_file(self.source)
        self.sql("""
            ALTER TABLE FCT_Race ADD COLUMN SpecialNPRID INTEGER;
            UPDATE FCT_Race SET SpecialNPRID=3 WHERE RaceID=456;
            CREATE TABLE FCT_AlienRace (GameID, ViewRaceID, AlienRaceID, AlienRaceName,
                CommStatus, ContactStatus, PortraitShown);
            INSERT INTO FCT_AlienRace VALUES (8,123,456,'Aliens #17',0,0,0);
            CREATE TABLE FCT_AlienClass (GameID,ViewRaceID,AlienRaceID,AlienClassID,ClassName,TCS,MaxSpeed,EngineType);
            INSERT INTO FCT_AlienClass VALUES (8,456,456,42,'Hidden Hive Ship',80,3200,1);
            CREATE TABLE FCT_Contacts (GameID,DetectRaceID,ContactRaceID,ContactID,ContactType,LastUpdate,SystemID,ContactName);
            INSERT INTO FCT_Contacts VALUES (8,123,456,1,1,259200,1,'Blue');
        """)
        self.app = Archive(root / "local")
        self.app.setup({"databasePath": str(self.source), "gameId": 8, "raceId": 123})

    def sql(self, commands):
        with closing(sqlite3.connect(self.source)) as conn:
            conn.executescript(commands)

    def get(self):
        return next(e for e in self.app.xenology({})["entries"] if e["id"] == "race:456")

    def sync(self):
        before = self.source.read_bytes()
        self.app.sync({})
        self.assertEqual(self.source.read_bytes(), before)
        return self.get()["assessment"]

    def apply(self, action, **more):
        entry = self.get()
        return self.app.updateXenology({"entryId": entry["id"], "version": entry["version"], "action": action, **more})

    def test_development_and_confirmation(self):
        start = self.get()["assessment"]
        self.assertEqual(start["status"], "Unidentified")
        self.sql("UPDATE FCT_Race SET SpecialNPRID=2 WHERE RaceID=456")
        self.assertEqual(self.sync(), start)
        self.apply("rename", name="Star Swarm")
        self.assertEqual(self.get()["assessment"], start)
        self.apply("rename", name="")
        self.sql("INSERT INTO FCT_AlienClass VALUES (8,123,456,44,'Hive Ship',80,3200,1)")
        self.assertEqual(self.sync()["status"], "Suspected")
        self.sql("UPDATE FCT_Contacts SET SystemID=2")
        result = self.sync()
        self.assertEqual(result["status"], "Probable")
        self.assertIn("Home", str(result))
        self.assertIn("Neighbour", str(result))
        timeline = self.get()["timeline"]
        self.assertEqual(result, self.sync())
        self.assertEqual(timeline, self.get()["timeline"])
        self.assertEqual(self.get()["classification"], "unknown")
        self.assertEqual(self.get()["links"], [])
        self.assertNotIn("Hive consciousness", self.get()["topics"])
        search = {g["id"]: g["items"] for g in self.app.search({"query": "Star Swarm"})["groups"]}
        self.assertIn("Aliens #17", str(search["xenology"]))
        preview = self.apply("preview", classification="swarm")
        self.assertEqual(result, self.get()["assessment"])
        self.apply("assign", classification="swarm", token=preview["token"])
        self.assertEqual(self.sync()["status"], "Player confirmed")
        preview = self.apply("preview", classification="")
        self.apply("restore", token=preview["token"])
        self.assertEqual(self.get()["assessment"], result)
        self.sql("UPDATE FCT_AlienRace SET AlienRaceName='Star Swarm #17'")
        self.assertEqual(self.sync()["status"], "Confirmed")
        self.assertTrue(any("Probable" in i["text"] and "Confirmed" in i["text"] for i in self.get()["timeline"]))

    def test_disappearing_contact_breaks_continuity_without_leaking_ids(self):
        first = self.get()
        self.assertEqual(first["encounters"]["count"], 1)
        self.assertNotIn("_observed", first)
        self.assertNotIn("observations", first)
        self.sql("DELETE FROM FCT_AlienRace")
        self.sync()
        self.assertTrue(self.get()["stale"])
        self.sql("""
            INSERT INTO FCT_AlienRace VALUES (8,123,456,'Aliens #17',0,0,0);
            UPDATE FCT_Game SET GameTime=8640000 WHERE GameID=8;
            UPDATE FCT_Contacts SET LastUpdate=8640000;
        """)
        self.sync()
        history = self.get()["encounters"]
        self.assertEqual(history["count"], 2)
        self.assertIn("Renewed ship contact", str(history))
        self.assertNotIn("97.0 days", str(history))

    def test_attributed_events_only(self):
        self.sql("""
            INSERT INTO FCT_GameLog VALUES
             (8,123,1,100,1,55,'Aliens #17 emerged from an Aether rift',1,0),
             (8,123,0,100,1,55,'Aliens #17 emerged from an Aether rift',3,0),
             (8,456,0,100,1,55,'Aliens #17 emerged from an Aether rift',1,0),
             (8,123,0,100,1,55,'Aliens #170 emerged from an Aether rift',1,0),
             (8,123,0,100,1,55,'Aliens #17 have not emerged from an Aether rift',1,0),
             (8,123,0,100,1,55,'Aliens #17 emerged from an Aether rift?',1,0),
             (8,123,0,999999,1,55,'Aliens #17 emerged from an Aether rift',1,0);
        """)
        self.assertEqual(self.sync()["status"], "Unidentified")
        self.sql("""
            INSERT INTO FCT_GameLog VALUES
             (8,123,0,100,1,55,'Aliens #17 emerged from an Aether gate',1,0),
             (8,123,0,100,1,334,'Aliens #17 attacked our ships. Extra text.',1,0);
        """)
        result = self.sync()
        self.assertEqual((result["status"], result["candidate"]), ("Probable", "raider"))
        self.assertNotIn("Extra text", json.dumps(result))
        self.sql("INSERT INTO FCT_AlienRace VALUES (8,123,470,'Aliens #17',0,0,0)")
        self.assertEqual(self.sync()["status"], "Unidentified")

    def test_only_independently_identified_unique_class_matches(self):
        self.sql("""
            INSERT INTO FCT_Race VALUES (8,770,'Other',1,2);
            INSERT INTO FCT_AlienRace VALUES (8,123,770,'Aliens #23',0,0,0);
            INSERT INTO FCT_AlienClass VALUES
             (8,123,456,40,'Blue',80,3200,1),(8,123,770,41,'Grey',80,3200,1);
        """)
        self.assertEqual(self.sync()["status"], "Unidentified")
        self.sql("UPDATE FCT_AlienRace SET AlienRaceName='Star Swarm #3' WHERE AlienRaceID=770")
        self.assertEqual(self.sync()["candidate"], "swarm")
        self.sql("""
            INSERT INTO FCT_Race VALUES (8,771,'Third',1,0);
            INSERT INTO FCT_AlienRace VALUES (8,123,771,'Orin',2,2,1);
            INSERT INTO FCT_AlienClass VALUES (8,123,771,47,'Orange',80,3200,1);
        """)
        self.assertEqual(self.sync()["status"], "Unidentified")
