"""Exercise scoped colony reports and artwork with a synthetic Aurora save."""

from contextlib import closing
from io import BytesIO
import json
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from PIL import Image
from pypdf import PdfReader

from archive import Archive
from source import ArchiveError
from test_archive import make_game_file


class ColonyReportTest(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.directory = Path(directory.name)
        self.source = self.directory / "fixture.db"
        make_game_file(self.source)
        with closing(sqlite3.connect(self.source)) as conn:
            conn.executescript("""
                CREATE TABLE FCT_Population (PopulationID INTEGER, GameID INTEGER, RaceID INTEGER, SystemID INTEGER,
                    SystemBodyID INTEGER, PopName TEXT, Population REAL, Capital INTEGER);
                INSERT INTO FCT_Population VALUES
                    (21, 8, 123, 1, 100, 'Fixture Reach', 2.5, 0),
                    (22, 8, 123, 1, 100, 'Fixture Shoal', 0.002, 0),
                    (30, 8, 456, 1, 100, 'Hidden Fixture', 7, 0);
                CREATE TABLE FCT_PopulationInstallations (GameID INTEGER, PopID INTEGER, PlanetaryInstallationID INTEGER, Amount REAL);
                INSERT INTO FCT_PopulationInstallations VALUES (8, 21, 10, 12), (8, 22, 11, 2), (8, 30, 11, 10);
                CREATE TABLE DIM_PlanetaryInstallation (PlanetaryInstallationID INTEGER, Name TEXT, MiningProductionValue REAL,
                    ResearchValue REAL, Workers REAL);
                INSERT INTO DIM_PlanetaryInstallation VALUES (10, 'Automated Mine', 10, 0, 0), (11, 'Research Facility', 0, 1, 0);
            """)
        self.original = self.source.read_bytes()
        self.archive = Archive(self.directory / "archive")
        self.archive.setup({"databasePath": str(self.source), "gameId": 8, "raceId": 123})
        self.request = {"colonyId": 21}
        self.gallery = {"targetKind": "colony", "targetId": 21}

    def file(self, report, kind):
        item = next(entry for entry in report["files"] if entry["kind"] == kind)
        return Path(self.archive.colonyReportFile(self.request | {"fileId": item["id"]})["path"])

    def test_report_and_artwork_use_active_colony_type(self):
        detail = self.archive.colony(self.request)["colony"]
        self.assertEqual(self.archive.colonyReport(self.request)["target"]["colonyType"], detail["type"])
        self.archive.setColonyType(self.request | {"type": "Frontier processing port"})
        report = self.archive.generateColonyReport(self.request)["reports"][0]
        document = json.loads(self.file(report, "json").read_text(encoding="utf-8"))
        self.assertEqual(document["evidence"]["type"], "Frontier processing port")
        self.assertEqual(document["evidence"]["typeSource"], "manual")
        self.assertEqual(document["evidence"]["facilities"][0]["name"], "Automated Mine")
        self.assertEqual(document["archiveIdentity"], {"gameId": 8, "raceId": 123, "colonyId": 21})
        pdf = "\n".join(page.extract_text() for page in PdfReader(self.file(report, "pdf")).pages)
        for expected in ("Fixture Reach", "Frontier processing port", "Player-entered classification", "Automated Mine"):
            self.assertIn(expected, pdf)
        prompt = self.archive.recordArtworkPrompt(self.gallery)["prompt"]
        self.assertIn("Frontier processing port", prompt)
        self.assertIn("Automated Mine", prompt)
        self.assertEqual(self.source.read_bytes(), self.original)

    def test_reports_preserve_earlier_type_and_allow_illustrated_archived_revisions(self):
        hosted = {"text": "The installation records support resource extraction.", "model": "gpt-5-mini", "request_id": "test"}
        with patch("colony_reports.dossier.provider_model", return_value="gpt-5-mini"), \
                patch("colony_story._text_response", return_value=hosted) as provider:
            initial = self.archive.generateColonyReport(self.request | {"provider": "openai"})["reports"][0]
        evidence = provider.call_args.args[0]
        self.assertEqual(evidence["facilities"][0]["amount"], 12)
        self.assertIn("typeSource", evidence)
        original = json.loads(self.file(initial, "json").read_text(encoding="utf-8"))
        self.archive.setColonyType(self.request | {"type": "New classification"})
        self.assertIn("New classification", self.archive.recordArtworkPrompt(self.gallery)["prompt"])
        historical_prompt = self.archive.recordArtworkPrompt(self.gallery | {"sourceReportId": initial["id"]})["prompt"]
        self.assertIn(original["evidence"]["type"], historical_prompt)
        self.assertNotIn("New classification", historical_prompt)
        path = self.directory / "colony.png"
        Image.new("RGB", (100, 100), "steelblue").save(path)
        art = self.archive.importRecordArtwork(self.gallery | {"filePath": str(path)})["artwork"][0]
        with closing(sqlite3.connect(self.source)) as conn, conn:
            conn.execute("DELETE FROM FCT_Population WHERE PopulationID = 21")
        self.archive.sync({})
        self.assertFalse(self.archive.colonyReport(self.request)["canGenerate"])
        illustrated = self.archive.generateColonyReport(self.request | {
            "sourceReportId": initial["id"], "artworkId": art["id"], "confirmRegeneration": True,
        })["reports"][0]
        revision = json.loads(self.file(illustrated, "json").read_text(encoding="utf-8"))
        self.assertEqual(revision["evidence"], original["evidence"])
        self.assertEqual(revision["sections"], original["sections"])
        self.assertEqual(revision["artworkId"], art["id"])
        self.assertGreater(len(PdfReader(self.file(illustrated, "pdf")).pages), len(PdfReader(self.file(initial, "pdf")).pages))
        with self.assertRaises(ArchiveError):
            self.archive.recordArtworkPrompt(self.gallery | {"targetId": 22, "sourceReportId": initial["id"]})
        with self.assertRaises(ArchiveError):
            self.archive.colonyReport({"colonyId": 30})
        renamed = self.archive.renameColonyReport(self.request | {"reportId": illustrated["id"], "title": "Frontier dispatch"})
        self.assertEqual(renamed["reports"][0]["title"], "Frontier dispatch")
        self.assertEqual(self.file(illustrated, "json").is_file(), True)
        self.archive.deleteColonyReport(self.request | {"reportId": illustrated["id"], "confirmDeletion": True})
        self.assertEqual(len(self.archive.colonyReport(self.request)["reports"]), 1)

    def test_generated_artwork_uses_approved_colony_evidence_with_user_direction(self):
        self.archive.setColonyType(self.request | {"type": "Frontier processing port"})
        buffer = BytesIO()
        Image.new("RGB", (100, 100), "steelblue").save(buffer, format="PNG")
        image = {"image_bytes": buffer.getvalue(), "provider": "openai", "model": "gpt-image-1"}
        with patch("dossier.provider_model", return_value="gpt-image-1"), \
                patch("ai_provider.generate_artwork", return_value=image) as provider:
            gallery = self.archive.generateRecordArtwork(self.gallery | {
                "style": "facility-study", "prompt": "Use a low-angle horizon.",
            })
        prompt = provider.call_args.args[0]
        self.assertIn("Frontier processing port", prompt)
        self.assertIn("Automated Mine", prompt)
        self.assertIn("Use a low-angle horizon.", prompt)
        art = gallery["artwork"][0]
        self.assertEqual(art["settings"]["style"], "facility-study")
        self.assertEqual(art["colonyArtworkTarget"]["colonyType"], "Frontier processing port")
        with self.assertRaises(ArchiveError):
            self.archive.recordArtworkFile(self.gallery | {"targetId": 22, "fileId": art["id"]})


if __name__ == "__main__":
    unittest.main()
