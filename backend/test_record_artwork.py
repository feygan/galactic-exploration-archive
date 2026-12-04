"""Verify append-only artwork, scope and the hosted generation boundary."""

from contextlib import closing
from io import BytesIO
import json
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from archive import Archive
from event_artwork import prepared_prompt
from source import ArchiveError
from test_archive import make_game_file


class RecordArtworkTest(unittest.TestCase):
    def setUp(self):
        try:
            from PIL import Image
        except ImportError:
            self.skipTest("Artwork runtime dependency unavailable")

        temporary = TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        root = Path(temporary.name)
        self.source = root / "source.db"
        make_game_file(self.source)
        with closing(sqlite3.connect(self.source)) as game:
            game.executescript("""
                CREATE TABLE DIM_StellarType (StellarTypeID, SpectralClass, SpectralNumber, SizeText, Temperature);
                INSERT INTO DIM_StellarType VALUES (4, 'G', 2, 'V', 5770), (5, 'M', 6, 'V', 2980), (6, 'K', 5, 'V', 4400);
                CREATE TABLE FCT_Star (GameID, SystemID, StarID, ComponentNumber, OrbitingComponent, StarTypeID, Luminosity);
                INSERT INTO FCT_Star VALUES (8, 1, 501, 1, NULL, 4, 1.0), (8, 1, 503, 2, 1, 5, 0.01), (8, 3, 502, 1, NULL, 6, 2.0);
                ALTER TABLE FCT_SystemBody ADD COLUMN StarID INTEGER;
                UPDATE FCT_SystemBody SET StarID = 501 WHERE SystemID = 1;
            """)
        self.original = self.source.read_bytes()
        self.archive = Archive(root / "archive")
        self.archive.setup({"databasePath": str(self.source), "gameId": 8, "raceId": 123})
        [event] = self.archive.events({"category": "research"})["events"]
        self.event = {"targetKind": "event", "targetId": event["id"]}
        self.system = {"targetKind": "system", "targetId": 1}
        self.star = {"targetKind": "star", "targetId": 503}
        self.art = root / "illustration.png"
        image = BytesIO()
        Image.new("RGB", (8, 4), "#2a5872").save(image, format="PNG")
        self.art.write_bytes(image.getvalue())

    def test_prepared_prompts_use_only_visible_record_context(self):
        system = self.archive.recordArtworkPrompt(self.system)
        self.assertIn('"system": "Home"', system["prompt"])
        self.assertIn('"name": "Star A"', system["prompt"])
        event = self.archive.recordArtworkPrompt(self.event | {"style": "documentary-study"})
        self.assertIn('"category": "research"', event["prompt"])
        self.assertIn("Photorealistic cinematic image", event["prompt"])
        self.assertNotIn(str(self.source), event["prompt"])
        with self.assertRaises(ArchiveError) as hidden:
            self.archive.recordArtworkPrompt(self.system | {"targetId": 3})
        self.assertEqual(hidden.exception.code, "selection_invalid")
        with self.assertRaises(ArchiveError) as invalid_style:
            self.archive.recordArtworkPrompt(self.system | {"style": "documentary-study"})
        self.assertEqual(invalid_style.exception.code, "input_invalid")

    def test_import_scopes_images_and_preserves_local_source(self):
        with patch("ai_provider.generate_artwork") as provider:
            album = self.archive.importRecordArtwork(self.event | {"filePath": str(self.art), "prompt": "My caption"})
            provider.assert_not_called()
        [image] = album["artwork"]
        self.assertEqual(image["settings"], {"method": "imported", "width": 8, "height": 4})
        self.assertEqual(image["prompt"], "My caption")
        file_id = {"fileId": image["id"]}
        file = self.archive.recordArtworkFile(self.event | file_id)
        self.assertEqual(Path(file["path"]).read_bytes(), self.art.read_bytes())
        self.assertEqual(self.archive.recordArtwork(self.system)["artwork"], [])
        with self.assertRaises(ArchiveError) as cross_record:
            self.archive.recordArtworkFile(self.system | file_id)
        self.assertEqual(cross_record.exception.code, "file_unavailable")
        self.assertEqual(self.archive.eventReport({"eventId": self.event["targetId"]})["artwork"], [image])
        self.assertEqual(self.source.read_bytes(), self.original)

    def test_event_artwork_presets_reach_generation_and_are_saved(self):
        gallery = self.archive.recordArtwork(self.event)
        self.assertEqual(gallery["defaultTheme"], "as-recorded")
        self.assertEqual(gallery["defaultStyle"], "historical-reconstruction")
        self.assertEqual(gallery["defaultVisualStyle"], "archive-realism")
        visual_options = {option["id"] for option in gallery["visualStyles"]}
        self.assertGreaterEqual(len(visual_options), 20)
        self.assertTrue({"star-trek", "star-wars", "the-expanse", "babylon-5", "stargate"} <= visual_options)
        self.assertNotIn("visualStyles", self.archive.recordArtwork(self.star))
        self.assertIn("working-industry", {option["id"] for option in gallery["themes"]})
        self.assertNotIn("ink-and-wash", {option["id"] for option in gallery["styles"]})
        self.assertEqual(gallery["legacyArtworkTypeLabels"]["ink-and-wash"], "Ink and wash")
        request = self.event | {"style": "photojournalism", "theme": "working-industry", "visualStyle": "star-wars"}
        prepared = self.archive.recordArtworkPrompt(request)
        self.assertEqual(prepared["visualStyle"], "star-wars")
        self.assertIn("Photorealistic cinematic image", prepared["prompt"])
        self.assertIn("Visual style: Star Wars", prepared["prompt"])
        self.assertIn("practical equipment, physical wear", prepared["prompt"])
        self.assertIn("original campaign characters", prepared["prompt"])
        self.assertIn("working surfaces", prepared["prompt"])
        self.assertIn('"category": "research"', prepared["prompt"])
        alternative = self.archive.recordArtworkPrompt(request | {"visualStyle": "star-trek"})
        self.assertIn("Visual style: Star Trek", alternative["prompt"])
        self.assertEqual(alternative["style"], prepared["style"])
        self.assertEqual(alternative["theme"], prepared["theme"])
        with self.assertRaises(ArchiveError) as wrong_franchise:
            self.archive.recordArtworkPrompt(request | {"visualStyle": "oil-painting"})
        self.assertEqual(wrong_franchise.exception.code, "input_invalid")
        legacy = self.archive.recordArtworkPrompt(request | {"style": "ink-and-wash"})
        self.assertEqual(legacy["style"], gallery["legacyArtworkTypes"]["ink-and-wash"])
        self.assertIn("Photorealistic cinematic image", legacy["prompt"])
        provider_response = {"image_bytes": self.art.read_bytes(), "provider": "openai", "model": "test-image"}
        with patch("dossier.provider_model", return_value="test-image"), \
                patch("ai_provider.generate_artwork", return_value=provider_response) as provider:
            with self.assertRaises(ArchiveError) as other_subject_theme:
                self.archive.generateRecordArtwork(request | {"theme": "frontier-western", "prompt": prepared["prompt"]})
            self.assertEqual(other_subject_theme.exception.code, "input_invalid")
            provider.assert_not_called()
            [item] = self.archive.generateRecordArtwork(request | {"prompt": prepared["prompt"]})["artwork"]
            self.assertEqual(provider.call_args.args[0], prepared["prompt"])
            edited, _earlier = self.archive.generateRecordArtwork(request | {
                "prompt": "Frame the lab door from a low angle.", "confirmRegeneration": True,
            })["artwork"]
            self.assertIn(prepared["prompt"], provider.call_args.args[0])
            self.assertIn("photographic treatment", provider.call_args.args[0])
            self.assertIn("Frame the lab door from a low angle.", provider.call_args.args[0])
        self.assertEqual(item["settings"]["themeLabel"], "Working industry")
        self.assertEqual(item["settings"]["styleLabel"], "Photojournalism")
        self.assertEqual((item["settings"]["visualStyle"], item["settings"]["visualStyleLabel"]), ("star-wars", "Star Wars"))
        self.assertEqual(self.archive.recordArtwork(self.event)["artwork"], [edited, item])

    def test_event_report_binds_the_selected_event_image(self):
        album = self.archive.importRecordArtwork(self.event | {"filePath": str(self.art)})
        image_id = album["artwork"][0]["id"]
        event_id = self.event["targetId"]
        with patch("event_reports.render_event_pdf", return_value=b"%PDF-fixture") as render:
            result = self.archive.generateEventReport({"eventId": event_id, "artworkId": image_id})
        self.assertEqual(render.call_args.kwargs["artwork"], self.art.read_bytes())
        export = next(file for file in result["reports"][0]["files"] if file["kind"] == "json")
        path = self.archive.eventReportFile({"eventId": event_id, "fileId": export["id"]})["path"]
        self.assertEqual(json.loads(Path(path).read_text(encoding="utf-8"))["artworkId"], image_id)

    def test_event_prompt_and_illustrated_revision_use_the_selected_version(self):
        event_id = self.event["targetId"]
        key = {"eventId": event_id}
        narrative = {"account": ["The milestone closed one line of enquiry."], "model": "test-narrative"}
        first_scene = "An analyst turned a brass dial beside the sample drawer."
        second_scene = "The doorway framed a crowded waiting room."
        with patch("dossier.provider_model", return_value="test-narrative"), patch(
            "event_reports.generate_event_narrative",
            side_effect=[narrative | {"vignette": scene} for scene in (first_scene, second_scene)],
        ), patch("event_reports.render_event_pdf", return_value=b"%PDF-fixture"):
            [first] = self.archive.generateEventReport(key | {"provider": "openai"})["reports"]
            second, _first = self.archive.generateEventReport(key | {
                "provider": "openai", "confirmRegeneration": True,
            })["reports"]
            discovery = self.archive.events({"category": "discovery"})["events"][0]
            [unrelated] = self.archive.generateEventReport({"eventId": discovery["id"]})["reports"]

        request = self.event | {"sourceReportId": first["id"]}
        self.assertEqual(self.archive.recordArtwork(self.event)["sourceReport"]["id"], second["id"])
        self.assertEqual(self.archive.recordArtwork(request)["sourceReport"]["id"], first["id"])
        prepared = self.archive.recordArtworkPrompt(request)["prompt"]
        self.assertIn(first_scene, prepared)
        self.assertNotIn(second_scene, prepared)
        self.assertNotIn(first_scene, self.archive.recordArtworkPrompt(self.event)["prompt"])
        self.assertNotIn(first_scene, self.archive.recordArtworkPrompt(request | {"style": "documentary-study"})["prompt"])
        with self.assertRaises(ArchiveError) as wrong_report:
            self.archive.recordArtworkPrompt(self.event | {"sourceReportId": unrelated["id"]})
        self.assertEqual(wrong_report.exception.code, "report_unavailable")

        provider_response = {"image_bytes": self.art.read_bytes(), "provider": "openai", "model": "test-image"}
        direction = "Show a warmly lit instrument and a quiet workspace."
        with patch("dossier.provider_model", return_value="test-image"), patch("ai_provider.generate_artwork", return_value=provider_response) as provider:
            [image] = self.archive.generateRecordArtwork(request | {"prompt": direction})["artwork"]
            self.assertIn(prepared, provider.call_args.args[0])
            self.assertIn(direction, provider.call_args.args[0])
            self.assertEqual(image["settings"]["sourceReportId"], first["id"])
            self.assertEqual(image["prompt"], direction)
            record_art, _photo = self.archive.generateRecordArtwork(self.event | {
                "prompt": direction, "confirmRegeneration": True,
            })["artwork"]
            self.assertNotIn("sourceReportId", record_art["settings"])
            self.assertNotIn(first_scene, provider.call_args.args[0])

        def document(report):
            registration = next(file["id"] for file in report["files"] if file["kind"] == "json")
            path = self.archive.eventReportFile(key | {"fileId": registration})["path"]
            return json.loads(Path(path).read_text(encoding="utf-8"))

        with patch("event_reports.generate_event_narrative") as text_provider, patch(
            "event_reports.render_event_pdf", return_value=b"%PDF-illustrated",
        ) as render:
            illustrated, *_history = self.archive.generateEventReport(key | {
                "sourceReportId": first["id"], "artworkId": image["id"], "confirmRegeneration": True,
            })["reports"]
            text_provider.assert_not_called()
            self.assertEqual(render.call_args.kwargs["artwork"], self.art.read_bytes())
        new_document, old_document = document(illustrated), document(first)
        self.assertEqual(new_document["sections"], old_document["sections"])
        self.assertEqual(new_document["briefing"], old_document["briefing"])
        self.assertEqual(new_document["artworkSourceReportId"], first["id"])
        self.assertEqual(new_document["artworkId"], image["id"])
        self.assertNotIn("artworkId", old_document)

    def test_artwork_targets_the_actual_subject_and_outcome(self):
        event = {"id": "fixture", "gameDate": "2254-04-25", "provenance": "aurora-log"}
        research = event | {"kind": "research", "title": "Research completed", "systemName": "Sol", "evidence": {
            "source": "save-log", "researchProject": "Genome Sequence Research", "researchSite": "Earth",
            "researchLead": "Ada Reed", "locationLabel": "Earth, Sol",
        }}
        death = event | {"kind": "commander-health", "title": "Commander health event", "evidence": {
            "source": "save-log", "healthObservation": "died of natural causes", "healthOutcome": "death",
            "commanderName": "Scientist Ellis Vale", "personnelAssignmentStatus": "unassigned",
        }}
        mine = event | {"kind": "mineral-exhaustion", "title": "All mineral deposits exhausted", "evidence": {
            "source": "save-log", "bodyName": "Lalande 21185 II", "mineral": "Neutronium", "allDepositsExhausted": True,
        }}
        for record, details in ((research, ("Genome Sequence Research", "Earth, Sol", "sequence-analysis")),
                                (death, ("died of natural causes", "records a death", "Exclude invented symptoms")),
                                (mine, ("Lalande 21185 II", "Neutronium", "spent working face"))):
            with self.subTest(kind=record["kind"]):
                prompt = prepared_prompt(record, "historical-reconstruction")
                for detail in details:
                    self.assertIn(detail, prompt)
                self.assertIn("without archive UI, page layout, panels", prompt)
                self.assertLessEqual(len(prompt), 4000)

    def test_selected_accident_report_illustrates_the_incident_and_keeps_the_legacy_epilogue_out(self):
        with closing(sqlite3.connect(self.source)) as game:
            game.execute("INSERT INTO DIM_EventType VALUES (99, 'Commander Health')")
            game.execute("INSERT INTO FCT_GameLog VALUES (8,123,0,250000,2,99,?,0,0)", (
                "Scientist Iona Vale has been killed in an accident. Assignment prior to death: Research Project: Survey Optics",
            ))
            game.commit()
        self.archive.sync({})
        event_id = self.archive.events({"category": "commander-health"})["events"][0]["id"]
        incident = "The stair tread broke under Iona Vale. Her companion called for help from the landing."
        epilogue = "That evening the companion opened the accounts ledger at a desk."
        account = "The research team lost its optics specialist."
        report = self.archive.saveManualReport({
            "eventId": event_id, "reportKind": "event", "title": "The stairway accident",
            "sections": [{"title": "Dispatch", "kind": "account", "paragraphs": [account]},
                         {"title": "Dramatised reconstruction", "kind": "fiction", "paragraphs": [incident, epilogue]}],
        })["reports"][0]
        request = {"targetKind": "event", "targetId": event_id, "sourceReportId": report["id"],
                   "style": "historical-reconstruction", "visualStyle": "the-expanse"}
        prompt = self.archive.recordArtworkPrompt(request)["prompt"]
        self.assertIn(incident, prompt)
        self.assertIn("Scientist Iona Vale is the person who died", prompt)
        self.assertNotIn("aftermath or remembrance", prompt)
        self.assertNotIn(epilogue, prompt)
        self.assertNotIn(account, prompt)
        provider_response = {"image_bytes": self.art.read_bytes(), "provider": "openai", "model": "test-image"}
        with patch("dossier.provider_model", return_value="test-image"), \
                patch("ai_provider.generate_artwork", return_value=provider_response) as provider:
            self.archive.generateRecordArtwork(request | {"prompt": prompt})
            self.assertEqual(provider.call_args.args[0], prompt)
        editorial = self.archive.recordArtworkPrompt(request | {"style": "editorial-illustration"})["prompt"]
        documentary = self.archive.recordArtworkPrompt(request | {"style": "documentary-study"})["prompt"]
        self.assertIn(account, editorial)
        for other in (editorial, documentary):
            self.assertNotIn(incident, other)
            self.assertNotIn(epilogue, other)

    def test_legacy_death_scene_can_follow_setup_or_be_entirely_absent(self):
        event = {"id": "health-fixture", "kind": "commander-health", "title": "Commander health event",
                 "provenance": "save-log", "gameDate": "2254-04-25", "evidence": {
                     "source": "save-log", "commanderName": "Rae",
                     "healthObservation": "been killed in an accident", "healthOutcome": "death"}}
        lead = "The research team finished breakfast early and set off for the lab."
        incident = "A catwalk buckled under Rae and sent her into the pit. A colleague called for a medic."
        aftermath = "At the memorial the team fell silent as the supervisor read out a letter."
        def revision(*scenes):
            return {"document": {"sections": [
                {"kind": "account", "paragraphs": ["Colleagues will need to review the outstanding work."]},
                {"kind": "fiction", "paragraphs": list(scenes)},
            ]}}

        prompt = prepared_prompt(event, "historical-reconstruction", revision(lead, incident, aftermath))
        self.assertIn(incident, prompt)
        self.assertNotIn(lead, prompt)
        self.assertNotIn(aftermath, prompt)
        for scenes in ((aftermath,), (lead, aftermath)):
            report = revision(*scenes)
            prompt = prepared_prompt(event, "historical-reconstruction", report)
            self.assertNotIn("Fictional scene:", prompt)
            self.assertNotIn("outstanding work", prompt)
            self.assertIn("Keep Rae as the subject", prompt)
            alternate = prepared_prompt(event, "aftermath-study", report)
            self.assertIn("immediate physical aftermath", alternate)
            self.assertNotIn("portrait study", alternate)

    def test_generation_requires_approval_and_keeps_original_image(self):
        original = self.archive.importRecordArtwork(self.system | {"filePath": str(self.art)})["artwork"][0]
        options = self.system | {
            "style": "orbital-observatory", "prompt": "An explicitly edited prompt", "quality": "auto",
            "previousArtworkId": original["id"],
        }
        with patch("dossier.provider_model", return_value="test-image"), patch("ai_provider.generate_artwork") as provider:
            with self.assertRaises(ArchiveError) as denied:
                self.archive.generateRecordArtwork(options)
            self.assertEqual(denied.exception.code, "regeneration_confirmation_required")
            provider.assert_not_called()
            provider.return_value = {
                "image_bytes": self.art.read_bytes(), "provider": "openai", "model": "test-image",
                "request_id": "req_fixture", "quality": "medium",
            }
            changed = self.archive.generateRecordArtwork(options | {"confirmRegeneration": True})
            provider.assert_called_once_with(options["prompt"], model="test-image", size="1536x1024", quality="auto")
        latest, older = changed["artwork"]
        self.assertEqual(older, original)
        self.assertEqual(latest["prompt"], options["prompt"])
        self.assertEqual(latest["model"], "test-image")
        self.assertEqual(latest["settings"]["previousArtworkId"], original["id"])
        self.assertEqual(latest["settings"]["requestId"], "req_fixture")
        self.assertEqual(latest["settings"]["requestedQuality"], "auto")
        self.assertEqual(latest["settings"]["quality"], "medium")
        with self.assertRaises(ArchiveError) as cross_record:
            self.archive.generateEventReport({"eventId": self.event["targetId"], "artworkId": latest["id"]})
        self.assertEqual(cross_record.exception.code, "file_unavailable")

    def test_star_generation_uses_scoped_facts_with_a_custom_visual_direction(self):
        album = self.archive.recordArtwork(self.star)
        self.assertEqual((album["systemId"], album["starId"], album["starName"]), (1, 503, "Star B"))
        prepared = self.archive.recordArtworkPrompt(self.star | {"style": "photosphere-study"})["prompt"]
        self.assertIn('"spectralType": "M6V"', prepared)
        self.assertIn('"effectiveTemperatureK": 2980', prepared)
        self.assertIn('"parentStarName": "Star A"', prepared)
        self.assertNotIn("K5V", prepared)
        self.assertNotIn(str(self.source), prepared)
        other = self.archive.importRecordArtwork(self.star | {"targetId": 501, "filePath": str(self.art)})["artwork"][0]
        request = self.star | {"style": "photosphere-study", "prompt": "A narrow crimson limb in very dark space."}
        with patch("dossier.provider_model", return_value="fixture-imager"), patch("ai_provider.generate_artwork") as provider:
            with self.assertRaises(ArchiveError) as hidden:
                self.archive.generateRecordArtwork(request | {"targetId": 502})
            self.assertEqual(hidden.exception.code, "selection_invalid")
            with self.assertRaises(ArchiveError) as cross_star:
                self.archive.generateRecordArtwork(request | {"previousArtworkId": other["id"]})
            self.assertEqual(cross_star.exception.code, "file_unavailable")
            provider.assert_not_called()
            provider.return_value = {"image_bytes": self.art.read_bytes(), "provider": "openai", "model": "fixture-imager"}
            [result] = self.archive.generateRecordArtwork(request)["artwork"]
            self.assertIn(prepared, provider.call_args.args[0])
            self.assertIn(request["prompt"], provider.call_args.args[0])
        self.assertEqual(result["prompt"], request["prompt"])
        self.assertEqual(result["settings"]["style"], "photosphere-study")
        self.assertEqual(self.archive.recordArtwork(self.system)["artwork"], [])
        self.assertEqual(self.source.read_bytes(), self.original)

    def test_selected_stellar_report_drives_the_frame_from_its_frozen_evidence(self):
        report = self.archive.generateStellarReport({"systemId": 1, "starId": 503})["reports"][0]
        request = self.star | {"sourceReportId": report["id"], "style": "photosphere-study"}
        before = self.archive.recordArtworkPrompt(request)["prompt"]
        self.assertIn("Fictional scene:", before)
        self.assertIn("one visible turning point", before)
        self.assertIn(report["gameDate"], before)
        self.assertIn('"effectiveTemperatureK": 2980', before)
        with closing(sqlite3.connect(self.source)) as game:
            game.executescript("""
                UPDATE FCT_Game SET GameTime = 345600;
                UPDATE DIM_StellarType SET Temperature = 3100 WHERE StellarTypeID = 5;
            """)
        updated = self.source.read_bytes()
        self.archive.sync({})
        self.assertEqual(before, self.archive.recordArtworkPrompt(request)["prompt"])
        self.assertIn('"effectiveTemperatureK": 3100', self.archive.recordArtworkPrompt(self.star)["prompt"])
        self.assertEqual(self.archive.recordArtwork(request)["sourceReport"]["id"], report["id"])
        with self.assertRaises(ArchiveError) as cross_target:
            self.archive.recordArtworkPrompt(request | {"targetId": 501})
        self.assertEqual(cross_target.exception.code, "report_unavailable")
        with patch("dossier.provider_model", return_value="test-image"), patch("ai_provider.generate_artwork") as provider:
            provider.return_value = {"image_bytes": self.art.read_bytes(), "provider": "openai", "model": "test-image"}
            [image] = self.archive.generateRecordArtwork(request | {"prompt": before})["artwork"]
            self.assertEqual(before, provider.call_args.args[0])
            self.assertEqual(image["settings"]["sourceReportId"], report["id"])
        self.assertEqual(updated, self.source.read_bytes())

    def test_star_report_uses_only_its_own_artwork_and_deletion_preserves_the_album(self):
        try:
            from pypdf import PdfReader
        except ImportError:
            self.skipTest("PDF runtime dependencies unavailable")

        [image] = self.archive.importRecordArtwork(self.star | {"filePath": str(self.art)})["artwork"]
        [system_image] = self.archive.importRecordArtwork(self.system | {"filePath": str(self.art)})["artwork"]
        target = {"systemId": 1, "starId": self.star["targetId"]}
        self.assertEqual(self.archive.stellarReport(target)["artwork"], [image])
        with self.assertRaises(ArchiveError) as wrong_artwork:
            self.archive.generateStellarReport(target | {"artworkId": system_image["id"]})
        self.assertEqual(wrong_artwork.exception.code, "file_unavailable")
        with self.assertRaises(ArchiveError) as wrong_star:
            self.archive.recordArtworkFile(self.star | {"targetId": 501, "fileId": image["id"]})
        self.assertEqual(wrong_star.exception.code, "file_unavailable")
        artwork_file = self.archive.recordArtworkFile(self.star | {"fileId": image["id"]})
        self.assertEqual(Path(artwork_file["path"]).read_bytes(), self.art.read_bytes())
        [report] = self.archive.generateStellarReport(target | {"artworkId": image["id"]})["reports"]
        for item in report["files"]:
            exported = Path(self.archive.stellarReportFile(target | {"fileId": item["id"]})["path"])
            if item["kind"] == "json":
                self.assertEqual(json.loads(exported.read_text(encoding="utf-8"))["artworkId"], image["id"])
            else:
                pdf = PdfReader(exported)
                self.assertTrue(any(len(page.images) for page in pdf.pages))
                self.assertIn("Star artwork", " ".join(page.extract_text() for page in pdf.pages))
        self.archive.deleteStellarReport(target | {"reportId": report["id"], "confirmDeletion": True})
        self.assertEqual(self.archive.recordArtwork(self.star)["artwork"], [image])
        self.assertEqual(self.archive.recordArtwork(self.system)["artwork"], [system_image])
        self.assertEqual(self.source.read_bytes(), self.original)

    def test_record_artwork_rename_and_delete_respect_each_album(self):
        images = [self.archive.importRecordArtwork(scope | {"filePath": str(self.art), "prompt": "Original scene"})["artwork"][0]
                  for scope in (self.system, self.star, self.event)]
        for index, scope in enumerate((self.system, self.star, self.event)):
            with self.subTest(scope=scope):
                original = images[index]
                request = scope | {"fileId": original["id"]}
                old_file = self.archive.recordArtworkFile(request)
                asset_request = request | {"title": "  An evening: on the frontier.PNG  "}
                [renamed] = self.archive.renameRecordArtwork(asset_request)["artwork"]
                self.assertEqual(renamed, original | {"title": "An evening: on the frontier", "name": "An evening_ on the frontier.png"})
                self.assertEqual(self.archive.recordArtworkFile(request), old_file | {"name": renamed["name"]})
                self.assertEqual(Path(old_file["path"]).read_bytes(), self.art.read_bytes())
                with self.assertRaises(ArchiveError) as unconfirmed:
                    self.archive.deleteRecordArtwork(request | {"confirm": 1})
                self.assertEqual(unconfirmed.exception.code, "deletion_confirmation_required")
                other = images[(index + 1) % len(images)]
                with self.assertRaises(ArchiveError) as cross_record:
                    self.archive.renameRecordArtwork(asset_request | {"fileId": other["id"]})
                self.assertEqual(cross_record.exception.code, "file_unavailable")
                with self.assertRaises(ArchiveError) as cross_record:
                    self.archive.deleteRecordArtwork(scope | {"fileId": other["id"], "confirm": True})
                self.assertEqual(cross_record.exception.code, "file_unavailable")
                removed = self.archive.deleteRecordArtwork(request | {"confirm": True})
                self.assertEqual(removed["artwork"], [])
                self.assertEqual(removed["removedFileIds"], [original["id"]])
                self.assertFalse(Path(old_file["path"]).exists())
                with self.assertRaises(ArchiveError) as unavailable:
                    self.archive.recordArtworkFile(request)
                self.assertEqual(unavailable.exception.code, "file_unavailable")
        self.assertEqual(self.source.read_bytes(), self.original)

    def test_body_artwork_edits_leave_report_exports_and_user_import_intact(self):
        try:
            from pypdf import PdfReader
        except ImportError:
            self.skipTest("PDF runtime dependencies unavailable")

        scope = {"bodyId": 100}
        [image] = self.archive.importArtwork(scope | {"filePath": str(self.art)})["artwork"]
        request = scope | {"fileId": image["id"]}
        [report] = self.archive.generateDossier(scope | {"artworkId": image["id"]})["reports"]
        exports = {
            item["kind"]: Path(self.archive.dossierFile(scope | {"fileId": item["id"]})["path"])
            for item in report["files"]
        }
        originals = {kind: path.read_bytes() for kind, path in exports.items()}
        self.assertTrue(any(len(page.images) for page in PdfReader(exports["pdf"]).pages))
        with self.assertRaises(ArchiveError) as empty_title:
            self.archive.renameArtwork(request | {"title": " "})
        self.assertEqual(empty_title.exception.code, "input_invalid")
        with self.assertRaises(ArchiveError) as wrong_body:
            self.archive.renameArtwork(request | {"bodyId": 101, "title": "Wrong body"})
        self.assertEqual(wrong_body.exception.code, "file_unavailable")
        with self.assertRaises(ArchiveError) as wrong_kind:
            self.archive.deleteArtwork(scope | {"fileId": report["files"][0]["id"], "confirm": True})
        self.assertEqual(wrong_kind.exception.code, "file_unavailable")

        [renamed] = self.archive.renameArtwork(request | {"title": "Moonrise / The night edge"})["artwork"]
        self.assertEqual(renamed["title"], "Moonrise / The night edge")
        materialized = self.archive.dossierFile(request)
        self.assertEqual(materialized["name"], "Moonrise _ The night edge.png")
        self.assertEqual(Path(materialized["path"]).read_bytes(), self.art.read_bytes())
        backup = self.archive.backupCreate({})
        selector = {"backupId": backup["id"]}
        inspected = self.archive.backupInspect(selector)
        self.assertEqual(self.archive.deleteArtwork(request | {"confirm": True})["artwork"], [])
        self.assertFalse(Path(materialized["path"]).exists())
        self.assertEqual(self.archive.dossier(scope)["reports"], [report])
        for kind, path in exports.items():
            self.assertEqual(path.read_bytes(), originals[kind])
        with self.assertRaises(ArchiveError) as deleted:
            self.archive.generateDossier(scope | {"artworkId": image["id"], "mode": "resurvey", "confirmRegeneration": True})
        self.assertEqual(deleted.exception.code, "file_unavailable")
        self.archive.backupRestore(selector | {"expectedSha256": inspected["sha256"], "confirmRestore": True})
        self.assertEqual(self.archive.dossier(scope)["artwork"], [renamed])
        self.assertEqual(Path(self.archive.dossierFile(request)["path"]).read_bytes(), self.art.read_bytes())
        self.assertTrue(self.art.is_file())
        self.assertEqual(self.source.read_bytes(), self.original)


if __name__ == "__main__":
    unittest.main()
