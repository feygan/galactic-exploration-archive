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

import dossier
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
                CREATE TABLE FCT_Star (GameID, SystemID, StarID, ComponentNumber, Luminosity);
                INSERT INTO FCT_Star VALUES (8, 1, 501, 1, 1.0), (8, 1, 502, 2, 0.8);
                ALTER TABLE FCT_SystemBody ADD COLUMN StarID INTEGER;
                UPDATE FCT_SystemBody SET StarID = 501 WHERE SystemBodyID = 100;
                UPDATE FCT_SystemBody SET StarID = 502 WHERE SystemBodyID = 101;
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

    def add_survey(self, report_id, day, ecology, *, native_status="native-life", introductions=None, **scope_overrides):
        with self.archive.connect(write=True) as conn:
            _, record = self.archive.read_record(conn)
            scope = dossier.context(record, 100)[4] | scope_overrides
            baseline = {
                "schemaVersion": 1, "assessmentMethod": "survey-record-import-v1", "nativeStatus": native_status,
                "originConfidence": "documented", "initialDate": day,
                "ecologicalBaseline": {"functionalEcology": ecology, "introductions": introductions or []},
            }
            dossier.save_report(conn, scope, {
                "id": report_id, "kind": "initial", "createdAt": "2026-11-30T00:00:00Z", "gameDate": day,
                "title": "Imported survey", "document": {"baseline": baseline}, "evidence": None,
                "provider": "local", "model": None, "assets": [],
            })

    def test_governor_appointment_story_is_separate_from_the_aurora_record(self):
        with self.archive.connect(write=True) as conn:
            revision, record = self.archive.read_record(conn)
            record["campaign"]["colonyDirectory"]["records"]["21"]["governor"] = "Recorded Incumbent"
            self.archive.save_record(conn, revision, record)
        appointment = {
            "name": "Archive Candidate", "date": "2050-01-03", "method": "election",
            "sourceColony": {"colonyId": 22, "name": "Fixture Shoal"},
            "reasons": ["Mining supports the colony's recorded facilities."],
            "narrative": "The mine crews backed the candidate's maintenance programme.",
        }
        hosted = {"text": "The register lists an automated mine at Fixture Reach.", "model": "gpt-5-mini"}
        with patch("governor_service.appointment_for", return_value=appointment), \
                patch("colony_reports.dossier.provider_model", return_value="gpt-5-mini"), \
                patch("colony_story._text_response", return_value=hosted) as response:
            for mode in ("local", "openai"):
                report = self.archive.generateColonyReport(self.request | {
                    "provider": mode, "confirmRegeneration": True,
                })["reports"][0]
                doc = json.loads(self.file(report, "json").read_text(encoding="utf-8"))
                self.assertEqual(doc["evidence"]["governor"], "Recorded Incumbent")
                self.assertEqual(doc["evidence"]["governorAppointment"]["name"], "Archive Candidate")
                self.assertEqual(doc["evidence"]["governorAppointment"]["source"], "archive-lore")
                sections = {part["title"]: part for part in doc["sections"]}
                self.assertIn("Governor in Aurora · Recorded Incumbent", sections["Settlement record"]["paragraphs"])
                scene = sections["Dramatised reconstruction"]
                self.assertEqual(scene["kind"], "fiction")
                self.assertEqual(len(scene["paragraphs"]), 3)
                self.assertIn("Automated Mine", scene["paragraphs"][0])
                self.assertIn("Recorded Incumbent", scene["paragraphs"][1])
                self.assertEqual(doc["provenance"]["fiction"]["method"], "local")
                lore = sections["Simulated governor appointment"]
                self.assertEqual(lore["kind"], "interpretation")
                self.assertIn("Transfer from · Fixture Shoal", lore["paragraphs"])
                self.assertIn(appointment["narrative"], lore["paragraphs"])
        self.assertNotIn("governorAppointment", response.call_args.args[0])
        self.assertEqual(response.call_args.args[0]["governor"], "Recorded Incumbent")
        pdf = " ".join(page.extract_text() for page in PdfReader(self.file(report, "pdf")).pages)
        self.assertIn("Simulated governor appointment", pdf)
        self.assertIn("Archive Candidate", pdf)

    def test_default_biosphere_follows_matching_survey_as_of_colony_date(self):
        manifest = self.archive.colonyReport(self.request)
        self.assertEqual(manifest["defaultTheme"], "record-led")
        self.assertEqual(manifest["defaultBiosphere"], "survey")
        self.assertEqual(manifest["defaultReportStyle"], "archive-profile")
        self.assertIn("Native life remains unspecified", manifest["surveyBiosphereSummary"])
        self.assertIn("Keep native life visually unspecified", self.archive.recordArtworkPrompt(self.gallery)["prompt"])

        introduction = {"description": "Sealed culture trials", "source": "Station inventory"}
        self.add_survey("native", "2050-01-01", "Low mats shelter beneath loose stones.", introductions=[introduction])
        self.add_survey("wrong-body", "2050-01-02", "Nearby body ecology.", starId=502, bodyId=101)
        self.add_survey("wrong-star", "2050-01-02", "Wrong stellar host ecology.", starId=502)
        self.add_survey("wrong-race", "2050-01-03", "Other civilisation ecology.", raceId=456)
        self.add_survey("future", "2050-02-01", "Later observations.")
        manifest = self.archive.colonyReport(self.request)
        self.assertIn("1 January 2050", manifest["surveyBiosphereSummary"])
        report = self.archive.generateColonyReport(self.request)["reports"][0]
        document = json.loads(self.file(report, "json").read_text(encoding="utf-8"))
        self.assertEqual(document["evidence"]["surveyBiosphere"]["reportId"], "native")
        self.assertEqual(document["evidence"]["surveyBiosphere"]["introductions"], [introduction])
        survey_section = next(section for section in document["sections"] if section["title"] == "Planetary survey context")
        self.assertIn("Current status unverified", " ".join(survey_section["paragraphs"]))
        self.assertEqual(document["creativeDirection"]["biosphere"], "survey")
        self.add_survey("sterile", "2050-01-03", "A sterile landscape.", native_status="sterile")
        current_prompt = self.archive.recordArtworkPrompt(self.gallery)["prompt"]
        archived_prompt = self.archive.recordArtworkPrompt(self.gallery | {"sourceReportId": report["id"]})["prompt"]
        self.assertIn("Do not depict a native biosphere", current_prompt)
        self.assertIn("Low mats shelter beneath loose stones.", archived_prompt)
        self.assertNotIn("A sterile landscape.", archived_prompt)

    def test_colony_creative_choices_are_saved_separately_from_facts(self):
        choices = {"theme": "hypertech-utopia", "biosphere": "lush-alien", "reportStyle": "survey-companion"}
        self.add_survey("original", "2050-01-01", "No life indicated.", native_status="sterile")
        hosted = {"text": "The records describe a mining settlement.", "model": "gpt-5-mini"}
        with patch("colony_reports.dossier.provider_model", return_value="gpt-5-mini"), \
                patch("colony_story._text_response", return_value=hosted) as provider:
            report = self.archive.generateColonyReport(self.request | choices | {"provider": "openai"})["reports"][0]
        document = json.loads(self.file(report, "json").read_text(encoding="utf-8"))
        self.assertEqual({key: report[key] for key in choices}, choices)
        self.assertEqual(document["evidence"]["surveyBiosphere"]["nativeStatus"], "sterile")
        self.assertEqual(document["creativeDirection"]["themeLabel"], "Hyper-tech utopia")
        provider_input = provider.call_args.args[0]
        self.assertNotIn("lush-alien", json.dumps(provider_input))
        self.assertEqual(provider_input["reportPresentation"]["style"], "Survey companion")
        self.assertEqual(document["sections"][1]["title"], "Planetary survey context")
        interpretation = next(section for section in document["sections"] if section["title"] == "Creative interpretation")
        self.assertIn("Lush alien ecology", " ".join(interpretation["paragraphs"]))

        from_report = self.gallery | {"sourceReportId": report["id"]}
        artwork_options = self.archive.recordArtwork(from_report)
        self.assertEqual(artwork_options["defaultTheme"], choices["theme"])
        self.assertEqual(artwork_options["defaultBiosphere"], choices["biosphere"])
        prompt = self.archive.recordArtworkPrompt(from_report)["prompt"]
        self.assertIn("Hyper-tech utopia", prompt)
        self.assertIn("Lush alien ecology", prompt)
        self.assertIn("alternate artistic interpretation", prompt)
        self.assertNotIn("No life indicated.", prompt)
        survey_prompt = self.archive.recordArtworkPrompt(from_report | {"biosphere": "survey"})["prompt"]
        self.assertIn("No life indicated.", survey_prompt)
        with self.assertRaises(ArchiveError):
            self.archive.recordArtworkPrompt(self.gallery | {"theme": "unsupported"})

    def test_new_colony_presets_affect_offline_report_and_artwork(self):
        choices = {"theme": "underground-refuge", "biosphere": "subsurface-life", "reportStyle": "planning-dossier"}
        manifest = self.archive.colonyReport(self.request)
        for key, field in (("theme", "themes"), ("biosphere", "biospheres"), ("reportStyle", "reportStyles")):
            self.assertIn(choices[key], {preset["id"] for preset in manifest[field]})
        with self.assertRaises(ArchiveError) as invalid:
            self.archive.generateColonyReport(self.request | {"reportStyle": "not-an-option"})
        self.assertEqual(invalid.exception.code, "input_invalid")
        report = self.archive.generateColonyReport(self.request | choices)["reports"][0]
        document = json.loads(self.file(report, "json").read_text(encoding="utf-8"))
        self.assertEqual(document["creativeDirection"]["reportStyle"], "planning-dossier")
        self.assertEqual([part["title"] for part in document["sections"][:2]],
                         ["Infrastructure baseline", "Facility inventory"])
        self.assertIn("provide a baseline for infrastructure planning", document["sections"][0]["paragraphs"][0])
        self.assertIsNone(document["evidence"]["surveyBiosphere"])
        pdf = "\n".join(page.extract_text() for page in PdfReader(self.file(report, "pdf")).pages)
        self.assertLess(pdf.index("Facility inventory"), pdf.index("Colony classification"))
        request = self.gallery | {"sourceReportId": report["id"], "style": "ground-observation"}
        styles = {preset["id"] for preset in self.archive.recordArtwork(request)["styles"]}
        self.assertIn("ground-observation", styles)
        self.assertNotIn("ink-and-wash", styles)
        prompt = self.archive.recordArtworkPrompt(request)["prompt"]
        self.assertEqual(self.archive.recordArtworkPrompt(request | {"style": "ink-and-wash"})["prompt"], prompt)
        for expected in ("an eye-level view", "Subsurface refuge", "Subsurface ecology"):
            self.assertIn(expected, prompt)

    def test_expanded_colony_catalogues_keep_defaults_and_inherit_report_choices(self):
        art_options = self.archive.recordArtwork(self.gallery)
        report_options = self.archive.colonyReport(self.request)
        for field, default in (("themes", "record-led"), ("biospheres", "survey")):
            with self.subTest(field=field):
                entries = art_options[field]
                self.assertEqual(entries, report_options[field])
                self.assertEqual(len(entries), 30)
                self.assertEqual(len({entry["id"] for entry in entries}), 30)
                self.assertEqual(len({entry["label"] for entry in entries}), 30)
                self.assertEqual(entries[0]["id"], default)

        self.add_survey("sterile", "2050-01-01", "No native ecology was observed.", native_status="sterile")
        choices = {"theme": "neon-district", "biosphere": "salt-flat-halos"}
        report = self.archive.generateColonyReport(self.request | choices)["reports"][0]
        artwork = self.gallery | {"sourceReportId": report["id"]}
        inherited = self.archive.recordArtwork(artwork)
        self.assertEqual(inherited["defaultTheme"], choices["theme"])
        self.assertEqual(inherited["defaultBiosphere"], choices["biosphere"])
        prompt = self.archive.recordArtworkPrompt(artwork)["prompt"]
        for expected in ("Neon street district", "Salt-flat halos", "alternate artistic interpretation", "recorded environment"):
            self.assertIn(expected, prompt)
        self.assertNotIn("No native ecology was observed.", prompt)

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
            initial = self.archive.generateColonyReport(self.request | {"provider": "openai", "reportStyle": "governors-brief"})["reports"][0]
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
        self.archive.setColonyRemoved(self.request | {"removed": True})
        hidden = self.archive.colonyReport(self.request)
        self.assertEqual(hidden["reports"][0]["id"], initial["id"])
        self.assertEqual(hidden["artwork"][0]["id"], art["id"])
        with closing(sqlite3.connect(self.source)) as conn, conn:
            conn.execute("DELETE FROM FCT_Population WHERE PopulationID = 21")
        self.archive.sync({})
        self.assertNotIn(21, {item["colonyId"] for item in self.archive.colonies({"showRemoved": True})["colonies"]})
        self.assertFalse(self.archive.colonyReport(self.request)["canGenerate"])
        illustrated = self.archive.generateColonyReport(self.request | {
            "sourceReportId": initial["id"], "artworkId": art["id"], "confirmRegeneration": True,
        })["reports"][0]
        revision = json.loads(self.file(illustrated, "json").read_text(encoding="utf-8"))
        self.assertEqual(revision["evidence"], original["evidence"])
        self.assertEqual(revision["sections"], original["sections"])
        self.assertEqual(revision["creativeDirection"]["reportStyle"], "governors-brief")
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
                "theme": "frontier-western", "biosphere": "introduced",
            })
        prompt = provider.call_args.args[0]
        self.assertIn("Frontier processing port", prompt)
        self.assertIn("Automated Mine", prompt)
        self.assertIn("Use a low-angle horizon.", prompt)
        self.assertIn("Frontier Western", prompt)
        self.assertIn("Introduced Earthlike greenery", prompt)
        art = gallery["artwork"][0]
        self.assertEqual(art["settings"]["style"], "facility-study")
        self.assertEqual(art["settings"]["theme"], "frontier-western")
        self.assertEqual(art["settings"]["biosphere"], "introduced")
        self.assertEqual(art["colonyArtworkTarget"]["colonyType"], "Frontier processing port")
        with self.assertRaises(ArchiveError):
            self.archive.recordArtworkFile(self.gallery | {"targetId": 22, "fileId": art["id"]})


if __name__ == "__main__":
    unittest.main()
