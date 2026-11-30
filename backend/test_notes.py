"""Ensure private notes have the same visibility and lifespan as their targets."""

from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from archive import Archive
from notes import read_event_note, visible_event_notes, write_event_note
from source import ArchiveError
from test_archive import make_game_file


class EventNotesTest(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.directory = Path(directory.name)
        self.archive = Archive(self.directory / "archive")
        self.source = self.directory / "test-save.db"
        make_game_file(self.source)
        self.source_before = self.source.read_bytes()
        self.archive.setup({"databasePath": str(self.source), "gameId": 8, "raceId": 123})
        [event] = self.archive.events({"category": "research"})["events"]
        self.event = event

    def note(self, text=None, event_id=None):
        request = {"eventId": event_id or self.event["id"]}
        with self.archive.connect(write=text is not None) as conn:
            _, record = self.archive.read_record(conn)
            if text is None:
                return read_event_note(conn, record, request)
            return write_event_note(conn, record, request | {"text": text})

    def test_save_update_persist_through_sync_dismiss_and_delete(self):
        self.assertIsNone(self.note()["updatedAt"])
        first = self.note("  Recheck the log.\nLook for the follow-up.  ")
        self.assertEqual(first["text"], "Recheck the log.\nLook for the follow-up.")
        self.assertTrue(first["updatedAt"])
        self.assertEqual(first, self.note("Recheck the log.\nLook for the follow-up."))
        self.archive.eventAction({"eventId": self.event["id"], "action": "dismiss"})
        self.archive.sync({})
        self.archive = Archive(self.directory / "archive")
        self.assertEqual(self.note(), first)
        edited = self.note("Follow-up checked.")
        self.assertEqual(self.note(), edited)
        self.assertEqual(self.note(""), {"eventId": self.event["id"], "text": "", "updatedAt": None})
        self.assertEqual(self.note()["text"], "")
        with self.archive.connect() as conn:
            _, record = self.archive.read_record(conn)
            self.assertFalse(list(visible_event_notes(conn, record)))
        self.assertEqual(self.source.read_bytes(), self.source_before)

    def test_unknown_targets_and_oversized_payloads_are_rejected(self):
        with self.assertRaises(ArchiveError):
            self.note("Secret", event_id="nonexistent")
        with self.assertRaises(ArchiveError):
            self.note("x" * 4001)
        self.assertFalse(self.note()["text"])

    def test_search_can_list_notes_only_for_currently_visible_events(self):
        self.note("Recheck the archive.")
        with self.archive.connect() as conn:
            _, record = self.archive.read_record(conn)
            [item] = visible_event_notes(conn, record)
            self.assertEqual(item["event"]["systemId"], self.event["systemId"])
            self.assertEqual(item["text"], "Recheck the archive.")
            del record["campaign"]["systems"][str(self.event["systemId"])]
            self.assertFalse(list(visible_event_notes(conn, record)))
            with self.assertRaises(ArchiveError):
                read_event_note(conn, record, {"eventId": self.event["id"]})


if __name__ == "__main__":
    unittest.main()
