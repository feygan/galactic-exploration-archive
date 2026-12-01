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

    def test_naval_styles_extend_only_ship_catalogues(self):
        shared = franchise_styles.manifest()
        self.assertEqual(len(shared["visualStyles"]), 25)
        for target in ("ship", "ship-class", "fleet"):
            manifest = franchise_styles.manifest(target)
            self.assertEqual(manifest["defaultVisualStyle"], shared["defaultVisualStyle"])
            self.assertEqual(manifest["visualStyles"][:25], shared["visualStyles"])
            naval_options = manifest["visualStyles"][25:]
            self.assertEqual(len(naval_options), 10)
            for option in naval_options:
                style_id = option["id"]
                self.assertEqual(franchise_styles.selected(style_id, target), style_id)
                geometry = franchise_styles.ship_geometry(style_id)
                self.assertIn(geometry, franchise_styles.direction(style_id, target))
                self.assertNotIn(geometry, franchise_styles.direction(style_id, target, include_geometry=False))
        for target in ("colony", "commander", "event"):
            self.assertEqual(franchise_styles.manifest(target), shared)
            with self.assertRaises(ArchiveError):
                franchise_styles.selected("space-1999", target)
            with self.assertRaises(ArchiveError):
                franchise_styles.direction("space-1999", target)
