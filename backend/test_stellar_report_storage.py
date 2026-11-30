"""Storage and visibility checks for system and star report revisions."""

from contextlib import closing
import json
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from archive import Archive
import artwork
import dossier
from source import ArchiveError
import stellar_reports
from test_archive import make_game_file


class StellarStorageTest(unittest.TestCase):
    def setUp(self):
        temporary = TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        root = Path(temporary.name)
        self.source = root / "aurora.db"
        make_game_file(self.source)
        with closing(sqlite3.connect(self.source)) as game:
            game.executescript("""
                CREATE TABLE FCT_Star (GameID INTEGER, SystemID INTEGER, StarID INTEGER, ComponentNumber INTEGER);
                INSERT INTO FCT_Star VALUES (8, 1, 501, 1), (8, 1, 502, 2), (8, 2, 503, 1), (8, 3, 504, 1);
                ALTER TABLE FCT_SystemBody ADD COLUMN StarID INTEGER;
                UPDATE FCT_SystemBody SET StarID = 501 WHERE SystemBodyID = 100;
                UPDATE FCT_SystemBody SET StarID = 502 WHERE SystemBodyID = 101;
                CREATE TABLE FCT_Population (
                    GameID INTEGER, RaceID INTEGER, PopulationID INTEGER, PopName TEXT,
                    SystemID INTEGER, SystemBodyID INTEGER, Population REAL
                );
                INSERT INTO FCT_Population VALUES
                    (8, 123, 10, 'Owned Colony', 1, 100, 10), (8, 456, 11, 'Foreign Colony', 1, 100, 50),
                    (8, 123, 12, 'Unpopulated Site', 1, 101, 0), (8, 123, 13, 'Hidden Colony', 3, 102, 25);
            """)
        self.original = self.source.read_bytes()
        self.archive = Archive(root / "archive")
        self.archive.setup({"databasePath": str(self.source), "gameId": 8, "raceId": 123})

    def generated(self, request):
        with self.archive.connect() as conn:
            revision, record = self.archive.read_record(conn)
            scope, doc, assets = stellar_reports.prepare(conn, record, request)
        with self.archive.connect(write=True) as conn:
            self.archive.assert_revision(conn, revision)
            stellar_reports.save(conn, scope, doc, assets)
            self.archive.save_record(conn, revision, record)
            return stellar_reports.manifest(conn, record, request)

    def apply(self, function, request, *, write=False):
        with self.archive.connect(write=write) as conn:
            _revision, record = self.archive.read_record(conn)
            return function(conn, record, request)

    @staticmethod
    def sample_composer(**inputs):
        target, imprint = inputs["target"], inputs["report_metadata"]
        return {
            "document": {
                "title": target["title"], "template": inputs["template"], "provider": inputs["provider"],
                "gameDate": target["gameDate"], "reportIdentifier": imprint["reportIdentifier"],
                "classification": imprint["classification"], "evidence": target,
            },
            "pdf": b"%PDF fixture\n",
        }

    def test_evidence_uses_only_selected_system_and_owned_known_body_locations(self):
        _, record = self.archive.read_previous()
        _scope, label, system, star = stellar_reports.context(record, {"systemId": 1})
        full = stellar_reports.evidence(record, label, system, star)
        self.assertEqual({body["bodyId"] for body in full["bodies"]}, {100, 101})
        self.assertEqual({item["starId"] for item in full["stars"]}, {501, 502})
        self.assertEqual({colony["name"] for colony in full["colonies"]}, {"Owned Colony", "Unpopulated Site"})
        self.assertEqual(full["connections"][0]["otherSystemId"], 2)
        self.assertEqual(full["survey"]["surveyedBodies"], 1)
        _scope, label, system, star = stellar_reports.context(record, {"systemId": 1, "starId": 501})
        target = stellar_reports.evidence(record, label, system, star)
        self.assertEqual([body["bodyId"] for body in target["bodies"]], [100])
        self.assertEqual([colony["name"] for colony in target["colonies"]], ["Owned Colony"])
        for system_id, star_id in ((1, 503), (1, 504), (3, 504)):
            with self.assertRaises(ArchiveError):
                stellar_reports.context(record, {"systemId": system_id, "starId": star_id})

    def test_immutable_generations_and_scoped_deletion_preserve_gallery_and_report_sequence(self):
        image = dossier.new_asset("artwork", "System diagram.png", b"fixture illustration", "image/png", ".png")
        with self.archive.connect(write=True) as conn:
            _revision, record = self.archive.read_record(conn)
            identity, _detail = artwork.context(conn, record, "system", 1)
            artwork.save(conn, identity, image)
        system_request, star_request = {"systemId": 1}, {"systemId": 1, "starId": 501}
        with patch("stellar_story.compose_report", side_effect=self.sample_composer) as composer:
            system = self.generated(system_request | {"artworkId": image["id"]})
            self.assertEqual(composer.call_args.kwargs["artwork"], b"fixture illustration")
            star = self.generated(star_request)
            with self.assertRaises(ArchiveError) as approval:
                self.generated(star_request)
            self.assertEqual(approval.exception.code, "regeneration_confirmation_required")
            revisions = self.generated(star_request | {"confirmRegeneration": True})

        self.assertEqual(system["artwork"][0]["id"], image["id"])
        self.assertEqual(star["artwork"], [])
        newest, original = revisions["reports"]
        self.assertEqual(original["id"], star["latestReportId"])
        next_number = self.archive.state({})["settings"]["branding"]["reportNextNumber"]
        json_id = next(item["id"] for item in newest["files"] if item["kind"] == "json")
        with self.archive.connect() as conn:
            _revision, record = self.archive.read_record(conn)
            value = stellar_reports.file(conn, record, self.archive.file.parent, star_request | {"fileId": json_id})
            evidence = json.loads(Path(value["path"]).read_text(encoding="utf-8"))
            self.assertEqual(evidence["archiveIdentity"]["starId"], 501)
            self.assertEqual(evidence["evidence"]["survey"]["planets"], 1)
            with self.assertRaises(ArchiveError) as wrong_file_scope:
                stellar_reports.file(conn, record, self.archive.file.parent, system_request | {"fileId": json_id})
            self.assertEqual(wrong_file_scope.exception.code, "file_unavailable")
            reports = list(stellar_reports.visible_reports(conn, record))
            self.assertEqual({row["starId"] for row in reports}, {None, 501})
            record["campaign"]["stars"].pop("501")
            self.assertEqual({row["starId"] for row in stellar_reports.visible_reports(conn, record)}, {None})

        deletion = star_request | {"reportId": newest["id"], "confirmDeletion": True}
        with self.assertRaises(ArchiveError) as wrong_report_scope:
            self.apply(stellar_reports.delete, deletion | {"starId": None}, write=True)
        self.assertEqual(wrong_report_scope.exception.code, "report_unavailable")
        updated, removed = self.apply(stellar_reports.delete, deletion, write=True)
        self.assertEqual(updated["latestReportId"], original["id"])
        self.assertEqual({item["id"] for item in removed}, {item["id"] for item in newest["files"]})
        self.assertEqual(self.apply(stellar_reports.manifest, system_request)["artwork"][0]["id"], image["id"])
        self.assertEqual(self.archive.state({})["settings"]["branding"]["reportNextNumber"], next_number)
        self.assertEqual(self.source.read_bytes(), self.original)


if __name__ == "__main__":
    unittest.main()
