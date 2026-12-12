"""Regeneration after an explicit reset or removal of the selected survey."""

from contextlib import closing
import json
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from archive import Archive
import backup
import dossier
from source import ArchiveError
from test_archive import make_game_file


class SurveyOutcomeTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.source = self.root / "fixture.db"
        make_game_file(self.source)
        with closing(sqlite3.connect(self.source)) as game:
            game.executescript("""
                CREATE TABLE FCT_Star (GameID, SystemID, StarID, ComponentNumber, Luminosity);
                INSERT INTO FCT_Star VALUES (8,1,501,1,1.0);
                ALTER TABLE FCT_SystemBody ADD COLUMN StarID INTEGER;
                ALTER TABLE FCT_SystemBody ADD COLUMN SurfaceTemp REAL;
                ALTER TABLE FCT_SystemBody ADD COLUMN AtmosPress REAL;
                ALTER TABLE FCT_SystemBody ADD COLUMN HydroExt REAL;
                ALTER TABLE FCT_SystemBody ADD COLUMN HydroID INTEGER;
                UPDATE FCT_SystemBody SET StarID = 501, SurfaceTemp = 285.15, AtmosPress = 1, HydroExt = 62, HydroID = 3;
                CREATE TABLE FCT_AtmosphericGas(GameID, SystemBodyID, AtmosGasID, GasAtm);
                CREATE TABLE DIM_Gases(GasID, Name);
                INSERT INTO FCT_AtmosphericGas VALUES(8,100,1,0.21);
                INSERT INTO DIM_Gases VALUES(1,'Oxygen');
            """)
        self.archive = Archive(self.root / "ArchiveData")
        self.archive.setup({"databasePath": str(self.source), "gameId": 8, "raceId": 123})
        pdf = patch("survey_report.render_survey_pdf", return_value=b"%PDF fixture")
        pdf.start()
        self.addCleanup(pdf.stop)

    def generate(self, mode="initial", roll=0, body_id=100):
        with patch("survey_ecology.randbelow", return_value=roll) as die:
            result = self.archive.generateDossier({"bodyId": body_id, "mode": mode, "confirmRegeneration": True})
            if mode == "initial":
                die.assert_called_once_with(100)
            else:
                die.assert_not_called()
            return result

    def manual(self, source):
        return self.archive.saveManualReport({
            "bodyId": 100, "reportKind": "survey", "sourceReportId": source,
            "title": "Landing", "sections": [{"title": "", "paragraphs": ["The coast was empty."]}],
        })

    def document(self, report):
        json_id = next(file["id"] for file in report["files"] if file["kind"] == "json")
        info = self.archive.dossierFile({"bodyId": 100, "fileId": json_id})
        return json.loads(Path(info["path"]).read_text(encoding="utf8"))

    def request(self, report_id):
        return {"bodyId": 100, "reportId": report_id, "confirmDeletion": True}

    def test_delete_initial_retains_later_editions_and_art_and_permits_new_roll(self):
        original_game = self.source.read_bytes()
        initial = self.generate()["reports"][0]
        revision = self.generate("resurvey")["reports"][0]
        old = self.document(revision)
        self.assertEqual(old["baseline"]["nativeStatus"], "native-life")
        self.assertEqual(self.manual(initial["id"])["baselineReportId"], initial["id"])
        with self.archive.connect(write=True) as conn:
            _, record = self.archive.read_record(conn)
            art = dossier.new_asset("artwork", "Old.png", b"old illustration", "image/png", ".png")
            dossier.save_asset(conn, dossier.context(record, 100)[4], art, initial["id"])
        cleared = self.archive.deleteDossier(self.request(initial["id"]))
        self.assertFalse(cleared["baselineAvailable"])
        self.assertIsNone(cleared["baselineReportId"])
        self.assertEqual(len(cleared["reports"]), 2)
        self.assertTrue(all(r["baselineRetired"] for r in cleared["reports"]))
        self.assertEqual(set(cleared["removedFileIds"]), {f["id"] for f in initial["files"]})
        self.assertEqual(cleared["artwork"][0]["id"], art["id"])
        self.assertEqual(self.document(revision), old)
        self.assertEqual(self.archive.science({})["biospheres"], [])
        with self.assertRaises(ArchiveError) as caught:
            self.generate("resurvey")
        self.assertEqual(caught.exception.code, "baseline_required")
        self.archive.sync({})
        self.assertFalse(self.manual(revision["id"])["baselineAvailable"])
        fresh = self.generate(roll=99)
        self.assertTrue(fresh["reports"][0]["baselineSource"])
        self.assertEqual(self.document(fresh["reports"][0])["baseline"]["nativeStatus"], "sterile")
        self.manual(revision["id"])
        follow_up = self.generate("resurvey")["reports"][0]
        self.assertEqual(self.document(follow_up)["baseline"]["nativeStatus"], "sterile")
        self.assertEqual(self.document(revision), old)
        self.assertEqual(self.source.read_bytes(), original_game)

    def test_reset_preserves_report_specific_art_prompt_and_clears_live_views(self):
        first = self.generate()["reports"][0]
        latest = self.generate("resurvey")
        body = {"bodyId": 100, "style": "Biosphere study"}
        prior_prompt = self.archive.dossierPrompt(body)["prompt"]
        self.assertTrue(self.archive.science({})["biospheres"])
        with closing(sqlite3.connect(self.source)) as game:
            game.executescript("UPDATE FCT_SystemBody SET SurfaceTemp = 300 WHERE SystemBodyID = 100;")
        self.archive.sync({})
        self.assertEqual(self.archive.state({})["dashboard"]["reportsNeedingUpdates"], 1)
        cleared = self.archive.deleteSurveyOutcome(self.request(first["id"]))
        self.assertEqual([r["files"] for r in latest["reports"]], [r["files"] for r in cleared["reports"]])
        self.assertFalse(cleared["stale"])
        self.assertFalse(cleared["baselineAvailable"])
        self.assertFalse(self.archive.sync({})["syncSummary"]["reportsNeedingAttention"])
        self.assertEqual(self.archive.science({})["biospheres"], [])
        with self.assertRaises(ArchiveError):
            self.archive.dossierPrompt(body)
        pinned = self.archive.dossierPrompt(body | {"sourceReportId": first["id"]})["prompt"]
        name = self.document(first)["baseline"]["ecologicalBaseline"]["biosphere"]["organisms"][0]["name"]
        self.assertIn(name, prior_prompt)
        self.assertIn(name, pinned)
        fresh = self.generate()
        result = self.archive.deleteDossier(self.request(first["id"]))
        self.assertEqual(result["baselineReportId"], fresh["baselineReportId"])
        self.assertEqual(self.archive.science({})["biospheres"][0]["reportId"], fresh["baselineReportId"])

    def test_legacy_schema_reset_requires_confirmed_owner_and_survives_restore(self):
        first = self.generate()["reports"][0]
        other = self.generate(body_id=101)
        revision = self.generate("resurvey")["reports"][0]
        with closing(sqlite3.connect(self.archive.file)) as conn:
            conn.execute("ALTER TABLE survey_reports DROP COLUMN outcome_retired")
        before = self.archive.dossier({"bodyId": 100})
        self.assertEqual(before["baselineReportId"], first["id"])
        self.assertTrue(self.archive.science({})["biospheres"])
        valid = self.request(first["id"])
        for change, expected in (({"confirmDeletion": 1}, "deletion_confirmation_required"),
                                 ({"bodyId": 101}, "report_unavailable"),
                                 ({"reportId": revision["id"]}, "baseline_changed")):
            with self.assertRaises(ArchiveError) as caught:
                self.archive.deleteSurveyOutcome(valid | change)
            self.assertEqual(caught.exception.code, expected)
        self.assertEqual(before, self.archive.dossier({"bodyId": 100}))
        self.archive.deleteSurveyOutcome(valid)
        self.assertEqual(other["baselineReportId"], self.archive.dossier({"bodyId": 101})["baselineReportId"])
        with self.assertRaises(ArchiveError):
            self.archive.deleteSurveyOutcome(valid)
        folder = self.archive.file.parent
        selector = {"backupId": backup.create_backup(folder)["id"]}
        metadata = backup.inspect_backup(folder, selector)
        self.generate()
        backup.restore_backup(folder, selector | {"expectedSha256": metadata["sha256"], "confirmRestore": True})
        self.assertFalse(self.archive.dossier({"bodyId": 100})["baselineAvailable"])

    def test_imported_assessment_and_manual_record_can_be_deleted_individually(self):
        first = self.generate()["reports"][0]
        path = self.root / "saved.json"
        path.write_text(json.dumps(self.document(first)), encoding="utf8")
        self.archive.deleteDossier(self.request(first["id"]))
        linked = self.archive.importDossier({"bodyId": 100, "filePath": str(path), "confirmLink": True})
        imported = linked["reports"][0]
        self.assertTrue(imported["baselineSource"])
        manual_id = self.manual(imported["id"])["savedReportId"]
        self.assertTrue(self.archive.deleteDossier(self.request(manual_id))["baselineAvailable"])
        self.generate("resurvey")
        cleared = self.archive.deleteDossier(self.request(imported["id"]))
        self.assertFalse(cleared["baselineAvailable"])
        self.assertEqual(cleared["reports"][0]["kind"], "resurvey")
        self.assertTrue(self.generate()["baselineAvailable"])

    def test_retirement_rolls_back_with_failed_report_deletion(self):
        initial = self.generate()["reports"][0]
        self.generate("resurvey")
        snapshot = self.archive.dossier({"bodyId": 100})
        with closing(sqlite3.connect(self.archive.file)) as conn:
            conn.execute("""CREATE TRIGGER reject_remove BEFORE DELETE ON survey_reports
                            BEGIN SELECT RAISE(ABORT, 'simulated failure'); END""")
        with self.assertRaises(sqlite3.IntegrityError):
            self.archive.deleteDossier(self.request(initial["id"]))
        self.assertEqual(self.archive.dossier({"bodyId": 100}), snapshot)


if __name__ == "__main__":
    unittest.main()
