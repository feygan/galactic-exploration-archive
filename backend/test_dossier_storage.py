"""Regression coverage for the survey archive's immutable and scoped records."""

from contextlib import closing
import json
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from archive import Archive
from source import ArchiveError
from test_archive import make_game_file


class DossierStorageTest(unittest.TestCase):
    def setUp(self):
        temporary = TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.source = self.root / "aurora.db"
        make_game_file(self.source)
        with closing(sqlite3.connect(self.source)) as game:
            game.executescript("""
                CREATE TABLE FCT_Star (GameID, SystemID, StarID, ComponentNumber, Luminosity);
                INSERT INTO FCT_Star VALUES (8, 1, 501, 1, 1.0);
                ALTER TABLE FCT_SystemBody ADD COLUMN StarID INTEGER;
                ALTER TABLE FCT_SystemBody ADD COLUMN PlanetNumber INTEGER;
                ALTER TABLE FCT_SystemBody ADD COLUMN OrbitNumber INTEGER;
                ALTER TABLE FCT_SystemBody ADD COLUMN ParentBodyID INTEGER;
                ALTER TABLE FCT_SystemBody ADD COLUMN SurfaceTemp REAL;
                ALTER TABLE FCT_SystemBody ADD COLUMN RuinID INTEGER;
                ALTER TABLE FCT_SystemBody ADD COLUMN RuinRaceID INTEGER;
                ALTER TABLE FCT_SystemBody ADD COLUMN AbandonedFactories INTEGER;
                UPDATE FCT_SystemBody SET StarID = 501, PlanetNumber = 1, SurfaceTemp = 285.15,
                    RuinID = 1, RuinRaceID = 9, AbandonedFactories = 3 WHERE SystemBodyID = 100;
                UPDATE FCT_SystemBody SET StarID = 501, PlanetNumber = 1, OrbitNumber = 1, ParentBodyID = 100,
                    SurfaceTemp = 250.0, RuinID = 1, RuinRaceID = 8, AbandonedFactories = 5 WHERE SystemBodyID = 101;
                CREATE TABLE DIM_Ruin (RuinID, Description);
                CREATE TABLE FCT_RuinRace (GameID, RuinRaceID, Name, Level);
                CREATE TABLE FCT_KnownRuinRace (GameID, RaceID, RuinRaceID);
                INSERT INTO DIM_Ruin VALUES (1, 'Known ruins');
                INSERT INTO FCT_RuinRace VALUES (8, 9, 'Player-known makers', 4), (8, 8, 'Unknown makers', 13);
                INSERT INTO FCT_KnownRuinRace VALUES (8, 123, 9);
                CREATE TABLE FCT_AncientConstruct (
                    GameID, SystemBodyID, AncientConstructID, AncientConstructTypeID, ResearchField, ResearchBonus, Active
                );
                INSERT INTO FCT_AncientConstruct VALUES (8, 100, 1, 7, 99, 4, 0), (8, 101, 2, 6, 99, 4, 1);
            """)
        self.original = self.source.read_bytes()
        self.archive = Archive(self.root / "archive")
        self.archive.setup({"databasePath": str(self.source), "gameId": 8, "raceId": 123})

    def generate(self, mode="initial", **kwargs):
        with patch("survey_report.render_survey_pdf", return_value=f"%PDF-test-{mode}\n".encode("ascii")):
            return self.archive.generateDossier({"bodyId": 100, "mode": mode, **kwargs})

    def document(self, files):
        record = next(file for file in files if file["kind"] == "json")
        materialized = self.archive.dossierFile({"bodyId": 100, "fileId": record["id"]})
        return json.loads(Path(materialized["path"]).read_text(encoding="utf-8"))

    def test_generation_and_resurvey_preserve_approved_evidence_and_older_files(self):
        initial = self.generate()
        self.assertTrue(initial["baselineAvailable"])
        first = initial["reports"][0]
        self.assertEqual(len(first["files"]), 2)
        initial_document = self.document(first["files"])
        evidence = initial_document["evidence"]["observations"]
        self.assertEqual(evidence["ruins"]["civilisation"], "Player-known makers")
        self.assertEqual(evidence["constructs"], [{"constructId": 1, "status": "dormant"}])
        unsurveyed = self.archive.system({"systemId": 1})["bodies"][1]
        self.assertIsNone(unsurveyed["ruins"])
        self.assertEqual(unsurveyed["constructs"], [])
        self.assertEqual(self.original, self.source.read_bytes())
        with self.assertRaises(ArchiveError) as missing_approval:
            self.generate("resurvey")
        self.assertEqual(missing_approval.exception.code, "regeneration_confirmation_required")
        with self.assertRaises(ArchiveError) as cross_body:
            self.archive.dossierFile({"bodyId": 101, "fileId": first["files"][0]["id"]})
        self.assertEqual(cross_body.exception.code, "file_unavailable")

        with closing(sqlite3.connect(self.source)) as game:
            game.executescript("""
                UPDATE FCT_Game SET GameTime = 345600;
                UPDATE FCT_SystemBody SET SurfaceTemp = 289.15 WHERE SystemBodyID = 100;
            """)
        updated = self.source.read_bytes()
        self.assertFalse(self.archive.dossier({"bodyId": 100})["stale"])
        self.assertEqual(self.archive.state({})["dashboard"]["reportsNeedingUpdates"], 0)
        sync = self.archive.sync({})
        self.assertEqual(sync["syncSummary"]["reportsNeedingAttention"][0]["bodyId"], 100)
        self.assertEqual(sync["dashboard"]["reportsNeedingUpdates"], 1)
        second = self.generate("resurvey", confirmRegeneration=True)
        self.assertEqual([report["kind"] for report in second["reports"]], ["resurvey", "initial"])
        self.assertFalse(second["stale"])
        self.assertTrue(second["reports"][1]["stale"])
        self.assertEqual(self.document(second["reports"][0]["files"])["baseline"], initial_document["baseline"])
        self.assertEqual(self.document(first["files"]), initial_document)
        self.assertEqual(updated, self.source.read_bytes())

    def test_moon_artwork_prompt_names_only_its_cache_verified_parent(self):
        planet = self.archive.dossier({"bodyId": 100})["bodyName"]
        moon = self.archive.dossier({"bodyId": 101})["bodyName"]
        prompt = self.archive.dossierPrompt({"bodyId": 101})["prompt"]
        self.assertTrue(prompt.startswith(f"Known location: {moon}, Home, hosted by Star A."))
        self.assertIn(f"Recorded parent body: {planet}.", prompt)

    def test_manifest_and_every_asset_roll_back_on_failed_insert(self):
        self.generate()
        before = self.archive.dossier({"bodyId": 100})
        next_report = self.archive.state({})["settings"]["branding"]["reportNextNumber"]
        with closing(sqlite3.connect(self.archive.file)) as conn:
            conn.execute("""
                CREATE TRIGGER prevent_pdf BEFORE INSERT ON survey_assets
                WHEN NEW.kind = 'json' BEGIN SELECT RAISE(ABORT, 'simulated asset write failure'); END
            """)
        with self.assertRaises(sqlite3.IntegrityError):
            self.generate("resurvey", confirmRegeneration=True)
        self.assertEqual(self.archive.dossier({"bodyId": 100}), before)
        self.assertEqual(self.archive.state({})["settings"]["branding"]["reportNextNumber"], next_report)

    def test_imported_comparison_without_native_status_uses_earlier_baseline(self):
        initial = self.generate()
        baseline = self.document(initial["reports"][0]["files"])["baseline"]
        with closing(sqlite3.connect(self.source)) as game:
            game.executescript("UPDATE FCT_Game SET GameTime = 432000;")
        self.archive.sync({})
        historic = self.root / "historic.json"
        historic.write_text(json.dumps({
            "source": {"game_name": "Fixture campaign", "player_empire": "Fixture player", "game_date": "2050-01-05"},
            "body": {"system_body_id": 100, "host_star_id": 501},
            "star": {"star_id": 501}, "system": {"name": "Home"},
            "climate": {"mean_temperature_c": 13.0},
        }), encoding="utf-8")
        linked = self.archive.importDossier({"bodyId": 100, "filePath": str(historic), "confirmLink": True})
        self.assertEqual(linked["reports"][0]["kind"], "imported")
        self.assertFalse(linked["reports"][0]["baselineAvailable"])
        self.assertTrue(linked["baselineAvailable"])
        result = self.generate("resurvey", confirmRegeneration=True)
        self.assertEqual(self.document(result["reports"][0]["files"])["baseline"], baseline)


if __name__ == "__main__":
    unittest.main()
