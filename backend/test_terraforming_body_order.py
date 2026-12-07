"""Verify the Terraforming body picker through a synced Aurora save."""

from contextlib import closing
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
import unittest

from archive import Archive
from test_archive import make_game_file


class TerraformingBodyOrderTests(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.source = Path(folder.name) / "AuroraDB.db"
        make_game_file(self.source)
        self.archive = Archive(Path(folder.name) / "archive")
        with closing(sqlite3.connect(self.source)) as db, db:
            db.executescript("""
                CREATE TABLE FCT_Star (GameID INTEGER, SystemID INTEGER, StarID INTEGER, ComponentNumber INTEGER);
                INSERT INTO FCT_Star VALUES (8,1,51,1), (8,1,11,2);
                ALTER TABLE FCT_SystemBody ADD COLUMN StarID INTEGER;
                ALTER TABLE FCT_SystemBody ADD COLUMN ParentBodyID INTEGER;
                ALTER TABLE FCT_SystemBody ADD COLUMN OrbitalDistance REAL;
                UPDATE FCT_SystemBody SET BodyClass=1, StarID=51 WHERE SystemID=1;
            """)
        self.archive.setup({"databasePath": str(self.source), "gameId": 8, "raceId": 123})

    def picker(self, **scope):
        return self.archive.terraforming({"systemId": 1, **scope})["bodies"]

    def test_stars_parents_moons_and_minor_bodies_keep_their_numbered_order(self):
        with closing(sqlite3.connect(self.source)) as db, db:
            db.executescript("""
                ALTER TABLE FCT_SystemBody ADD COLUMN PlanetNumber INTEGER;
                ALTER TABLE FCT_SystemBody ADD COLUMN OrbitNumber INTEGER;
                UPDATE FCT_SystemBody SET PlanetNumber=2 WHERE SystemBodyID=100;
                UPDATE FCT_SystemBody SET PlanetNumber=1 WHERE SystemBodyID=101;
                INSERT INTO FCT_SystemBody
                    (GameID,SystemID,SystemBodyID,StarID,BodyClass,ParentBodyID,PlanetNumber,OrbitNumber)
                VALUES (8,1,25,11,1,NULL,1,1), (8,1,99,51,2,101,1,10), (8,1,201,NULL,2,101,1,2),
                       (8,1,202,51,2,NULL,2,1), (8,1,22,51,3,NULL,0,10), (8,1,198,51,3,NULL,0,2),
                       (8,1,19,11,3,NULL,0,1), (8,1,12,51,5,NULL,0,10), (8,1,111,51,5,NULL,0,2);
                CREATE TABLE FCT_SystemBodyName
                    (GameID INTEGER, RaceID INTEGER, SystemID INTEGER, SystemBodyID INTEGER, Name TEXT);
                INSERT INTO FCT_SystemBodyName VALUES (8,123,1,201,'Zenith'), (8,123,1,99,'Alpha');
            """)
        self.archive.sync({})
        self.assertEqual([r["bodyId"] for r in self.picker()], [101,201,99,100,202,25,198,22,19,111,12])
        first = self.picker(starId=51)
        self.assertEqual([r["bodyId"] for r in first], [101,201,99,100,202,198,22,111,12])
        self.assertEqual([r["name"] for r in first[1:3]], ["Zenith", "Alpha"])
        self.assertEqual([r["bodyId"] for r in self.picker(starId=11)], [25,19])

    def test_legacy_save_uses_orbital_distance_for_planets_and_their_moons(self):
        with closing(sqlite3.connect(self.source)) as db, db:
            db.executescript("""
                UPDATE FCT_SystemBody SET OrbitalDistance=2 WHERE SystemBodyID=100;
                UPDATE FCT_SystemBody SET OrbitalDistance=1 WHERE SystemBodyID=101;
                INSERT INTO FCT_SystemBody
                    (GameID,SystemID,SystemBodyID,StarID,BodyClass,ParentBodyID,OrbitalDistance)
                VALUES (8,1,3,51,2,101,900), (8,1,12,51,2,101,50), (8,1,2,51,3,NULL,NULL),
                       (8,1,1,51,5,NULL,NULL);
            """)
        self.archive.sync({})
        self.assertEqual([r["bodyId"] for r in self.picker()], [101,12,3,100,2,1])
