"""Keep terraforming forecasts and optional narrative grounded in the same route."""

import json
import unittest
from unittest.mock import patch

from report_authoring import write_fields
from source import ArchiveError
import terraforming_story as story


BODY = {"name": "Cinder", "speciesName": "Human", "gameDate": "2100-03-01",
        "databasePath": "private fixture path"}
PLAN = {
    "status": "ready", "reached": True, "details": "Both targets reached.", "route": "Water first",
    "target": {"colonyCost": 0, "hydroPercent": 30}, "effectiveRateAtmPerYear": 0.05, "years": 18.5,
    "current": {"colonyCost": 2, "temperatureC": -45, "hydroPercent": 0,
                "atmosphereAtm": 0.25, "populationCapacityMillions": 20, "supportedPopulationMillions": 0},
    "projected": {"colonyCost": 0, "temperatureC": 4, "hydroPercent": 30.0,
                  "atmosphereAtm": 0.78, "populationCapacityMillions": 20, "supportedPopulationMillions": 20},
    "steps": [
        {"gas": "Water vapour", "action": "add", "targetAtm": 0.01234567,
         "switchHydroPercent": 28, "years": 15.5, "projected": {"hydroPercent": 28.0}},
        {"gas": "Aestusium", "action": "add", "targetAtm": 0.15, "years": 3,
         "finishDate": "2118-09-01", "cumulativeYears": 18.5},
    ],
    "assumptions": ["Capacity held constant."],
}


class TerraformingStoryTests(unittest.TestCase):
    def test_offline_report_keeps_exact_orders_then_dramatises_a_working_decision(self):
        with patch("terraforming_story._text_response") as call:
            fields = story.compose(BODY, PLAN, {"loreEnabled": True, "voice": "scientist",
                                               "reportTheme": "water-and-climate", "reportStyle": "field-dispatch"})
        call.assert_not_called()
        self.assertEqual(write_fields(fields), fields)
        self.assertIn("Cinder", fields["title"])
        sections = fields["sections"]
        fictional = [part for part in sections if part["kind"] == "fiction"]
        self.assertEqual(fictional, sections[-1:])
        self.assertEqual(fictional[0]["title"], "Dramatised reconstruction")
        scene = fictional[0]["paragraphs"]
        self.assertEqual(len(scene), 4)
        self.assertGreater(sum(len(line.split()) for line in scene), 170)
        self.assertIn("Cinder", scene[0])
        self.assertIn("Aether-fed radar buoys", scene[1])
        self.assertIn("condensation", scene[1])
        self.assertIn("add aestusium", scene[2])
        self.assertIn("incoming officer", scene[3])
        orders = next(part["paragraphs"] for part in sections if part["title"] == "Aurora terraforming orders")
        for value in ("Add Water vapour", "Maximum Atm 0.01234567 atm", "switch manually at 28%", "15.5 game years"):
            self.assertIn(value, orders[0])
        self.assertIn("Add Aestusium", orders[1])
        self.assertIn("2118-09-01", orders[1])
        self.assertIn("Population supported by infrastructure — 20 million", str(sections))
        self.assertIn("Forecast assumptions", str(sections))

    def test_manual_water_order_distinguishes_the_limit_quantity_and_air_reading(self):
        step = {"action": "add", "gas": "Water Vapour", "targetAtm": 0, "switchHydroPercent": 30.171,
                "switchWaterVapourAtm": 0, "waterTransferAtm": 0.504275}
        line = story.step_line(1, step)
        self.assertIn("Maximum Atm 0 atm (no automatic stop)", line)
        self.assertIn("switch manually at 30.171% water coverage", line)
        self.assertIn("expected atmospheric water vapour 0 atm", line)
        self.assertIn("estimated water added 0.504275 atm-equivalent", line)

    def test_report_preserves_automatic_cutoff_and_copyable_fleet_alarm_details(self):
        message = "Cinder water dose due. Check Hydro Extent, then add Argon."
        plan = PLAN | {"capacity": {"operatingColonyName": "Cinder Station", "constructionTurnDays": 30}, "steps": [
            {"action": "add", "gas": "Water Vapour", "targetAtm": 0, "waterOrderMode": "fleet-message",
             "switchHydroPercent": 28, "fleetMessage": {"delaySeconds": 185967792, "message": message}},
            {"action": "add", "gas": "Water Vapour", "targetAtm": 0.754, "waterOrderMode": "automatic-pressure",
             "switchHydroPercent": 0, "switchWaterVapourAtm": 0.7547},
            {"action": "add", "gas": "Water Vapour", "waterOrderMode": "pressure-unavailable",
             "waterOrderReason": "Water Vapour falls out before the cutoff can be checked.", "switchHydroPercent": 29},
        ]}
        sections = story.compose(BODY, plan, {"loreEnabled": True})["sections"]
        by_title = {part["title"]: part["paragraphs"] for part in sections}
        orders = by_title["Aurora terraforming orders"]
        self.assertIn("Maximum Atm 0 atm (no automatic stop)", orders[0])
        self.assertIn("Maximum Atm 0.754 atm", orders[1])
        self.assertIn("Aurora stops the water order at its pressure cutoff", orders[1])
        self.assertIn("Water Vapour falls out before the cutoff can be checked.", orders[2])
        self.assertNotIn("switch manually", orders[2])
        self.assertIn("Colony issuing the order - Cinder Station", by_title["Project brief"])
        self.assertIn("Modelled construction interval - 30 game days", by_title["Project brief"])
        self.assertIn("185967792", by_title["Fleet Message alarms"][1])
        self.assertIn(message, by_title["Fleet Message alarms"][2])

    def test_report_records_which_orbit_point_the_ideal_temperature_describes(self):
        plan = PLAN | {
            "status": "unreachable", "reached": False, "details": "The orbit prevents colony cost zero year-round.",
            "target": PLAN["target"] | {"temperatureC": 18},
            "orbit": {"label": "Best orbital compromise", "selectedPosition": "Selected orbital point", "distanceAu": 1.2},
            "projected": PLAN["projected"] | {"temperatureC": 18, "wholeOrbitColonyCost": 1.2},
        }
        document = str(story.compose(BODY, plan, {"loreEnabled": True})["sections"])
        self.assertIn("Ideal final temperature - 18 °C", document)
        self.assertIn("Orbital planning basis - Best orbital compromise", document)
        self.assertIn("Selected orbital point (1.2 AU)", document)
        self.assertIn("Worst colony cost across the orbit — 1.2", document)

    def test_lore_opt_in_and_capability_are_validated_before_network(self):
        with patch("terraforming_story._text_response") as call:
            for enabled in (False, "true", 1):
                with self.subTest(enabled=enabled), self.assertRaises(ArchiveError) as error:
                    story.compose(BODY, PLAN, {"loreEnabled": enabled, "provider": "openai"}, model="gpt-4.1-mini")
                self.assertEqual(error.exception.code, "input_invalid")
            with self.assertRaises(ArchiveError) as error:
                story.compose(BODY, {"status": "unavailable"}, {"loreEnabled": True})
            self.assertEqual(error.exception.code, "report_unavailable")
            with self.assertRaises(ArchiveError) as error:
                story.compose(BODY, PLAN, {"loreEnabled": True, "provider": "openai"})
            self.assertEqual(error.exception.code, "provider_unavailable")
        call.assert_not_called()

    def test_hosted_voice_projects_only_the_brief_and_requires_a_complete_story(self):
        paragraph = ("I would ask the observation watches to trace this change in a series of carefully dated passes. "
                     "The project has a clear place for comparison and a sound reason to preserve the work of previous "
                     "departure crews. Our field copy will carry the record into the next season.")
        response = {"text": json.dumps({"reconstruction": [
            paragraph, paragraph.replace("observation watches", "relay crew"), paragraph.replace("field copy", "handover record"),
        ]})}
        with patch("terraforming_story._text_response", return_value=response) as call:
            fields = story.compose(BODY, PLAN, {"loreEnabled": True, "provider": "openai"}, model="gpt-4.1-mini")
            fiction = [part for part in fields["sections"] if part["kind"] == "fiction"]
            self.assertEqual(len(fiction), 1)
            self.assertEqual(len(fiction[0]["paragraphs"]), 3)
            self.assertEqual(fiction[0]["paragraphs"][0], paragraph)
            self.assertNotIn(BODY["databasePath"], str(call.call_args))
            self.assertIn("Maximum Atm 0.01234567 atm", str(call.call_args.args[0]["agreedOrder"]))
            call.return_value = {"text": "{}"}
            with self.assertRaises(ArchiveError) as error:
                story.compose(BODY, PLAN, {"loreEnabled": True, "provider": "openai"}, model="gpt-4.1-mini")
            self.assertEqual(error.exception.code, "ai_response_invalid")

    def test_unreachable_report_keeps_assumption_and_partial_recommendation(self):
        plan = PLAN | {"status": "unreachable", "reached": False, "details": "Gravity imposes a colony cost floor.",
                       "projected": PLAN["projected"] | {"colonyCost": 1}}
        fields = story.compose(BODY, plan, {"loreEnabled": True})
        document = str(fields["sections"])
        self.assertIn("Gravity imposes a colony cost floor.", document)
        self.assertIn("Colony cost — 1", document)
        self.assertIn("partial improvement", document)
