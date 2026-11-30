"""Archive labels change without replacing the saved report revision."""

from contextlib import closing
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from archive import Archive
import report_titles
from source import ArchiveError
from test_archive import make_game_file


class ReportRenamingTest(unittest.TestCase):
    def setUp(self):
        temporary = TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.source = self.root / "aurora.db"
        make_game_file(self.source)
        with closing(sqlite3.connect(self.source)) as game:
            game.executescript("""
                CREATE TABLE FCT_Star (GameID INTEGER, SystemID INTEGER, StarID INTEGER, ComponentNumber INTEGER);
                INSERT INTO FCT_Star VALUES (8, 1, 501, 1), (8, 1, 502, 2);
                ALTER TABLE FCT_SystemBody ADD COLUMN StarID INTEGER;
                UPDATE FCT_SystemBody SET StarID = 501 WHERE SystemID = 1;
            """)
        self.source_bytes = self.source.read_bytes()
        self.archive = Archive(self.root / "archive")
        self.archive.setup({"databasePath": str(self.source), "gameId": 8, "raceId": 123})

    def test_all_report_renames_keep_revisions_and_export_contents(self):
        event_id = self.archive.events({"category": "research"})["events"][0]["id"]
        other_event = self.archive.events({"category": "discovery"})["events"][0]["id"]
        scopes = (
            ("Dossier", {"bodyId": 100}, {"bodyId": 101}, "Hearth", "dossierFile"),
            ("EventReport", {"eventId": event_id}, {"eventId": other_event}, "Research", "eventReportFile"),
            ("StellarReport", {"systemId": 1}, {"systemId": 1, "starId": 501}, "System", "stellarReportFile"),
            ("StellarReport", {"systemId": 1, "starId": 501}, {"systemId": 1, "starId": 502}, "Star", "stellarReportFile"),
        )
        # Report generation, search, and file management are real. PDF rendering has its own tests.
        mock_pdf = b"%PDF rename fixture\n"
        with patch("survey_report.render_survey_pdf", return_value=mock_pdf), \
                patch("event_reports.render_event_pdf", return_value=mock_pdf), \
                patch("stellar_story.render_event_pdf", return_value=mock_pdf):
            for subject, scope, other_scope, name, file_op in scopes:
                with self.subTest(name=name):
                    generate = getattr(self.archive, "generate" + subject)
                    rename = getattr(self.archive, "rename" + subject)
                    export = getattr(self.archive, file_op)
                    old_report = generate(scope)["reports"][0]
                    revision_request = scope | {"confirmRegeneration": True}
                    if subject == "Dossier":
                        revision_request["mode"] = "resurvey"
                    next_revision = generate(revision_request)["reports"][0]
                    self.assertNotEqual(old_report["id"], next_revision["id"])
                    exported = {
                        file["id"]: Path(export(scope | {"fileId": file["id"]})["path"]).read_bytes()
                        for file in old_report["files"]
                    }
                    report_id = old_report["id"]
                    with self.assertRaises(ArchiveError) as error:
                        rename(other_scope | {"reportId": report_id, "title": "Different scope"})
                    self.assertEqual(error.exception.code, "report_unavailable")
                    title = f"{name} / revised"
                    changed = rename(scope | {"reportId": report_id, "title": f"  {name}   /  revised   "})
                    self.assertEqual(changed["latestReportId"], next_revision["id"])
                    self.assertEqual(changed["reports"][0], next_revision)
                    report = changed["reports"][1]
                    self.assertEqual(report["title"], title)
                    self.assertEqual(report["reportIdentifier"], old_report["reportIdentifier"])
                    self.assertEqual(report["createdAt"], old_report["createdAt"])
                    for file in report["files"]:
                        materialized = export(scope | {"fileId": file["id"]})
                        self.assertEqual(materialized["name"], f"{name} _ revised.{file['kind']}")
                        self.assertEqual(Path(materialized["path"]).read_bytes(), exported[file["id"]])
                    group = self.archive.search({"query": title})["groups"][0]
                    self.assertEqual(group["id"], "reports")
                    self.assertEqual(group["items"][0]["title"], title)
                    self.assertEqual(group["items"][0]["action"]["reportId"], report_id)
                    alert = next(item for item in self.archive.notifications({})["items"]
                                 if item.get("action", {}).get("reportId") == report_id)
                    self.assertEqual(alert["message"], title)
        self.assertEqual(self.source.read_bytes(), self.source_bytes)

    def test_imported_report_renames_and_validates_title(self):
        from pypdf import PdfWriter

        path = self.root / "Imported notes.pdf"
        writer = PdfWriter()
        writer.add_blank_page(width=612, height=792)
        writer.write(path)
        scope = {"bodyId": 100}
        manifest = self.archive.importDossier(scope | {"filePath": str(path), "confirmLink": True})
        report = manifest["reports"][0]
        request = scope | {"reportId": report["id"]}
        for invalid in (" ", "a" * 161, "foo\nbar", {"invalid": True}):
            with self.subTest(title=invalid), self.assertRaises(ArchiveError) as error:
                self.archive.renameDossier(request | {"title": invalid})
            self.assertEqual(error.exception.code, "input_invalid")
        self.assertEqual(self.archive.dossier(scope), manifest)
        renamed = self.archive.renameDossier(request | {"title": "  CON.test   "})["reports"][0]
        self.assertEqual(renamed["title"], "CON.test")
        self.assertEqual(renamed["files"][0]["name"], "_CON.test.pdf")
        self.archive.deleteDossier(request | {"confirmDeletion": True})
        with self.archive.connect() as conn:
            self.assertNotIn(report["id"], report_titles.titles(conn, "survey"))


if __name__ == "__main__":
    unittest.main()
