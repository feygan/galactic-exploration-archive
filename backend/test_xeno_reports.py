"""Exercise the desktop worker methods with a synthetic archive and no hosted traffic."""
import json
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from PIL import Image
from pypdf import PdfReader

from archive import Archive
from source import ArchiveError
from test_archive import make_game_file
from test_xeno_creative import observed_class
import xeno_reports


class XenologyReportsTest(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(TemporaryDirectory()))
        self.source = self.root / "sample.db"
        make_game_file(self.source)
        self.app = Archive(self.root / "records")
        self.app.setup({"databasePath": str(self.source), "gameId": 8, "raceId": 123})
        self.key = self.create("Rill Confederacy", "major")
        self.snapshot = self.app.xenoReports(self.key)
        self.report = self.key | {"reportType": self.snapshot["reportTypes"][0], "provider": "local"}
        self.picture = self.root / "sample.png"
        Image.new("RGB", (48, 32), "blue").save(self.picture)

    def create(self, name, code):
        result = self.app.updateXenology({"action": "create", "name": name, "classification": code})
        return {"entryId": result["entryId"]}

    @staticmethod
    def asset_id(report, kind):
        return next(item["id"] for item in report["files"] if item["kind"] == kind)

    def payload(self, report, kind):
        result = self.app.xenoFile(self.key | {"fileId": self.asset_id(report, kind)})
        return Path(result["path"]).read_bytes()

    def test_class_editions_and_galleries_are_independent_and_freeze_the_observations(self):
        cards = [observed_class(kind) for kind in ("ship-class", "ground-class")]
        by_id = {entry["id"]: entry for entry in cards}
        with patch("xenology.detail", side_effect=lambda conn, record, key: by_id[key]):
            for card in cards:
                self.key = {"entryId": card["id"]}
                other = {"entryId": next(key for key in by_id if key != card["id"])}
                manifest = self.app.xenoReports(self.key)
                self.assertFalse(manifest["reports"] or manifest["artwork"])
                request = self.key | {"provider": "local", "reportType": manifest["reportTypes"][0]}
                prompt = self.app.xenoReports(request | {"action": "reportPrompt"})["prompt"]
                self.assertIn(card["name"], prompt)
                self.assertNotIn("HIDDEN", prompt)
                report = self.app.saveXenoReport(request)["reports"][0]
                saved = json.loads(self.payload(report, "json"))
                self.assertEqual(saved["evidence"]["parentId"], card["parentId"])
                self.assertEqual(saved["evidence"]["id"], card["id"])
                self.assertNotIn("HIDDEN", str(saved))
                pdf = self.payload(report, "pdf")
                text = " ".join(" ".join(p.extract_text() for p in PdfReader(BytesIO(pdf)).pages).split())
                self.assertIn(card["name"], text)
                self.assertIn(card["sections"][0]["rows"][0]["label"], text)
                self.assertIn("Aran Reach", text)
                self.assertNotIn("HIDDEN", text)
                self.assertNotIn("76321", text)

                by_id[card["id"]] = card | {"name": "Later designation", "version": "v2"}
                revision = self.key | {"sourceReportId": report["id"], "confirmRegeneration": True}
                art = revision | {"artType": manifest["artTypes"][0]}
                image_prompt = self.app.xenoReports(art | {"action": "artPrompt"})["prompt"]
                self.assertIn(card["name"], image_prompt)
                self.assertNotIn("Later designation", image_prompt)
                self.assertNotIn("HIDDEN", image_prompt)
                with patch("dossier.provider_model", return_value="test-model"), patch(
                    "ai_provider.generate_artwork", return_value={
                        "model": "test-model", "provider": "openai", "image_bytes": self.picture.read_bytes(),
                    },
                ) as hosted:
                    picture = self.app.saveXenoArtwork(art)["artwork"][0]
                self.assertEqual(hosted.call_args.args[0], image_prompt)
                self.assertTrue(picture["review"])
                with self.assertRaises(ArchiveError):
                    self.app.xenoFile(other | {"fileId": picture["id"]})
                with self.assertRaises(ArchiveError):
                    self.app.xenoReports(other | {"action": "draft", "reportId": report["id"]})
                illustrated = self.app.saveXenoReport(revision | {
                    "action": "illustrate", "artworkId": picture["id"],
                })["reports"][0]
                self.assertTrue(illustrated["review"])
                self.assertEqual(json.loads(self.payload(illustrated, "json"))["evidence"], saved["evidence"])
                filed = self.app.keepHistoricalRecord(self.key | {
                    "reportKind": "xeno", "reportId": illustrated["id"],
                })["entry"]
                self.assertEqual(filed["artworkCount"], 1)
                draft = self.app.xenoReports(self.key | {"action": "draft", "reportId": report["id"]})["draft"]
                edited = self.app.saveXenoReport(revision | draft | {"action": "manual"})["reports"][0]
                self.assertEqual(json.loads(self.payload(edited, "json"))["evidence"], saved["evidence"])
                path = self.app.xenoFile(self.key | {"fileId": self.asset_id(edited, "json")})["path"]
                imported = self.app.importXenoReport(self.key | {"filePath": path})["reports"][0]
                self.assertFalse(imported["review"])
                self.assertEqual(json.loads(self.payload(imported, "json"))["evidence"]["name"], "Later designation")
                self.assertEqual(self.payload(report, "pdf"), pdf)

    def test_editions_export_freeze_edit_and_review(self):
        result = self.app.saveXenoReport(self.report)
        report = result["reports"][0]
        self.assertTrue(self.payload(report, "pdf").startswith(b"%PDF-"))
        original = json.loads(self.payload(report, "json"))
        self.assertEqual("Rill Confederacy", original["evidence"]["name"])
        self.assertEqual("GEA-0001", report["reportIdentifier"])
        self.assertFalse(report["review"])
        with self.assertRaises(ArchiveError):
            self.app.saveXenoReport(self.report)
        self.app.updateXenology(self.key | {"action": "rename", "name": "Red Choir", "version": result["version"]})
        with self.assertRaisesRegex(ArchiveError, "changed"):
            self.app.saveXenoReport(self.report | {"version": result["version"], "confirmRegeneration": True})
        draft = self.app.xenoReports(self.key | {"action": "draft", "reportId": report["id"]})["draft"]
        second = self.app.saveXenoReport(self.key | draft | {
            "action": "manual", "sourceReportId": report["id"], "title": "Unconfirmed origins",
        })["reports"][0]
        self.assertEqual("GEA-0002", second["reportIdentifier"])
        self.assertTrue(second["review"])
        self.assertEqual(original["evidence"], json.loads(self.payload(second, "json"))["evidence"])
        third = self.app.importXenoReport(self.key | {"filePath": self.app.xenoFile(
            self.key | {"fileId": self.asset_id(second, "json")})["path"]})["reports"][0]
        self.assertEqual("imported", third["provider"])
        self.assertFalse(third["review"])
        self.assertEqual("Red Choir", json.loads(self.payload(third, "json"))["evidence"]["name"])
        self.assertEqual(original, json.loads(self.payload(report, "json")))
        self.app.sync({})
        self.assertTrue(self.app.xenoReports(self.key)["reports"][-1]["review"])

    def test_report_freezes_the_assessment_at_issue_even_after_confirmation(self):
        self.key = self.create("Aliens #17", "unknown")
        with self.app.connect() as conn:
            entry = xeno_reports._entry(conn, self.app.read_record(conn)[1], self.key)
        assessment = {
            "status": "Highly probable", "candidate": "swarm", "label": "Star Swarm",
            "reasons": ["Three sightings in the Calyx system."], "limits": ["No direct exchange."],
            "alternatives": [],
        }
        request = self.key | {"reportType": "Intelligence assessment", "provider": "local"}
        with patch.object(xeno_reports, "_entry", return_value=entry | {
            "assessment": assessment | {"privateNote": "HIDDEN FIELD"},
        }):
            first = self.app.saveXenoReport(request)["reports"][0]
        saved = json.loads(self.payload(first, "json"))
        self.assertEqual(assessment, saved["evidence"]["assessment"])
        self.assertEqual("unknown", saved["evidence"]["classification"])
        pdf = self.payload(first, "pdf")
        text = " ".join(" ".join(p.extract_text() for p in PdfReader(BytesIO(pdf)).pages).split())
        for wording in ("Highly probable", "Star Swarm", "Calyx system", "No direct exchange"):
            self.assertIn(wording, text)
        changed = entry | {"version": "new-version", "assessment": assessment | {"status": "Confirmed"}}
        with patch.object(xeno_reports, "_entry", return_value=changed):
            newer = self.app.saveXenoReport(request | {"confirmRegeneration": True})["reports"]
            self.assertTrue(newer[-1]["review"])
            current = json.loads(self.payload(newer[0], "json"))
            self.assertEqual("Confirmed", current["evidence"]["assessment"]["status"])
            draft = self.app.xenoReports(self.key | {"action": "draft", "reportId": first["id"]})["draft"]
            revision = self.app.saveXenoReport(self.key | draft | {
                "action": "manual", "sourceReportId": first["id"],
            })["reports"][0]
            self.assertEqual(saved["evidence"], json.loads(self.payload(revision, "json"))["evidence"])
            self.assertEqual(pdf, self.payload(first, "pdf"))

    def test_frozen_profile_evidence_and_inquiry_history(self):
        self.key = self.create("Amber", "unknown")
        with self.app.connect() as conn:
            entry = xeno_reports._entry(conn, self.app.read_record(conn)[1], self.key)
        entry.update(
            assessment={
                "status": "Confirmed", "label": "Star Swarm",
                "requirements": ["Review the later sighting."],
                "profiles": [{"label": "Precursors", "score": -4, "support": ["Earlier resemblance."],
                              "against": ["Incompatible records."], "hidden": "HIDDEN DATA"}],
                "references": ["Player identification of the Jade contact."],
            },
            encounters={"count": 4, "summary": ["Three recorded systems."], "systems": ["Violet", "Larch", "Veil"],
                        "history": [{"date": "2220-01-23", "text": "New sighting in Veil.", "hull": "HIDDEN DATA"}],
                        "live": "HIDDEN DATA"},
            timeline=[{"date": "2220-01-14", "text": "Suspected · Precursors", "kind": "assessment",
                       "basis": "An earlier sighting in Larch."}],
        )
        request = self.key | {"reportType": "Misidentification inquiry", "provider": "local"}
        with patch.object(xeno_reports, "_entry", return_value=entry):
            report = self.app.saveXenoReport(request)["reports"][0]
        content = self.payload(report, "json")
        self.assertNotIn(b"HIDDEN DATA", content)
        evidence = json.loads(content)["evidence"]
        self.assertEqual(evidence["assessment"]["profiles"][0]["score"], -4)
        self.assertEqual(evidence["encounters"]["history"], [{"date": "2220-01-23", "text": "New sighting in Veil."}])
        pdf = self.payload(report, "pdf")
        text = " ".join(" ".join(p.extract_text() for p in PdfReader(BytesIO(pdf)).pages).split())
        for part in ("Confirmed", "Star Swarm", "New sighting in Veil", "An earlier sighting in Larch",
                     "Player identification", "Review the later sighting", "Incompatible records"):
            self.assertIn(part, text)
        self.app.sync({})
        self.assertEqual(self.payload(report, "json"), content)
        self.assertEqual(self.payload(report, "pdf"), pdf)

    def test_scoped_artwork_and_independent_filed_copy(self):
        other = self.create("Other contact", "swarm")
        picture = self.app.importXenoArtwork(self.key | {"filePath": str(self.picture)})["artwork"][0]
        art = self.key | {"fileId": picture["id"]}
        report = self.app.saveXenoReport(self.report | {"artworkId": picture["id"]})["reports"][0]
        report_key = self.key | {"reportId": report["id"]}
        for operation, request in [
            (self.app.xenoFile, other | {"fileId": self.asset_id(report, "pdf")}),
            (self.app.xenoFile, art | other),
            (self.app.deleteXenoArtwork, art | other | {"confirm": True}),
            (self.app.saveXenoReport, report_key | other | {"action": "rename", "title": "Wrong"}),
            (self.app.deleteXenoReport, report_key),
            (self.app.deleteXenoArtwork, art),
            (self.app.keepHistoricalRecord, report_key | other | {"reportKind": "xeno"}),
        ]:
            with self.assertRaises(ArchiveError):
                operation(request)
        self.app.saveXenoArtwork(art | {"action": "rename", "title": "Water temple"})
        self.app.saveXenoReport(report_key | {"action": "rename", "title": "Across the flood"})
        filed = self.app.keepHistoricalRecord(report_key | {"reportKind": "xeno"})["entry"]
        self.assertTrue(self.app.keepHistoricalRecord(report_key | {"reportKind": "xeno"})["alreadyFiled"])
        self.assertEqual("Across the flood", filed["title"])
        self.assertEqual(1, filed["artworkCount"])
        preview = Path(self.app.xenoFile(art)["path"])
        self.assertEqual(self.picture.read_bytes(), preview.read_bytes())
        self.app.deleteXenoArtwork(art | {"confirm": True})
        self.assertFalse(preview.exists())
        pdf = self.payload(report, "pdf")
        files = self.app.deleteXenoReport(report_key | {"confirmDeletion": True})["removedFileIds"]
        self.assertEqual(len(files), 2)
        with self.assertRaises(ArchiveError):
            self.payload(report, "pdf")
        entry = self.app.historicalArchive({"entryId": filed["id"]})["entry"]
        self.assertEqual("Water temple.png", entry["artwork"][0]["name"])
        stored = self.app.historicalArchiveFile({"entryId": filed["id"],
                                                 "fileId": self.asset_id(entry["reports"][0], "pdf")})
        self.assertEqual(pdf, Path(stored["path"]).read_bytes())

    def test_prepared_prompts_frozen_references_and_hosted_generation(self):
        prompt = self.app.xenoReports(self.report | {"action": "reportPrompt"})["prompt"]
        self.assertIn("Rill Confederacy", prompt)
        report = self.app.saveXenoReport(self.report)["reports"][0]
        ref = self.app.importXenoArtwork(self.key | {"filePath": str(self.picture)})["artwork"][0]
        data = self.key | {"sourceReportId": report["id"], "artType": self.snapshot["artTypes"][0]}
        self.app.updateXenology(self.key | {"action": "rename", "name": "Relabelled", "version": self.snapshot["version"]})
        art_prompt = self.app.xenoReports(data | {"action": "artPrompt"})["prompt"]
        self.assertIn("Rill Confederacy", art_prompt)
        self.assertNotIn("Relabelled", art_prompt)
        raw = self.picture.read_bytes()
        with patch("dossier.provider_model", return_value="test-model"), patch("ai_provider.generate_artwork",
                return_value={"model": "test-model", "provider": "openai", "image_bytes": raw}) as hosted:
            result = self.app.saveXenoArtwork(data | {"referenceId": ref["id"], "confirmRegeneration": True})
        self.assertEqual([(raw, "image/png")], hosted.call_args.kwargs["references"])
        self.assertTrue(result["artwork"][0]["review"])
        self.assertEqual(report["id"], result["artwork"][0]["settings"]["sourceReportId"])
        illustrated = self.app.saveXenoReport(self.key | {"action": "illustrate", "sourceReportId": report["id"],
            "artworkId": ref["id"], "confirmRegeneration": True})["reports"][0]
        self.assertTrue(illustrated["review"])
        self.assertEqual(ref["id"], illustrated["artworkId"])

    def test_import_operations_cannot_be_bypassed_and_stale_links_fail(self):
        with self.assertRaises(ArchiveError):
            self.app.saveXenoReport(self.key | {"action": "import", "filePath": str(self.picture)})
        with self.assertRaises(ArchiveError):
            self.app.saveXenoReport(self.report | {"artworkId": "a" * 32})
        self.assertFalse(self.app.xenoReports(self.key)["reports"])
