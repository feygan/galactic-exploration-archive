"""Check field-account selection and units with invented body observations."""

import unittest

from survey_field_story import field_story


def evidence(**observations):
    return {
        "bodyName": "Sample B II", "systemName": "Sample", "hostName": "Star B",
        "parentBodyName": "Sample B I", "observations": observations,
    }


class SurveyFieldStoryTest(unittest.TestCase):
    def test_giant_uses_orbital_geometry_without_inventing_a_surface(self):
        sections = field_story(evidence(
            bodyType="Superjovian", gaseousBody=True, surfaceTemperatureC=-141.25,
            radiusKm=72000, massEarth=2500, gravityEarth=18.5, magneticFieldEarth=62,
            orbitalDistance=0.3, orbitalDistanceUnit="AU", eccentricity=0.1,
            stellarFluxEarth=0.065, spectralType="M4V", hostLuminositySolar=0.006,
            rotationHours=2900.5, orbitalPeriodHours=2900.5, tidallyLocked=True,
            companionStars=[{"name": "Star A"}], atmospherePressureAtm=0, dominantTerrain="Barren",
        ))
        copy = str(sections)
        self.assertEqual([item["key"] for item in sections], ["overview", "environment", "investigation", "operations"])
        for detail in ("2,500 Earth masses", "72,000 km", "18.5 g", "49% stronger", "Star B of Sample",
                       "recorded at 62 times Earth standard", "Star A", "M4V", "latitude"):
            self.assertIn(detail, copy)
        for invented in ("hard vacuum", "0 atm", "solid ground", "Barren", "escape speed"):
            self.assertNotIn(invented, copy)

    def test_locked_moon_never_uses_satellite_distance_for_starlight(self):
        sections = field_story(evidence(
            bodyType="Moon", isMoon=True, surfaceTemperatureC=-100, atmospherePressureAtm=0,
            orbitalDistance=421_800, orbitalDistanceUnit="km", eccentricity=0.105,
            rotationHours=42.5, tidallyLocked=True, spectralType="K6V", hostLuminositySolar=0.28,
        ))
        copy = str(sections)
        self.assertIn("Sample B I", copy)
        self.assertIn("cold traps", copy)
        self.assertIn("exposed flats", copy)
        self.assertNotIn("periapsis", copy)
        self.assertNotIn("permanent night", copy)

    def test_comet_and_dense_planet_have_different_programmes(self):
        comet = field_story(evidence(bodyType="Comet", orbitalDistance=5.5, orbitalDistanceUnit="AU", eccentricity=0.7))
        dense = field_story(evidence(bodyType="Terrestrial", atmospherePressureAtm=85.2))
        self.assertIn("nucleus", comet[0]["title"])
        self.assertIn("before and after closest approach", str(comet))
        self.assertIn("dense atmosphere", str(dense))
        self.assertIn("entry corridor", str(dense))
        self.assertIn("Sample B II in the Sample system as a terrestrial world", str(dense))
        self.assertNotIn("comet", str(dense))

    def test_resurvey_leads_with_material_change(self):
        current = evidence(bodyType="Terrestrial", surfaceTemperatureC=12, atmospherePressureAtm=0.81)
        changed = field_story(current, mode="resurvey", previous_observations={"atmospherePressureAtm": 0.31})
        self.assertIn("Atmospheric pressure has shifted", changed[0]["paragraphs"][0])
        self.assertEqual(changed[-2]["key"], "resurvey")
        unchanged = field_story(current, mode="resurvey", previous_observations={"atmospherePressureAtm": 0.81})
        self.assertNotEqual(unchanged[0]["title"], changed[0]["title"])
        self.assertIn("earlier campaign", str(unchanged[-2]))


if __name__ == "__main__":
    unittest.main()
