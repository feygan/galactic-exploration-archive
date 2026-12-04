"""Regression coverage for event visibility, historical snapshots and report scope."""

from contextlib import closing
import json
import os
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from archive import Archive
from history import unassigned_personnel
from source import ArchiveError, EVENT_TYPES
from test_ai_provider import FakeTransport
from test_archive import make_game_file


class HistoryTest(unittest.TestCase):
    def setUp(self):
        temporary = TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        directory = Path(temporary.name)
        self.source = directory / "source.db"
        self.archive = Archive(directory / "archive")
        make_game_file(self.source)
        self.archive.setup({"databasePath": str(self.source), "gameId": 8, "raceId": 123})

    def research_events(self):
        return self.archive.events({"category": "research"})["events"]

    def test_medical_retirement_saves_usable_sections_and_identifies_their_writers(self):
        entry = "Rear Admiral Elena Vidal has developed a severe medical problem that has forced her to retire."
        with closing(sqlite3.connect(self.source)) as game:
            game.execute("INSERT INTO DIM_EventType VALUES (99, 'Commander Health')")
            game.execute("INSERT INTO FCT_GameLog VALUES (8,123,0,250000,2,99,?,0,0)", (entry,))
            game.commit()
        self.archive.sync({})
        event_id = self.archive.events({"category": "commander-health"})["events"][0]["id"]
        request = {"eventId": event_id, "provider": "openai"}
        scene = {"action": "Vidal tried once more to read the instrument panel.",
                 "resolution": "The medical board retired her from active service."}
        replies = [
            (json.dumps({"incident": scene}), "openai", "local", "openai"),
            (json.dumps({"account": ["The admiral left the service on medical grounds."]}), "openai", "openai", "local"),
            ("A completed response without identifiable sections.", "local", "local", "local"),
        ]
        with patch("dossier.provider_model", return_value="fixture-model"), \
                patch.dict(os.environ, {"OPENAI_API_KEY": "fixture"}), patch("ai_provider.build_opener") as opener:
            for i, (text, provider, account_writer, scene_writer) in enumerate(replies):
                with self.subTest(provider=provider, account=account_writer, scene=scene_writer):
                    transport = FakeTransport({"status": "completed", "id": "resp_fixture", "model": "fixture-model",
                                               "output": [{"type": "message", "content": [{"type": "output_text", "text": text}]}]})
                    opener.return_value.open = transport
                    result = self.archive.generateEventReport(request | {"confirmRegeneration": i > 0})
                    self.assertEqual(len(result["reports"]), i + 1)
                    self.assertEqual(len(transport.calls), 1)
                    latest = result["reports"][0]
                    self.assertEqual(latest["provider"], provider)
                    self.assertEqual(latest["model"], "fixture-model" if provider == "openai" else None)
                    files = {asset["kind"]: self.archive.eventReportFile({"eventId": event_id, "fileId": asset["id"]})
                             for asset in latest["files"]}
                    self.assertTrue(Path(files["pdf"]["path"]).read_bytes().startswith(b"%PDF"))
                    document = json.loads(Path(files["json"]["path"]).read_text(encoding="utf-8"))
                    origin = document["provenance"]
                    self.assertEqual(origin["account"]["method"], account_writer)
                    self.assertEqual(origin["fiction"]["method"], scene_writer)
                    self.assertEqual(origin["ai"]["responseId"], "resp_fixture")
                    self.assertEqual(origin["writingNotice"], latest["writingNotice"])
                    self.assertTrue(latest["writingNotice"])
                    self.assertEqual(document["evidence"]["healthOutcome"], "forced-retirement")
                    self.assertEqual(document["evidence"]["commanderName"], "Rear Admiral Elena Vidal")
                    sections = {part["kind"]: part["paragraphs"] for part in document["sections"]}
                    self.assertTrue(sections["account"])
                    self.assertTrue(sections["fiction"])
                    self.assertEqual("instrument panel" in " ".join(sections["fiction"]), scene_writer == "openai")

            refusal = FakeTransport({"status": "completed", "output": [{"type": "message", "content": [
                {"type": "refusal", "refusal": "Declined."}]}]})
            opener.return_value.open = refusal
            with self.assertRaises(ArchiveError) as declined:
                self.archive.generateEventReport(request | {"confirmRegeneration": True})
            self.assertEqual(declined.exception.code, "ai_response_declined")
            self.assertEqual(len(refusal.calls), 1)
            self.assertEqual(len(self.archive.eventReport(request)["reports"]), len(replies))

        scope = {"reportKind": "event", "eventId": event_id}
        draft = self.archive.reportEditor(scope | {"reportId": latest["id"]})["draft"]
        edited = self.archive.saveManualReport(scope | {"sourceReportId": latest["id"], "title": draft["title"],
                                                         "sections": draft["sections"]})["reports"]
        self.assertEqual(edited[0]["provider"], "manual")
        self.assertIsNone(edited[0]["writingNotice"])
        self.assertEqual(edited[1]["writingNotice"], latest["writingNotice"])

    def test_catalogue_imports_exact_types_and_keeps_group_preferences_usable(self):
        with closing(sqlite3.connect(self.source)) as game:
            game.executescript("""
                UPDATE FCT_Game SET GameTime = 518400;
                INSERT INTO DIM_EventType VALUES
                    (980, 'Squadron Status'), (981, 'Idle Colony Check'),
                    (982, 'No Recent Entries'), (376, 'All Minerals Exhausted'), (66, 'Mineral Exhausted');
                INSERT INTO FCT_GameLog VALUES
                    (8, 123, 0, 518400, 7, 980, 'A player-visible log entry', 2, 0),
                    (8, 123, 0, 518400, 7, 981, 'Another player-visible entry', 0, 0),
                    (8, 123, 0, 518400, 7, 376, 'All deposits are exhausted', 2, 0),
                    (8, 123, 0, 518400, 7, 66, 'One deposit is exhausted', 2, 0),
                    (8, 123, 1, 518400, 7, 980, 'SpaceMaster only', 2, 0),
                    (8, 124, 0, 518400, 7, 980, 'Different civilisation', 2, 0),
                    (9, 123, 0, 518400, 7, 980, 'Different campaign', 2, 0),
                    (8, 123, 0, 518400, 7, 980, 'Undiscovered system', 3, 0);
            """)
        snapshot = self.archive.sync({})
        catalogue = {category["id"]: category for category in snapshot["eventCategories"]}
        self.assertEqual(catalogue["aurora:980"]["label"], "Squadron Status")
        self.assertEqual(catalogue["aurora:982"]["source"], "aurora")
        self.assertEqual(self.archive.events({"category": "aurora:982"})["events"], [])
        [status] = self.archive.events({"category": "aurora:980"})["events"]
        self.assertEqual((status["typeLabel"], status["summary"]), ("Squadron Status", "A player-visible log entry"))
        self.assertFalse(any(event["kind"] == "aurora-event" for event in snapshot["dashboard"]["significantEvents"]))
        self.archive.eventAction({"eventId": status["id"], "action": "ignoreCategory"})
        self.assertEqual(self.archive.events({"category": "aurora:980"})["suggestions"], [])
        self.assertEqual(len(self.archive.events({"category": "aurora:981"})["suggestions"]), 1)
        self.assertEqual(self.archive.history({"category": "aurora:980"})["timeline"][0]["id"], status["id"])
        self.assertNotIn(status["id"], {row["id"] for row in self.archive.state({})["syncSummary"]["newEvents"]})
        self.archive.eventPreferences({"kind": "aurora:980", "ignored": False})
        self.assertEqual(len(self.archive.events({"category": "aurora:980"})["suggestions"]), 1)

        self.archive.eventPreferences({"kind": "mineral-exhaustion", "ignored": True})
        self.archive.eventPreferences({"kind": "aurora:66", "ignored": False})
        [remaining] = self.archive.events({"category": "mineral-exhaustion"})["suggestions"]
        self.assertEqual(remaining["typeId"], "aurora:66")
        self.assertEqual(remaining["typeLabel"], "Mineral Exhausted")

    def test_paged_bulk_dismiss_selects_all_matching_rows_with_one_request(self):
        with closing(sqlite3.connect(self.source)) as game:
            game.executescript("""
                UPDATE FCT_Game SET GameTime = 518400;
                INSERT INTO DIM_EventType VALUES (980, 'Squadron Status');
            """)
            game.executemany("INSERT INTO FCT_GameLog VALUES (8, 123, 0, 518400, 7, 980, ?, 2, 0)",
                             [(f"Player log entry {i}",) for i in range(1010)])
            game.commit()
        self.archive.sync({})
        page_request = {"category": "aurora:980", "pagination": {"tab": "inbox", "page": 1}}
        page = self.archive.events(page_request)
        self.assertEqual(page["pagination"], {"page": 1, "tab": "inbox", "total": 1010})
        self.assertEqual(len(page["events"]), 15)
        anchor_id = page["events"][0]["id"]
        focused = self.archive.events({"pagination": {"tab": "reviewed", "page": 0, "focusEventId": anchor_id}})
        self.assertEqual(focused["focusedEvent"]["id"], anchor_id)
        self.assertEqual(focused["pagination"]["tab"], "inbox")
        selection = {"category": "aurora:980", "syncStamp": page["syncStamp"], "exceptEventIds": [anchor_id]}
        with self.assertRaises(ArchiveError):
            self.archive.dismissEvents({**page_request, "selection": selection | {"syncStamp": "old"}})
        result = self.archive.dismissEvents({**page_request, "selection": selection})
        self.assertEqual(result["dismissedCount"], 1009)
        self.assertEqual(result["pagination"], {"page": 0, "tab": "inbox", "total": 1})
        self.assertEqual([row["id"] for row in result["events"]], [anchor_id])
        self.assertEqual(len(self.archive.events({"category": "research"})["suggestions"]), 1)
        reviewed = self.archive.events(page_request | {"pagination": {"tab": "reviewed", "page": 200}})
        self.assertEqual(reviewed["pagination"]["total"], 1009)
        self.assertEqual(len(reviewed["events"]), 4)

    def test_inbox_filters_dismisses_and_suppresses_without_losing_history(self):
        [initial] = self.research_events()
        eid = initial["id"]
        self.archive.eventAction({"eventId": eid, "action": "saveToJournal"})
        self.archive.eventAction({"eventId": eid, "action": "dismiss"})
        self.archive.eventPreferences({"kind": "research", "ignored": True})
        with closing(sqlite3.connect(self.source)) as game:
            game.executescript("""
                UPDATE FCT_Game SET GameTime = 518400;
                INSERT INTO FCT_GameLog VALUES
                    (8, 123, 0, 518400, 7, 60, 'Research into Valid project completed', 2, 0),
                    (8, 123, 0, 518400, 7, 60, 'Research into Valid project completed', 2, 0),
                    (8, 123, 1, 518400, 7, 60, 'Research into Spacemaster secret completed', 2, 0),
                    (8, 123, 0, 518400, 7, 60, 'Research into Undiscovered secret completed', 3, 0);
            """)
        self.archive.sync({})
        self.archive.sync({})
        new, old = self.research_events()
        self.assertEqual(new["summary"], "Aurora recorded completion of Valid project.")
        self.assertEqual(old["inboxStatus"], "dismissed")
        self.assertEqual(new["inboxStatus"], "ignored")
        self.assertTrue(old["journal"])
        self.assertEqual([item["id"] for item in self.archive.history({"category": "research"})["journal"]], [eid])
        report = self.archive.history({"category": "research", "systemId": 2, "startDate": "2050-01-07"})
        self.assertEqual([item["id"] for item in report["timeline"]], [new["id"]])
        self.archive.eventPreferences({"kind": "research", "ignored": False})
        self.assertEqual(self.research_events()[0]["inboxStatus"], "ignored")
        self.archive.eventAction({"eventId": new["id"], "action": "restore"})
        self.assertEqual(self.research_events()[0]["inboxStatus"], "pending")

    def test_bulk_dismisses_only_pending_ids_and_retains_reviewable_records(self):
        with closing(sqlite3.connect(self.source)) as game:
            game.executescript("""
                UPDATE FCT_Game SET GameTime = 518400;
                INSERT INTO FCT_GameLog VALUES
                    (8, 123, 0, 518400, 7, 60, 'Research into Station Control completed', 2, 0),
                    (8, 123, 0, 518400, 7, 60, 'Research into Array Tracking completed', 2, 0);
            """)
        self.archive.sync({})
        first, second, reported = [event["id"] for event in self.research_events()]
        self.archive.eventAction({"eventId": first, "action": "saveToJournal"})
        with patch("event_reports.render_event_pdf", return_value=b"%PDF-fixture"):
            self.archive.generateEventReport({"eventId": reported})
        self.archive.eventPreferences({"kind": "discovery", "ignored": True})
        ignored = self.archive.events({"category": "discovery"})["events"][0]["id"]
        selected = {"eventIds": [first, second, first, reported, ignored, "missing-event"]}

        with self.assertRaises(ArchiveError) as bad_input:
            self.archive.dismissEvents({"eventIds": [first, 2]})
        self.assertEqual(bad_input.exception.code, "input_invalid")
        with patch.object(self.archive, "save_record", side_effect=RuntimeError("fixture write failure")):
            with self.assertRaises(RuntimeError):
                self.archive.dismissEvents(selected)
        pending = {event["id"] for event in self.archive.events({})["suggestions"]}
        self.assertTrue({first, second} <= pending)

        result = self.archive.dismissEvents(selected)
        self.assertEqual(result["dismissedCount"], 2)
        indexed = {event["id"]: event for event in result["events"]}
        self.assertEqual(indexed[first]["inboxStatus"], "dismissed")
        self.assertTrue(indexed[first]["journal"])
        self.assertEqual(indexed[second]["inboxStatus"], "dismissed")
        self.assertEqual(indexed[reported]["inboxStatus"], "generated")
        self.assertEqual(indexed[ignored]["inboxStatus"], "ignored")
        self.assertEqual({event["id"] for event in result["suggestions"]}, pending - {first, second})
        self.assertEqual(self.archive.dismissEvents(selected)["dismissedCount"], 0)
        self.archive.eventAction({"eventId": first, "action": "restore"})
        self.assertIn(first, {event["id"] for event in self.archive.events({})["suggestions"]})

    def test_unassigned_personnel_override_is_reversible_and_preserves_history(self):
        self.assertFalse(self.archive.state({})["settings"]["events"]["hideUnassignedPersonnel"])
        with closing(sqlite3.connect(self.source)) as game:
            game.executescript("""
                UPDATE FCT_Game SET GameTime = 518400;
                INSERT INTO DIM_EventType VALUES (99, 'Commander Health'), (292, 'Retirement');
                INSERT INTO FCT_GameLog VALUES
                    (8, 123, 0, 518400, 7, 292, 'Administrator Alden has retired from government service at the age of 61. Current Assignment: Unassigned', 0, 0),
                    (8, 123, 0, 518400, 7, 99, 'Scientist Bhatt has died of natural causes. Assignment prior to death: Unassigned', 0, 0),
                    (8, 123, 0, 518400, 7, 292, 'Lieutenant Cato has retired from the service at the age of 63. Current Assignment: Cargo Transport Alpha', 0, 0),
                    (8, 123, 0, 518400, 7, 292, 'Lieutenant Deniz has retired from the service at the age of 64.', 0, 0);
            """)
        self.archive.sync({})
        initial = self.archive.events({})
        people = {row["evidence"]["commanderName"].split()[-1]: row["id"] for row in initial["events"] if "commanderName" in row["evidence"]}
        hidden = {people["Alden"], people["Bhatt"]}
        initial_ids = {row["id"] for row in initial["suggestions"]}
        self.assertTrue(hidden <= initial_ids)

        self.archive.eventAction({"eventId": people["Cato"], "action": "dismiss"})
        updated = self.archive.settings({"events": {"hideUnassignedPersonnel": True}})
        self.assertTrue(updated["settings"]["events"]["hideUnassignedPersonnel"])
        self.assertEqual(updated["dashboard"]["outstandingSuggestions"], len(initial_ids) - 3)
        self.assertTrue(hidden.isdisjoint(row["id"] for row in updated["dashboard"]["significantEvents"]))
        reopened = Archive(self.archive.file.parent)
        visible = reopened.events({})
        self.assertEqual({row["id"] for row in visible["suggestions"]}, initial_ids - hidden - {people["Cato"]})
        self.assertEqual({row["id"] for row in visible["events"] if row["inboxStatus"] == "filtered-unassigned"}, hidden)
        self.assertTrue(hidden <= {row["id"] for row in reopened.history({})["timeline"]})
        reopened.eventAction({"eventId": people["Alden"], "action": "saveToJournal"})
        self.assertIn(people["Alden"], {row["id"] for row in reopened.history({})["journal"]})
        self.assertTrue(hidden.isdisjoint(row["id"] for row in reopened.events({})["suggestions"]))

        with self.assertRaises(ArchiveError):
            reopened.settings({"events": {"hideUnassignedPersonnel": "false"}})
        reopened.settings({"events": {"hideUnassignedPersonnel": False}})
        self.assertEqual({row["id"] for row in reopened.events({})["suggestions"]}, initial_ids - {people["Cato"]})

    def test_unassigned_personnel_evidence_works_across_categories(self):
        explicit = {"kind": "production", "evidence": {"personnelAssignmentStatus": "unassigned"}}
        self.assertTrue(unassigned_personnel(explicit))
        evidence = {
            "source": "save-log", "personnelAssignmentStatus": "unknown",
            "participants": [{"name": "Scientist Singh"}],
            "recordDetails": [{"label": "Assignment prior to death", "value": "Unassigned"}],
        }
        self.assertFalse(unassigned_personnel({"evidence": evidence}))
        del evidence["personnelAssignmentStatus"]
        self.assertTrue(unassigned_personnel({"evidence": evidence}))
        evidence["logText"] = "Scientist Singh has died. Assignment prior to death: Research Project: Navigation."
        self.assertFalse(unassigned_personnel({"evidence": evidence}))
        evidence["logText"] = "Scientist Singh has died. Assignment prior to death: Unassigned."
        evidence["participants"].append({"name": "Captain Terry"})
        self.assertFalse(unassigned_personnel({"evidence": evidence}))
        evidence = {"source": "save-log", "commanderName": "Scientist Singh", "currentContext": {
            "facts": [{"label": "Current assignment", "value": "Unassigned"}],
        }}
        self.assertFalse(unassigned_personnel({"evidence": evidence}))

    def test_discovery_dates_and_original_snapshots_survive_later_syncs(self):
        historical = self.archive.history({})
        [first] = historical["snapshots"]
        self.archive.sync({})
        self.assertEqual(self.archive.history({})["snapshots"], [first])
        discovery = next(item for item in historical["milestones"] if item["systemId"] == 2)
        self.assertEqual(discovery["gameDate"], "2050-01-02")
        self.assertIsNone(discovery["snapshotId"])
        listed = next(item for item in historical["journal"] if item["id"] == discovery["id"])
        self.assertEqual(listed["journalReason"], "discovery")

        first_data = self.archive.historyMap({"snapshotId": first["id"]})
        self.archive.mapSettings({"positions": [{"systemId": 1, "x": 100, "y": 200}]})
        with closing(sqlite3.connect(self.source)) as game:
            game.executescript("""
                UPDATE FCT_Game SET GameTime = 345600;
                INSERT INTO FCT_RaceSysSurvey VALUES (8, 123, 4, 'New world', '05 January 2050', 345600);
            """)
        self.archive.sync({})
        current = self.archive.history({})
        self.assertEqual(len(current["snapshots"]), 2)
        newest = current["snapshots"][0]
        self.assertNotEqual(first["id"], newest["id"])
        self.assertEqual(first_data, self.archive.historyMap({"snapshotId": first["id"]}))
        latest_systems = self.archive.historyMap({"snapshotId": newest["id"]})["systems"]
        self.assertEqual(next(system for system in latest_systems if system["systemId"] == 1)["x"], 100)
        created = self.archive.createMilestone({"title": "First chart", "snapshotId": first["id"], "systemId": 1})
        manual = next(item for item in created["milestones"] if item["provenance"] == "manual")
        self.assertEqual(manual["snapshotId"], first["id"])
        self.assertEqual(manual["gameDate"], first["gameDate"])
        self.assertEqual(manual["title"], "First chart")

    def test_legacy_log_rows_backfill_in_place_after_manual_sync(self):
        [old] = self.research_events()
        with closing(sqlite3.connect(self.archive.file)) as conn, conn:
            doc = conn.execute("SELECT document FROM archive_record").fetchone()[0]
            legacy = json.loads(doc)
            legacy.pop("historyVersion")
            legacy.pop("latestSnapshotId")
            conn.execute("UPDATE archive_record SET document = ?", (json.dumps(legacy),))
            conn.execute("DROP TABLE historical_discoveries")
            conn.execute("DROP TABLE historical_maps")
            stripped = {key: old[key] for key in ("id", "kind", "title", "gameDate", "systemId")}
            conn.execute("UPDATE historical_events SET document = ?", (json.dumps(stripped),))
        before = self.source.read_bytes()
        self.assertEqual(self.research_events()[0]["id"], old["id"])
        self.assertFalse(self.archive.history({})["initialized"])
        self.assertFalse(self.archive.history({})["snapshots"])
        refreshed = self.archive.sync({})
        self.assertEqual(refreshed["syncSummary"]["newEvents"], [])
        self.assertTrue(self.archive.history({})["initialized"])
        self.assertEqual(self.research_events()[0]["id"], old["id"])
        self.assertEqual(self.source.read_bytes(), before)

    def test_report_revisions_and_asset_access_are_event_scoped(self):
        [research] = self.research_events()
        event_id = research["id"]
        other = self.archive.events({"category": "discovery"})["events"][0]["id"]
        with patch("event_reports.render_event_pdf", return_value=b"%PDF-test\n"):
            report = self.archive.generateEventReport({"eventId": event_id})
            self.assertEqual(report["event"]["inboxStatus"], "generated")
            self.assertFalse(report["event"]["journal"])
            entry = next(item for item in self.archive.history({})["journal"] if item["id"] == event_id)
            self.assertEqual(entry["journalReason"], "report")
            self.assertEqual(len(report["reports"]), 1)
            file = next(file for file in report["reports"][0]["files"] if file["kind"] == "pdf")
            resolved = self.archive.eventReportFile({"eventId": event_id, "fileId": file["id"]})
            self.assertEqual(Path(resolved["path"]).read_bytes(), b"%PDF-test\n")
            with self.assertRaises(ArchiveError):
                self.archive.eventReportFile({"eventId": other, "fileId": file["id"]})
            with self.assertRaises(ArchiveError) as unconfirmed:
                self.archive.generateEventReport({"eventId": event_id})
            self.assertEqual(unconfirmed.exception.code, "regeneration_confirmation_required")
            preset = {"reportTheme": "archival-provenance", "reportStyle": "annotated-record"}
            second = self.archive.generateEventReport({"eventId": event_id, "confirmRegeneration": True} | preset)
            self.assertEqual(len(second["reports"]), 2)
            self.assertEqual(second["reports"][1]["id"], report["reports"][0]["id"])
            latest = second["reports"][0]
            self.assertEqual({key: latest[key] for key in preset}, preset)
            json_id = next(asset["id"] for asset in latest["files"] if asset["kind"] == "json")
            path = self.archive.eventReportFile({"eventId": event_id, "fileId": json_id})["path"]
            document = json.loads(Path(path).read_text(encoding="utf-8"))
            self.assertEqual({key: document[key] for key in preset}, preset)
            self.assertIn("Registrar's commentary", {part["title"] for part in document["sections"]})

    def test_new_catalogue_entries_stay_player_scoped_and_deduplicate(self):
        with closing(sqlite3.connect(self.source)) as game:
            game.executescript("""
                UPDATE FCT_Game SET GameTime = 518400;
                INSERT INTO DIM_EventType VALUES
                    (1, 'Production'), (2, 'Ship Construction'), (66, 'Mineral Exhausted'), (376, 'All Minerals Exhausted'),
                    (99, 'Commander Health'), (292, 'Retirement');
                INSERT INTO FCT_GameLog VALUES
                    (8, 123, 0, 518400, 7, 1, 'Production of Mine completed at Home', 1, 0),
                    (8, 123, 0, 518400, 7, 1, 'Production of Mine completed at Home', 1, 0),
                    (8, 123, 1, 518400, 7, 1, 'Production of Secret completed at Home', 1, 0),
                    (8, 123, 0, 518400, 7, 2, 'Surveyor (Scout) built at Home and assigned to Earth Shipyard', 1, 0),
                    (8, 123, 0, 518400, 7, 66, 'Deposits of Sorium have been exhausted on Body #100', 1, 0),
                    (8, 123, 0, 518400, 7, 376, 'Deposits of Corundium have been exhausted on Body #100. This body is now exhausted of all deposits.', 1, 0),
                    (8, 123, 0, 518400, 7, 99, 'Commander Sample has been killed in an accident. Assignment prior to death: Locker', 0, 0),
                    (8, 123, 0, 518400, 7, 292, 'Administrator Sample has retired from government service at the age of 61. Current Assignment: Locker', 0, 0),
                    (8, 456, 0, 518400, 7, 292, 'Commander Foreign has retired from the service at the age of 60.', 0, 0),
                    (8, 123, 0, 518400, 7, 99, 'Commander Hidden has died of natural causes.', 3, 0);
            """)
        change = self.archive.sync({})
        self.assertEqual(len(change["syncSummary"]["newEvents"]), 6)
        checks = {
            "production": ("productionItem", "Mine"),
            "ship-construction": ("shipClass", "Scout"),
            "commander-health": ("healthObservation", "been killed in an accident"),
            "retirement": ("ageYears", 61),
        }
        for kind, (field, value) in checks.items():
            [event] = self.archive.events({"category": kind})["events"]
            self.assertEqual(event["evidence"][field], value)
        minerals = self.archive.events({"category": "mineral-exhaustion"})["events"]
        self.assertEqual({event["evidence"]["mineral"] for event in minerals}, {"Sorium", "Corundium"})
        self.assertTrue(all(event["evidence"]["bodyName"] == "Body #100" for event in minerals))
        self.assertEqual(self.archive.sync({})["syncSummary"]["newEvents"], [])

    def test_colony_appearance_and_first_population_are_distinct_observations(self):
        with closing(sqlite3.connect(self.source)) as game:
            game.executescript("""
                CREATE TABLE FCT_Population (
                    GameID INTEGER, RaceID INTEGER, PopulationID INTEGER, PopName TEXT, SystemID INTEGER,
                    SystemBodyID INTEGER, Population REAL, Capital INTEGER
                );
                CREATE TABLE DIM_PlanetaryInstallation (
                    PlanetaryInstallationID INTEGER, Name TEXT, MiningProductionValue REAL, MassRefuelling REAL
                );
                CREATE TABLE FCT_PopulationInstallations (
                    GameID INTEGER, PopID INTEGER, PlanetaryInstallationID INTEGER, Amount REAL
                );
                INSERT INTO DIM_PlanetaryInstallation VALUES
                    (12, 'Automated Mine', 1, 0), (43, 'Refuelling Station', 0, 1);
                INSERT INTO FCT_Population VALUES (8, 123, 10, 'Existing Refuelling Site', 1, 100, 0, 0);
            """)
        self.archive.sync({})
        self.assertFalse(self.archive.events({"category": "colony"})["events"])
        with closing(sqlite3.connect(self.source)) as game:
            game.executescript("""
                UPDATE FCT_Game SET GameTime = 345600;
                INSERT INTO FCT_Population VALUES
                    (8, 123, 11, 'New Mine', 1, 101, 0, 0),
                    (8, 456, 12, 'Foreign Site', 1, 101, 100, 0),
                    (8, 123, 13, 'Unexplored Site', 3, 102, 10, 0);
                INSERT INTO FCT_PopulationInstallations VALUES
                    (8, 11, 12, 300), (8, 11, 43, 2), (8, 12, 43, 99);
            """)
        new = self.archive.sync({})["syncSummary"]["newEvents"]
        self.assertEqual([event["kind"] for event in new], ["colony"])
        [appearance] = self.archive.events({"category": "colony"})["events"]
        self.assertEqual(appearance["bodyId"], 101)
        summary = appearance["evidence"]["colonyProfile"]
        self.assertEqual(summary["label"], "Resource extraction outpost")
        self.assertEqual(summary["populationMillions"], 0)
        self.assertEqual([row["amount"] for row in summary["facilities"]], [300, 2])
        self.assertFalse(self.archive.events({"category": "colony-population"})["events"])
        with patch("event_reports.render_event_pdf", return_value=b"%PDF-test\n"):
            report = self.archive.generateEventReport({"eventId": appearance["id"]})["reports"][0]
        json_id = next(file["id"] for file in report["files"] if file["kind"] == "json")
        decoded = self.archive.eventReportFile({"eventId": appearance["id"], "fileId": json_id})
        document = json.loads(Path(decoded["path"]).read_text(encoding="utf-8"))
        self.assertEqual(document["template"], "colonial")
        self.assertEqual(document["evidence"]["colonyProfile"]["facilities"][0]["name"], "Automated Mine")

        with closing(sqlite3.connect(self.source)) as game:
            game.executescript("""
                UPDATE FCT_Game SET GameTime = 432000;
                UPDATE FCT_Population SET Population = 0.25 WHERE PopulationID = 11;
                INSERT INTO FCT_Population VALUES (8, 123, 14, 'Arrivals Landing', 1, 100, 1.75, 0);
                INSERT INTO FCT_PopulationInstallations VALUES (8, 14, 43, 2);
            """)
        second = self.archive.sync({})["syncSummary"]["newEvents"]
        self.assertEqual(len(second), 3)
        sequence = [event["kind"] for event in second if "Arrivals Landing" in event["title"]]
        self.assertEqual(sequence, ["colony", "colony-population"])
        population = self.archive.events({"category": "colony-population"})["events"]
        self.assertEqual({event["evidence"]["populationMillions"] for event in population}, {0.25, 1.75})
        self.assertEqual(self.archive.sync({})["syncSummary"]["newEvents"], [])

    def test_event_evidence_backfills_without_changing_decisions_or_old_report(self):
        with closing(sqlite3.connect(self.source)) as game:
            game.executescript("""
                UPDATE FCT_Game SET GameTime = 518400;
                INSERT INTO DIM_EventType VALUES (211, 'Civilian Mining Colony'), (380, 'Mining Colony Update');
                INSERT INTO FCT_GameLog VALUES
                    (8, 123, 0, 172800, 3, 380, 'Sample Mining on Named Comet has been expanded to 11  mining complexes', 1, 0),
                    (8, 123, 0, 345600, 4, 380, 'Sample Mining on Named Comet has been expanded to 99  mining complexes', 2, 0),
                    (8, 123, 1, 432000, 5, 380, 'Sample Mining on Named Comet has been expanded to 44  mining complexes', 1, 0),
                    (8, 123, 0, 518400, 6, 211, 'Named Comet has exhausted all mineral deposits. Therefore, the civilian mining complexes at Sample Mining have been disbanded and the colony has been removed.', 1, 0),
                    (8, 123, 0, 518400, 7, 60, 'A science team led by Mina Example working on Body #100 has completed research into Safe project', 1, 0);
            """)
        self.archive.sync({})
        report_event = next(
            event for event in self.archive.events({"category": "civilian-colony"})["events"]
            if event["evidence"]["eventTypeId"] == 211
        )
        eid = report_event["id"]
        with patch("event_reports.render_event_pdf", return_value=b"%PDF-old narrative\n"):
            issued = self.archive.generateEventReport({"eventId": eid})["reports"][0]
        self.archive.eventAction({"eventId": eid, "action": "dismiss"})
        self.archive.eventAction({"eventId": eid, "action": "saveToJournal"})

        with closing(sqlite3.connect(self.archive.file)) as conn, conn:
            stored = json.loads(conn.execute("SELECT document FROM historical_events WHERE event_id = ?", (eid,)).fetchone()[0])
            thin = {key: stored["evidence"][key] for key in ("source", "gameDate", "systemId", "eventTypeId", "eventLabel")}
            stored.update(evidence=thin, summary="An earlier version stored a generic event description.")
            conn.execute("UPDATE historical_events SET document = ? WHERE event_id = ?", (json.dumps(stored), eid))
        baseline = self.source.read_bytes()
        state = self.archive.sync({})
        self.assertEqual(state["syncSummary"]["newEvents"], [])
        linked = self.archive.eventReport({"eventId": eid})
        enriched = linked["event"]
        self.assertTrue(enriched["journal"])
        self.assertEqual(enriched["inboxStatus"], "generated")
        with self.archive.connect() as conn:
            flags = conn.execute("SELECT status, journal FROM historical_event_state WHERE event_id = ?", (eid,)).fetchone()
        self.assertEqual((flags["status"], flags["journal"]), ("dismissed", 1))
        self.assertEqual(enriched["evidence"]["locationLabel"], "Named Comet, Home")
        self.assertIsNone(enriched["bodyId"])
        self.assertEqual(enriched["evidence"]["participants"], [{"role": "Civilian operator", "name": "Sample Mining"}])
        earlier = enriched["evidence"]["relatedRecords"]
        self.assertEqual(len(earlier), 1)
        self.assertIn("11 complexes", earlier[0]["summary"])
        self.assertEqual(linked["reports"][0]["id"], issued["id"])
        file_id = next(file["id"] for file in issued["files"] if file["kind"] == "pdf")
        file_info = self.archive.eventReportFile({"eventId": eid, "fileId": file_id})
        self.assertEqual(Path(file_info["path"]).read_bytes(), b"%PDF-old narrative\n")
        science = self.research_events()[0]
        self.assertEqual(science["evidence"]["participants"], [{"role": "Science team lead", "name": "Mina Example"}])
        self.assertEqual(science["evidence"]["locationLabel"], "Body #100, Home")
        self.assertEqual(self.source.read_bytes(), baseline)

    def test_terrain_transition_uses_dated_log_and_separate_later_body_context(self):
        with closing(sqlite3.connect(self.source)) as game:
            game.executescript("""
                ALTER TABLE FCT_SystemBody ADD COLUMN DominantTerrain INTEGER;
                ALTER TABLE FCT_SystemBody ADD COLUMN SurfaceTemp REAL;
                UPDATE FCT_SystemBody SET DominantTerrain = 3, SurfaceTemp = 237.15 WHERE SystemBodyID = 100;
                CREATE TABLE DIM_PlanetaryTerrain (TerrainID INTEGER, Name TEXT, Abbreviation TEXT);
                INSERT INTO DIM_PlanetaryTerrain VALUES
                    (68, 'Regolith Plains', 'RGP'), (22, 'Cold Desert', 'CDT'), (3, 'Ice Fields', 'ICE');
                CREATE TABLE FCT_SystemBodyName (GameID INTEGER, RaceID INTEGER, SystemID INTEGER, SystemBodyID INTEGER, Name TEXT);
                INSERT INTO FCT_SystemBodyName VALUES (8, 123, 1, 100, 'Polaris');
                CREATE TABLE FCT_Population (
                    GameID INTEGER, RaceID INTEGER, PopulationID INTEGER, PopName TEXT, SystemID INTEGER,
                    SystemBodyID INTEGER, Population REAL
                );
                INSERT INTO FCT_Population VALUES (8, 123, 400, 'Polaris', 1, 100, 0.1), (8, 123, 401, 'Mine', 1, 101, 0);
                INSERT INTO DIM_EventType VALUES (284, 'Change to Dominant Terrain'), (77, 'Terraforming Report'), (179, 'Breathable Atmosphere');
                UPDATE FCT_Game SET GameTime = 518400;
                INSERT INTO FCT_GameLog VALUES
                    (8, 123, 0, 259200, 5, 284, 'Due to a change in environmental conditions, the dominant terrain on Polaris has changed from Regolith Plains to Cold Desert', 1, 400),
                    (8, 123, 0, 259200, 5, 77, 'Different body at the same timestamp', 1, 401),
                    (8, 123, 0, 259201, 5, 77, 'Different timestamp at the same body', 1, 400),
                    (8, 123, 1, 259200, 5, 77, 'Unapproved record', 1, 400),
                    (8, 456, 0, 259200, 5, 77, 'Foreign report', 1, 400),
                    (8, 123, 0, 259200, 5, 179, 'Same timestamp, same owned site', 1, 400);
            """)
        self.archive.sync({})
        [terrain] = self.archive.events({"category": "terrain"})["events"]
        eid = terrain["id"]
        with closing(sqlite3.connect(self.archive.file)) as conn, conn:
            record = json.loads(conn.execute("SELECT document FROM historical_events WHERE event_id = ?", (eid,)).fetchone()[0])
            record["evidence"] = {"source": "save-log", "eventTypeId": 284, "systemId": 1, "gameDate": "2050-01-04"}
            conn.execute("UPDATE historical_events SET document = ? WHERE event_id = ?", (json.dumps(record), eid))
        self.archive.eventAction({"eventId": eid, "action": "dismiss"})
        before = self.source.read_bytes()
        refreshed = self.archive.sync({})
        self.assertFalse(refreshed["syncSummary"]["newEvents"])
        [terrain] = self.archive.events({"category": "terrain"})["events"]
        self.assertEqual(terrain["id"], eid)
        self.assertEqual(terrain["bodyId"], 100)
        self.assertEqual(terrain["inboxStatus"], "dismissed")
        evidence = terrain["evidence"]
        self.assertEqual(evidence["locationLabel"], "Polaris, Home")
        self.assertEqual(evidence["previousTerrain"], "Regolith Plains")
        self.assertEqual(evidence["newTerrain"], "Cold Desert")
        self.assertEqual(evidence["statedCause"], "A change in environmental conditions")
        self.assertEqual(evidence["terrainCatalogue"]["new"]["id"], 22)
        self.assertEqual(evidence["currentContext"]["gameDate"], "2050-01-07")
        context = {item["label"]: item["value"] for item in evidence["currentContext"]["facts"]}
        self.assertEqual(context["Dominant terrain"], "Ice Fields")
        self.assertEqual(context["Mean surface temperature"], "-36.00 °C")
        [related] = evidence["relatedRecords"]
        self.assertEqual(related["title"], "Breathable Atmosphere")
        self.assertEqual(self.source.read_bytes(), before)

    def test_terraforming_backfills_standalone_milestones_and_reuses_terrain_events(self):
        with closing(sqlite3.connect(self.source)) as game:
            game.executescript("""
                CREATE TABLE FCT_Population (
                    GameID INTEGER, RaceID INTEGER, PopulationID INTEGER, PopName TEXT, SystemID INTEGER,
                    SystemBodyID INTEGER, Population REAL
                );
                INSERT INTO FCT_Population VALUES (8, 123, 400, 'Cinder', 1, 100, 0.1);
                INSERT INTO DIM_EventType VALUES (76, 'Gas Removed'), (77, 'Terraforming Report'),
                    (81, 'Ice Sheet Melted'), (179, 'Breathable Atmosphere'),
                    (284, 'Change to Dominant Terrain'), (316, 'Ice Sheet Frozen');
                INSERT INTO FCT_GameLog VALUES
                    (8, 123, 0, 100, 1, 76, 'All traces of Methane have been removed from the atmosphere of Cinder', 1, 400),
                    (8, 123, 0, 100, 1, 76, 'All traces of Methane have been removed from the atmosphere of Cinder', 1, 400),
                    (8, 123, 0, 100, 1, 284, 'Due to a change in environmental conditions, the dominant terrain on Cinder has changed from Regolith Plains to Cold Desert', 1, 400),
                    (8, 123, 0, 200, 1, 76, 'Removal of Hydrogen from the atmosphere of Cinder has reached the required level', 1, 400),
                    (8, 123, 0, 300, 1, 77, 'Addition of Argon to the atmosphere of Cinder has reached the required level', 1, 400),
                    (8, 123, 0, 400, 1, 81, 'Ice sheets have melted in the northern hemisphere of Cinder.', 1, 400),
                    (8, 123, 0, 500, 1, 316, 'The ice sheet on Cinder has frozen', 1, 400),
                    (8, 123, 0, 600, 1, 179, 'The atmosphere of Cinder is now breathable', 1, 400),
                    (8, 123, 0, 700, 1, 284, 'Due to terraforming, the dominant terrain on Cinder has changed from Cold Desert to Temperate Forest', 1, 400),
                    (8, 123, 0, 800, 1, 284, 'Due to a loss of atmospheric pressure, the dominant terrain on Cinder has changed from Temperate Forest to Regolith Plains', 1, 400),
                    (8, 123, 1, 100, 1, 77, 'Spacemaster event', 1, 400),
                    (8, 456, 0, 100, 1, 77, 'Foreign event', 1, 0),
                    (8, 123, 0, 100, 1, 77, 'An event in an unknown system', 3, 0);
            """)
        old_types = {key: event for key, event in EVENT_TYPES.items() if event[0] != "terraforming"}
        with patch("source.EVENT_TYPES", old_types):
            self.archive.sync({})
        old_terrain = self.archive.events({"category": "terrain"})["events"]
        old_ids = {event["id"] for event in old_terrain}
        companion = next(event for event in old_terrain if event["evidence"].get("newTerrain") == "Cold Desert")
        self.archive.eventAction({"eventId": companion["id"], "action": "saveToJournal"})
        self.archive.eventAction({"eventId": companion["id"], "action": "dismiss"})

        before = self.source.read_bytes()
        self.archive.sync({})
        archived = self.archive.events({"category": "terraforming"})
        events = archived["events"]
        self.assertEqual(len(events), 8)
        self.assertEqual({event["id"] for event in self.archive.events({"category": "terrain"})["events"]}, old_ids)
        by_outcome = {event["evidence"]["terraformingOutcome"]: event for event in events if event["kind"] == "terraforming"}
        self.assertEqual(set(by_outcome), {"gas-removed", "gas-removal-target", "gas-addition-target",
                                           "ice-melted", "ice-frozen", "breathable-atmosphere"})
        self.assertEqual(by_outcome["gas-removed"]["evidence"]["terraformingGas"], "Methane")
        self.assertEqual(by_outcome["gas-addition-target"]["evidence"]["terraformingGas"], "Argon")
        self.assertIn("northern hemisphere", by_outcome["ice-melted"]["evidence"]["logText"])
        self.assertTrue(all(event["bodyId"] == 100 for event in events))
        by_id = {event["id"]: event for event in events}
        self.assertEqual(by_id[companion["id"]]["inboxStatus"], "dismissed")
        self.assertTrue(by_id[companion["id"]]["journal"])
        self.assertEqual(by_id[companion["id"]]["evidence"]["relatedRecords"][0]["title"], "Gas Removed")
        explicit = next(event for event in events if event["evidence"].get("newTerrain") == "Temperate Forest")
        self.assertEqual(explicit["evidence"]["statedCause"], "Terraforming")
        timeline = self.archive.history({"category": "terraforming"})["timeline"]
        self.assertEqual({event["id"] for event in timeline}, set(by_id))
        pending = [event["id"] for event in archived["suggestions"]]
        self.assertEqual(self.archive.dismissEvents({"eventIds": pending})["dismissedCount"], 7)
        self.archive.sync({})
        refreshed = self.archive.events({"category": "terraforming"})
        self.assertEqual({event["id"] for event in refreshed["events"]}, set(by_id))
        self.assertFalse(refreshed["suggestions"])
        self.assertEqual(self.source.read_bytes(), before)


if __name__ == "__main__":
    unittest.main()
