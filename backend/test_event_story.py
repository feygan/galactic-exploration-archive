"""Offline reconstructions stop at the incident and stay separate from source facts."""

import unittest

from event_reports import prepare_event_report
from event_story import offline_reconstruction


class EventStoryTests(unittest.TestCase):
    def test_medical_retirement_stays_in_the_consultation_and_only_invents_in_fiction(self):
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
        self.assertEqual(next(s for s in report["sections"] if s["kind"] == "source")["paragraphs"], [raw])
        scene, = report["sections"][-1]["paragraphs"]
        self.assertIn(name, scene)
        self.assertIn("academy on Selene", scene)
        self.assertTrue(scene.endswith("Medical retirement took effect that day."))
        diagnosis, = (d for d in ("glaucoma", "inner-ear disorder", "heart rhythm disorder") if d in scene)
        self.assertNotIn(diagnosis, str(report["sections"][:-1]))
        self.assertEqual(report["sections"][-1], prepare_event_report(event=event, campaign={})["sections"][-1])

    def test_accidental_death_ends_at_the_death_and_keeps_unrelated_posting_in_the_record(self):
        name = "Scientist Lina Voss"
        assignment = "Research Project: Stellar Survey"
        raw = f"{name} has been killed in an accident. Assignment prior to death: {assignment}"
        event = {"kind": "commander-health", "id": "fixture-accident", "title": "Commander health event",
                 "gameDate": "2260-08-06", "evidence": {"source": "save-log", "commanderName": name, "logText": raw,
                    "healthObservation": "been killed in an accident", "healthOutcome": "death", "assignmentAtEvent": assignment}}
        seen = set()
        for i in range(25):
            report = prepare_event_report(event=event | {"id": f"fixture-{i}"}, campaign={})
            scene, = report["sections"][-1]["paragraphs"]
            self.assertIn(assignment, str(report["sections"][0]))
            self.assertIn(name, scene)
            self.assertNotIn("Stellar Survey", scene)
            self.assertRegex(scene.rsplit(". ", 1)[-1], r"died|killed")
            seen.add(scene)
        self.assertGreater(len(seen), 1)

    def test_other_medical_outcomes_do_not_imply_an_accident_or_retirement(self):
        event = {"kind": "commander-health", "commanderName": "Dr Ellis", "eventId": "fixture",
                 "personnelAssignmentStatus": "unassigned", "assignmentAtEvent": "Unassigned"}
        natural, = offline_reconstruction(event | {"healthOutcome": "death", "healthObservation": "died of natural causes"})
        self.assertRegex(natural, r"blood vessel|heart attack")
        self.assertNotRegex(natural, r"accident|retirement")
        ongoing, = offline_reconstruction(event | {"healthOutcome": "ongoing-health-impact"})
        self.assertIn("symptoms to persist", ongoing)
        self.assertNotRegex(ongoing, r"retirement|command")
        acute, = offline_reconstruction(event | {"healthOutcome": "medical-problem"})
        self.assertNotIn("persist", acute)
        self.assertEqual(offline_reconstruction(event | {"healthOutcome": "death"}), ())

    def test_system_alone_is_not_a_local_building_or_body(self):
        event = {"kind": "commander-health", "commanderName": "Rowan Ellis", "systemName": "Selene", "location": "Selene",
                 "healthOutcome": "death", "healthObservation": "been killed in an accident"}
        scene, = offline_reconstruction(event)
        self.assertIn("in the Selene system", scene)
        self.assertNotIn("at Selene", scene)
        scene, = offline_reconstruction(event | {"bodyName": "East Landing"})
        self.assertIn("at East Landing", scene)

    def test_native_events_centre_the_recorded_person_or_unit(self):
        cases = (
            ("Orders Completed", "Leda has completed orders. Orbiting Test IV", ("Leda", "Orbiting Test IV")),
            ("Command Assignment", "Ellis Vale assigned as Commanding Officer of Tempest", ("Ellis Vale", "Tempest")),
            ("New Ground Force Officer", "Alex West Ground Combat Training 15%", ("Alex West",)),
        )
        for title, message, expected in cases:
            with self.subTest(title=title):
                scene, = offline_reconstruction({"kind": "aurora-event", "title": title, "logEntry": message})
                for value in expected:
                    self.assertIn(value, scene)

    def test_sparse_unrecognised_event_keeps_original_entry_without_standin_scene(self):
        log = "The relay at North Point has fallen silent."
        event = {"kind": "aurora-event", "id": "fixture-relay", "title": "Custom event",
                 "gameDate": "2260-08-06", "evidence": {"source": "save-log", "logText": log}}
        report = prepare_event_report(event=event, campaign={})
        self.assertIn(log, str(report["sections"]))
        self.assertNotIn("fiction", [s["kind"] for s in report["sections"]])

    def test_fieldwork_and_mining_end_with_the_observed_result(self):
        for evidence, ending in (
            ({"kind": "archaeology", "title": "Ruin recovery", "bodyName": "Outer Moon"}, "in the sling."),
            ({"kind": "mineral-exhaustion", "mineral": "Duranium", "allDepositsExhausted": False}, "known Duranium deposits."),
            ({"kind": "minerals", "title": "Unknown"}, None),
            ({"kind": "terrain", "newTerrain": "Cold Desert", "previousTerrain": "Regolith"}, "terrain Cold Desert."),
            ({"kind": "civilian-colony", "miningOutcome": "closure", "companyName": "West Mining"}, "for West Mining."),
        ):
            with self.subTest(evidence=evidence):
                scenes = offline_reconstruction(evidence)
                if ending:
                    scene, = scenes
                    self.assertTrue(scene.endswith(ending))
                else:
                    self.assertFalse(scenes)
