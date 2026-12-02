"""Follow a governor's exact colony, environment, and gallery across snapshots."""

from contextlib import closing
import json
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from PIL import Image

from archive import Archive
import commander_artwork
import dossier
import franchise_styles
import governor_artwork
from test_archive import make_game_file


class GovernorArtworkTest(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.directory = Path(directory.name)
        self.source = self.directory / "campaign.db"
        make_game_file(self.source)
        with closing(sqlite3.connect(self.source)) as db:
            db.executescript("""
                ALTER TABLE FCT_SystemBody ADD COLUMN StarID INTEGER;
                ALTER TABLE FCT_SystemBody ADD COLUMN BodyTypeID INTEGER;
                ALTER TABLE FCT_SystemBody ADD COLUMN Gravity REAL;
                ALTER TABLE FCT_SystemBody ADD COLUMN SurfaceTemp REAL;
                ALTER TABLE FCT_SystemBody ADD COLUMN AtmosPress REAL;
                ALTER TABLE FCT_SystemBody ADD COLUMN HydroExt REAL;
                ALTER TABLE FCT_SystemBody ADD COLUMN DominantTerrain INTEGER;
                UPDATE FCT_SystemBody SET StarID=501, BodyTypeID=2, Gravity=0.24, SurfaceTemp=176.15,
                    AtmosPress=0, HydroExt=0, DominantTerrain=1 WHERE SystemBodyID=100;
                UPDATE FCT_SystemBody SET StarID=502, BodyTypeID=2, Gravity=1, SurfaceTemp=290,
                    AtmosPress=1, HydroExt=65, DominantTerrain=2 WHERE SystemBodyID=101;
                CREATE TABLE FCT_Star (GameID, SystemID, StarID, ComponentNumber, Luminosity);
                INSERT INTO FCT_Star VALUES (8, 1, 501, 1, 1.0), (8, 1, 502, 2, 0.8);
                CREATE TABLE DIM_PlanetaryTerrain (TerrainID INTEGER, Name TEXT);
                INSERT INTO DIM_PlanetaryTerrain VALUES (1, 'Basalt plain'), (2, 'Temperate forest');
                CREATE TABLE FCT_SystemBodyName (GameID, RaceID, SystemID, SystemBodyID, Name);
                INSERT INTO FCT_SystemBodyName VALUES (8, 123, 1, 100, 'Cinder'), (8, 123, 1, 101, 'Clover');
                CREATE TABLE FCT_Population (GameID, RaceID, PopulationID, SystemID, SystemBodyID, PopName, Population);
                INSERT INTO FCT_Population VALUES (8, 123, 21, 1, 100, 'Cinder Reach', 2.5),
                    (8, 123, 22, 1, 101, 'Clover Port', 7), (8, 123, 23, 1, 100, 'Cinder Spur', 3);
                CREATE TABLE FCT_Commander (GameID, RaceID, CommanderID, Name, CommanderType, CommandType,
                    CommandID, CareerStart, Deceased, RetireStatus);
                INSERT INTO FCT_Commander VALUES (8, 123, 11, 'Maria Vale', 2, 3, 21, -1324512000, 0, 0),
                    (8, 123, 12, 'Alex Vale', 2, 4, 5, -31536000, 0, 0),
                    (8, 123, 13, 'James Vale', 2, 4, 7, -31536000, 0, 0);
                CREATE TABLE FCT_SectorCommand (GameID, RaceID, SectorCommandID, SectorName, PopulationID);
                INSERT INTO FCT_SectorCommand VALUES (8, 123, 5, 'Known Sector', 21),
                    (8, 123, 7, 'Unresolved Sector', 999);
            """)
        self.original = self.source.read_bytes()
        self.archive = Archive(self.directory / "archive")
        self.archive.setup({"databasePath": str(self.source), "gameId": 8, "raceId": 123})
        self.portrait = {"targetKind": "commander", "targetId": 11, "style": "window-light-portrait"}

    def colony_image(self, colony_id, filename, colour):
        path = self.directory / filename
        Image.new("RGB", (10, 8), colour).save(path, "PNG")
        [newest, *_previous] = self.archive.importRecordArtwork({"targetKind": "colony", "targetId": colony_id,
                                                                "filePath": str(path)})["artwork"]
        return newest["id"], path.read_bytes()

    def sterile_survey(self, report_id, day, **overrides):
        with self.archive.connect(write=True) as conn:
            _version, record = self.archive.read_record(conn)
            scope = dossier.context(record, 100)[4] | overrides
            baseline = {"schemaVersion": 1, "assessmentMethod": "survey-record-import-v1", "nativeStatus": "sterile",
                        "originConfidence": "documented", "initialDate": day,
                        "ecologicalBaseline": {"functionalEcology": "A sterile rocky surface.", "introductions": []}}
            dossier.save_report(conn, scope, {
                "id": report_id, "kind": "initial", "createdAt": "2026-11-30T00:00:00Z", "gameDate": day,
                "title": "Dated survey", "document": {"baseline": baseline}, "evidence": None,
                "provider": "local", "model": None, "assets": [],
            })

    def test_exact_colony_environment_and_valid_asset_reach_the_provider(self):
        wanted, picture = self.colony_image(21, "cinder.png", "gray")
        self.colony_image(23, "same-world-different-colony.png", "red")
        self.colony_image(22, "another-world.png", "green")
        self.sterile_survey("cinder-survey", "2050-01-01")
        self.sterile_survey("different-race", "2050-01-02", raceId=456)
        self.sterile_survey("different-star", "2050-01-02", starId=502)
        self.sterile_survey("future", "2050-01-05")
        request = self.portrait | {"theme": "habitat-atrium"}
        result = self.archive.recordArtworkPrompt(request)
        setting = result["portrait"]["governorSetting"]
        self.assertEqual((setting["colonyId"], setting["bodyName"]), (21, "Cinder"))
        self.assertEqual(setting["environment"]["terrain"], "Basalt plain")
        self.assertEqual(setting["environment"]["atmospherePressureAtm"], 0)
        self.assertEqual(setting["environment"]["surfaceTemperatureC"], -97)
        self.assertEqual(setting["surveyBiosphere"]["gameDate"], "2050-01-01")
        self.assertEqual(result["portrait"]["colonyReference"]["artworkId"], wanted)
        for phrase in ("sealed, pressurised room", "black sky", "background reference only", "atmospherePressureAtm",
                       "sheltered public interior"):
            self.assertIn(phrase, result["prompt"])
        self.assertNotIn("Clover", result["prompt"])
        self.assertLessEqual(len(result["prompt"]), 4000)

        corrupted, _ = self.colony_image(21, "corrupt.png", "orange")
        with self.archive.connect(write=True) as conn:
            conn.execute("UPDATE record_artwork SET payload = ? WHERE id = ?", (b"invalid", corrupted))
        self.assertEqual(self.archive.recordArtworkPrompt(self.portrait)["portrait"]["colonyReference"]["artworkId"], wanted)
        reply = {"image_bytes": picture, "provider": "openai", "model": "fixture-model"}
        with patch("dossier.provider_model", return_value="fixture-model"), \
             patch("ai_provider.generate_artwork", return_value=reply) as provider:
            [item] = self.archive.generateRecordArtwork(request | {"prompt": result["prompt"]})["artwork"]
        self.assertEqual(provider.call_args.kwargs["references"], ((picture, "image/png"),))
        self.assertIn("sheltered public interior", provider.call_args.args[0])
        self.assertEqual(item["settings"]["theme"], "habitat-atrium")
        self.assertEqual(item["settings"]["themeLabel"], "Habitat atrium")
        self.assertEqual(item["settings"]["portrait"]["colonyReference"]["artworkId"], wanted)
        self.assertEqual(self.source.read_bytes(), self.original)

    def test_archived_portrait_keeps_earlier_environment_and_reference(self):
        wanted, _ = self.colony_image(21, "cinder-before-terraforming.png", "gray")
        [report] = self.archive.generateCommanderReport({"commanderId": 11})["reports"]
        with closing(sqlite3.connect(self.source)) as db, db:
            db.executescript("""
                UPDATE FCT_Game SET GameTime=345600;
                UPDATE FCT_Commander SET CommandID=22 WHERE CommanderID=11;
                UPDATE FCT_SystemBody SET AtmosPress=0.9, HydroExt=22 WHERE SystemBodyID=100;
            """)
        self.archive.sync({})
        self.colony_image(21, "cinder-after-terraforming.png", "blue")
        new_post, _ = self.colony_image(22, "clover-post.png", "green")
        current = self.archive.recordArtworkPrompt(self.portrait)["portrait"]
        self.assertEqual(current["governorSetting"]["bodyName"], "Clover")
        self.assertEqual(current["colonyReference"]["artworkId"], new_post)
        request = self.portrait | {"sourceReportId": report["id"]}
        historical = self.archive.recordArtworkPrompt(request)
        self.assertEqual(historical["portrait"]["governorSetting"]["environment"]["atmospherePressureAtm"], 0)
        self.assertEqual(historical["portrait"]["colonyReference"]["artworkId"], wanted)
        self.assertNotIn("Clover", historical["prompt"])

        with self.archive.connect(write=True) as conn:
            row = conn.execute("SELECT document FROM commander_reports WHERE id = ?", (report["id"],)).fetchone()
            legacy = json.loads(row["document"])
            legacy["evidence"].pop("governorPosting")
            conn.execute("UPDATE commander_reports SET document = ? WHERE id = ?", (json.dumps(legacy), report["id"]))
        older_format = self.archive.recordArtworkPrompt(request)
        self.assertIsNone(older_format["portrait"]["governorSetting"])
        self.assertIsNone(older_format["portrait"]["colonyReference"])
        self.assertIn("neutral enclosed government interior", older_format["prompt"])

    def test_sector_governor_uses_only_a_verified_headquarters(self):
        known = self.archive.recordArtworkPrompt(self.portrait | {"targetId": 12})
        unknown = self.archive.recordArtworkPrompt(self.portrait | {"targetId": 13})
        self.assertEqual(known["portrait"]["governorSetting"]["role"], "Sector headquarters")
        self.assertEqual(known["portrait"]["governorSetting"]["colonyId"], 21)
        self.assertIsNone(unknown["portrait"]["colonyReference"])
        self.assertIn("frosted glass", unknown["prompt"])

    def test_oversized_portrait_brief_preserves_readings_and_reference_direction(self):
        environment = {
            "terrain": "t" * 120, "bodyType": "Gas giant", "gravityG": 2.8, "surfaceTemperatureC": -97,
            "atmospherePressureAtm": 0, "hydrospherePercent": 0,
            "atmosphericGases": [{"name": "g" * 50, "percentage": number} for number in range(1, 7)],
        }
        setting = {
            "role": "Planetary governor", "colonyId": 21, "colonyName": "c" * 110, "systemId": 1,
            "systemName": "s" * 110, "bodyId": 100, "bodyName": "b" * 110, "gameDate": "2050-01-01",
            "environment": environment,
            "surveyBiosphere": {"gameDate": "2050-01-01", "nativeStatus": "sterile", "assessment": "sterile"},
        }
        reference = {"artworkId": "colony-reference"}
        governor = governor_artwork.GovernorContext(setting, governor_artwork.setting_direction(setting, reference), reference)
        portrait = commander_artwork.PortraitContext(65, {"presentation": "female", "basis": "name"}, governor)
        evidence = {
            "name": "n" * 140, "branch": "administrator", "ageYears": 65, "rank": "r" * 100,
            "specialty": "p" * 140, "assignment": "Planetary Governor: " + "a" * 180, "snapshotDate": "2050-01-01",
        }
        prompt = commander_artwork.portrait_prompt(
            evidence, "working-portrait", theme="habitat-atrium", portrait=portrait,
            visual_direction=franchise_styles.direction("space-battleship-yamato", "commander"),
        )
        self.assertEqual(dossier.prompt_text(prompt, required=True), prompt)
        self.assertIn("recorded age of 65 years", prompt)
        self.assertIn("background reference only", prompt)
        self.assertIn("sheltered public interior", prompt)
        prompt_setting = json.loads(prompt.rsplit("\n\n", 1)[-1])["governed colony"]
        self.assertEqual(prompt_setting, {"environment": environment})
        self.assertEqual(portrait.manifest()["governorSetting"], setting)
        reconstruction = {"sections": [{
            "title": "Dramatised reconstruction", "kind": "fiction",
            "paragraphs": ["The governor reached the inner lock just as the gauge fell.",
                           "The pilot shifted the docking arms while they held the seal.",
                           "The next boat came in on the sheltered side."],
        }]}
        illustrated = commander_artwork.portrait_prompt(
            evidence, "working-portrait", theme="habitat-atrium", portrait=portrait, document=reconstruction,
            visual_direction=franchise_styles.direction("space-battleship-yamato", "commander"),
        )
        self.assertLessEqual(len(illustrated), 3900)
        self.assertIn("shifted the docking arms", illustrated)
        self.assertIn("recorded age of 65 years", illustrated)
        self.assertIn("sealed, pressurised room", illustrated)
        self.assertIn('"surfaceTemperatureC":-97', illustrated)
