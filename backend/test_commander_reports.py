"""Exercise commander report and artwork ownership from a synthetic Aurora save."""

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

import commander_artwork
import dossier
from archive import Archive
from source import ArchiveError
from test_archive import make_game_file


class CommanderReportTest(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.directory = Path(directory.name)
        self.source = self.directory / "campaign.db"
        make_game_file(self.source)
        with closing(sqlite3.connect(self.source)) as conn:
            conn.executescript("""
                CREATE TABLE FCT_Commander (GameID, RaceID, CommanderID, Name, CommanderType, RankID,
                    CommandType, CommandID, HomeworldID, CareerStart, HealthRisk, Deceased, RetireStatus);
                INSERT INTO FCT_Commander VALUES
                    (8, 123, 11, 'Ada Vale', 0, 5, 12, 0, 100, -31536000, 1, 0, 0),
                    (8, 123, 12, 'Luca Keene', 0, 5, 0, 0, 100, 0, 1, 0, 0),
                    (8, 456, 13, 'Foreign Officer', 0, 5, 0, 0, 102, 0, 1, 0, 0);
                CREATE TABLE FCT_Ranks (GameID, RaceID, RankID, RankName, RankAbbrev, Priority);
                INSERT INTO FCT_Ranks VALUES (8, 123, 5, 'Captain', 'CAPT', 5);
                CREATE TABLE DIM_CommanderBonusType (BonusID, Description, Percentage, DisplayOrder);
                INSERT INTO DIM_CommanderBonusType VALUES (10, 'Crew Training', 1, 1);
                CREATE TABLE FCT_CommanderBonuses (GameID, CommanderID, BonusID, BonusValue);
                INSERT INTO FCT_CommanderBonuses VALUES (8, 11, 10, 1.25);
                CREATE TABLE DIM_TraitsList (TraitID, Name);
                INSERT INTO DIM_TraitsList VALUES (1, 'Reserved');
                CREATE TABLE FCT_CommanderTraits (GameID, CmdrID, TraitID);
                INSERT INTO FCT_CommanderTraits VALUES (8, 11, 1);
                CREATE TABLE FCT_RaceMedals (GameID, RaceID, MedalID, MedalName, MedalDescription, Abbreviation);
                INSERT INTO FCT_RaceMedals VALUES (8, 123, 51, 'Service Ribbon', 'Length of service', 'SR');
                CREATE TABLE FCT_CommanderMedal (GameID, CommanderID, MedalID, NumAwarded, AwardReason);
                INSERT INTO FCT_CommanderMedal VALUES (8, 11, 51, 1, 'Campaign service');
                CREATE TABLE FCT_CommanderHistory (GameID, CommanderID, HistoryText, GameTime);
                INSERT INTO FCT_CommanderHistory VALUES
                    (8, 11, 'Appointed to the Survey Division', 86400),
                    (8, 11, 'Awarded the Service Ribbon: Campaign service', 172800),
                    (8, 13, 'Foreign deployment', 172800);
            """)
        self.original = self.source.read_bytes()
        self.archive = Archive(self.directory / "archive")
        self.archive.setup({"databasePath": str(self.source), "gameId": 8, "raceId": 123})
        self.request = {"commanderId": 11}
        self.gallery = {"targetKind": "commander", "targetId": 11}

    def report_file(self, report, kind):
        file_id = next(item["id"] for item in report["files"] if item["kind"] == kind)
        return Path(self.archive.commanderReportFile(self.request | {"fileId": file_id})["path"])

    def document(self, report):
        return json.loads(self.report_file(report, "json").read_text(encoding="utf-8"))

    def test_career_profile_uses_selected_personnel_and_owns_its_exports(self):
        manifest = self.archive.commanderReport(self.request)
        self.assertEqual(manifest["defaultTemplate"], "career-profile")
        self.assertGreaterEqual(len(manifest["reportThemes"]), 10)
        self.assertGreaterEqual(len(manifest["reportStyles"]), 10)
        self.assertEqual(manifest["target"]["commanderName"], "Ada Vale")
        report = self.archive.generateCommanderReport(self.request)["reports"][0]
        document = self.document(report)
        evidence = document["evidence"]
        scene = document["sections"][-1]
        self.assertEqual(scene["kind"], "fiction")
        self.assertEqual(len(scene["paragraphs"]), 3)
        self.assertIn("Ada Vale", scene["paragraphs"][1])
        self.assertEqual(document["archiveIdentity"], {"gameId": 8, "raceId": 123, "commanderId": 11})
        self.assertEqual(evidence["rank"], "Captain")
        self.assertEqual(evidence["skills"], [{"name": "Crew Training", "value": 25, "unit": "%"}])
        self.assertEqual(evidence["traits"], ["Reserved"])
        self.assertEqual(evidence["medals"][0]["date"], "2050-01-03")
        self.assertEqual(evidence["medals"][0]["reason"], "Campaign service")
        pdf = "\n".join(page.extract_text() for page in PdfReader(self.report_file(report, "pdf")).pages)
        for phrase in ("Ada Vale", "Crew Training", "Service Ribbon", "Appointed to the Survey Division"):
            self.assertIn(phrase, pdf)
        self.assertNotIn("Foreign deployment", pdf)
        results = self.archive.search({"query": "Crew Training"})["groups"]
        reports = next(group["items"] for group in results if group["id"] == "reports")
        self.assertEqual(reports[0]["action"], {"kind": "commander-report", "commanderId": 11, "reportId": report["id"]})
        with self.assertRaises(ArchiveError):
            self.archive.commanderReport({"commanderId": 13})
        with self.assertRaises(ArchiveError):
            self.archive.commanderReportFile({"commanderId": 12, "fileId": report["files"][0]["id"]})
        with self.assertRaises(ArchiveError):
            self.archive.generateCommanderReport(self.request)
        self.assertEqual(self.source.read_bytes(), self.original)

    def test_portrait_and_illustrated_revision_preserve_archived_evidence(self):
        hosted = {"text": "The record lists Captain Vale's Survey Division appointment.", "model": "gpt-5-mini"}
        preset = {"reportTheme": "career-progression", "reportStyle": "service-timeline"}
        with patch("commander_reports.dossier.provider_model", return_value="gpt-5-mini"), \
                patch("commander_story._text_response", return_value=hosted) as provider:
            original = self.archive.generateCommanderReport(self.request | preset | {"provider": "openai"})["reports"][0]
        original_doc = self.document(original)
        self.assertEqual(provider.call_args.args[0]["name"], "Ada Vale")
        self.assertIn("recorded dates and sequence of postings", provider.call_args.args[1])
        self.assertIn("Career progression", {part["title"] for part in original_doc["sections"]})
        prompt_request = self.gallery | {"style": "cinematic-still", "theme": "noir-atmosphere", "sourceReportId": original["id"]}
        gallery = self.archive.recordArtwork(self.gallery)
        self.assertEqual(gallery["defaultStyle"], "formal-portrait")
        self.assertEqual(gallery["reportSources"][0]["id"], original["id"])
        prepared = self.archive.recordArtworkPrompt(prompt_request)
        prompt = prepared["prompt"]
        age = original_doc["evidence"]["ageYears"]
        self.assertIsInstance(age, int)
        self.assertEqual(prepared["portrait"]["ageYears"], age)
        self.assertEqual(prepared["portrait"]["appearance"], {"presentation": "female", "basis": "name"})
        self.assertIsNone(prepared["portrait"]["governorSetting"])
        self.assertIn(f"recorded age of {age} years", prompt)
        self.assertIn("as an adult woman", prompt)
        for phrase in ("Ada Vale", "Captain", "Naval command", "artistic interpretation", "reflected highlights", "cinematic character still"):
            self.assertIn(phrase, prompt)
        for phrase in ("Reserved", "Service Ribbon", "Good", "Foreign Officer"):
            self.assertNotIn(phrase, prompt)
        with self.assertRaises(ArchiveError):
            self.archive.recordArtworkPrompt(prompt_request | {"targetId": 12})

        with closing(sqlite3.connect(self.source)) as conn, conn:
            conn.execute("UPDATE FCT_Ranks SET RankName = 'Admiral' WHERE RankID = 5")
            conn.execute("UPDATE FCT_Commander SET CareerStart = CareerStart - 31536000 WHERE CommanderID = 11")
        self.archive.sync({})
        current = self.archive.recordArtworkPrompt(self.gallery)
        self.assertIn("Admiral", current["prompt"])
        self.assertEqual(current["portrait"]["ageYears"], age + 1)
        self.assertEqual(current["portrait"]["appearance"], prepared["portrait"]["appearance"])
        self.assertEqual(self.archive.recordArtworkPrompt(prompt_request)["portrait"]["ageYears"], age)
        buffer = BytesIO()
        Image.new("RGB", (64, 64), "steelblue").save(buffer, format="PNG")
        image = {"image_bytes": buffer.getvalue(), "provider": "openai", "model": "gpt-image-1"}
        with patch("dossier.provider_model", return_value="gpt-image-1"), \
                patch("ai_provider.generate_artwork", return_value=image) as provider:
            art = self.archive.generateRecordArtwork(prompt_request | {"prompt": prompt})["artwork"][0]
        self.assertEqual(provider.call_args.args[0], prompt)
        self.assertNotIn("references", provider.call_args.kwargs)
        self.assertEqual(art["commanderArtworkTarget"]["commanderName"], "Ada Vale")
        self.assertEqual(art["commanderArtworkTarget"]["rank"], "Captain")
        self.assertEqual(art["settings"]["style"], "cinematic-still")
        self.assertEqual(art["settings"]["theme"], "noir-atmosphere")
        self.assertEqual(art["settings"]["portrait"], prepared["portrait"])

        with closing(sqlite3.connect(self.source)) as conn, conn:
            conn.execute("DELETE FROM FCT_Commander WHERE CommanderID = 11")
        self.archive.sync({})
        self.assertFalse(self.archive.commanderReport(self.request)["canGenerate"])
        self.assertIn("Ada Vale", self.archive.recordArtworkPrompt(prompt_request)["prompt"])
        illustrated = self.archive.generateCommanderReport(self.request | {
            "sourceReportId": original["id"], "artworkId": art["id"], "confirmRegeneration": True,
        })["reports"][0]
        revision = self.document(illustrated)
        self.assertEqual({key: revision[key] for key in preset}, preset)
        self.assertEqual(revision["evidence"], original_doc["evidence"])
        self.assertEqual(revision["sections"], original_doc["sections"])
        self.assertEqual(revision["artworkId"], art["id"])
        self.assertGreater(len(PdfReader(self.report_file(illustrated, "pdf")).pages),
                           len(PdfReader(self.report_file(original, "pdf")).pages))
        details = self.request | {"reportId": illustrated["id"]}
        renamed = self.archive.renameCommanderReport(details | {"title": "Survey Division career profile"})
        self.assertEqual(renamed["reports"][0]["title"], "Survey Division career profile")
        self.archive.deleteCommanderReport(details | {"confirmDeletion": True})
        self.assertEqual([item["id"] for item in self.archive.commanderReport(self.request)["reports"]], [original["id"]])

    def test_graduation_and_archive_homeworld_have_separate_provenance(self):
        with self.archive.connect(write=True) as conn:
            revision, record = self.archive.read_record(conn)
            commander = record["campaign"]["commanderDirectory"]["records"]["11"]
            commander.update({
                "homeworld": "Aurora register world", "graduationWorld": "Academy World", "education": "Survey Academy",
                "origin": {"source": "archive-lore", "world": "Colony Home", "systemName": "Local Sector",
                           "biography": "Ada Vale grew up near the colony's civilian docks."},
            })
            self.archive.save_record(conn, revision, record)
        hosted = {"text": "The register records an education at Survey Academy.", "model": "gpt-5-mini"}
        with patch("commander_reports.dossier.provider_model", return_value="gpt-5-mini"), \
                patch("commander_story._text_response", return_value=hosted) as response:
            for mode in ("local", "openai"):
                report = self.archive.generateCommanderReport(self.request | {
                    "provider": mode, "confirmRegeneration": True,
                })["reports"][0]
                doc = self.document(report)
                self.assertEqual(doc["evidence"]["graduationWorld"], "Academy World")
                self.assertEqual(doc["evidence"]["origin"]["world"], "Colony Home")
                sections = {part["title"]: part for part in doc["sections"]}
                self.assertIn("Graduation world · Academy World", sections["Personnel record"]["paragraphs"])
                self.assertIn("Aurora homeworld field · Aurora register world", sections["Personnel record"]["paragraphs"])
                self.assertEqual(sections["Archive lore"]["kind"], "interpretation")
                self.assertIn("Homeworld · Colony Home · Local Sector", sections["Archive lore"]["paragraphs"])
                self.assertIn("Ada Vale grew up near the colony's civilian docks.", sections["Archive lore"]["paragraphs"])
        self.assertNotIn("origin", response.call_args.args[0])
        self.assertEqual(response.call_args.args[0]["graduationWorld"], "Academy World")
        pdf = " ".join(page.extract_text() for page in PdfReader(self.report_file(report, "pdf")).pages)
        self.assertIn("Archive lore", pdf)
        self.assertIn("Colony Home", pdf)

    def test_portrait_prompt_bounds_unusually_long_unicode_fields(self):
        evidence = dict.fromkeys(("name", "rank", "specialty", "snapshotDate", "assignment"), "Étoile 雲 " * 1200)
        prompt = commander_artwork.portrait_prompt(evidence, "posting-portrait")
        self.assertEqual(dossier.prompt_text(prompt, required=True), prompt)
        self.assertIn("Étoile 雲", prompt)
        self.assertLess(len(prompt), 1500)

    def test_commander_gallery_exposes_thirty_themes_including_the_original_default(self):
        gallery = self.archive.recordArtwork(self.gallery)
        themes = gallery["themes"]
        self.assertEqual(gallery["defaultTheme"], "as-recorded")
        self.assertEqual(themes[0], {"id": "as-recorded", "label": "As recorded"})
        self.assertEqual(len(themes), 30)
        self.assertEqual(len({theme["id"] for theme in themes}), 30)
        self.assertEqual(len({theme["label"] for theme in themes}), 30)
        self.assertIn({"id": "bridge-watch", "label": "Bridge watch"}, themes)
        self.assertIn({"id": "habitat-atrium", "label": "Habitat atrium"}, themes)
