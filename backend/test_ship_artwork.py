"""Ship-specific artwork controls, evidence and gallery scope."""

from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from archive import Archive
from ship_artwork import specification_rows
from source import ArchiveError
from test_archive import make_game_file
from test_naval import add_naval_fixture


class ShipArtworkTest(TestCase):
    def setUp(self):
        try:
            from PIL import Image
        except ImportError:
            self.skipTest("Artwork runtime dependency unavailable")
        scratch = TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        folder = Path(scratch.name)
        source = folder / "source.db"
        make_game_file(source)
        add_naval_fixture(source)
        self.archive = Archive(folder / "archive")
        self.archive.setup({"databasePath": str(source), "gameId": 8, "raceId": 123})
        self.ship = {"targetKind": "ship", "targetId": 31}
        self.other_ship = self.ship | {"targetId": 32}
        buffer = BytesIO()
        Image.new("RGB", (125, 80), "#496a80").save(buffer, format="PNG")
        self.image = folder / "ship_image.png"
        self.image.write_bytes(buffer.getvalue())

    def test_independent_controls_and_schematic_output(self):
        gallery = self.archive.recordArtwork(self.ship)
        self.assertEqual(gallery["defaultStyle"], "ship-schematic")
        self.assertEqual(gallery["defaultTheme"], "archive-standard")
        self.assertTrue({"ship-schematic", "ship-scene"}.issubset({option["id"] for option in gallery["styles"]}))
        self.assertGreaterEqual(len(gallery["styles"]), 10)
        self.assertGreaterEqual(len(gallery["themes"]), 10)
        self.assertNotIn("ink-rendering", {option["id"] for option in gallery["styles"]})
        legacy = self.archive.recordArtworkPrompt(self.ship | {"style": "ink-rendering"})
        hull_profile = self.archive.recordArtworkPrompt(self.ship | {"style": "hull-profile"})
        self.assertEqual(legacy["prompt"], hull_profile["prompt"])
        self.assertIn("a full side-on photograph", hull_profile["prompt"])

        schematic = self.ship | {"style": "ship-schematic", "theme": "industrial-modular", "visualStyle": "star-trek"}
        scenic = self.ship | {"style": "ship-scene", "theme": "retro-futurist", "confirmRegeneration": True}
        cutaway = self.ship | {"style": "engineering-cutaway", "theme": "pioneer-age", "confirmRegeneration": True}
        audit = []
        response = {"image_bytes": self.image.read_bytes(), "provider": "openai", "model": "fixture-image"}
        with patch("dossier.provider_model", return_value="fixture-image"), patch(
            "ai_provider.generate_artwork", return_value=response,
        ) as provider:
            for request in (schematic, scenic, cutaway):
                prompt = self.archive.recordArtworkPrompt(request)
                self.assertEqual(prompt["theme"], request["theme"])
                self.assertIn("Fixture Pathfinder class", prompt["prompt"])
                gallery = self.archive.generateRecordArtwork(request | {"prompt": prompt["prompt"]})
                self.assertEqual(provider.call_args.args[0], prompt["prompt"])
                artwork = gallery["artwork"][0]
                self.assertEqual(artwork["settings"]["style"], request["style"])
                self.assertEqual(artwork["settings"]["theme"], request["theme"])
                self.assertEqual(artwork["settings"]["hullDesign"], prompt["hullDesign"])
                audit.append((artwork["settings"], self.archive.recordArtworkFile(self.ship | {"fileId": artwork["id"]})))
        self.assertGreater(audit[0][0]["width"], 125)
        self.assertGreater(audit[0][0]["height"], 80)
        self.assertNotEqual(Path(audit[0][1]["path"]).read_bytes(), self.image.read_bytes())
        self.assertEqual(Path(audit[1][1]["path"]).read_bytes(), self.image.read_bytes())
        self.assertIn("engineering-cutaway", gallery["designPlateStyles"])
        self.assertGreater(audit[2][0]["width"], 125)
        self.assertNotEqual(Path(audit[2][1]["path"]).read_bytes(), self.image.read_bytes())
        self.assertIn(("Design speed", "1,861 km/s"), specification_rows({"speedKmS": 1861}))
        with self.assertRaises(ArchiveError) as failure:
            self.archive.recordArtworkPrompt(self.ship | {"theme": "not-a-theme"})
        self.assertEqual(failure.exception.code, "input_invalid")

    def test_franchise_changes_structure_across_ship_and_class_artwork(self):
        request = self.ship | {"style": "ship-schematic", "theme": "industrial-modular", "visualStyle": "star-trek"}
        trek = self.archive.recordArtworkPrompt(request)
        wars = self.archive.recordArtworkPrompt(request | {"visualStyle": "star-wars"})
        expanse = self.archive.recordArtworkPrompt(request | {"visualStyle": "the-expanse"})
        finish = self.archive.recordArtworkPrompt(request | {"theme": "sculptural-composite"})
        class_view = self.archive.recordArtworkPrompt(request | {"targetKind": "ship-class", "targetId": 61})
        for result, structural_cue in ((trek, "swept or elliptical forward volumes"), (wars, "deep wedge or stepped block"),
                                       (expanse, "pressure decks along the primary thrust axis")):
            self.assertIn("Role-driven hull layout", result["prompt"])
            self.assertIn("Sci-fi hull geometry", result["prompt"])
            self.assertIn(structural_cue, result["prompt"])
            self.assertIn("matching bow and stern views", result["prompt"])
            self.assertEqual(result["hullDesign"], trek["hullDesign"])
            self.assertLessEqual(len(result["prompt"]), 4000)
        self.assertIn("Finish theme: light-catching composite surfaces", finish["prompt"])
        self.assertEqual(finish["hullDesign"], trek["hullDesign"])
        self.assertEqual(class_view["hullDesign"], trek["hullDesign"])
        self.assertIn("representative serviceable vessel", class_view["prompt"])

    def test_optional_ship_types_guide_and_are_saved_for_both_galleries(self):
        chosen_roles = {"military": "fleet-carrier", "logistics": "freighter", "science": "geological-survey"}
        defaults = dict.fromkeys(chosen_roles, "none")
        targets = (self.ship, {"targetKind": "ship-class", "targetId": 61})
        response = {"image_bytes": self.image.read_bytes(), "provider": "openai", "model": "fixture-image"}
        with patch("dossier.provider_model", return_value="fixture-image"), patch(
            "ai_provider.generate_artwork", return_value=response,
        ) as provider:
            for target in targets:
                with self.subTest(target=target):
                    gallery = self.archive.recordArtwork(target)
                    groups = {group["id"]: group["options"] for group in gallery["navalRoleGroups"]}
                    self.assertEqual(tuple(groups), tuple(chosen_roles))
                    for choices in groups.values():
                        self.assertEqual(len(choices), 21)
                        self.assertEqual(choices[0], {"id": "none", "label": "N/A"})
                    labels = {group: next(option["label"] for option in groups[group] if option["id"] == choice)
                              for group, choice in chosen_roles.items()}
                    self.assertIn("space-1999", {style["id"] for style in gallery["visualStyles"]})
                    request = target | {"style": "ship-scene", "visualStyle": "space-1999"}
                    basic = self.archive.recordArtworkPrompt(request)
                    self.assertEqual(basic["navalRoles"], defaults)
                    self.assertEqual(basic["navalRoleLabels"], {})
                    self.assertNotIn("Selected ship types", basic["prompt"])
                    self.assertNotIn("Finish theme", basic["prompt"])

                    request["navalRoles"] = chosen_roles
                    prepared = self.archive.recordArtworkPrompt(request)
                    self.assertEqual(prepared["navalRoles"], chosen_roles)
                    self.assertEqual(prepared["navalRoleLabels"], labels)
                    self.assertIn("Selected ship types", prepared["prompt"])
                    for label in labels.values():
                        self.assertIn(label, prepared["prompt"])
                    self.assertIn("Keep visible equipment consistent with recorded fittings and counts", prepared["prompt"])
                    self.assertEqual(prepared["hullDesign"], basic["hullDesign"])
                    self.assertLessEqual(len(prepared["prompt"]), 4000)
                    self.assertLess(prepared["prompt"].index("Role-driven hull layout"),
                                    prepared["prompt"].index("Selected ship types"))
                    self.assertLess(prepared["prompt"].index("Selected ship types"),
                                    prepared["prompt"].index("Create a cinematic exterior"))

                    generated = self.archive.generateRecordArtwork(request | {"prompt": prepared["prompt"]})
                    self.assertEqual(provider.call_args.args[0], prepared["prompt"])
                    artwork = generated["artwork"][0]
                    self.assertEqual(artwork["settings"]["navalRoles"], chosen_roles)
                    self.assertEqual(artwork["settings"]["navalRoleLabels"], labels)
                    self.assertEqual(artwork["settings"]["visualStyle"], "space-1999")
                    self.assertNotIn("theme", artwork["settings"])
                    with self.assertRaises(ArchiveError) as invalid:
                        self.archive.recordArtworkPrompt(request | {"navalRoles": {"science": "fleet-carrier"}})
                    self.assertEqual(invalid.exception.code, "input_invalid")

    def test_import_and_lifecycle_stay_scoped_to_the_individual_ship(self):
        gallery = self.archive.importRecordArtwork(self.ship | {"filePath": str(self.image)})
        [image] = gallery["artwork"]
        file_id = {"fileId": image["id"]}
        self.assertEqual(self.archive.recordArtwork(self.other_ship)["artwork"], [])
        with self.assertRaises(ArchiveError) as failure:
            self.archive.recordArtworkFile(self.other_ship | file_id)
        self.assertEqual(failure.exception.code, "file_unavailable")
        renamed = self.archive.renameRecordArtwork(self.ship | file_id | {"title": "Hull portrait"})
        self.assertEqual(renamed["artwork"][0]["name"], "Hull portrait.png")
        path = self.archive.recordArtworkFile(self.ship | file_id)["path"]
        self.assertEqual(Path(path).read_bytes(), self.image.read_bytes())
        self.assertEqual(self.archive.deleteRecordArtwork(self.ship | file_id | {"confirm": True})["artwork"], [])
