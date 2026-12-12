"""Regression coverage for archive scope and immutability using an invented SQLite campaign."""

from contextlib import closing
import json
import os
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from archive import Archive
from source import ArchiveError
from test_ai_provider import FakeTransport, MOCK_AUTH_VALUE, SURVEY_SECTIONS
from test_archive import make_game_file


class DossierStorageTest(unittest.TestCase):
    def setUp(self):
        temporary = TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.source = self.root / "fixture-game.sqlite"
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

    def test_science_register_report_and_illustrations_follow_same_history(self):
        request = {"bodyId": 100, "style": "Construct study"}
        with self.assertRaises(ArchiveError):
            self.archive.dossierPrompt(request | {"bodyId": 101})
        with self.assertRaises(ArchiveError):
            self.archive.dossierPrompt(request | {"style": "Biosphere study"})
        with closing(sqlite3.connect(self.source)) as game:
            game.executescript("""
                ALTER TABLE FCT_SystemBody ADD COLUMN AtmosPress REAL;
                ALTER TABLE FCT_SystemBody ADD COLUMN HydroExt REAL;
                ALTER TABLE FCT_SystemBody ADD COLUMN HydroID INTEGER;
                UPDATE FCT_SystemBody SET AtmosPress = 1, HydroExt = 62, HydroID = 3;
                CREATE TABLE FCT_AtmosphericGas(GameID, SystemBodyID, AtmosGasID, GasAtm);
                CREATE TABLE DIM_Gases(GasID, Name);
                INSERT INTO FCT_AtmosphericGas VALUES(8,100,1,0.21);
                INSERT INTO DIM_Gases VALUES(1,'Oxygen');
                CREATE TABLE DIM_ResearchField(ResearchFieldID, FieldName);
                INSERT INTO DIM_ResearchField VALUES(99,'Power and Propulsion');
            """)
        self.archive.sync({})
        with patch("survey_ecology.randbelow", return_value=0) as die:
            original = self.generate()["reports"][0]
            die.assert_called_once_with(100)
        snapshot = self.document(original["files"])
        guide = self.archive.science({})
        self.assertEqual(len(guide["biospheres"]), 1)
        world = guide["biospheres"][0]
        self.assertEqual(world["chemistry"], "Oxygen")
        self.assertEqual(world["reportId"], original["id"])
        self.assertIn(world["organisms"][0]["name"], self.archive.dossierPrompt(request | {"style": "Biosphere study"})["prompt"])
        self.assertNotIn("Power and Propulsion", json.dumps([guide, snapshot]))
        self.assertNotIn("Unknown makers", json.dumps([guide, snapshot]))
        source = request | {"sourceReportId": original["id"]}
        prompt = self.archive.dossierPrompt(source)["prompt"]
        self.assertIn(guide["constructs"][0]["lore"]["form"], prompt)
        self.assertIn(guide["ruins"][0]["lore"]["motif"],
                      self.archive.dossierPrompt(source | {"style": "Archaeological reconstruction"})["prompt"])
        with closing(sqlite3.connect(self.source)) as game:
            game.executescript("""
                UPDATE FCT_Game SET GameTime = 432000;
                UPDATE FCT_SystemBody SET AbandonedFactories = 1 WHERE SystemBodyID = 100;
                UPDATE FCT_AncientConstruct SET Active = 1;
            """)
        with patch("science_history._draw", return_value=True):
            self.archive.sync({})
        updated = self.archive.science({})
        self.assertEqual(updated["ruins"][0]["stage"], "recovering")
        self.assertEqual(updated["constructs"][0]["stage"], "active")
        self.assertEqual(prompt, self.archive.dossierPrompt(source)["prompt"])
        self.assertNotEqual(prompt, self.archive.dossierPrompt(request)["prompt"])
        with patch("survey_ecology.randbelow", side_effect=AssertionError("reroll")):
            revision = self.generate("resurvey", confirmRegeneration=True)["reports"][0]
        document = self.document(revision["files"])
        comparison = " ".join(document["sections"][1]["paragraphs"])
        for term in ("from 3 to 1", "dormant to active", "Power and Propulsion", "+300%"):
            self.assertIn(term, comparison)
        self.assertIn("Recovered fragment", json.dumps(document))
        self.assertEqual(snapshot["baseline"], document["baseline"])
        self.assertEqual(self.archive.science({})["biospheres"][0]["organisms"], world["organisms"])
        self.assertEqual(self.archive.science({})["biospheres"][0]["baselineReportId"], original["id"])
        with closing(sqlite3.connect(self.source)) as game:
            game.executescript("UPDATE FCT_SystemBody SET AbandonedFactories = 0 WHERE SystemBodyID = 100;")
        self.archive.sync({})
        final = self.document(self.generate("resurvey", confirmRegeneration=True)["reports"][0]["files"])
        self.assertIn("Recovery completed", json.dumps(final))
        self.assertIn("recovery is complete", json.dumps(final))
        self.assertIsNone(final["evidence"]["observations"]["ruins"])
        self.assertEqual(self.document(original["files"]), snapshot)

    def test_player_attribution_follows_the_site_in_new_editions_and_can_be_restored(self):
        with closing(sqlite3.connect(self.source)) as game:
            game.executescript("""
                INSERT INTO FCT_SystemBodySurveys VALUES (8, 123, 101);
                INSERT INTO FCT_KnownRuinRace VALUES (8, 123, 8);
                UPDATE FCT_RuinRace SET Name = 'Harbour League', Level = 2 WHERE RuinRaceID = 8;
            """)
        self.archive.sync({})
        original = self.generate()["reports"][0]
        first = self.document(original["files"])
        sites = {site["bodyId"]: site for site in self.archive.science({})["ruins"]}
        change = {"siteKey": sites[100]["siteKey"], "action": "assign", "civilisationKey": sites[101]["civilisationKey"]}
        catalogue = self.archive.updateScience(change)
        approved = next(s for s in catalogue["ruins"] if s["bodyId"] == 100)
        self.assertEqual(approved["auroraCivilisation"], "Player-known makers")
        self.assertIn("custom", approved["lore"])
        self.assertTrue(self.archive.dossier({"bodyId": 100})["stale"])
        self.assertEqual(self.archive.state({})["dashboard"]["reportsNeedingUpdates"], 1)
        with closing(sqlite3.connect(self.source)) as game:
            game.executescript("UPDATE FCT_SystemBody SET AbandonedFactories = 2 WHERE SystemBodyID = 100;")
        self.archive.sync({})
        response = SURVEY_SECTIONS | {"fieldNotes": ["The second site shares a mark.", "We returned at noon."]}
        transport = FakeTransport({"output": [{"type": "message", "content": [
            {"type": "output_text", "text": json.dumps(response)}]}]})
        with patch.dict(os.environ, {"OPENAI_API_KEY": MOCK_AUTH_VALUE}), patch("ai_provider.build_opener") as opener:
            opener.return_value.open.side_effect = transport
            self.archive.settings({"dossier": {"useOpenAI": True, "textModel": "configured-text"}})
            manifest = self.generate("resurvey", provider="openai", confirmRegeneration=True)
        self.assertFalse(manifest["stale"])
        current = self.document(manifest["reports"][0]["files"])
        sent = json.loads(transport.payload["input"])
        self.assertEqual(sent["body"]["archiveAttribution"], "Harbour League")
        self.assertNotIn("Player-known makers", json.dumps([sent, current]))
        self.assertEqual(sent["body"]["ruins"]["civilisationTechLevel"], 2)
        self.assertEqual(sent["body"]["ruins"]["remainingRecoverySites"], 2)
        opening = " ".join(current["sections"][1]["paragraphs"])
        self.assertIn("from 3 to 2", opening)
        self.assertIn("attributes this site to Harbour League", opening)
        self.assertIn(approved["lore"]["motif"], current["scienceArt"]["Archaeological reconstruction"])
        self.assertEqual(self.document(original["files"]), first)
        with closing(sqlite3.connect(self.source)) as game:
            game.executescript("UPDATE FCT_SystemBody SET AbandonedFactories = 0 WHERE SystemBodyID = 100;")
        self.archive.sync({})
        depleted = self.document(self.generate("resurvey", confirmRegeneration=True)["reports"][0]["files"])
        self.assertIn("attributes this settlement to Harbour League", json.dumps(depleted))
        self.assertNotIn("Player-known makers", json.dumps(depleted))
        self.archive.updateScience(change | {"civilisationKey": ""})
        self.assertTrue(self.archive.dossier({"bodyId": 100})["stale"])
        restored = self.document(self.generate("resurvey", confirmRegeneration=True)["reports"][0]["files"])
        self.assertIn("Player-known makers", json.dumps(restored))
        self.assertNotIn("Harbour League", json.dumps(restored))
        self.assertEqual(self.document(original["files"]), first)

    def test_hosted_journals_are_based_on_visible_lore_only(self):
        response = SURVEY_SECTIONS | {"fieldNotes": ["A mason left the last mark unfinished.",
                                                    "The surveyors traced the outline twice."]}
        transport = FakeTransport({"output": [{"type": "message", "content": [
            {"type": "output_text", "text": json.dumps(response)}]}]})
        with patch.dict(os.environ, {"OPENAI_API_KEY": MOCK_AUTH_VALUE}), patch("ai_provider.build_opener") as opener:
            opener.return_value.open.side_effect = transport
            self.archive.settings({"dossier": {"useOpenAI": True, "textModel": "configured-text"}})
            item = self.generate(provider="openai")["reports"][0]
        sent = json.loads(transport.payload["input"])
        self.assertEqual([s["subject"] for s in sent["siteBriefs"]], ["archaeology", "construct"])
        self.assertEqual(sent["body"]["constructs"], [{"status": "dormant"}])
        with self.archive.connect() as conn:
            register = json.loads(conn.execute("SELECT document FROM science_register").fetchone()[0])
        history = next(iter(register["histories"].values()))
        document = self.document(item["files"])
        for text in (history["legacy"], history["history"], "Unknown makers"):
            self.assertNotIn(text, json.dumps([document, sent], ensure_ascii=False))
        for note in response["fieldNotes"]:
            self.assertIn(note, json.dumps(document))

    def test_moon_artwork_prompt_names_only_its_cache_verified_parent(self):
        planet = self.archive.dossier({"bodyId": 100})["bodyName"]
        moon = self.archive.dossier({"bodyId": 101})["bodyName"]
        prompt = self.archive.dossierPrompt({"bodyId": 101})["prompt"]
        self.assertTrue(prompt.startswith(f"Known location: {moon}, Home, hosted by Star A."))
        self.assertIn(f"Recorded parent body: {planet}.", prompt)

    def test_report_reconstruction_artwork_keeps_the_selected_planetary_snapshot(self):
        first = self.generate()["reports"][0]
        request = {"bodyId": 100, "sourceReportId": first["id"], "style": "Report reconstruction"}
        before = self.archive.dossierPrompt(request)["prompt"]
        self.assertIn("Fictional scene:", before)
        self.assertIn(first["gameDate"], before)
        self.assertIn("12.0 °C", before)
        with closing(sqlite3.connect(self.source)) as game:
            game.executescript("""
                UPDATE FCT_Game SET GameTime = 345600;
                UPDATE FCT_SystemBody SET SurfaceTemp = 289.15 WHERE SystemBodyID = 100;
            """)
        updated = self.source.read_bytes()
        self.archive.sync({})
        self.assertEqual(before, self.archive.dossierPrompt(request)["prompt"])
        self.assertIn("16.0 °C", self.archive.dossierPrompt({"bodyId": 100})["prompt"])
        with self.assertRaises(ArchiveError) as cross_body:
            self.archive.dossierPrompt(request | {"bodyId": 101})
        self.assertEqual(cross_body.exception.code, "report_unavailable")
        self.assertEqual(updated, self.source.read_bytes())

    def test_survey_presets_are_optional_scoped_to_reports_and_saved_per_revision(self):
        scope = {"bodyId": 100}
        dossier = self.archive.dossier(scope)
        self.assertEqual(dossier["defaultReportTheme"], "balanced-survey")
        self.assertEqual(dossier["defaultReportStyle"], "directorate-standard")
        self.assertGreaterEqual(len(dossier["reportThemes"]), 8)
        self.assertGreaterEqual(len(dossier["reportStyles"]), 8)
        art_prompt = self.archive.dossierPrompt(scope)["prompt"]
        with self.assertRaisesRegex(ArchiveError, "supported report style"):
            self.generate(reportStyle="terrain-cutaway")
        self.assertFalse(self.archive.dossier(scope)["reports"])
        first = self.generate(reportTheme="biosphere-and-habitats", reportStyle="reference-atlas")["reports"][0]
        first_document = self.document(first["files"])
        self.assertEqual(first["reportStyleLabel"], "Reference atlas")
        self.assertEqual(first_document["reportTheme"], "biosphere-and-habitats")
        self.assertIn("Biosphere and habitats", [section["title"] for section in first_document["sections"]])

        recent, earlier = self.generate("resurvey", confirmRegeneration=True,
                                        reportTheme="comparative-planetology", reportStyle="minimal-print")["reports"]
        recent_document = self.document(recent["files"])
        self.assertEqual(recent_document["baseline"], first_document["baseline"])
        self.assertEqual(recent_document["evidence"], first_document["evidence"])
        self.assertEqual(recent["reportStyle"], "minimal-print")
        self.assertEqual(earlier["reportThemeLabel"], "Biosphere and habitats")
        self.assertEqual(self.document(earlier["files"]), first_document)
        self.assertEqual(self.archive.dossierPrompt(scope)["prompt"], art_prompt)

    def test_hosted_field_narrative_is_inline_and_keeps_the_linked_pdf_artwork(self):
        try:
            from PIL import Image
            from pypdf import PdfReader
        except ImportError:
            self.skipTest("PDF and artwork runtime dependencies unavailable")

        scope = {"bodyId": 100}
        art_path = self.root / "planet.png"
        Image.new("RGB", (8, 4), "#2a5872").save(art_path)
        [art] = self.archive.importArtwork(scope | {"filePath": str(art_path)})["artwork"]
        request = scope | {"artworkId": art["id"]}
        paragraphs = {
            "overview": ["The Directorate will first chart this world's thermal boundaries."],
            "environment": ["Repeat the daylight measurements against the same background field."],
            "investigation": ["Compare each candidate site with the nearby control area."],
            "operations": ["Use the resulting maps to choose the next reconnaissance track."],
        }
        scene = ["Rook stopped the second scan when its tracking clock slipped.",
                 "The team gave up its full contour map to acquire one strip at the earlier geometry.",
                 "The repeat told the relief staff which results to stand behind the following morning."]
        response = {"id": "survey_fixture", "model": "configured-text-snapshot", "output": [
            {"type": "message", "content": [{"type": "output_text", "text": json.dumps(paragraphs | {"reconstruction": scene})}]},
        ]}
        transport = FakeTransport(response)
        with patch.dict(os.environ, {"OPENAI_API_KEY": MOCK_AUTH_VALUE}), patch("ai_provider.build_opener") as opener:
            opener.return_value.open.side_effect = transport
            self.archive.settings({"dossier": {"useOpenAI": True, "textModel": "configured-text"}})
            [original] = self.archive.generateDossier(request)["reports"]
            opener.assert_not_called()
            original_asset = next(file for file in original["files"] if file["kind"] == "pdf")
            original_pdf = Path(self.archive.dossierFile(scope | {"fileId": original_asset["id"]})["path"])
            original_pdf_bytes = original_pdf.read_bytes()
            hosted, retained = self.archive.generateDossier(request | {
                "mode": "resurvey", "provider": "openai", "confirmRegeneration": True,
                "reportTheme": "atmosphere-and-climate", "reportStyle": "scientific-journal",
            })["reports"]
            opener.assert_called_once()

        self.assertEqual(transport.calls[0][0].full_url, "https://api.openai.com/v1/responses")
        evidence = json.loads(transport.payload["input"])
        self.assertEqual(evidence["mode"], "resurvey")
        self.assertEqual(evidence["system"]["name"], "Home")
        self.assertIn("Relate measured gases", transport.payload["instructions"])
        self.assertIn("formal, neutral voice", transport.payload["instructions"])
        document = self.document(hosted["files"])
        self.assertEqual(document["ai"], {"provider": "openai", "model": "configured-text-snapshot",
                                         "request_id": "req_fixture", "response_id": "survey_fixture"})
        self.assertIn("OpenAI field narrative", document["provenance"]["composition"])
        self.assertIn("AI-assisted", document["provenance"]["fiction"])
        self.assertEqual(document["baseline"], self.document(original["files"])["baseline"])
        self.assertEqual(document["artworkId"], art["id"])
        hosted_parts = [part for part in document["sections"] if part.get("key") in paragraphs]
        self.assertEqual({part["key"]: part["paragraphs"] for part in hosted_parts}, paragraphs)
        self.assertTrue({part["title"] for part in hosted_parts} <= {brief["title"] for brief in evidence["fieldBriefs"]})
        self.assertTrue(any(part["kind"] == "record" for part in document["sections"]))
        self.assertEqual(document["sections"][-1], {
            "kind": "fiction", "title": "Dramatised reconstruction", "paragraphs": scene,
        })
        hosted_asset = next(file for file in hosted["files"] if file["kind"] == "pdf")
        hosted_pdf = Path(self.archive.dossierFile(scope | {"fileId": hosted_asset["id"]})["path"])
        pages = PdfReader(hosted_pdf).pages
        content = " ".join(" ".join(page.extract_text().split()) for page in pages)
        self.assertIn("AI-assisted field narrative", content)
        self.assertIn("Atmosphere and climate", content)
        self.assertIn("Scientific journal", content)
        for prose in paragraphs.values():
            self.assertIn(prose[0], content)
        self.assertNotIn("AI-assisted interpretation", content)
        self.assertNotIn("appendix", content.casefold())
        self.assertTrue(any(len(page.images) for page in pages))
        self.assertEqual(retained["id"], original["id"])
        self.assertEqual(original_pdf.read_bytes(), original_pdf_bytes)
        linked_path = self.archive.dossierFile(scope | {"fileId": art["id"]})["path"]
        self.assertEqual(Path(linked_path).read_bytes(), art_path.read_bytes())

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

    def test_manual_reports_keep_the_original_revision_and_verified_baseline(self):
        from pypdf import PdfReader

        scope = {"bodyId": 100, "reportKind": "survey"}
        draft = self.archive.reportEditor(scope)["draft"]
        self.assertEqual(draft["sections"], [])
        authored = {
            "title": "Day shift notes",
            "sections": [{"title": "", "paragraphs": ["A manually written field note."]}],
        }
        manual = self.archive.saveManualReport(scope | authored)
        [manual_report] = manual["reports"]
        self.assertEqual(manual["savedReportId"], manual_report["id"])
        self.assertEqual(manual_report["provider"], "manual")
        self.assertFalse(manual["baselineAvailable"])
        self.assertNotIn("baseline", self.document(manual_report["files"]))

        initial = self.generate(confirmRegeneration=True)["reports"][0]
        first_doc = self.document(initial["files"])
        with closing(sqlite3.connect(self.source)) as game:
            game.execute("UPDATE FCT_Game SET GameTime = 432000")
            game.commit()
        self.archive.sync({})
        updated_game = self.source.read_bytes()
        later = self.generate("resurvey", confirmRegeneration=True)["reports"][0]
        first_draft = self.archive.reportEditor(scope | {"reportId": initial["id"]})["draft"]
        self.assertEqual(first_draft["sections"][0]["paragraphs"], first_doc["sections"][0]["paragraphs"])
        revised = self.archive.saveManualReport(scope | authored | {"sourceReportId": initial["id"]})
        self.assertEqual(revised["latestReportId"], later["id"])
        revision = next(report for report in revised["reports"] if report["id"] == revised["savedReportId"])
        document = self.document(revision["files"])
        self.assertEqual(document["baseline"], first_doc["baseline"])
        self.assertEqual(document["archiveObservations"], first_doc["archiveObservations"])
        self.assertEqual(document["sourceReportId"], initial["id"])
        self.assertEqual(revision["gameDate"], initial["gameDate"])
        self.assertEqual(self.document(initial["files"]), first_doc)
        asset = next(file for file in revision["files"] if file["kind"] == "pdf")
        result = self.archive.dossierFile({"bodyId": 100, "fileId": asset["id"]})
        text = "\n".join(page.extract_text() for page in PdfReader(result["path"]).pages)
        self.assertIn("Day shift notes", text)
        self.assertIn("A manually written field note.", text)
        self.assertNotIn(first_doc["sections"][0]["paragraphs"][0], text)
        self.assertEqual(self.source.read_bytes(), updated_game)

    def test_imported_pdf_and_legacy_link_both_open_in_the_editor(self):
        from reportlab.pdfgen.canvas import Canvas

        source = self.root / "Observatory notes.pdf"
        pdf = Canvas(str(source))
        pdf.drawString(50, 700, "Keep this paragraph from the original PDF.")
        pdf.save()
        scope = {"bodyId": 100, "reportKind": "survey"}
        existing = self.archive.importDossier({"bodyId": 100, "filePath": str(source), "confirmLink": True})
        legacy = existing["reports"][0]
        legacy_draft = self.archive.reportEditor(scope | {"reportId": legacy["id"]})["draft"]
        self.assertIn("Keep this paragraph", legacy_draft["sections"][0]["paragraphs"][0])

        result = self.archive.importManualReport(scope | {"filePath": str(source)})
        imported = next(report for report in result["reports"] if report["id"] == result["savedReportId"])
        self.assertEqual(imported["kind"], "imported")
        self.assertFalse(result["baselineAvailable"])
        pdf_file = next(file for file in imported["files"] if file["kind"] == "pdf")
        path = self.archive.dossierFile({"bodyId": 100, "fileId": pdf_file["id"]})["path"]
        self.assertEqual(Path(path).read_bytes(), source.read_bytes())
        draft = self.archive.reportEditor(scope | {"reportId": imported["id"]})["draft"]
        self.assertEqual(draft["sections"], legacy_draft["sections"])
        self.assertEqual(self.source.read_bytes(), self.original)


if __name__ == "__main__":
    unittest.main()
