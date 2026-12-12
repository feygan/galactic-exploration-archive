"""History is driven by selected-player evidence in a successful Sync only."""

from contextlib import closing
from copy import deepcopy
import json
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from archive import Archive
import science_history as register
from test_archive import make_game_file


def world(ident, name, ruin=None):
    return {"bodyId": ident, "name": name, "starId": 8, "systemId": 1,
            "surveyed": True, "ruins": ruin, "constructs": []}


def known(count=7, ident=9):
    return {"description": "Abandoned harbour", "civilisation": "Taran",
            "civilisationId": ident, "remainingRecoverySites": count, "civilisationTechLevel": 3}


class HistoryTest(unittest.TestCase):
    def setUp(self):
        self.conn = sqlite3.connect(":memory:")
        self.addCleanup(self.conn.close)
        self.a = world(101, "Bran", known())
        self.b = world(102, "Lyr")
        self.campaign = {
            "gameId": 1, "startYear": 2400, "identity": {"raceId": 3},
            "gameDate": "2401-03-01", "bodies": {"101": self.a, "102": self.b},
            "systems": {"1": {"name": "Idris"}},
        }
        self.record = {"campaign": self.campaign}

    def sync(self, day=1):
        self.campaign["gameDate"] = f"2401-03-{day:02}"
        register.sync_science(self.conn, self.record)
        return register.science_catalogue(self.conn, self.record)

    def test_hidden_master_shared_across_known_sites_only(self):
        self.b["ruins"] = {"description": "Acrid ruins", "civilisationId": 9,
                           "civilisationTechLevel": 13, "remainingRecoverySites": 55}
        initial = self.sync()
        first, second = initial["ruins"]
        self.assertEqual(second["stage"], "discovered")
        self.assertEqual(second["lore"], {})
        self.assertNotIn("remainingRecoverySites", second)
        self.assertNotIn("civilisationTechLevel", second)
        self.assertNotIn("civilisationId", json.dumps(initial))
        self.assertFalse(first["relatedSites"])
        self.assertIn("motif", first["lore"])
        self.assertNotIn("history", first["lore"])

        self.b["ruins"] = known(4)
        self.a["ruins"]["remainingRecoverySites"] = 6
        self.sync(2)
        left = register.body_science(self.conn, self.record, 101)["ruins"][0]
        right = register.body_science(self.conn, self.record, 102)["ruins"][0]
        self.assertEqual(left["stage"], "recovering")
        self.assertEqual(right["stage"], "identified")
        self.assertEqual(right["knowledgeStage"], "recovering")
        self.assertEqual(right["appearance"], second["appearance"])
        self.assertEqual(right["lore"], left["lore"])
        self.assertEqual(left["relatedSites"], ["Lyr"])
        self.assertEqual(right["relatedSites"], ["Bran"])
        self.assertIn("custom", right["lore"])
        self.assertNotIn("history", right["lore"])
        self.assertEqual(left["firstSeen"], "2401-03-01")
        self.assertEqual(left["lastProgress"], "2401-03-02")
        self.a.update(ruins=None, recoveryExhausted=True)
        self.sync(3)
        self.assertIn("history", register.body_science(self.conn, self.record, 102)["ruins"][0]["lore"])

    def test_distinct_aurora_identities_can_share_a_name(self):
        self.b["ruins"] = known(ident=11)
        results = self.sync()
        self.assertFalse(any(site["relatedSites"] for site in results["ruins"]))
        self.assertEqual(len({site["civilisationKey"] for site in results["ruins"]}), 2)
        self.assertEqual(len(register._load(self.conn, self.campaign)["histories"]), 2)

    def test_cross_site_comparison_expands_knowledge_before_recovery(self):
        original = self.sync()["ruins"][0]["lore"]
        self.assertNotIn("custom", original)
        for day, field in enumerate(("custom", "physiology", "industry"), start=2):
            ident = 100 + day
            self.campaign["bodies"][str(ident)] = world(ident, f"Port {day}", known())
            for site in self.sync(day)["ruins"]:
                self.assertEqual(site["stage"], "identified")
                self.assertEqual(site["lore"]["motif"], original["motif"])
                self.assertIn(field, site["lore"])
                self.assertNotIn("legacy", site["lore"])
                self.assertNotIn("history", site["lore"])

    def test_each_recovery_can_yield_a_distinct_fragment(self):
        with patch.object(register, "_draw", return_value=True):
            for day, count in enumerate(range(11, 0, -1), start=1):
                self.a["ruins"] = known(count)
                self.sync(day)
        site = register.body_science(self.conn, self.record, 101)["ruins"][0]
        self.assertEqual(len(set(item["text"] for item in site["fragments"])), 11)

    def test_exhausted_unknown_ruin_has_no_translations_or_master_history(self):
        self.a["ruins"] = {"description": "A little courtyard"}
        with patch.object(register, "_draw", return_value=True), patch.object(
            register.science_lore, "fragment", wraps=register.science_lore.fragment
        ) as fragment:
            self.sync()
            self.a.update(ruins=None, recoveryExhausted=True)
            site = self.sync(2)["ruins"][0]
            self.assertEqual(site["stage"], "completed")
            self.assertEqual(site["lore"], {})
            self.assertEqual(fragment.call_args.args[2], "discovered")
            self.assertFalse(register._load(self.conn, self.campaign)["histories"])

    def test_no_draw_on_resurvey_missing_data_repeats_or_count_regression(self):
        with patch.object(register, "_draw", side_effect=[True, False, True]) as roll:
            initial = self.sync()["ruins"][0]
            self.assertEqual(len(initial["fragments"]), 1)
            for _ in range(3):
                self.assertEqual(self.sync(2)["ruins"][0], initial)
                self.assertEqual(register.body_science(self.conn, self.record, 101)["ruins"][0], initial)
            self.a["ruins"] = None
            absent = self.sync(3)["ruins"][0]
            self.assertFalse(absent["present"])
            self.assertEqual(absent["stage"], "identified")
            self.a["ruins"] = known(4)
            partial = self.sync(4)["ruins"][0]
            self.assertEqual(partial["fragments"], initial["fragments"])
            self.assertEqual(partial["stage"], "recovering")
            for count in (7, 5, 4):
                self.a["ruins"] = known(count)
                unchanged = self.sync(5)["ruins"][0]
                self.assertEqual(unchanged["timeline"], partial["timeline"])
            self.a.update(ruins=None, recoveryExhausted=True)
            done = self.sync(6)["ruins"][0]
            self.assertEqual(done["stage"], "completed")
            self.assertEqual(done["remainingRecoverySites"], 0)
            self.assertEqual(len(done["fragments"]), 2)
            self.assertEqual(done["fragments"][-1]["date"], "2401-03-06")
            self.assertEqual(self.sync(7)["ruins"][0], done)
            self.assertEqual(roll.call_count, 3)

    def test_activation_is_per_construct_and_current_dormancy_is_respected(self):
        self.a["constructs"] = [
            {"constructId": 42, "status": "dormant", "researchField": "Secret propulsion",
             "researchBonusPercent": 777, "constructTypeCode": 331},
            {"constructId": 43, "status": "unknown"},
        ]
        with patch.object(register, "_draw", return_value=True) as roll:
            initial = self.sync()["constructs"]
            self.assertNotIn("Secret propulsion", json.dumps(initial))
            self.assertNotIn("researchBonusPercent", initial[0])
            self.assertNotIn("constructTypeCode", initial[0])
            self.assertNotIn("response", initial[0]["lore"])
            self.a["constructs"][0]["status"] = "active"
            active = self.sync(2)["constructs"][0]
            self.assertEqual(active["researchField"], "Secret propulsion")
            self.assertEqual(active["researchBonusPercent"], 777)
            self.assertTrue(active["lore"]["response"])
            self.assertEqual(len(active["timeline"]), 2)
            self.assertEqual(active["lore"]["form"], initial[0]["lore"]["form"])
            self.a["constructs"][0]["status"] = "dormant"
            dormant = self.sync(3)
            self.assertNotIn("Secret propulsion", json.dumps(dormant))
            self.assertNotIn("response", dormant["constructs"][0]["lore"])
            self.a["constructs"][0]["status"] = "active"
            self.assertEqual(self.sync(4)["constructs"][0], active)
            self.assertEqual(roll.call_count, 4)  # One ruin, two constructs, one activation.

    def test_upgrade_read_only_preview_then_first_sync_catches_up(self):
        del self.a["ruins"]["civilisationId"]
        previous = deepcopy(self.campaign)
        with patch.object(register, "_draw") as roll:
            preview = register.science_catalogue(self.conn, self.record)
            self.assertTrue(preview["syncRequired"])
            self.assertEqual(preview["ruins"][0]["stage"], "identified")
            self.assertEqual(self.conn.total_changes, 0)
            roll.assert_not_called()
        self.a["ruins"] = known(1)
        self.campaign["gameDate"] = "2401-03-04"
        register.sync_science(self.conn, self.record, previous)
        result = register.science_catalogue(self.conn, self.record)
        self.assertFalse(result["syncRequired"])
        current = result["ruins"][0]
        self.assertEqual(current["firstSeen"], previous["gameDate"])
        self.assertEqual(current["stage"], "recovering")
        self.assertEqual(current["lore"]["motif"], preview["ruins"][0]["lore"]["motif"])
        self.assertEqual(current["appearance"], preview["ruins"][0]["appearance"])

    def test_player_scope_and_lost_survey_do_not_reveal_old_findings(self):
        self.sync()
        self.campaign["identity"]["raceId"] = 4
        self.a["ruins"] = None
        self.assertFalse(self.sync()["ruins"])
        self.campaign["identity"]["raceId"] = 3
        self.a["surveyed"] = False
        self.assertFalse(self.sync()["ruins"])
        self.a.update(surveyed=True, ruins=known())
        self.assertEqual(len(self.sync()["ruins"][0]["timeline"]), 1)


class ScienceSyncTest(unittest.TestCase):
    def test_archive_setup_sync_transaction_and_read_only_source(self):
        with TemporaryDirectory() as folder:
            root = Path(folder)
            path = root / "test.db"
            make_game_file(path)
            with closing(sqlite3.connect(path)) as game:
                game.executescript("""
                    ALTER TABLE FCT_SystemBody ADD COLUMN RuinID;
                    ALTER TABLE FCT_SystemBody ADD COLUMN RuinRaceID;
                    ALTER TABLE FCT_SystemBody ADD COLUMN AbandonedFactories;
                    UPDATE FCT_SystemBody SET RuinID=1, RuinRaceID=8, AbandonedFactories=5;
                    CREATE TABLE FCT_RuinRace (GameID, RuinRaceID, Name, Level);
                    CREATE TABLE FCT_KnownRuinRace (GameID, RaceID, RuinRaceID);
                    INSERT INTO FCT_RuinRace VALUES (8, 8, 'Builders of Archive Hill', 8);
                    INSERT INTO FCT_KnownRuinRace VALUES (8, 456, 8);
                    CREATE TABLE FCT_AncientConstruct (
                        GameID, SystemBodyID, AncientConstructID, AncientConstructTypeID, ResearchField, ResearchBonus, Active
                    );
                    INSERT INTO FCT_AncientConstruct VALUES (8, 100, 1, 7, 99, 4, 0), (8, 101, 2, 6, 99, 4, 1);
                """)
            archive = Archive(root / "data")
            original = path.read_bytes()
            archive.setup({"databasePath": str(path), "gameId": 8, "raceId": 123})
            self.assertEqual(original, path.read_bytes())
            first = archive.science({})
            self.assertEqual(len(first["ruins"]), 1)
            self.assertEqual(len(first["constructs"]), 1)
            self.assertNotIn("Builders of Archive Hill", json.dumps(first))
            self.assertNotIn("researchBonusPercent", first["constructs"][0])
            with closing(sqlite3.connect(path)) as game:
                game.executescript("""
                    INSERT INTO FCT_KnownRuinRace VALUES (8, 123, 8);
                    UPDATE FCT_AncientConstruct SET Active=1;
                    UPDATE FCT_Game SET GameTime=345600;
                """)
            updated = path.read_bytes()
            with patch.object(archive, "save_record", side_effect=sqlite3.IntegrityError):
                with self.assertRaises(sqlite3.IntegrityError):
                    archive.sync({})
            self.assertEqual(first, archive.science({}))
            archive.sync({})
            self.assertEqual(updated, path.read_bytes())
            second = Archive(root / "data").science({})
            self.assertEqual(second["ruins"][0]["civilisation"], "Builders of Archive Hill")
            self.assertEqual(second["constructs"][0]["researchBonusPercent"], 300)
            self.assertEqual(second["constructs"][0]["stage"], "active")
            with closing(sqlite3.connect(path)) as game:
                game.executescript("UPDATE FCT_SystemBody SET RuinID=0, AbandonedFactories=0;")
            archive.sync({})
            complete = archive.science({})["ruins"][0]
            self.assertEqual(complete["stage"], "completed")
            self.assertEqual(len(complete["timeline"]), 3)
            self.assertFalse(complete["present"])


if __name__ == "__main__":
    unittest.main()
