"""Grounded creative reports and the mocked hosted provider contract."""

from copy import deepcopy
from io import BytesIO
import json
from os import environ
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from source import ArchiveError
from stellar_story import approved_facts, compose_report, templates
from test_ai_provider import FakeTransport


CAMPAIGN = {"gameId": 7, "raceId": 11, "identity": {"raceTitle": "United Earth Coalition"}}
PRIMARY = {"name": "Star A", "systemId": 2, "starId": 5, "spectralType": "G8V", "luminositySolar": 0.68}
SECONDARY = {"name": "Star B", "systemId": 2, "starId": 6, "parentStarId": 5, "spectralType": "M6V",
             "luminositySolar": 0.003, "effectiveTemperatureK": 2980, "orbitTime": "withheld"}
TARGET = {
    "targetKind": "star", "targetId": 6, "systemId": 2, "systemName": "Psi Ceti", "gameDate": "2254-09-01",
    "system": {"name": "Psi Ceti", "gameDate": "2252-03-04", "gravitationalSurveyComplete": True},
    "star": SECONDARY, "stars": [PRIMARY, SECONDARY], "survey": {"planets": 2, "totalBodies": 2, "surveyedBodies": 1},
    "bodies": [
        {"name": "B I", "bodyId": 100, "starId": 6, "bodyClass": 1, "bodyType": "Dwarf planet", "orbitalDistance": 0.102, "orbitalDistanceUnit": "AU"},
        {"name": "B II", "bodyId": 200, "starId": 6, "bodyClass": 1, "bodyType": "Superjovian", "orbitalDistance": 0.283, "orbitalDistanceUnit": "AU"},
    ],
    "connections": [{"otherSystemName": "Sol", "direction": "inbound", "privatePath": "withheld"}],
    "chartedOnlyJumpPointCount": 1, "databasePath": "withheld", "privateNote": "withheld",
}


class StellarStoryTest(unittest.TestCase):
    def test_companion_and_exact_orbits_shape_each_style_and_scene(self):
        self.assertEqual(templates(TARGET)["defaultTemplate"], "feature")
        headlines = set()
        with patch("stellar_story.generate_stellar_narrative") as provider, patch("stellar_story.render_event_pdf", return_value=b"pdf"):
            for variant in ("expedition", "gazetteer", "feature"):
                document = compose_report(target=TARGET, campaign=CAMPAIGN, template=variant)["document"]
                headlines.add(document["headline"])
                account, *_, fiction = document["sections"]
                self.assertEqual((account["kind"], fiction["kind"]), ("account", "fiction"))
                article = " ".join(account["paragraphs"])
                for term in ("M6V", "Star A", "fainter", "0.102 AU", "0.283 AU", "dwarf planet", "superjovian"):
                    self.assertIn(term, article)
                self.assertIn("0.102 AU", fiction["paragraphs"][0])
                self.assertIn("0.283 AU", fiction["paragraphs"][0])
                self.assertEqual(fiction["title"], "Dramatised reconstruction")
                self.assertEqual(len(fiction["paragraphs"]), 3)
                self.assertLessEqual(len(" ".join(fiction["paragraphs"]).split()), 130)
                self.assertNotIn("withheld", json.dumps(document))
            provider.assert_not_called()
        self.assertEqual(len(headlines), 3)

    def test_unresolved_moon_and_unverified_terrain_are_omitted(self):
        target = deepcopy(TARGET)
        target["bodies"].append({"name": "Satellite", "bodyClass": 2, "starId": 6, "parentBodyId": 508,
            "orbitalDistance": 138, "orbitalDistanceUnit": "km", "dominantTerrain": "Hidden terrain"})
        target["stars"].append(SECONDARY | {"name": "Outside scope", "systemId": 3, "starId": 28})
        projection = approved_facts(target, "feature")
        moon = next(item for item in projection["bodies"] if item["name"] == "Satellite")
        for field in ("orbitalDistance", "orbitalDistanceUnit", "orbits", "terrain"):
            self.assertNotIn(field, moon)
        self.assertNotIn("Outside scope", json.dumps(projection))

    def test_inhabited_system_story_preserves_snapshot_and_discovery_scopes(self):
        sol = TARGET | {"targetKind": "system", "targetId": 8, "systemId": 8, "systemName": "Sol",
                        "system": {"name": "Sol", "gameDate": "2050-01-01", "discoveredTime": 0},
                        "star": None, "stars": [], "bodies": [], "colonies": [
            {"name": "Earth", "bodyName": "Earth", "population": 1800},
            {"name": "Europa Station", "bodyName": "Europa", "population": 4.2},
            {"name": "Facility", "bodyName": "Ganymede", "population": 0},
        ]}
        with patch("stellar_story.render_event_pdf", return_value=b"pdf"):
            document = compose_report(target=sol, campaign=CAMPAIGN)["document"]
        self.assertEqual(document["template"], "expedition")
        self.assertEqual(document["evidence"]["discoveryDate"], "2050-01-01")
        self.assertEqual(document["gameDate"], "2254-09-01")
        account, *_, fiction = document["sections"]
        self.assertIn("chart opens with the campaign", account["paragraphs"][0])
        self.assertIn("Earth and Europa", account["paragraphs"][0])
        self.assertNotIn("Ganymede", account["paragraphs"][0])
        self.assertIn("Europa on the other", fiction["paragraphs"][0])

    def test_hosted_uses_a_bounded_fact_allowlist_and_separates_fiction(self):
        model_text = json.dumps({"headline": "A wider exposure", "account": ["Star B lights two recorded planets.",
            "Their distances give a reader two local scales."],
            "reconstruction": ["Mara set both prints on the bench. An unexpected flare had spoiled the inner exposure.",
                "She persuaded the watch supervisor to repeat it even though the next campaign was waiting.",
                "The repeat cleared the disputed image and left the relief crew a different track to follow."]})
        transport = FakeTransport({"id": "resp_stellar", "status": "completed", "output": [{"type": "message",
            "content": [{"type": "output_text", "text": model_text}]}]})
        with patch.dict(environ, {"OPENAI_API_KEY": "fake-stellar-test-key"}), \
             patch("ai_provider.build_opener", return_value=SimpleNamespace(open=transport)), \
             patch("stellar_story.render_event_pdf", return_value=b"pdf") as render:
            report = compose_report(target=TARGET, campaign=CAMPAIGN, provider="openai", model="gpt-6.2-astra")
        self.assertEqual(len(transport.calls), 1)
        payload = transport.payload
        self.assertFalse(payload["store"])
        self.assertNotIn("withheld", payload["input"])
        evidence = json.loads(payload["input"])
        self.assertEqual(evidence["star"]["parentStarName"], "Star A")
        self.assertEqual(evidence["connections"][0]["direction"], "inbound")
        self.assertEqual(evidence["bodies"][1]["orbitalDistance"], 0.283)
        document = report["document"]
        self.assertEqual(document["headline"], "A wider exposure")
        self.assertEqual(document["provenance"]["ai"]["responseId"], "resp_stellar")
        self.assertNotIn("Mara", json.dumps(document["evidence"]))
        self.assertEqual(document["sections"][-1]["kind"], "fiction")
        self.assertIn("Mara set both prints", document["sections"][-1]["paragraphs"][0])
        self.assertEqual(len(document["sections"][-1]["paragraphs"]), 3)
        self.assertIs(render.call_args.args[0], document)

    def test_legacy_hosted_vignette_uses_grounded_offline_reconstruction(self):
        hosted = {"headline": "Archive reading", "account": ["Recorded comparison."],
                  "vignette": "An observer looked at the page.", "model": "fixture-writer"}
        with patch("stellar_story.generate_stellar_narrative", return_value=hosted), \
             patch("stellar_story.render_event_pdf", return_value=b"pdf"):
            document = compose_report(target=TARGET, campaign=CAMPAIGN, provider="openai", model="fixture-writer")["document"]
        self.assertEqual(document["sections"][0]["paragraphs"], hosted["account"])
        self.assertEqual(len(document["sections"][-1]["paragraphs"]), 3)
        self.assertIn("B II", document["sections"][-1]["paragraphs"][0])
        self.assertIn("Offline", document["provenance"]["fiction"])

    def test_pdf_places_the_ledger_before_the_story_and_can_attach_star_artwork(self):
        try:
            from PIL import Image
            from pypdf import PdfReader
        except ImportError:
            self.skipTest("PDF runtime dependencies unavailable")
        image = BytesIO()
        Image.new("RGB", (16, 9), "#2a5872").save(image, format="PNG")
        report = compose_report(target=TARGET, campaign=CAMPAIGN, artwork=image.getvalue(),
                                report_metadata={"reportIdentifier": "GEA-0130", "classification": "Reader access"})
        pdf = PdfReader(BytesIO(report["pdf"]))
        text = " ".join(" ".join(page.extract_text().split()) for page in pdf.pages)
        self.assertLess(text.index("Archive snapshot"), text.index("The long view"))
        self.assertLess(text.index("From the body catalogue"), text.index("Dramatised reconstruction"))
        self.assertIn("FICTIONAL SCENE Dramatised reconstruction", text)
        self.assertIn("Star artwork", text)
        self.assertIn("GEA-0130", text)
        self.assertTrue(any(len(page.images) for page in pdf.pages))

    def test_bad_style_stops_before_composition(self):
        with self.assertRaises(ArchiveError):
            compose_report(target=TARGET, campaign=CAMPAIGN, template="unused")


if __name__ == "__main__":
    unittest.main()
