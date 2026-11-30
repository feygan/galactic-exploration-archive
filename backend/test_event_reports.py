"""Historical report template, output, and provider-boundary tests."""

from copy import deepcopy
from io import BytesIO
import json
import os
import unittest
from unittest.mock import patch

from ai_provider import AIProviderError, generate_event_narrative
from event_reports import compose_event_report, event_report_templates, prepare_event_report, report_preset
from source import ArchiveError
from test_ai_provider import FakeTransport, text_transport


EVENT = {
    "id": "event-mock-1", "kind": "research", "title": "Research completed",
    "summary": "The player event log records a research completion.",
    "gameDate": "2254-09-23", "systemId": 39, "systemName": "Sol", "provenance": "save-log",
    "evidence": {"source": "save-log", "eventTypeId": 60, "systemId": 39, "gameDate": "2254-09-23"},
}
CAMPAIGN = {"gameId": 400, "raceId": 91, "identity": {"raceTitle": "United Earth Coalition"}}


def account_transport():
    payload = json.dumps({"account": ["The science team logged a completion on Earth."],
                          "vignette": "An unnamed reader traced the new entry with a fingertip."})
    return FakeTransport({"id": "resp_fixture", "status": "completed", "output": [
        {"type": "message", "content": [{"type": "output_text", "text": payload}]},
    ]})


class EventReportTests(unittest.TestCase):
    def test_template_styles_and_unavailable_source(self):
        expected = {"scientific", "military", "diplomatic", "colonial", "exploration"}
        choices = event_report_templates(EVENT)
        self.assertEqual({value["id"] for value in choices["templates"]}, expected)
        self.assertEqual(choices["defaultTemplate"], "scientific")
        self.assertEqual(event_report_templates({"kind": "ship-destruction"})["defaultTemplate"], "military")
        for template in expected:
            with self.subTest(template=template):
                document = prepare_event_report(event=EVENT, campaign=CAMPAIGN, template=template)
                self.assertEqual(document["template"], template)
                self.assertEqual(document["sections"][0]["kind"], "account")
                self.assertEqual(next(item["value"] for item in document["briefing"] if item["label"] == "Location"), "Sol")
        invalid = EVENT | {"evidence": {"source": "speculation"}, "provenance": ""}
        with self.assertRaisesRegex(ArchiveError, "verified archive record"):
            prepare_event_report(event=invalid, campaign=CAMPAIGN)

    def test_offline_export_preserves_date_origin_and_does_not_call_provider(self):
        try:
            from pypdf import PdfReader
        except ImportError:
            self.skipTest("PDF runtime dependencies unavailable")
        observation = EVENT | {
            "kind": "colony-observed", "title": "Colony observed", "summary": "A colony entered the archive.",
            "provenance": "sync-observation", "evidence": {"source": "sync-observation"},
        }
        with patch("event_reports.generate_event_narrative") as provider:
            result = compose_event_report(event=observation, campaign=CAMPAIGN)
            provider.assert_not_called()
        document = json.loads(json.dumps(result["document"]))
        self.assertEqual(document["eventId"], EVENT["id"])
        self.assertEqual(document["template"], "colonial")
        self.assertEqual(document["provider"], "local")
        page = PdfReader(BytesIO(result["pdf"]))
        text = "\n".join(part.extract_text() for part in page.pages)
        self.assertEqual(page.metadata.author, "United Earth Coalition")
        self.assertIn("Observation date 23 September 2254", " ".join(text.split()))
        self.assertIn("foundation or arrival date is unknown", " ".join(text.split()))
        self.assertNotIn(EVENT["id"], text)
        self.assertNotIn("AI-assisted", text)

    def test_hosted_account_and_fiction_keep_verified_facts_separate(self):
        note = {
            "account": ["The team tracked the milestone.", "A second paragraph."],
            "vignette": "An unnamed clerk made room for the new line in the building's register.",
            "provider": "openai", "model": "test-model", "request_id": "req_test", "response_id": "resp_test",
        }
        untouched = deepcopy(EVENT)
        preset = report_preset({"reportTheme": "discovery-and-research", "reportStyle": "public-bulletin"})
        with patch("event_reports.generate_event_narrative", return_value=note) as provider, \
             patch("event_reports.render_event_pdf", return_value=b"pdf"):
            result = compose_event_report(event=EVENT, campaign=CAMPAIGN, provider="openai", model="test-model", preset=preset)
        self.assertEqual(EVENT, untouched)
        sent = provider.call_args.args[0]
        self.assertIn("Focus on the named project", provider.call_args.kwargs["preset_direction"])
        self.assertIn("Use plain language", provider.call_args.kwargs["preset_direction"])
        self.assertNotIn("eventTypeId", sent)
        self.assertNotIn("systemId", sent)
        self.assertEqual(sent["civilisationName"], CAMPAIGN["identity"]["raceTitle"])
        self.assertEqual(result["model"], note["model"])
        document = result["document"]
        self.assertEqual(document["sections"][0]["title"], "What changed")
        self.assertEqual(document["reportTheme"], "discovery-and-research")
        self.assertNotIn("reportTheme", document["evidence"])
        self.assertEqual(document["sections"][0]["kind"], "account")
        self.assertEqual(document["sections"][-1]["kind"], "fiction")
        self.assertIn("second paragraph", str(document["sections"][0]))
        self.assertNotIn("A second paragraph", str(document["briefing"]))
        self.assertNotIn("unnamed clerk", str(document["evidence"]))
        self.assertEqual(document["provenance"]["ai"]["responseId"], "resp_test")

    def test_event_provider_projection_and_model_reasoning(self):
        evidence = {
            "source": "save-log", "systemName": "Sol", "template": "scientific",
            "gameDate": "2254-09-23", "kind": "research", "title": "Research completed",
            "summary": "A" * 640, "eventId": "private-id", "databasePath": "C:\\private.db",
            "unconfirmedContact": "Hidden race", "notes": "Private event note",
            "logEntry": "A verified log line", "bodyName": "Earth",
            "participants": [{"name": "Ashley Short", "role": "Team lead", "personnelId": "private-id"}],
            "currentContext": {"gameDate": "2254-09-28", "facts": [{"label": "Facilities", "value": "100", "notes": "private"}]},
            "relatedRecords": [{"title": "Validated predecessor", "gameDate": "2253-01-01", "summary": "A related event", "secret": "private"}],
        }
        with patch.dict(os.environ, {"OPENAI_API_KEY": "fake-event-report-test-key"}):
            for model in ("gpt-4.1-mini", "gpt-6.2-astra"):
                transport = account_transport()
                note = generate_event_narrative(evidence, model=model, transport=transport)
                self.assertEqual(note["provider"], "openai")
                facts = json.loads(transport.payload["input"])
                self.assertEqual(set(facts), {"source", "systemName", "template", "gameDate", "kind", "title", "summary",
                                             "logEntry", "bodyName", "participants", "currentContext", "relatedRecords"})
                self.assertNotIn("private", json.dumps(facts))
                self.assertIn("Ashley Short", json.dumps(facts))
                self.assertEqual(len(facts["summary"]), 600)
                self.assertFalse(transport.payload["store"])
                self.assertIn("An observation date is not necessarily", transport.payload["instructions"])
                if model == "gpt-6.2-astra":
                    self.assertEqual(transport.payload["reasoning"], {"effort": "low"})
                    self.assertEqual(transport.payload["max_output_tokens"], 4096)
                else:
                    self.assertNotIn("reasoning", transport.payload)
                    self.assertEqual(transport.payload["max_output_tokens"], 768)
            with self.assertRaises(AIProviderError):
                generate_event_narrative(evidence | {"source": "unapproved"}, model="gpt-4.1-mini", transport=text_transport())
            with self.assertRaisesRegex(AIProviderError, "usable event account"):
                generate_event_narrative(evidence, model="gpt-4.1-mini", transport=text_transport())

    def test_offline_mining_article_links_named_operator_site_and_prior_activity(self):
        event = EVENT | {"kind": "civilian-colony", "evidence": {
            "source": "save-log", "bodyName": "Van Biesbroeck", "civilianOperator": "Ramón Mining and Refining",
            "civilianMiningActivity": "closure", "locationLabel": "Van Biesbroeck, Sol",
            "logText": "The mining complexes were disbanded and the colony was removed.",
            "relatedRecords": [{"title": "Mining expansion", "gameDate": "2251-04-18", "summary": "Ramón Mining and Refining expanded to 11 complexes.", "provenance": "save-log"}],
        }}
        document = prepare_event_report(event=event, campaign=CAMPAIGN)
        self.assertEqual(document["headline"], "Ramón Mining and Refining shuts down on Van Biesbroeck")
        self.assertEqual(document["subtitle"], "Van Biesbroeck, Sol")
        self.assertIn("11 complexes", str(document["sections"][0]))
        self.assertIn("18 April 2251", str(document["sections"][0]))
        self.assertTrue(any(item["label"] == "Participants" and "Ramón Mining and Refining" in item["value"] for item in document["briefing"]))

    def test_terrain_account_records_transition_and_separates_imagined_fieldwork(self):
        event = EVENT | {"gameDate": "2251-12-14", "kind": "terrain", "evidence": {
            "source": "save-log", "bodyName": "Mars", "previousTerrain": "Regolith Plains", "newTerrain": "Cold Desert",
            "statedCause": "a change in environmental conditions",
            "currentContext": {"gameDate": "2254-09-23", "facts": [{"label": "Dominant terrain", "value": "Other terrain"}]},
        }}
        report = prepare_event_report(event=event, campaign=CAMPAIGN)
        self.assertIn("Cold Desert", report["headline"])
        self.assertEqual(next(item["value"] for item in report["briefing"] if item["label"] == "Terrain"), "Regolith Plains to Cold Desert")
        self.assertNotIn("Other terrain", str(report["sections"][0]))
        self.assertEqual(report["evidence"]["currentContext"]["gameDate"], "2254-09-23")
        self.assertEqual(report["sections"][-1]["kind"], "fiction")
        self.assertIn("survey driver", str(report["sections"][-1]))
        self.assertNotIn("survey driver", str(report["evidence"]))
        self.assertEqual(report["provenance"]["fiction"]["method"], "local")

    def test_research_opening_stays_specific_with_hosted_continuation(self):
        event = EVENT | {"evidence": {
            "source": "save-log", "researchProject": "Genome Sequence Research", "researchLead": "Ada Reed",
            "reportedLocation": "Earth", "currentContext": {"gameDate": "2255-01-02", "facts": [
                {"label": "Project description in the technology catalogue", "value": "Background technology for further in-game genetics research."},
                {"label": "Research field in the technology catalogue", "value": "Biology / Genetics"},
                {"label": "Ada's current assignment", "value": "Later Study"},
            ]},
        }}
        narrative = {"account": ["The catalogue places the completed work within the broader genetics programme."],
                     "vignette": "The technician left the bench lamp on for the next shift.", "model": "gpt-6.2-sol"}
        with patch("event_reports.generate_event_narrative", return_value=narrative) as provider, \
             patch("event_reports.render_event_pdf", return_value=b"pdf"):
            report = compose_event_report(event=event, campaign=CAMPAIGN, provider="openai", model=narrative["model"])["document"]
        evidence = provider.call_args.args[0]
        self.assertIn("Ada Reed completed Genome Sequence Research on Earth in Sol on 23 September 2254", evidence["eventLead"])
        self.assertIn("Background technology", evidence["researchPurpose"])
        self.assertEqual(evidence["researchField"], "Biology / Genetics")
        self.assertNotIn("Later Study", evidence["eventLead"])
        self.assertEqual(report["sections"][0]["paragraphs"], [evidence["eventLead"], *narrative["account"]])
        self.assertEqual(report["sections"][-1]["paragraphs"], [narrative["vignette"]])

    def test_offline_personnel_and_mineral_report_preserve_outcome(self):
        health = EVENT | {"kind": "commander-health", "title": "Commander health event", "systemName": None,
                          "evidence": {"source": "save-log", "commanderName": "Scientist Ellis Vale",
                                       "healthObservation": "died of natural causes", "healthOutcome": "death",
                                       "recordDetails": [{"label": "Assignment prior to death", "value": "Unassigned"}]}}
        report = prepare_event_report(event=health, campaign=CAMPAIGN)
        self.assertEqual(report["headline"], "Scientist Ellis Vale dies of natural causes")
        self.assertEqual(report["evidence"]["personnelAssignmentStatus"], "unassigned")
        self.assertIn("no active assignment", str(report["sections"][0]))
        self.assertIn("share a memory", str(report["sections"][-1]))
        self.assertNotIn("relief officer", str(report["sections"]))

        event = EVENT | {"kind": "mineral-exhaustion", "systemName": "Lalande 21185", "evidence": {
            "source": "save-log", "mineral": "Neutronium", "bodyName": "Lalande 21185 II", "eventTypeId": 376,
        }}
        report = prepare_event_report(event=event, campaign=CAMPAIGN)
        self.assertEqual(report["headline"], "Neutronium deposits exhausted on Lalande 21185 II")
        self.assertIn("all mineral deposits", str(report["sections"][0]))
        self.assertNotIn("closed", str(report["sections"][0]))
        limited = prepare_event_report(event=event | {"evidence": event["evidence"] | {"eventTypeId": 66}}, campaign=CAMPAIGN)
        self.assertNotIn("all mineral deposits", str(limited["sections"][0]))

    def test_mineral_exhaustion_direction_and_boolean_are_sent_to_provider(self):
        evidence = EVENT | {"source": "save-log", "template": "colonial", "kind": "mineral-exhaustion", "mineral": "Neutronium",
                            "bodyName": "Lalande 21185 II", "allDepositsExhausted": False}
        with patch.dict(os.environ, {"OPENAI_API_KEY": "fake-event-report-test-key"}):
            transport = account_transport()
            generate_event_narrative(evidence, model="gpt-6.2-sol", transport=transport)
        facts = json.loads(transport.payload["input"])
        self.assertEqual(facts["bodyName"], "Lalande 21185 II")
        self.assertIs(facts["allDepositsExhausted"], False)
        self.assertIn("Exhaustion alone does not establish closure", transport.payload["instructions"])


if __name__ == "__main__":
    unittest.main()
