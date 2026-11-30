"""Exercise the saved colony directory through setup, settings and subsequent sync."""

from contextlib import closing
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from archive import Archive
from colony_data import visible_colonies
from source import ArchiveError
from test_archive import make_game_file


def add_colony_fixture(path):
    with closing(sqlite3.connect(path)) as db, db:
        db.executescript("""
          CREATE TABLE FCT_Population (GameID INTEGER, RaceID INTEGER, PopulationID INTEGER,
            PopName TEXT, SystemID INTEGER, SystemBodyID INTEGER, Population REAL, Capital INTEGER, FuelStockpile REAL);
          CREATE TABLE FCT_PopulationInstallations (GameID INTEGER, PopID INTEGER, PlanetaryInstallationID INTEGER, Amount REAL);
          CREATE TABLE DIM_PlanetaryInstallation (PlanetaryInstallationID INTEGER, Name TEXT, Cost REAL,
            ResearchValue REAL, MiningProductionValue REAL, InfrastructureValue REAL);
          CREATE TABLE FCT_Shipyard (GameID INTEGER, RaceID INTEGER, ShipyardID INTEGER, PopulationID INTEGER,
            ShipyardName TEXT, SYType INTEGER, Slipways INTEGER, Capacity REAL);
          INSERT INTO FCT_Population VALUES
            (8,123,1,'Research Port',1,100,45,0,39000),
            (8,123,2,'No facilities',1,101,0,0,0),
            (8,123,3,'Automated Outpost',1,101,0,0,0),
            (8,123,4,'Yard Alone',1,100,0,0,0),
            (8,123,5,'Unknown Installation',1,101,0,0,0),
            (8,123,6,'Unresolved Host',77,99,0,0,0),
            (8,456,7,'Foreign Colony',1,100,400,0,0),
            (9,123,8,'Different Campaign',1,100,400,0,0);
          INSERT INTO DIM_PlanetaryInstallation VALUES
            (8,'Research Facility',2400,1,0,0),(9,'Infrastructure',2,0,0,1),
            (12,'Automated Mine',240,0,1,0),(11,'Deep Space Tracking Station',300,0,0,0);
          INSERT INTO FCT_PopulationInstallations VALUES
            (8,1,8,4),(8,1,9,32000),(8,2,9,0),(8,3,12,15),(8,5,801,1),(8,6,11,1),(8,7,8,50),(9,8,12,100);
          INSERT INTO FCT_Shipyard VALUES (8,123,10,4,'Pilot Yard',2,2,1000),
            (8,456,12,2,'Another Civilisation Yard',1,1,1000);
        """)


class ColonyDirectoryTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        folder = Path(tmp.name)
        self.save = folder / "fixture.db"
        self.archive = Archive(folder / "archive")
        make_game_file(self.save)
        add_colony_fixture(self.save)
        self.setup_request = {"databasePath": str(self.save), "gameId": 8, "raceId": 123}
        self.archive.setup(self.setup_request)

    def listings(self):
        return {item["colonyId"]: item for item in self.archive.colonies({})["colonies"]}

    def test_facility_based_filter_preserves_automation_unknown_and_yards(self):
        self.assertFalse(self.archive.state({})["settings"]["colonies"]["showEmptyColonies"])
        listed = self.listings()
        self.assertEqual(set(listed), {1, 3, 4, 5, 6})
        self.assertEqual((listed[1]["type"], listed[1]["typeSource"]), ("Research colony", "inferred"))
        self.assertEqual((listed[3]["type"], listed[3]["typeSource"]), ("Automated mining colony", "recorded"))
        self.assertEqual(listed[4]["type"], "Shipyard site")
        self.assertTrue(listed[5]["hasFacilities"])
        self.assertEqual(listed[6]["type"], "Listening post")
        self.assertIsNone(listed[6]["bodyId"])
        self.assertNotIn(2, {c["colonyId"] for c in self.archive.system({"systemId": 1})["colonyDirectory"]})
        self.archive.settings({"colonies": {"showEmptyColonies": True}})
        self.assertEqual(set(self.listings()), {1, 2, 3, 4, 5, 6})
        self.assertFalse(self.archive.colony({"colonyId": 2})["colony"]["hasFacilities"])
        with self.assertRaises(ArchiveError):
            self.archive.colony({"colonyId": 7})

    def test_type_override_survives_sync_and_reset_uses_latest_evidence(self):
        label = {"colonyId": 1}
        self.archive.setColonyType(label | {"type": "  Observatory   Annex  "})
        with closing(sqlite3.connect(self.save)) as db, db:
            db.execute("DELETE FROM FCT_PopulationInstallations WHERE GameID = 8 AND PopID = 1 AND PlanetaryInstallationID = 8")
            db.execute("INSERT INTO FCT_PopulationInstallations VALUES (8,1,12,32)")
        expected = self.save.read_bytes()
        self.archive.sync({})
        self.assertEqual(self.save.read_bytes(), expected)
        item = self.archive.colony(label)["colony"]
        self.assertEqual((item["type"], item["automaticType"], item["typeSource"]),
                         ("Observatory Annex", "Mining colony", "manual"))
        self.assertEqual(item["typeEvidence"][0]["name"], "Automated Mine")
        reset = self.archive.setColonyType(label | {"type": None})["colony"]
        self.assertEqual((reset["type"], reset["typeSource"]), ("Mining colony", "inferred"))
        with self.assertRaises(ArchiveError):
            self.archive.setColonyType(label | {"type": "x" * 81})

    def test_opt_in_ai_suggestion_preserves_manual_and_uses_bounded_evidence(self):
        label = {"colonyId": 1}
        with patch("dossier.provider_model", return_value="configured-text-model"), patch(
            "ai_provider._text_response", return_value={"text": '{"type":"Academic hub","reason":"Four research facilities."}'}
        ) as writer:
            result = self.archive.suggestColonyType(label)
        self.assertEqual(result["type"], "Academic hub")
        facts = writer.call_args.args[0]
        self.assertEqual(facts["facilities"][0]["amount"], 4)
        self.assertNotIn("stockpiles", facts)
        self.assertEqual(self.archive.colony(label)["colony"]["type"], "Research colony")

    def test_local_removal_hides_the_colony_from_directories_and_survives_sync(self):
        label = {"colonyId": 1}
        self.archive.setColonyType(label | {"type": "Archive fixture"})
        expected = self.save.read_bytes()
        for invalid in ({"colonyId": 7, "removed": True}, label | {"removed": "true"}):
            with self.assertRaises(ArchiveError):
                self.archive.setColonyRemoved(invalid)
        self.assertFalse(self.archive.colonies({})["hasRemoved"])
        self.assertTrue(self.archive.setColonyRemoved(label | {"removed": True})["colony"]["removed"])
        self.archive.sync({})
        self.assertEqual(self.save.read_bytes(), expected)
        self.assertNotIn(1, self.listings())
        self.assertNotIn(1, {item["colonyId"] for item in self.archive.system({"systemId": 1})["colonyDirectory"]})
        _, record = self.archive.read_previous()
        self.assertNotIn(1, {item["colonyId"] for item in visible_colonies(record, body_id=100)})

        self.assertTrue(self.archive.colonies({})["hasRemoved"])
        shown = {item["colonyId"]: item for item in self.archive.colonies({"showRemoved": True})["colonies"]}
        self.assertTrue(shown[1]["removed"])
        self.assertNotIn(2, shown)
        self.assertEqual(self.archive.colony(label)["colony"]["type"], "Archive fixture")
        self.assertFalse(self.archive.setColonyRemoved(label | {"removed": False})["colony"]["removed"])
        self.assertIn(1, self.listings())

    def test_removed_colony_that_becomes_empty_remains_restorable(self):
        label = {"colonyId": 1}
        self.archive.setColonyRemoved(label | {"removed": True})
        with closing(sqlite3.connect(self.save)) as db, db:
            db.execute("DELETE FROM FCT_PopulationInstallations WHERE GameID = 8 AND PopID = 1")
        self.archive.sync({})
        shown = {item["colonyId"]: item for item in self.archive.colonies({"showRemoved": True})["colonies"]}
        self.assertTrue(shown[1]["removed"])
        self.assertFalse(shown[1]["hasFacilities"])
        self.archive.setColonyRemoved(label | {"removed": False})
        self.assertNotIn(1, self.listings())
        self.assertFalse(self.archive.colonies({})["hasRemoved"])

    def test_old_archive_prompts_for_sync_and_missing_yard_schema_does_not_hide_sites(self):
        with self.archive.connect(write=True) as conn:
            revision, record = self.archive.read_record(conn)
            record["campaign"].pop("colonyDirectory")
            self.archive.save_record(conn, revision, record)
        self.assertEqual(self.archive.colonies({})["status"], "syncRequired")
        self.assertIsNone(self.archive.system({"systemId": 1})["colonyDirectory"])
        with closing(sqlite3.connect(self.save)) as db, db:
            db.execute("DROP TABLE FCT_Shipyard")
        self.archive.sync({})
        self.assertIsNone(self.listings()[2]["hasFacilities"])


if __name__ == "__main__":
    unittest.main()
