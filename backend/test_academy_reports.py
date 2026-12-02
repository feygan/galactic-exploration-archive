"""Academy report and artwork revisions share a scoped archive subject."""

from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory
import sqlite3
import unittest

import academy_reports
import artwork
import search
import subject_authoring
from source import ArchiveError


class AcademyReportTest(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.conn = self.enterContext(closing(sqlite3.connect(":memory:")))
        self.conn.row_factory = sqlite3.Row
        self.record = {
            "settings": {"raceId": 1, "branding": {}, "academyProfiles": {
                "12": {"name": "Olympus Institute", "academyType": "science", "factors": {}, "appointment": {
                    "commanderId": 42, "name": "Asha Martin", "academyType": "science",
                    "previousAssignment": "Research: Orbital ecology", "date": "2264-02-03",
                    "narrative": "At dawn, the science council handed Martin the keys to the observatory.",
                }},
            }},
            "campaign": {"gameId": 7, "gameDate": "2264-02-03", "identity": {"raceTitle": "Solar Union"},
                         "academyDirectory": {"version": 1, "available": True, "records": {
                             "12": {"colonyId": 12, "colonyName": "Mars Colony", "bodyId": 4, "bodyName": "Mars",
                                    "systemId": 1, "systemName": "Sol", "installationCount": 2,
                                    "scienceRequirement": 10, "auroraName": "Mars Academy",
                                    "auroraCommandant": {"commanderId": 51, "name": "Ishan Wells"}},
                             "13": {"colonyId": 13, "colonyName": "Europa Colony", "bodyId": 21,
                                    "bodyName": "Europa", "systemId": 1, "systemName": "Sol",
                                    "installationCount": 1, "scienceRequirement": 5, "auroraCommandant": None},
                         }}},
        }
        self.request = {"academyId": "12"}

    def create_report(self):
        scope, document, files = academy_reports.prepare(self.conn, self.record, self.request)
        report_id = academy_reports.save(self.conn, scope, document, files)
        self.conn.commit()
        return report_id, document

    def test_report_keeps_aurora_posting_separate_from_roleplay(self):
        report_id, document = self.create_report()
        self.assertEqual("Olympus Institute", document["academyName"])
        sections = {part["title"]: "\n".join(part["paragraphs"]) for part in document["sections"]}
        self.assertIn("Commandant in Aurora · Ishan Wells", sections["Aurora record"])
        self.assertNotIn("Asha Martin", sections["Aurora record"])
        self.assertIn("Simulated commandant · Asha Martin", sections["Archive roleplay"])
        self.assertIn("keys to the observatory", sections["Archive roleplay"])
        scene = document["sections"][-1]
        self.assertEqual(scene["kind"], "fiction")
        self.assertEqual(len(scene["paragraphs"]), 3)
        self.assertIn("Olympus Institute on Mars", scene["paragraphs"][0])
        self.assertIn("Ishan Wells", scene["paragraphs"][1])
        self.assertNotIn("Asha Martin", sections["Dramatised reconstruction"])

        manifest = academy_reports.manifest(self.conn, self.record, self.request)
        report = manifest["reports"][0]
        self.assertEqual(report_id, report["id"])
        pdf_id = next(item["id"] for item in report["files"] if item["kind"] == "pdf")
        package = academy_reports.file(self.conn, self.record, self.root, self.request | {"fileId": pdf_id})
        self.assertTrue(Path(package["path"]).read_bytes().startswith(b"%PDF-"))
        with self.assertRaises(ArchiveError):
            academy_reports.file(self.conn, self.record, self.root, {"academyId": "13", "fileId": pdf_id})
        scopes = [candidate.action for _group, candidate in search.record_report_candidates(self.conn, self.record)]
        self.assertIn({"kind": "academy-report", "academyId": "12", "reportId": report_id}, scopes)

    def test_artwork_prompt_preserves_dossier_snapshot_and_scope(self):
        report_id, _document = self.create_report()
        self.record["settings"]["academyProfiles"]["12"]["name"] = "Current Institute"
        request = {"targetKind": "academy", "targetId": "12", "sourceReportId": report_id, "theme": "frontier"}
        album = artwork.manifest(self.conn, self.record, request)
        self.assertEqual("Current Institute", album["title"])
        result = artwork.prompt(self.conn, self.record, request)
        self.assertIn("Olympus Institute", result["prompt"])
        self.assertIn("Frontier", result["prompt"])
        self.assertNotIn("Current Institute", result["prompt"])
        with self.assertRaises(ArchiveError):
            artwork.prompt(self.conn, self.record, request | {"targetId": "13"})

    def test_manual_revision_reuses_academy_scope(self):
        report_id, _document = self.create_report()
        request = self.request | {"reportKind": "academy", "reportId": report_id}
        self.assertIn("Olympus Institute", subject_authoring.draft(self.conn, self.record, request)["draft"]["title"])
        fields = {"title": "Registrar's Notes", "sections": [{"title": "Training",
                   "kind": "account", "paragraphs": ["A note about the academy."]}]}
        module, scope, document, files = subject_authoring.prepare(
            self.conn, self.record, request | {"sourceReportId": report_id}, fields=fields,
        )
        manual_id = module.save(self.conn, scope, document, files)
        self.assertEqual("manual", document["provider"])
        self.assertEqual("12", document["targetId"])
        self.assertEqual(report_id, document["authoredFromReportId"])
        self.assertNotEqual(report_id, manual_id)
