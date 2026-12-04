"""Offline reconstructions foreground the recorded event and keep its outcome intact."""

import unittest

from event_reports import prepare_event_report
from event_story import RECONSTRUCTIONS, offline_reconstruction


class EventStoryTests(unittest.TestCase):
    def test_medical_retirement_leads_with_specific_cause_and_explicit_personal_outcome(self):
        name = "Rear Admiral Rowan Ellis"
        raw = f"{name} has developed a severe medical problem that has forced them to retire. Assignment prior to retirement: Academy Commandant: Selene"
        event = {
            "id": "fixture-retirement", "kind": "commander-health", "title": "Commander health event",
            "gameDate": "2261-05-03", "summary": "Medical retirement", "evidence": {
                "source": "save-log", "commanderName": name, "logText": raw,
                "healthObservation": "developed a severe medical problem that forced retirement",
                "healthOutcome": "forced-retirement", "assignmentAtEvent": "Academy Commandant: Selene",
            },
        }
        report = prepare_event_report(event=event, campaign={})
        source = next(s for s in report["sections"] if s["kind"] == "source")
        self.assertEqual(source["paragraphs"], [raw])
        fiction = report["sections"][-1]["paragraphs"]
        self.assertIn(name, fiction[0])
        self.assertIn("retirement", fiction[0])
        diagnoses = {"glaucoma", "inner-ear disorder", "heart rhythm disorder"}
        diagnosis, = (d for d in diagnoses if d in fiction[0])
        self.assertNotIn(diagnosis, str(report["sections"][:-1]))
        self.assertIn("academy on Selene", fiction[1])
        self.assertIn("goodbye", fiction[-1])
        self.assertLessEqual(len(" ".join(fiction).split()), 120)
        self.assertEqual(report["sections"][-1], prepare_event_report(event=event, campaign={})["sections"][-1])

    def test_outcomes_and_postings_change_the_scene(self):
        event = {"kind": "commander-health", "commanderName": "Dr Ellis", "eventId": "fixture",
                 "personnelAssignmentStatus": "unassigned", "assignmentAtEvent": "Unassigned"}
        medical = offline_reconstruction(event | {"healthOutcome": "forced-retirement"})
        self.assertIn("service was over", medical[-1])
        self.assertNotIn("command", " ".join(medical))
        for observation, phrase in (("been killed in an accident", "had died in an accident"),
                                    ("died of natural causes", "had died of natural causes")):
            death = offline_reconstruction(event | {"healthOutcome": "death", "healthObservation": observation})
            self.assertIn(phrase, death[0])
            self.assertNotIn("retirement", " ".join(death))
        ongoing = offline_reconstruction(event | {"healthOutcome": "ongoing-health-impact"})
        self.assertNotIn("retirement", " ".join(ongoing))

    def test_each_event_family_has_a_short_finished_scene(self):
        for kind in {*RECONSTRUCTIONS, "aurora-event"}:
            with self.subTest(kind=kind):
                scene = offline_reconstruction({"kind": kind, "title": "Historical event", "summary": "The scout returned."})
                self.assertLessEqual(len(" ".join(scene).split()), 125)
                self.assertGreaterEqual(len(scene), 2)
                self.assertTrue(all(p.endswith((".", ".”", "?”")) for p in scene))
                self.assertNotIn("None", " ".join(scene))

    def test_native_catalogue_events_keep_the_payload_subject_or_exact_message(self):
        cases = (
            ("Orders Completed", "Leda has completed orders. Orbiting Test IV", ("Leda", "Orbiting Test IV")),
            ("Command Assignment", "Ellis Vale assigned as Commanding Officer of Tempest", ("Ellis Vale", "Tempest")),
            ("New Ground Force Officer", "Alex West Ground Combat Training 15%", ("Alex West",)),
            ("Original custom event", "The relay at North Point has fallen silent.", ("The relay at North Point has fallen silent.",)),
        )
        for title, message, expected in cases:
            with self.subTest(title=title):
                story = " ".join(offline_reconstruction({"kind": "aurora-event", "title": title, "logEntry": message}))
                for value in expected:
                    self.assertIn(value, story)
