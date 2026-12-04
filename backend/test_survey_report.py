"""Check native-life continuity and report exports with invented survey evidence."""

from copy import deepcopy
from io import BytesIO
import unittest
from unittest.mock import patch

from source import ArchiveError
from survey_report import prepare_survey, render_survey_pdf, validate_baseline


class SurveyReportTest(unittest.TestCase):
    def setUp(self):
        self.campaign = {
            "gameId": 5, "raceId": 7, "gameDate": "2184-04-22",
            "identity": {"raceTitle": "Fixture Astronomical Society"},
        }
        self.body = {
            "bodyId": 9, "systemId": 23, "starId": 770041, "name": "Survey World",
            "dominantTerrain": "Temperate Forest", "bodyType": "Terrestrial",
            "surfaceTemperatureC": 14.2, "atmospherePressureAtm": 1.02,
            "hydrospherePercent": 67, "hydrosphereType": "Liquid", "surveyed": True,
            "atmosphere": {
                "pressureAtm": 1.02,
                "gases": [{"name": "Oxygen", "percentage": 20, "partialPressureAtm": 0.204}],
            },
        }
        self.star = {"starId": 770041, "systemId": 23, "name": "Star A", "spectralType": "G2V"}
        self.system = {"systemId": 23, "name": "Lakeview", "ageGyr": 4.4}

    def prepare(self, **kwargs):
        return prepare_survey(campaign=self.campaign, body=self.body, star=self.star, system=self.system, **kwargs)

    def test_initial_assessment_rolls_once_and_revision_keeps_it(self):
        with patch("survey_ecology.randbelow", return_value=0) as roll:
            first = self.prepare()
            roll.assert_called_once_with(100)
            self.assertTrue(validate_baseline(first["baseline"]))
            self.assertEqual(first["baseline"]["nativeStatus"], "native-life")
            self.campaign["gameDate"] = "2184-04-30"
            self.body["surfaceTemperatureC"] = 15.8
            self.body["dominantTerrain"] = "Jungle"
            second = self.prepare(mode="resurvey", previous=first)
            roll.assert_called_once_with(100)
        self.assertEqual(second["baseline"], first["baseline"])
        comparison = next(s for s in second["sections"] if s["title"].startswith("Comparison"))
        self.assertIn("8 in-game days", " ".join(comparison["paragraphs"]))
        self.assertIn("14.2 °C to 15.8 °C", " ".join(comparison["paragraphs"]))
        initial_scene, repeat_scene = [report["sections"][-1] for report in (first, second)]
        self.assertEqual(initial_scene["kind"], "fiction")
        self.assertIn("67% hydrosphere coverage", initial_scene["paragraphs"][0])
        self.assertEqual(len(repeat_scene["paragraphs"]), 2)
        self.assertIn("Temperate Forest to Jungle", repeat_scene["paragraphs"][0])
        self.assertIn("old track beside the new", repeat_scene["paragraphs"][-1])
        self.assertNotIn("missed their first slot", " ".join(comparison["paragraphs"]))

    def test_resurvey_requires_matching_baseline_and_rejects_future_observations(self):
        with self.assertRaisesRegex(ArchiveError, "matching survey"):
            self.prepare(mode="resurvey")
        first = self.prepare()
        wrong = deepcopy(first)
        wrong["evidence"]["starId"] = 123456
        with self.assertRaisesRegex(ArchiveError, "different body"):
            self.prepare(mode="resurvey", previous=wrong)
        self.campaign["gameDate"] = "2184-01-01"
        with self.assertRaisesRegex(ArchiveError, "after the current"):
            self.prepare(mode="resurvey", previous=first)
        self.assertFalse(validate_baseline(first["baseline"] | {"nativeStatus": []}))

    def test_missing_or_unobservable_measurements_are_not_assigned_a_status(self):
        self.body["surfaceTemperatureC"] = None
        self.body["surveyed"] = False
        self.body["minerals"] = [{"name": "Never-visible resource", "amount": 5000}]
        with patch("survey_ecology.randbelow") as roll:
            report = self.prepare()
            roll.assert_not_called()
        self.assertEqual(report["baseline"]["nativeStatus"], "undetermined")
        self.assertIsNone(report["evidence"]["observations"]["minerals"])

    def test_construct_is_independent_of_unchanged_ruins_and_dormancy_hides_dividend(self):
        self.body["ruins"] = {"description": "Ruined Outpost", "remainingRecoverySites": 10.0}
        self.body["constructs"] = [{"constructId": 41, "status": "dormant", "researchField": "Hidden", "researchBonusPercent": 99}]
        report = self.prepare()
        titles = [s["title"] for s in report["sections"]]
        self.assertLess(titles.index("Archaeological Report"), titles.index("Xenotechnology Dossier"))
        xenotech = next(part for part in report["sections"] if part["kind"] == "construct")
        self.assertNotIn("Hidden", " ".join(xenotech["paragraphs"]))
        self.assertEqual(report["evidence"]["observations"]["constructs"], [{"constructId": 41, "status": "dormant"}])
        self.assertIn("Research field   Unrevealed", xenotech["paragraphs"])
        repeat = self.prepare(mode="resurvey", previous=report)
        titles = [s["title"] for s in repeat["sections"]]
        self.assertNotIn("Archaeological Report", titles)
        self.assertIn("Xenotechnology Dossier", titles)

    def test_resurvey_marks_completed_geology_and_distinguishes_locked_moon_illumination(self):
        self.body.update(bodyClass=2, orbitalDistanceUnit="km", tidallyLocked=True, surveyed=False,
                         atmospherePressureAtm=0, surfaceTemperatureC=-123)
        initial = self.prepare()
        self.assertIn("Survey World", initial["sections"][0]["paragraphs"][0])
        context = next(part for part in initial["sections"] if part.get("key") == "environment")
        self.assertIn("stellar illumination", " ".join(context["paragraphs"]))
        self.assertIn("parent world", " ".join(context["paragraphs"]))
        self.body["surveyed"] = True
        revision = self.prepare(mode="resurvey", previous=initial)
        self.assertIn("The geological survey is now marked complete.", revision["sections"][1]["paragraphs"])

    def test_gas_giant_ignores_surface_placeholders(self):
        self.body.update(bodyType="Superjovian", atmospherePressureAtm=0, hydrospherePercent=0,
                         dominantTerrain="Barren", tidallyLocked=True)
        self.body["atmosphere"] = {"pressureAtm": 0, "gases": []}
        report = self.prepare()
        self.assertIn("atmosphere", report["sections"][0]["title"].lower())
        self.assertEqual(report["baseline"]["nativeStatus"], "undetermined")
        self.assertIsNone(report["evidence"]["observations"]["atmospherePressureAtm"])
        text = " ".join(paragraph for part in report["sections"] for paragraph in part["paragraphs"])
        self.assertIn("pressure reference altitude", text)
        self.assertNotIn("Barren", text)
        self.assertNotIn("zero surface pressure", text)
        scene = report["sections"][-1]
        self.assertEqual(scene["kind"], "fiction")
        self.assertIn("above the limb of Survey World", scene["paragraphs"][0])
        self.assertIn("took the feature off the proposed probe track", scene["paragraphs"][-1])

    def test_survey_register_retains_only_companions_in_the_surveyed_system(self):
        self.body.update(orbitalDistance=0.3, orbitalDistanceUnit="AU", eccentricity=0.1,
                         orbitalPeriodHours=2900, rotationHours=2900, axialTiltDegrees=0)
        self.star["luminositySolar"] = 0.006
        same_system = {"starId": 770042, "systemId": 23, "name": "Star B", "spectralType": "M5V",
                       "luminositySolar": 0.012}
        distant = same_system | {"starId": 770101, "systemId": 11, "name": "Other system's star"}
        report = self.prepare(companions=[self.star, same_system, distant])
        record = next(part for part in report["sections"] if part["title"] == "Survey Record")
        self.assertIn("Orbit and rotation", record["subheadings"])
        self.assertIn("Stellar environment", record["subheadings"])
        self.assertIn("Orbital period   2,900 h", record["paragraphs"])
        self.assertEqual([companion["name"] for companion in report["evidence"]["observations"]["companionStars"]],
                         ["Star B"])

    def test_resurvey_uses_known_ruin_count_without_inventing_recoveries(self):
        self.body["ruins"] = {"description": "Ruined Outpost", "civilisation": "Prior Survey Builders", "remainingRecoverySites": 10}
        initial = self.prepare()
        self.body["ruins"]["remainingRecoverySites"] = 7
        revision = self.prepare(mode="resurvey", previous=initial)
        archaeology = next(part for part in revision["sections"] if part["title"] == "Archaeological Report")
        self.assertIn("Individual recoveries remain unspecified", " ".join(archaeology["paragraphs"]))
        self.assertIn("3 lower", " ".join(archaeology["paragraphs"]))

    def test_pdf_has_selectable_current_record_and_embeds_landscape_plate(self):
        # The release carries ReportLab and pypdf. Source-only development can
        # still run tests on the survey rules without either PDF dependency.
        try:
            from PIL import Image
            from pypdf import PdfReader
        except ImportError:
            self.skipTest("PDF runtime dependencies are unavailable")
        image_data = BytesIO()
        Image.new("RGB", (1000, 500), (20, 120, 160)).save(image_data, format="PNG")
        document = self.prepare()
        report = render_survey_pdf(document, artwork={
            "bytes": image_data.getvalue(), "kind": "planetary", "title": "Local survey plate",
        })
        reader = PdfReader(BytesIO(report))
        text = "\n".join(page.extract_text() for page in reader.pages)
        self.assertEqual(reader.metadata.author, "Fixture Astronomical Society")
        self.assertIn("Physical profile", text)
        self.assertIn("Thermal baseline", text)
        self.assertIn("Survey Archive", text)
        self.assertIn("Survey date 22 April 2184", text)
        self.assertIn("Survey location Survey World, Star A, Lakeview system", text)
        self.assertIn("FICTIONAL SCENE", text)
        self.assertLess(text.index("Survey Archive"), text.index("Dramatised reconstruction"))
        self.assertIn("Local survey plate", text)
        self.assertNotIn("770041", text)
        self.assertNotIn("d100", text)
        plate = reader.pages[-1]
        self.assertGreater(plate.mediabox.width, plate.mediabox.height)
        self.assertEqual(len(plate.images), 1)


if __name__ == "__main__":
    unittest.main()
