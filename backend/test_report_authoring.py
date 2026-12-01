"""Report authoring accepts editable prose while retaining original PDF imports."""

from io import BytesIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from pypdf import PdfReader, PdfWriter

from archive import Archive
import report_authoring as authoring
from source import ArchiveError
from test_archive import make_game_file


class ReportAuthoringTest(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.sections = [{
            "title": "Course notes",
            "kind": "account",
            "paragraphs": ["First line <angle> & ampersand\nSecond line.", "A separate paragraph."],
        }]

    def path(self, name, content):
        path = self.root / name
        path.write_bytes(content)
        return str(path)

    def test_draft_projections_and_payload_validation(self):
        self.assertEqual(authoring.editor_draft(default_title="Untitled"),
                         {"draft": {"title": "Untitled", "sections": []}})
        authored = authoring.write_fields({
            "title": "  My   log  ",
            "sections": [self.sections[0] | {"constructId": 4}],
            "gameDate": "untrusted",
        })
        self.assertEqual(authored, {"title": "My log", "sections": self.sections})
        self.assertEqual(authoring.editor_draft(authored, display_title="Renamed")["draft"],
                         {"title": "Renamed", "sections": self.sections})
        survey_part = self.sections[0] | {"kind": "evidence"}
        self.assertEqual(authoring.write_fields({"title": "Resurvey", "sections": [survey_part]})["sections"],
                         [survey_part])
        invalid = (
            self.sections[0] | {"paragraphs": ["\0"]},
            self.sections[0] | {"paragraphs": ["X" * (authoring.MAX_TEXT + 1)]},
            self.sections[0] | {"paragraphs": [""]},
            self.sections[0] | {"paragraphs": "String in place of a list"},
            self.sections[0] | {"kind": []},
        )
        for part in invalid:
            with self.subTest(fields=tuple(part.keys())), self.assertRaises(ArchiveError):
                authoring.write_fields({"title": "Report", "sections": [part]})

    def test_utf8_and_markdown_imports_are_editable(self):
        txt = self.path("Separately_written.txt", "\ufeffFirst line.\r\nSecond line.\r\n\r\nAnother paragraph.".encode())
        contents = authoring.import_file(txt)
        self.assertIsNone(contents.original_pdf)
        self.assertEqual(contents.fields["title"], "Separately written")
        self.assertEqual(contents.fields["sections"][0]["paragraphs"], ["First line.\nSecond line.", "Another paragraph."])

        md = self.path("note.md", b"# My title\n\n## C# ##\nText.\n\n~~~\n# Held as text\n~~~\n")
        contents = authoring.import_file(md)
        self.assertEqual(contents.fields, {
            "title": "My title",
            "sections": [{"title": "C#", "kind": "account", "paragraphs": ["Text.", "~~~\n# Held as text\n~~~"]}],
        })

    def test_json_import_provides_authored_text_without_foreign_identity(self):
        document = {
            "title": "Imported narrative",
            "sections": self.sections,
            "archiveIdentity": {"gameId": -100},
            "evidence": {"population": -200},
            "provider": "openai",
        }
        imported = authoring.import_file(self.path("Export.json", json.dumps(document).encode()))
        self.assertEqual(imported.fields, {"title": document["title"], "sections": self.sections})

    def test_generated_pdf_has_authored_content_and_import_keeps_exact_bytes(self):
        authored = {
            "title": "My report",
            "gameDate": "2050-01-01",
            "issuer": "Observer",
            "sections": self.sections,
            "evidence": {"name": "Do not render this evidence string"},
        }
        pdf, data = authoring.pdf_and_json(authored)
        text = PdfReader(BytesIO(pdf["payload"])).pages[0].extract_text()
        for value in ("My report", "Course notes", "First line <angle> & ampersand", "Second line."):
            self.assertIn(value, text)
        self.assertNotIn("Do not render this evidence string", text)
        self.assertEqual(json.loads(data["payload"]), authored)

        imported = authoring.import_file(self.path("Finished.pdf", pdf["payload"]))
        self.assertEqual(imported.original_pdf, pdf["payload"])
        self.assertIn("Course notes", imported.fields["sections"][0]["paragraphs"][0])
        self.assertIsNone(imported.notice)
        linked, _data = authoring.pdf_and_json(imported.fields, imported=imported)
        self.assertEqual((linked["name"], linked["payload"]), ("Finished.pdf", pdf["payload"]))

    def test_pdf_without_text_can_be_linked(self):
        writer = PdfWriter()
        writer.add_blank_page(width=400, height=500)
        buffer = BytesIO()
        writer.write(buffer)
        imported = authoring.import_file(self.path("Scan.pdf", buffer.getvalue()))
        self.assertEqual(imported.fields, {"title": "Scan", "sections": []})
        self.assertIn("no readable text", imported.notice)
        self.assertEqual(
            authoring.editor_draft(imported.fields | {"manualImportNotice": imported.notice})["draft"]["notice"],
            imported.notice,
        )

    def test_editing_generated_event_saves_new_files_in_the_same_scope(self):
        source = self.root / "fixture.db"
        make_game_file(source)
        archive = Archive(self.root / "archive")
        archive.setup({"databasePath": str(source), "gameId": 8, "raceId": 123})
        event = archive.events({"category": "research"})["events"][0]
        scope = {"reportKind": "event", "eventId": event["id"]}
        self.assertEqual(archive.reportEditor(scope)["draft"]["sections"], [])
        with patch("event_reports.render_event_pdf", return_value=b"%PDF original fixture"):
            original = archive.generateEventReport(scope)["reports"][0]
        archive.renameEventReport(scope | {"reportId": original["id"], "title": "Custom old title"})
        draft = archive.reportEditor(scope | {"reportId": original["id"]})["draft"]
        self.assertEqual(draft["title"], "Custom old title")
        self.assertTrue(draft["sections"])

        revised = archive.saveManualReport(scope | {
            "sourceReportId": original["id"], "title": "My written event report", "sections": self.sections,
        })
        saved, earlier = revised["reports"]
        self.assertEqual(earlier["id"], original["id"])
        self.assertEqual(saved["authoredFromReportId"], original["id"])
        self.assertEqual(saved["provider"], "manual")

        def file_bytes(report, kind):
            file = next(item for item in report["files"] if item["kind"] == kind)
            return Path(archive.eventReportFile(scope | {"fileId": file["id"]})["path"]).read_bytes()

        self.assertEqual(file_bytes(earlier, "pdf"), b"%PDF original fixture")
        document = json.loads(file_bytes(saved, "json"))
        self.assertEqual(document["eventId"], event["id"])
        self.assertEqual(document["sections"], self.sections)
        self.assertIn("My written event report", PdfReader(BytesIO(file_bytes(saved, "pdf"))).pages[0].extract_text())
        other = archive.events({"category": "discovery"})["events"][0]["id"]
        with self.assertRaises(ArchiveError) as wrong_owner:
            archive.reportEditor(scope | {"eventId": other, "reportId": saved["id"]})
        self.assertEqual(wrong_owner.exception.code, "report_unavailable")
