"""Test the boundary between survey evidence and persistent fiction."""

from copy import deepcopy
import json
import unittest

import science_lore as lore
from survey_report import archaeology_section, construct_sections


def ruin(stage="identified"):
    master = lore.master_history("builders")
    return {
        "stage": stage, "present": True, "bodyName": "Farwater",
        "civilisation": "First Cartographers", "appearance": lore.site_appearance("quay"),
        "lore": lore.reveal_master(master, stage), "relatedSites": [],
        "fragments": [dict(lore.fragment("letter", "ruin", stage), date="2202-01-19")],
    }


def construct(ident=12, stage="dormant"):
    return {"constructId": ident, "present": True, "stage": stage, "status": stage,
            "lore": lore.construct_identity(str(ident)), "bodyName": "Farwater"}


def annotated(site):
    obs = {"ruins": {"description": "Ruined outpost"}}
    original = archaeology_section(obs, {}, "initial")
    sections = [deepcopy(original)]
    lore.enrich_science_sections(sections, {"ruins": [site]}, obs)
    paragraphs = sections[0]["paragraphs"]
    return original["paragraphs"], paragraphs


class ScienceLoreTest(unittest.TestCase):
    def test_stage_projection_keeps_the_original_and_excludes_unpublished_fields(self):
        master = lore.master_history("builders")
        self.assertEqual(master, lore.master_history("builders"))
        self.assertEqual({}, lore.reveal_master(master, "discovered", 10))
        first = lore.reveal_master(master, "identified")
        self.assertEqual(set(first), {"motif", "culture", "technology"})
        self.assertIn("custom", lore.reveal_master(master, "identified", 2))
        self.assertNotIn("physiology", lore.reveal_master(master, "identified", 2))
        self.assertEqual(lore.reveal_master(master, "identified", 4), lore.reveal_master(master, "recovering"))
        self.assertEqual(lore.reveal_master(master | {"private": "secret"}, "completed"), master)
        self.assertNotIn("history", lore.reveal_master(master, "recovering"))
        self.assertEqual(set(master), {"motif", "culture", "technology", "physiology", "custom",
                                       "industry", "history", "legacy"})

    def test_unknown_site_keeps_local_observations_and_all_four_headings(self):
        site = ruin("discovered")
        del site["civilisation"]
        site["lore"] = lore.master_history("builders")  # a malformed context must not publish a name or motif
        before, after = annotated(site)
        self.assertEqual(before, [line for line in after if line in before])
        self.assertEqual(4, sum(line.startswith("Archive lore") for line in after))
        self.assertIn(site["appearance"], " ".join(after))
        self.assertIn("Recovered fragment · ", " ".join(after))
        self.assertIn("2202-01-19", " ".join(after))
        for detail in site["lore"].values():
            self.assertNotIn(detail, " ".join(after))
            self.assertNotIn(detail, lore.art_direction({"ruins": [site]}))

    def test_related_sites_and_later_recovery_open_the_same_history(self):
        site = ruin("identified")
        _, before = annotated(site)
        master = lore.master_history("builders")
        site.update(knowledgeStage="completed", relatedSites=["Lakeview"], lore=master)
        _, after = annotated(site)
        self.assertNotIn(master["legacy"], " ".join(before))
        self.assertIn("Lakeview", " ".join(after))
        self.assertIn(master["motif"], " ".join(before))
        for detail in master.values():
            self.assertIn(detail, " ".join(after))
        art = lore.art_direction({"ruins": [site]}, "archaeology")
        self.assertIn(master["motif"], art)
        self.assertNotIn(master["legacy"], art)
        site.update(present=False)
        self.assertEqual("", lore.art_direction({"ruins": [site]}))
        site.update(stage="completed")
        self.assertIn(site["appearance"], lore.art_direction({"ruins": [site]}))

    def test_each_construct_has_its_own_dossier_and_safe_activation(self):
        dormant, active = construct(), construct(13, "active")
        dormant.update(researchField="CLASSIFIED", researchBonusPercent=987)
        active.update(researchField="Power and Propulsion", researchBonusPercent=40)
        context = {"constructs": [active, dormant]}
        original = deepcopy(context)
        observations = {"constructs": [dormant, active], "dominantTerrain": "Moorland"}
        sections = construct_sections(observations, {})
        before = deepcopy(sections)
        lore.enrich_science_sections(sections, context, observations)
        self.assertEqual(original, context)
        for i, site in enumerate((dormant, active)):
            lines = sections[i]["paragraphs"]
            self.assertEqual(before[i]["paragraphs"], [line for line in lines if line in before[i]["paragraphs"]])
            self.assertEqual(6, sum(line.startswith("Archive lore") for line in lines))
            self.assertIn(site["lore"]["designation"], " ".join(lines))
            self.assertIn(site["lore"]["form"], " ".join(lines))
        self.assertNotIn("CLASSIFIED", json.dumps(sections))
        self.assertNotIn("987%", json.dumps(sections))
        self.assertIn("Unrevealed", json.dumps(sections[0]))
        self.assertIn("+40%", json.dumps(sections[1]))
        self.assertIn("apparent inertia", json.dumps(sections[1]))
        self.assertEqual(lore.construct_response(dormant), "")
        self.assertIn("apparent inertia", lore.construct_response(active))
        before = lore.art_direction(context, "construct", 12)
        self.assertNotIn("CLASSIFIED", before)
        self.assertNotIn(lore._activation(dormant["lore"]), before)
        dormant.update(stage="active")
        after = lore.art_direction(context, "construct", 12)
        self.assertIn(lore._activation(dormant["lore"]), after)
        for prompt in (before, after):
            self.assertIn(dormant["lore"]["form"], prompt)
            self.assertNotIn("CLASSIFIED", prompt)

    def test_stage_safe_fragments_are_distinct_even_in_a_large_dig(self):
        seen = set()
        for number in range(50):
            found = lore.fragment(str(number), "ruin", "recovering", seen)
            self.assertNotIn(found["text"], seen)
            seen.add(found["text"])
        self.assertEqual(len(seen), 50)
        for number in range(30):
            item = lore.fragment(str(number), "ruin", "discovered")
            self.assertIn((item["title"], item["text"]), lore.FIELD_FINDS)

    def test_visual_variety_and_complete_matched_studies(self):
        self.assertGreater(len({lore.site_appearance(i) for i in range(90)}), 40)
        self.assertGreater(len({lore.construct_identity(i)["form"] for i in range(90)}), 30)
        for i in range(80):
            self.assertTrue(lore._activation(lore.construct_identity(i)))
            self.assertNotIn("{name}", json.dumps(lore.master_history(i)))


if __name__ == "__main__":
    unittest.main()
