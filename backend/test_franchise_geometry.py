"""Check the structural design vocabulary used by the artwork gallery."""

import unittest

import franchise_styles
from source import ArchiveError


class FranchiseGeometryTests(unittest.TestCase):
    def test_all_presets_shape_unreferenced_hulls(self):
        geometries = set()
        for style in franchise_styles.STYLES:
            with self.subTest(style=style):
                geometry = franchise_styles.ship_geometry(style)
                self.assertTrue(geometry)
                self.assertNotIn(geometry, geometries)
                geometries.add(geometry)
                for kind in ("ship", "ship-class", "fleet"):
                    brief = franchise_styles.direction(style, kind)
                    self.assertIn(geometry, brief)
                    self.assertIn("where no exact class image is supplied", brief)
                    self.assertIn("exact designs and markings of supplied references", brief)

    def test_reusing_geometry_in_a_role_brief_keeps_the_style_finish(self):
        style = "star-trek"
        geometry = franchise_styles.ship_geometry(style)
        brief = franchise_styles.direction(style, "ship", include_geometry=False)
        self.assertIn("pale ceramic skins", brief)
        self.assertNotIn(geometry, brief)
        for target in ("colony", "commander", "event"):
            self.assertEqual(franchise_styles.direction(style, target),
                             franchise_styles.direction(style, target, include_geometry=False))
            self.assertNotIn(geometry, franchise_styles.direction(style, target))

    def test_colony_and_commander_catalogues_match_naval_styles(self):
        shared = franchise_styles.manifest()
        full = franchise_styles.manifest("ship")
        self.assertEqual(len(shared["visualStyles"]), 25)
        self.assertEqual(len(full["visualStyles"]), 35)
        self.assertEqual(full["defaultVisualStyle"], shared["defaultVisualStyle"])
        self.assertEqual(full["visualStyles"][:25], shared["visualStyles"])
        for target in ("ship-class", "fleet", "colony", "commander"):
            self.assertEqual(franchise_styles.manifest(target), full)

        for target in ("colony", "commander"):
            cues_seen = set()
            for style_id, preset in franchise_styles.STYLES.items():
                with self.subTest(target=target, style=style_id):
                    self.assertEqual(franchise_styles.selected(style_id, target), style_id)
                    cues = getattr(preset, target)
                    self.assertTrue(cues)
                    self.assertNotIn(cues, cues_seen)
                    cues_seen.add(cues)
                    brief = franchise_styles.direction(style_id, target)
                    self.assertIn(cues, brief)
                    self.assertIn("Photorealistic cinematic image", brief)
                    self.assertNotIn(preset.ship_geometry, brief)

    def test_event_catalogue_keeps_its_existing_choices(self):
        self.assertEqual(franchise_styles.manifest("event"), franchise_styles.manifest())
        with self.assertRaises(ArchiveError):
            franchise_styles.selected("space-1999", "event")
        with self.assertRaises(ArchiveError):
            franchise_styles.direction("space-1999", "event")
