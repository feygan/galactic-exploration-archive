"""Regression tests for the manual sync, visibility and data safety guarantees."""

from contextlib import closing
import json
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
import unittest
from unittest import mock

from archive import Archive, NAVIGATION_IDS
from source import ArchiveError


def make_game_file(path):
    with closing(sqlite3.connect(path)) as source:
        source.executescript("""
            CREATE TABLE FCT_Game (GameID INTEGER, GameName TEXT, StartYear INTEGER, GameTime REAL);
            CREATE TABLE FCT_Race (GameID INTEGER, RaceID INTEGER, RaceName TEXT, NPR INTEGER);
            CREATE TABLE FCT_System (GameID INTEGER, SystemID INTEGER);
            CREATE TABLE FCT_RaceSysSurvey (
                GameID INTEGER, RaceID INTEGER, SystemID INTEGER, Name TEXT, Discovered TEXT, DiscoveredTime REAL);
            CREATE TABLE FCT_SystemBody (GameID INTEGER, SystemID INTEGER, SystemBodyID INTEGER, BodyClass INTEGER);
            CREATE TABLE FCT_SystemBodySurveys (GameID INTEGER, RaceID INTEGER, SystemBodyID INTEGER);
            CREATE TABLE FCT_MineralDeposit (
                GameID INTEGER, SystemID INTEGER, SystemBodyID INTEGER, MaterialID INTEGER, Amount REAL, Accessibility REAL);
            CREATE TABLE FCT_RaceJumpPointSurvey (
                GameID INTEGER, RaceID INTEGER, WarpPointID INTEGER, Charted INTEGER, Explored INTEGER);
            CREATE TABLE FCT_JumpPoint (GameID INTEGER, WarpPointID INTEGER, SystemID INTEGER, WPLink INTEGER, Xcor REAL, Ycor REAL);
            CREATE TABLE DIM_EventType (EventTypeID INTEGER, Description TEXT);
            CREATE TABLE FCT_GameLog (
                GameID INTEGER, RaceID INTEGER, SMOnly INTEGER, Time REAL, IncrementID INTEGER,
                EventType INTEGER, MessageText TEXT, SystemID INTEGER, PopulationID INTEGER);

            INSERT INTO FCT_Game VALUES (8, 'Fixture campaign', 2050, 259200);
            INSERT INTO FCT_Race VALUES (8, 123, 'Fixture player', 0), (8, 456, 'NPC', 1);
            INSERT INTO FCT_System VALUES (8, 1), (8, 2), (8, 3), (8, 4);
            INSERT INTO FCT_RaceSysSurvey VALUES
                (8, 123, 1, 'Home', '01 January 2050', 0),
                (8, 123, 2, 'Neighbour', '02 January 2050', 86400),
                (8, 456, 3, 'Hidden', '03 January 2050', 172800);
            INSERT INTO FCT_SystemBody VALUES (8, 1, 100, 1), (8, 1, 101, 2), (8, 3, 102, 2);
            INSERT INTO FCT_SystemBodySurveys VALUES (8, 123, 100), (8, 456, 101);
            INSERT INTO FCT_MineralDeposit VALUES (8, 1, 100, 1, 111, 0.4), (8, 1, 101, 1, 222, 0.8);
            INSERT INTO FCT_JumpPoint VALUES
                (8, 10, 1, 20, 0, 0), (8, 20, 2, 10, 0, 0),
                (8, 11, 1, 21, 4, 5), (8, 21, 2, 11, 6, 7),
                (8, 22, 2, 30, 1, 1), (8, 30, 3, 22, 1, 1);
            INSERT INTO FCT_RaceJumpPointSurvey VALUES (8, 123, 10, 1, 1), (8, 123, 11, 1, 0), (8, 123, 22, 1, 1);
            INSERT INTO DIM_EventType VALUES (60, 'Research Completed');
            INSERT INTO FCT_GameLog VALUES
                (8, 123, 0, 100, 1, 60, 'Player research', 1, 0),
                (8, 123, 0, 100, 1, 60, 'Player research', 1, 0),
                (8, 123, 1, 100, 1, 60, 'Spacemaster research', 1, 0),
                (8, 123, 0, 100, 1, 60, 'Undiscovered system research', 3, 0),
                (8, 456, 0, 100, 1, 60, 'NPC research', 1, 0);
        """)


class ArchiveTest(unittest.TestCase):
    def setUp(self):
        self.temp = TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        path = Path(self.temp.name)
        self.source = path / "input.db"
        make_game_file(self.source)
        self.archive = Archive(path / "app-data")
        self.request = {"databasePath": str(self.source), "gameId": 8, "raceId": 123}

    def evolve_save(self):
        with closing(sqlite3.connect(self.source)) as source:
            source.executescript("""
                UPDATE FCT_Game SET GameTime = 345600;
                INSERT INTO FCT_RaceSysSurvey VALUES (8, 123, 4, 'New system', '05 January 2050', 345600);
                INSERT INTO FCT_GameLog VALUES (8, 123, 0, 345600, 5, 60, 'New player research', 4, 0);
            """)

    def test_source_is_unchanged_and_only_manual_sync_refreshes_cache(self):
        original = self.source.read_bytes()
        self.assertFalse(self.archive.state({})["configured"])
        self.assertFalse(self.archive.file.exists())
        self.assertEqual(self.archive.probe(self.request)["games"][0]["players"][0]["raceId"], 123)
        self.assertFalse(self.archive.file.exists())
        baseline = self.archive.setup(self.request)
        self.assertEqual(self.source.read_bytes(), original)
        self.evolve_save()
        evolved = self.source.read_bytes()
        self.assertEqual(self.archive.state({}), baseline)
        updated = self.archive.sync({})
        self.assertEqual(updated["dashboard"]["discoveredSystems"], 3)
        self.assertEqual([row["name"] for row in updated["syncSummary"]["newSystems"]], ["New system"])
        self.assertEqual(self.source.read_bytes(), evolved)
        self.assertEqual(list(self.source.parent.glob(self.source.name + "-*")), [])
        repeated = self.archive.sync({})
        self.assertEqual(repeated["syncSummary"]["newSystems"], [])
        self.assertEqual(repeated["syncSummary"]["newEvents"], [])
        self.assertEqual(len(repeated["dashboard"]["significantEvents"]), 2)

    def test_visibility_distinguishes_charts_surveys_and_player_events(self):
        result = self.archive.setup(self.request)
        _, record = self.archive.read_previous()
        campaign = record["campaign"]
        self.assertEqual(set(campaign["systems"]), {"1", "2"})
        self.assertEqual(set(campaign["bodies"]), {"100", "101"})
        self.assertIsNone(campaign["bodies"]["101"]["minerals"])
        self.assertEqual(campaign["bodies"]["100"]["minerals"][0]["amount"], 111.0)
        self.assertEqual(set(campaign["jumps"]), {"10:20"})
        self.assertIn("11", campaign["jumpPoints"])
        self.assertIn("20", campaign["jumpPoints"])
        self.assertNotIn("21", campaign["jumpPoints"])
        self.assertNotIn("30", campaign["jumpPoints"])
        self.assertEqual(len(result["syncSummary"]["newEvents"]), 1)

    def test_import_rolls_back_if_archive_write_fails_after_events_are_read(self):
        baseline = self.archive.setup(self.request)
        self.evolve_save()
        with mock.patch.object(self.archive, "save_record", side_effect=sqlite3.IntegrityError("forced failure")):
            with self.assertRaises(sqlite3.IntegrityError):
                self.archive.sync({})
        self.assertEqual(self.archive.state({}), baseline)
        with closing(sqlite3.connect(self.archive.file)) as connection:
            self.assertEqual(connection.execute("SELECT count(*) FROM historical_events").fetchone()[0], 1)

    def test_missing_source_leaves_settings_summary_and_dashboard_intact(self):
        baseline = self.archive.setup(self.request)
        self.source.rename(self.source.with_suffix(".retired"))
        self.assertEqual(self.archive.state({}), baseline)
        with self.assertRaises(ArchiveError) as raised:
            self.archive.sync({})
        self.assertEqual(raised.exception.code, "database_unavailable")
        self.assertEqual(self.archive.state({}), baseline)
        modified = self.archive.settings({"appearance": {"reduceMotion": True}})
        self.assertTrue(modified["settings"]["appearance"]["reduceMotion"])
        self.assertEqual(modified["syncSummary"], baseline["syncSummary"])

    def test_sidebar_order_survives_restart_and_sync(self):
        initial = self.archive.setup(self.request)
        self.assertNotIn("navigationOrder", initial["settings"])
        ordered = list(reversed(NAVIGATION_IDS))
        saved = self.archive.settings({"navigationOrder": ordered})
        self.assertEqual(saved["settings"]["navigationOrder"], ordered)
        reopened = Archive(self.archive.file.parent)
        self.assertEqual(reopened.state({})["settings"]["navigationOrder"], ordered)
        self.evolve_save()
        self.assertEqual(reopened.sync({})["settings"]["navigationOrder"], ordered)
        for invalid in (None, ordered[:-1], [ordered[0], *ordered[:-1]], [*ordered[:-1], "unknown"]):
            with self.subTest(order=invalid), self.assertRaises(ArchiveError) as raised:
                reopened.settings({"navigationOrder": invalid})
            self.assertEqual(raised.exception.code, "input_invalid")
        self.assertEqual(reopened.state({})["settings"]["navigationOrder"], ordered)

    def test_sidebar_sections_keep_layout_and_collapse_preference_after_sync(self):
        self.archive.setup(self.request)
        members = ["map", "system"]
        section = {"id": "section-1", "name": " Galaxy ", "pages": members, "collapsed": True}
        tail = [item for item in NAVIGATION_IDS if item not in {"dashboard", *members}]
        layout = ["dashboard", section, *tail]
        saved = self.archive.settings({"navigationLayout": layout})["settings"]
        expected = ["dashboard", section | {"name": "Galaxy"}, *tail]
        self.assertEqual(saved["navigationLayout"], expected)
        self.assertEqual(saved["navigationOrder"], ["dashboard", *members, *tail])

        reopened = Archive(self.archive.file.parent)
        self.assertEqual(reopened.state({})["settings"]["navigationLayout"], expected)
        self.evolve_save()
        self.assertEqual(reopened.sync({})["settings"]["navigationLayout"], expected)
        for invalid in (
            None, ["dashboard", section, *tail, "map"], [section, *tail], [section, *tail, section],
            ["dashboard", section | {"pages": [{"id": "section-2"}, "system"]}, *tail],
            ["dashboard", section | {"id": "settings"}, *tail],
            ["dashboard", section | {"name": "  "}, *tail],
            ["dashboard", section | {"collapsed": 1}, *tail],
        ):
            with self.subTest(layout=invalid), self.assertRaises(ArchiveError) as raised:
                reopened.settings({"navigationLayout": invalid})
            self.assertEqual(raised.exception.code, "input_invalid")
        self.assertEqual(reopened.state({})["settings"]["navigationLayout"], expected)
        flat = reopened.settings({"navigationOrder": list(NAVIGATION_IDS)})["settings"]
        self.assertNotIn("navigationLayout", flat)
        self.assertEqual(flat["navigationOrder"], list(NAVIGATION_IDS))

    def test_builtin_sidebar_groups_preserve_distinct_landing_ids_and_leaf_order(self):
        self.archive.setup(self.request)
        cartography = {"id": "cartography", "name": "Alternate name", "pages": ["system"], "collapsed": True}
        government = {"id": "government", "name": "Government", "pages": ["sectors", "colonies"], "collapsed": False}
        custom = {"id": "section-1", "name": "My bookmarks", "pages": ["map", "commanders"], "collapsed": True}
        tail = [key for key in NAVIGATION_IDS if key not in ("system", "sectors", "colonies", "map", "commanders")]
        layout = [cartography, tail[0], custom, government, *tail[1:]]
        expected = [cartography | {"name": "Cartography"}, *layout[1:]]
        settings = self.archive.settings({"navigationLayout": layout})["settings"]
        self.assertEqual(settings["navigationLayout"], expected)
        self.assertEqual(settings["navigationOrder"], ["system", tail[0], "map", "commanders", "sectors", "colonies", *tail[1:]])
        self.assertEqual(Archive(self.archive.file.parent).state({})["settings"]["navigationLayout"], expected)
        self.evolve_save()
        self.assertEqual(self.archive.sync({})["settings"]["navigationLayout"], expected)

        for invalid in ([*layout, "government"], [*layout, government | {"pages": []}],
                        [cartography | {"pages": ["system", "cartography"]}, *layout[1:]]):
            with self.subTest(layout=invalid), self.assertRaises(ArchiveError):
                self.archive.settings({"navigationLayout": invalid})

    def test_explorer_builds_multistar_names_and_withholds_hidden_objects(self):
        with closing(sqlite3.connect(self.source)) as source:
            source.executescript("""
                CREATE TABLE FCT_Star (
                    GameID INTEGER, SystemID INTEGER, StarID INTEGER, ComponentNumber INTEGER,
                    OrbitingComponent INTEGER, Xcor REAL, Ycor REAL);
                INSERT INTO FCT_Star VALUES
                    (8, 1, 501, 1, 0, 0, 0), (8, 1, 502, 2, 1, 10000, 0), (8, 3, 503, 1, 0, 0, 0);
                ALTER TABLE FCT_SystemBody ADD COLUMN StarID INTEGER;
                ALTER TABLE FCT_SystemBody ADD COLUMN ParentBodyID INTEGER;
                ALTER TABLE FCT_SystemBody ADD COLUMN PlanetNumber INTEGER;
                ALTER TABLE FCT_SystemBody ADD COLUMN OrbitNumber INTEGER;
                ALTER TABLE FCT_SystemBody ADD COLUMN BodyTypeID INTEGER;
                ALTER TABLE FCT_SystemBody ADD COLUMN OrbitalDistance REAL;
                ALTER TABLE FCT_SystemBody ADD COLUMN SurfaceTemp REAL;
                UPDATE FCT_SystemBody SET StarID = 502, PlanetNumber = 4, BodyTypeID = 2,
                    OrbitalDistance = 1.25, SurfaceTemp = 288.15 WHERE SystemBodyID = 100;
                UPDATE FCT_SystemBody SET StarID = 502, ParentBodyID = 100, OrbitNumber = 2,
                    OrbitalDistance = 10000 WHERE SystemBodyID = 101;
                CREATE TABLE FCT_SystemBodyName (GameID INTEGER, RaceID INTEGER, SystemID INTEGER, SystemBodyID INTEGER, Name TEXT);
                INSERT INTO FCT_SystemBodyName VALUES (8, 456, 1, 100, 'Foreign name');
            """)
        self.archive.setup(self.request)
        constellation = self.archive.galaxy({})
        details = self.archive.system({"systemId": 1})
        self.assertEqual({star["name"] for star in details["stars"]}, {"Star A", "Star B"})
        self.assertEqual(details["stars"][1]["orbitingComponent"], 1)
        self.assertEqual({body["name"] for body in constellation["bodies"]}, {"Home-B IV", "Home-B IV - Moon 2"})
        planet, moon = details["bodies"]
        self.assertEqual(planet["surfaceTemperatureC"], 15)
        self.assertIsNone(planet["hasRings"])
        self.assertEqual(planet["orbitalDistanceUnit"], "AU")
        self.assertEqual(moon["orbitalDistanceUnit"], "km")
        self.assertEqual(moon["parentBodyId"], planet["bodyId"])
        self.assertEqual(planet["minerals"][0]["name"], "Duranium")
        self.assertIsNone(moon["minerals"])
        self.assertEqual({point["jumpPointId"] for point in details["jumpPoints"]}, {10, 11})
        self.assertEqual([link["fromJumpPointId"] for link in details["connections"]], [10])
        self.assertRaises(ArchiveError, self.archive.system, {"systemId": 3})
        with self.assertRaises(ArchiveError):
            self.archive.mapSettings({"positions": [{"systemId": 3, "x": 80, "y": 80}]})
        with self.assertRaises(ArchiveError):
            self.archive.mapSettings({"bodyNote": {"bodyId": 102, "note": "hidden"}})

    def test_system_sync_imports_recorded_ring_values_when_available(self):
        with closing(sqlite3.connect(self.source)) as source:
            source.executescript("""
                ALTER TABLE FCT_SystemBody ADD COLUMN Ring BOOLEAN;
                UPDATE FCT_SystemBody SET Ring = 1 WHERE SystemBodyID = 100;
                UPDATE FCT_SystemBody SET Ring = 0 WHERE SystemBodyID = 101;
            """)
        self.archive.setup(self.request)
        self.assertEqual({body["bodyId"]: body["hasRings"] for body in self.archive.system({"systemId": 1})["bodies"]},
                         {100: True, 101: False})
        with closing(sqlite3.connect(self.source)) as source, source:
            source.execute("UPDATE FCT_SystemBody SET Ring = 0 WHERE SystemBodyID = 100")
        self.archive.sync({})
        self.assertIs(self.archive.system({"systemId": 1})["bodies"][0]["hasRings"], False)

    def test_layout_positions_markers_and_notes_survive_sync_and_explicit_reset(self):
        self.archive.setup(self.request)
        initial = self.archive.mapSettings({
            "positions": [{"systemId": 1, "x": 12, "y": -21}],
            "layers": {"survey": False},
            "marker": {"systemId": 1, "label": "Station", "kind": "strategic"},
            "annotation": {"systemId": 1, "note": "Watch this system."},
            "bodyNote": {"bodyId": 100, "note": "Watch this body."},
        })
        self.evolve_save()
        self.archive.sync({})
        self.assertEqual(self.archive.galaxy({})["mapSettings"], initial)
        self.assertEqual(self.archive.system({"systemId": 1})["bodies"][0]["note"], "Watch this body.")
        changed = self.archive.mapSettings({"positions": [{"systemId": 4, "x": 45, "y": 55}]})
        self.assertEqual({point["systemId"] for point in changed["positions"]}, {1, 4})
        reset = self.archive.mapSettings({"resetPositions": True})
        self.assertEqual(reset, initial | {"positions": []})
        deleted = self.archive.mapSettings({
            "marker": {"systemId": 1, "label": ""},
            "annotation": {"systemId": 1, "note": ""},
            "bodyNote": {"bodyId": 100, "note": ""},
        })
        self.assertEqual(deleted, reset | {"markers": [], "annotations": [], "bodyNotes": []})

    def test_phase_two_cache_is_reopened_offline_and_backfilled_only_on_sync(self):
        initial = self.archive.setup(self.request)
        _, record = self.archive.read_previous()
        campaign = record["campaign"]
        campaign.pop("explorationVersion")
        campaign.pop("stars")
        for body in campaign["bodies"].values():
            body["name"] = None
        with closing(sqlite3.connect(self.archive.file)) as connection, connection:
            connection.execute("UPDATE archive_record SET document = ?", (json.dumps(record),))
        saved_source = self.source.with_suffix(".retired")
        self.source.rename(saved_source)
        self.assertEqual(self.archive.state({}), initial)
        self.assertTrue(self.archive.galaxy({})["needsSync"])
        self.assertRaises(ArchiveError, self.archive.route, {"startSystemId": 1, "endSystemId": 2})
        saved_source.rename(self.source)
        refreshed = self.archive.sync({})
        self.assertFalse(self.archive.galaxy({})["needsSync"])
        self.assertEqual(refreshed["syncSummary"]["newSystems"], [])
        self.assertEqual(refreshed["syncSummary"]["newEvents"], [])


if __name__ == "__main__":
    unittest.main()
