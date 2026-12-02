"""Sector reports freeze Aurora records and keep simulated governor lore separate."""

from contextlib import closing
import json
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from PIL import Image

import artwork
import search
import sector_reports
import sector_story
import subject_authoring
from source import ArchiveError


class SectorReportTest(unittest.TestCase):
    def setUp(self):
        directory = self.enterContext(TemporaryDirectory())
        self.root = Path(directory)
        self.conn = self.enterContext(closing(sqlite3.connect(":memory:")))
        self.conn.row_factory = sqlite3.Row
        self.request = {"sectorId": 12}
        headquarters = {"name": "Mars Colony", "bodyName": "Mars", "systemName": "Sol", "systemId": 1, "bodyId": 4}
        self.sectors = {
            "12": {"sectorId": 12, "name": "Homeward", "headquarters": headquarters,
                   "currentGovernor": {"commanderId": 11, "name": "Ishan Wells",
                                       "administrationRating": 6, "bonuses": [
                                           {"name": "Mining", "value": 20, "unit": "%", "effectiveValue": 5},
                                       ]},
                   "systemCount": 1, "colonyCount": 1, "inhabitedColonyCount": 1, "populationMillions": 123.25,
                   "coverage": {"membership": True, "colonies": True, "population": True, "governor": True},
                   "roles": [{"label": "Mining", "colonyCount": 1}],
                   "systems": [{"name": "Sol", "systemId": 1}], "colonies": [headquarters], "requirement": 4},
            "13": {"sectorId": 13, "name": "Long Reach"},
        }
        self.record = {
            "settings": {"raceId": 1, "branding": {}},
            "campaign": {"gameId": 7, "gameDate": "2264-02-03", "identity": {"raceTitle": "Solar Union"},
                         "sectorDirectory": {"available": True, "records": self.sectors}},
            "sectorAppointments": {
                "12": {"commanderId": 42, "name": "Asha Martin", "method": "election", "date": "2264-02-03",
                       "narrative": "The sector delegates met under the old transit dome."},
            },
        }

    def create_report(self, request=None):
        scope, document, files = sector_reports.prepare(self.conn, self.record, request or self.request)
        report_id = sector_reports.save(self.conn, scope, document, files)
        self.conn.commit()
        return report_id, document

    def test_reports_preserve_aurora_and_lore_export_scope(self):
        report_id, document = self.create_report()
        sections = {part["title"]: "\n".join(part["paragraphs"]) for part in document["sections"]}
        self.assertIn("Governor in Aurora · Ishan Wells", sections["Aurora sector record"])
        self.assertIn("Recorded surface population · 123.25 million", sections["Aurora sector record"])
        self.assertIn("Mining · 20% (5% at sector level)", sections["Aurora sector record"])
        self.assertNotIn("Asha Martin", sections["Aurora sector record"])
        self.assertIn("Simulated sector governor · Asha Martin", sections["Archive roleplay"])
        self.assertEqual("Sol", sections["Member systems"])
        self.assertEqual("Mars Colony · Sol", sections["Member colonies"])
        scene = document["sections"][-1]
        self.assertEqual(scene["kind"], "fiction")
        self.assertEqual(len(scene["paragraphs"]), 3)
        self.assertIn("Homeward desk at Mars Colony", scene["paragraphs"][0])
        self.assertIn("Ishan Wells", scene["paragraphs"][1])
        self.assertNotIn("Asha Martin", sections["Dramatised reconstruction"])
        manifest = sector_reports.manifest(self.conn, self.record, self.request)
        self.assertEqual(12, manifest["target"]["sectorId"])
        self.assertEqual(report_id, manifest["latestReportId"])
        pdf_id = next(item["id"] for item in manifest["reports"][0]["files"] if item["kind"] == "pdf")
        package = sector_reports.file(self.conn, self.record, self.root, self.request | {"fileId": pdf_id})
        self.assertTrue(Path(package["path"]).read_bytes().startswith(b"%PDF-"))
        with self.assertRaisesRegex(ArchiveError, "Select a file"):
            sector_reports.file(self.conn, self.record, self.root, {"sectorId": 13, "fileId": pdf_id})
        self.record["settings"]["raceId"] = 2
        self.assertEqual([], list(sector_reports.visible_reports(self.conn, self.record)))

    def test_hosted_profile_receives_only_aurora_facts(self):
        scope, label, sector = sector_reports.target(self.conn, self.record, self.request)
        self.assertEqual((7, 1, 12), scope)
        evidence = sector_reports.facts(self.record, label, sector)
        with patch("sector_story._text_response", return_value={"text": "Dated profile.", "model": "test-model"}) as provider:
            part, reply = sector_story.hosted_profile(evidence, sector_story.preset({}), "gpt-5-mini")
        self.assertEqual(["Dated profile."], part["paragraphs"])
        self.assertEqual("test-model", reply["model"])
        brief = provider.call_args.args[0]
        self.assertEqual("Ishan Wells", brief["currentGovernor"]["name"])
        self.assertNotIn("appointment", brief)

    def test_hosted_reconstruction_is_saved_separately_after_one_request(self):
        story = ["The governor found the crews together at the berth.",
                 "The ship would leave either way, so they moved the part themselves.",
                 "The receiving clerk stayed late to meet them."]
        response = {"text": json.dumps({"account": ["Mars Colony is the sector headquarters."],
                                        "reconstruction": story}), "model": "test-model"}
        with patch("dossier.provider_model", return_value="test-model"), \
                patch("sector_story._text_response", return_value=response) as provider:
            _, document = self.create_report(self.request | {"provider": "openai"})
        provider.assert_called_once()
        scene = document["sections"][-1]
        self.assertEqual(scene["paragraphs"], story)
        self.assertEqual(scene["kind"], "fiction")
        self.assertEqual(document["provenance"]["fiction"]["method"], "openai")
        self.assertEqual(document["sections"][0]["paragraphs"], ["Mars Colony is the sector headquarters."])

    def test_artwork_and_manual_revision_reuse_frozen_scope(self):
        report_id, _document = self.create_report()
        self.sectors["12"]["name"] = "New Homeward"
        request = {"targetKind": "sector", "targetId": 12, "sourceReportId": report_id, "theme": "frontier"}
        album = artwork.manifest(self.conn, self.record, request)
        self.assertEqual("New Homeward", album["title"])
        result = artwork.prompt(self.conn, self.record, request)
        self.assertIn("Homeward", result["prompt"])
        self.assertIn("Frontier", result["prompt"])
        self.assertNotIn("New Homeward", result["prompt"])
        with self.assertRaises(ArchiveError):
            artwork.prompt(self.conn, self.record, request | {"targetId": 13})
        with self.assertRaises(ArchiveError):
            artwork.prompt(self.conn, self.record, request | {"targetId": "12"})

        path = self.root / "headquarters.png"
        Image.new("RGB", (16, 16), "cyan").save(path)
        identity, asset = artwork.prepare_import(self.conn, self.record, request | {"filePath": str(path)})
        self.assertEqual((7, 1, "sector", "12"), identity)
        artwork.save(self.conn, identity, asset)
        self.conn.commit()
        self.assertEqual(asset["id"], sector_reports.manifest(self.conn, self.record, self.request)["artwork"][0]["id"])
        _, illustrated = self.create_report(self.request | {
            "artworkId": asset["id"], "sourceReportId": report_id, "confirmRegeneration": True,
        })
        self.assertEqual("Homeward", illustrated["sectorName"])
        self.assertEqual(asset["id"], illustrated["artworkId"])
        self.sectors.clear()
        self.assertFalse(sector_reports.manifest(self.conn, self.record, self.request)["canGenerate"])

        fields = {"title": "Council Register", "sections": [
            {"title": "Notes", "kind": "account", "paragraphs": ["A register of council proceedings."]},
        ]}
        module, scope, document, files = subject_authoring.prepare(
            self.conn, self.record, self.request | {"reportKind": "sector", "sourceReportId": report_id}, fields=fields,
        )
        manual_id = module.save(self.conn, scope, document, files)
        self.assertEqual("manual", document["provider"])
        self.assertEqual(12, document["targetId"])
        self.assertEqual(report_id, document["authoredFromReportId"])
        self.assertEqual("Homeward", document["evidence"]["name"])
        actions = [candidate.action for _group, candidate in search.record_report_candidates(self.conn, self.record)]
        self.assertIn({"kind": "sector-report", "sectorId": 12, "reportId": manual_id}, actions)

    def test_artwork_only_subject_reopens_after_sector_leaves_snapshot(self):
        path = self.root / "headquarters.png"
        Image.new("RGB", (16, 16), "cyan").save(path)
        request = {"targetKind": "sector", "targetId": 12, "filePath": str(path)}
        identity, asset = artwork.prepare_import(self.conn, self.record, request)
        artwork.save(self.conn, identity, asset)
        self.conn.commit()
        del self.sectors["12"]
        album = artwork.manifest(self.conn, self.record, request)
        self.assertEqual("Homeward", album["title"])
        self.assertEqual("Sol", album["systemName"])
        self.assertFalse(album["canPrepareArtwork"])
