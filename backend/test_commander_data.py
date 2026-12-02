"""Verify personnel joins, retained careers and scoped navigation using a save fixture."""

from contextlib import closing
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
import unittest

from PIL import Image

from archive import Archive
from commander_data import commanders
from source import ArchiveError
from test_archive import make_game_file
from test_naval import add_naval_fixture


def add_personnel(path):
    with closing(sqlite3.connect(path)) as db:
        db.executescript("""
            ALTER TABLE FCT_Commander ADD COLUMN CommanderType INTEGER DEFAULT 0;
            ALTER TABLE FCT_Commander ADD COLUMN ResSpecID INTEGER;
            ALTER TABLE FCT_Commander ADD COLUMN SpeciesID INTEGER DEFAULT 2;
            ALTER TABLE FCT_Commander ADD COLUMN EducationColony INTEGER DEFAULT 11;
            ALTER TABLE FCT_Commander ADD COLUMN HomeworldID INTEGER DEFAULT 100;
            ALTER TABLE FCT_Commander ADD COLUMN CareerStart REAL DEFAULT -31536000;
            ALTER TABLE FCT_Commander ADD COLUMN HealthRisk INTEGER DEFAULT 1;
            ALTER TABLE FCT_Population ADD COLUMN SystemBodyID INTEGER DEFAULT 100;
            ALTER TABLE FCT_Population ADD COLUMN Population REAL DEFAULT 5;
            ALTER TABLE FCT_Population ADD COLUMN AcademyName TEXT DEFAULT 'Fixture Academy';
            ALTER TABLE FCT_RaceSysSurvey ADD COLUMN SectorID INTEGER DEFAULT 1;
            ALTER TABLE DIM_CommanderBonusType ADD COLUMN Percentage INTEGER DEFAULT 1;
            ALTER TABLE DIM_CommanderBonusType ADD COLUMN DisplayOrder INTEGER DEFAULT 0;
            INSERT INTO DIM_CommanderBonusType VALUES (25, 'Colony Administration', 0, 1);
            CREATE TABLE FCT_Species (GameID INTEGER, SpeciesID INTEGER, GraduationAge INTEGER);
            INSERT INTO FCT_Species VALUES (8, 2, 24), (9, 2, 100);
            CREATE TABLE FCT_SectorCommand (GameID INTEGER, RaceID INTEGER, SectorCommandID INTEGER,
                SectorName TEXT, PopulationID INTEGER);
            INSERT INTO FCT_SectorCommand VALUES (8, 123, 1, 'Home Sector', 11), (8, 456, 1, 'NPC Sector', 12);
            CREATE TABLE DIM_ResearchField (ResearchFieldID INTEGER, FieldName TEXT);
            INSERT INTO DIM_ResearchField VALUES (7, 'Logistics');
            CREATE TABLE FCT_CommanderHistory (GameID INTEGER, CommanderID INTEGER, HistoryText TEXT, GameTime REAL);
            INSERT INTO FCT_CommanderHistory VALUES (8, 57, 'Assigned to Home Sector', 200000),
                (8, 57, 'Awarded the Service Ribbon: Five years', 100000),
                (8, 55, 'Forced to retire due to ill health', 80000), (8, 58, 'Died of natural causes', 240000),
                (9, 57, 'Private other game history', 215000), (8, 56, 'Private NPC history', 230000);
            CREATE TABLE FCT_CommanderBonuses (GameID INTEGER, CommanderID INTEGER, BonusID INTEGER, BonusValue REAL);
            INSERT INTO FCT_CommanderBonuses VALUES (8, 57, 1, 1.25), (8, 57, 25, 8), (9, 57, 25, 100);
            CREATE TABLE DIM_TraitsList (TraitID INTEGER, Name TEXT);
            INSERT INTO DIM_TraitsList VALUES (4, 'Diligent'), (5, 'Private other game trait');
            CREATE TABLE FCT_CommanderTraits (GameID INTEGER, CmdrID INTEGER, TraitID INTEGER);
            INSERT INTO FCT_CommanderTraits VALUES (8, 57, 4), (9, 57, 5);
            CREATE TABLE FCT_RaceMedals (GameID INTEGER, RaceID INTEGER, MedalID INTEGER,
                MedalName TEXT, MedalDescription TEXT, Abbreviation TEXT);
            INSERT INTO FCT_RaceMedals VALUES (8, 123, 2, 'Service Ribbon', 'Length of service', 'SR'),
                (8, 456, 9, 'Private NPC medal', '', ''), (9, 123, 10, 'Private other game medal', '', '');
            CREATE TABLE FCT_CommanderMedal (GameID INTEGER, CommanderID INTEGER, MedalID INTEGER,
                NumAwarded INTEGER, AwardReason TEXT);
            INSERT INTO FCT_CommanderMedal VALUES (8, 57, 2, 1, 'Five years'), (8, 57, 9, 1, ''), (9, 57, 10, 1, '');
            INSERT INTO FCT_Commander (GameID, RaceID, CommanderID, CommandType, CommandID, Name, CommanderType,
                ResSpecID, HealthRisk, Deceased, RetireStatus) VALUES
                (8, 123, 57, 4, 1, 'Fixture Administrator', 2, NULL, 2, 0, 0),
                (8, 123, 58, 0, 0, 'Fixture Scientist', 3, 7, 1, 1, 1),
                (8, 123, 59, 1, 36, 'Fixture Civilian Captain', 0, NULL, 5, 0, 0),
                (8, 123, 60, 8, 31, 'Fixture Executive Officer', 0, NULL, 1, 0, 0),
                (9, 123, 61, 0, 0, 'Private other game commander', 0, NULL, 1, 0, 0);
        """)


class CommanderDirectoryTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        folder = Path(tmp.name)
        self.source = folder / "input.db"
        self.archive = Archive(folder / "archive")
        make_game_file(self.source)
        add_naval_fixture(self.source)
        add_personnel(self.source)
        original = self.source.read_bytes()
        self.archive.setup({"databasePath": str(self.source), "gameId": 8, "raceId": 123})
        self.assertEqual(self.source.read_bytes(), original)

    def person(self, identity):
        return self.archive.commander({"commanderId": identity})["commander"]

    def test_personnel_directory_is_scoped_and_retained_careers_are_distinguished(self):
        result = self.archive.commanders({})
        self.assertEqual(result["status"], "ready")
        self.assertEqual({person["commanderId"] for person in result["commanders"]}, {52, 53, 54, 57, 59, 60})
        all_people = self.archive.commanders({"includeFormer": True})["commanders"]
        self.assertEqual({person["commanderId"] for person in all_people}, {52, 53, 54, 55, 57, 58, 59, 60})
        with self.assertRaises(ArchiveError):
            self.person(56)
        person = self.person(57)
        self.assertEqual((person["status"], person["administrationRating"], person["ageYears"], person["health"]),
                         ("active", 8, 25, "Good"))
        self.assertEqual(person["education"], "Fixture Academy")
        self.assertEqual((person["educationColonyId"], person["graduationBodyId"]), (11, 100))
        self.assertEqual(person["graduationWorld"], self.archive.colony({"colonyId": 11})["colony"]["bodyName"])
        self.assertEqual(person["careerStartDate"], "2049-01-01")
        self.assertEqual(person["traits"], ["Diligent"])
        self.assertEqual([item["trait"] for item in person["traitLore"]], ["Diligent"])
        self.assertIn("Fixture Administrator", person["traitLore"][0]["narrative"])
        self.assertEqual(person["traitLore"], self.person(57)["traitLore"])
        self.assertNotIn("traitLore", self.archive.read_previous()[1]["campaign"]["commanderDirectory"]["records"]["57"])
        self.assertEqual(person["skills"][0], {"name": "Survey", "value": 25, "unit": "%"})
        self.assertEqual([medal["date"] for medal in person["medals"]], ["2050-01-02"])
        self.assertEqual([event["date"] for event in person["timeline"]], ["2050-01-03", "2050-01-02"])
        self.assertEqual((self.person(55)["status"], self.person(55)["retirementDate"]), ("retired", "2050-01-01"))
        death = self.person(58)
        self.assertEqual((death["status"], death["deathDate"], death["specialty"]), ("deceased", "2050-01-03", "Logistics"))

    def test_sync_removes_former_commanders_from_active_directory(self):
        request = {"commanderId": 57}
        gallery = {"targetKind": "commander", "targetId": 57}
        report = self.archive.generateCommanderReport(request)["reports"][0]
        image = self.source.with_suffix(".png")
        Image.new("RGB", (24, 24), "royalblue").save(image)
        artwork = self.archive.importRecordArtwork(gallery | {"filePath": str(image)})["artwork"][0]
        with closing(sqlite3.connect(self.source)) as db, db:
            db.execute("UPDATE FCT_Commander SET RetireStatus = 1 WHERE GameID = 8 AND RaceID = 123 AND CommanderID = 57")
            db.execute("UPDATE FCT_Commander SET Deceased = 1 WHERE GameID = 8 AND RaceID = 123 AND CommanderID = 53")
        original = self.source.read_bytes()
        self.archive.sync({})

        active = self.archive.commanders({})["commanders"]
        self.assertEqual({person["commanderId"] for person in active}, {52, 54, 59, 60})
        all_people = self.archive.commanders({"includeFormer": True})["commanders"]
        self.assertEqual({person["commanderId"]: person["status"] for person in all_people if person["status"] != "active"},
                         {53: "deceased", 55: "retired", 57: "retired", 58: "deceased"})
        self.assertEqual(self.person(57)["status"], "retired")
        self.assertIsNone(self.archive.colony({"colonyId": 11})["colony"].get("sectorGovernorId"))
        self.assertEqual(self.archive.commanderReport(request)["reports"], [report])
        self.assertEqual(self.archive.recordArtwork(gallery)["artwork"], [artwork])
        self.assertEqual(self.source.read_bytes(), original)

    def test_reciprocal_links_preserve_colony_and_naval_visibility(self):
        self.assertEqual(self.person(52)["links"], [
            {"kind": "naval-command", "commandId": 21, "label": "Fixture High Command"},
        ])
        self.assertEqual(self.person(57)["links"][0]["colonyId"], 11)
        self.assertEqual(self.archive.colony({"colonyId": 11})["colony"]["sectorGovernorId"], 57)
        self.assertEqual(self.person(60)["assignment"], "Executive officer: Fixture Explorer")
        ship_link = self.person(53)["links"][0]
        self.assertEqual((ship_link["shipId"], ship_link["fleetId"]), (31, "subfleet:41"))
        self.assertEqual(self.archive.naval({"fleetId": "subfleet:41"})["roster"][0]["commanderId"], 53)
        self.assertEqual(self.person(59)["links"], [])
        self.archive.settings({"naval": {"showCivilianShipping": True}})
        self.assertEqual(self.person(59)["links"][0]["shipId"], 36)

    def test_snapshots_require_sync_to_backfill_personnel(self):
        _, record = self.archive.read_previous()
        record["campaign"].pop("commanderDirectory")
        self.assertEqual(commanders(record, {})["status"], "syncRequired")

    def test_sync_keeps_an_origin_through_later_service_changes(self):
        before = self.person(57)["origin"]
        with closing(sqlite3.connect(self.source)) as db, db:
            db.execute("UPDATE FCT_Commander SET CommandType = 3, CommandID = 11 WHERE GameID = 8 AND CommanderID = 57")
        unchanged = self.source.read_bytes()
        self.archive.sync({})
        after = self.person(57)["origin"]
        self.assertEqual((before["bodyId"], before["source"]), (100, "archive-lore"))
        self.assertEqual((before["colonyId"], before["world"]), (after["colonyId"], after["world"]))
        self.assertIn("Planetary governor", after["biography"])
        self.assertEqual(self.source.read_bytes(), unchanged)


if __name__ == "__main__":
    unittest.main()
