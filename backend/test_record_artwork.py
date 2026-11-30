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
                CREATE TABLE FCT_Star (GameID, SystemID, StarID, ComponentNumber, Luminosity);
                INSERT INTO FCT_Star VALUES (8, 1, 501, 1, 1.0), (8, 3, 502, 1, 2.0);
            """)
        self.original = self.source.read_bytes()
        self.archive = Archive(root / "archive")
        self.archive.setup({"databasePath": str(self.source), "gameId": 8, "raceId": 123})
        [event] = self.archive.events({"category": "research"})["events"]
        self.event = {"targetKind": "event", "targetId": event["id"]}
        self.system = {"targetKind": "system", "targetId": 1}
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
        self.assertIn("documentary-style study", event["prompt"])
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


if __name__ == "__main__":
    unittest.main()
