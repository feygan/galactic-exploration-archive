"""Player-directed interpretations must never modify the underlying survey."""

from copy import deepcopy
import json
import sqlite3
import unittest
from unittest.mock import patch

import science_history as history
import science_lore as lore
from source import ArchiveError
from survey_report import archaeology_section, construct_sections
from test_science_history import known, world


class ScienceEditTest(unittest.TestCase):
    def setUp(self):
        self.conn = sqlite3.connect(":memory:")
        self.addCleanup(self.conn.close)
        self.a = world(101, "First", known(3))
        self.b = world(102, "Second", known(8, 10) | {"civilisation": "Orna", "civilisationTechLevel": 5})
        self.c = world(103, "Third", {"description": "Ruined colony"})
        self.c["constructs"] = [{"constructId": 44, "status": "dormant", "researchField": "SECRET"}]
        self.campaign = {
            "gameId": 1, "startYear": 2400, "identity": {"raceId": 3},
            "gameDate": "2401-03-01", "bodies": {"101": self.a, "102": self.b, "103": self.c},
            "systems": {"1": {"name": "Idris"}},
        }
        self.record = {"campaign": self.campaign}
        with patch.object(history, "_draw", return_value=True):
            history.sync_science(self.conn, self.record)
        self.initial = self.read()
        self.alpha, self.beta, self.unknown = self.initial["ruins"]
        self.construct, = self.initial["constructs"]

    def read(self):
        return history.science_catalogue(self.conn, self.record)

    def edit(self, site, action, **options):
        return history.update_science(self.conn, self.record, {"siteKey": site["siteKey"], "action": action, **options})

    def assign(self, site, target):
        return self.edit(site, "assign", civilisationKey=target["civilisationKey"] if target else "")

    def body(self, number, kind="ruins"):
        return history.body_science(self.conn, self.record, number)[kind][0]

    def test_assignment_combines_history_and_knowledge_without_merging_evidence(self):
        original = deepcopy(self.record)
        assigned = self.assign(self.beta, self.alpha)
        a, b, c = assigned["ruins"]
        self.assertEqual(self.record, original)
        self.assertTrue(b["assigned"])
        self.assertEqual((b["civilisation"], b["civilisationTechLevel"]), ("Taran", 3))
        self.assertEqual((b["auroraCivilisation"], b["auroraCivilisationTechLevel"]), ("Orna", 5))
        self.assertEqual(b["auroraCivilisationKey"], self.beta["civilisationKey"])
        self.assertEqual(a["relatedSites"], ["Second"])
        self.assertEqual(b["relatedSites"], ["First"])
        self.assertEqual(a["lore"], b["lore"])
        self.assertIn("custom", b["lore"])
        self.assertNotIn("physiology", b["lore"])
        for key in ("fragments", "timeline", "stage", "appearance", "remainingRecoverySites"):
            self.assertEqual(b[key], self.beta[key])
        self.assertEqual(b, self.body(102))
        self.assertEqual({row["civilisation"]: row["siteCount"] for row in assigned["civilisations"]},
                         {"Orna": 0, "Taran": 2})
        self.assertNotIn("civilisation", c)
        self.assertEqual(self.assign(c, self.beta)["ruins"][2]["civilisation"], "Orna")
        self.assign(c, None)
        self.assertEqual(self.assign(b, self.beta), self.initial)

    def test_unknown_assignment_is_local_and_later_identification_can_be_restored(self):
        c = self.assign(self.unknown, self.alpha)["ruins"][2]
        self.assertEqual((c["stage"], c["auroraStage"]), ("identified", "discovered"))
        self.assertNotIn("remainingRecoverySites", c)
        self.assertEqual(self.assign(c, None), self.initial)
        self.assign(c, self.alpha)
        self.c["ruins"] = self.b["ruins"].copy()
        history.sync_science(self.conn, self.record)
        identified = self.body(103)
        self.assertEqual((identified["civilisation"], identified["auroraCivilisation"]), ("Taran", "Orna"))
        self.assertEqual(identified["remainingRecoverySites"], 8)
        self.assertEqual(identified["stage"], "identified")
        self.assign(c, None)
        self.assertEqual(self.body(103)["civilisation"], "Orna")
        self.assertEqual(self.body(103)["relatedSites"], ["Second"])

    def test_completed_site_can_be_reassigned_then_restored_following_sync(self):
        self.b.update(ruins=None, recoveryExhausted=True)
        history.sync_science(self.conn, self.record)
        self.assign(self.beta, self.alpha)
        with patch.object(history, "_draw", side_effect=AssertionError("extra draw")):
            history.sync_science(self.conn, self.record)
            first, second = self.body(101), self.body(102)
            self.assertEqual(first["stage"], "identified")
            self.assertEqual(first["knowledgeStage"], "completed")
            self.assertIn("legacy", first["lore"])
            self.assertEqual(second["lore"], first["lore"])
            self.assertEqual(second["remainingRecoverySites"], 0)
            self.assertEqual(second["stage"], "completed")
            self.assign(second, None)
        self.assertEqual(self.body(101), self.alpha)
        self.assertIn("legacy", self.body(102)["lore"])
        self.assertEqual(self.body(102)["civilisation"], "Orna")

    def test_three_neighbouring_civilisations_can_share_progress_in_one_history(self):
        self.c["ruins"] = known(11, 15) | {"civilisation": "Eld"}
        history.sync_science(self.conn, self.record)
        self.assign(self.beta, self.alpha)
        self.assign(self.unknown, self.alpha)
        a, b, c = self.read()["ruins"]
        self.assertEqual(a["relatedSites"], ["Second", "Third"])
        self.assertEqual(a["lore"], b["lore"])
        self.assertEqual(a["lore"], c["lore"])
        self.assertIn("physiology", a["lore"])
        self.assertNotIn("industry", a["lore"])
        self.c["ruins"]["remainingRecoverySites"] = 9
        history.sync_science(self.conn, self.record)
        self.assertIn("industry", self.body(101)["lore"])
        self.assertEqual(self.body(102)["remainingRecoverySites"], 8)
        self.assertEqual(self.body(103)["remainingRecoverySites"], 9)
        self.assertEqual(self.body(103)["auroraCivilisation"], "Eld")
        self.assign(c, None)
        self.assertEqual(self.body(103)["civilisation"], "Eld")
        self.assertNotIn("industry", self.body(101)["lore"])
        self.assertIn("industry", self.body(103)["lore"])

    def test_legacy_civilisation_assignment_tracks_new_id_and_duplicate_names_stay_separate(self):
        self.campaign["gameId"] += 1
        self.b["ruins"]["civilisation"] = self.a["ruins"]["civilisation"]
        history.sync_science(self.conn, self.record)
        a, b, _ = self.read()["ruins"]
        self.assertNotEqual(a["civilisationKey"], b["civilisationKey"])
        self.assertTrue(self.assign(b, a)["ruins"][1]["assigned"])

        self.campaign["gameId"] += 1
        self.b["ruins"]["civilisation"] = "Orna"
        del self.a["ruins"]["civilisationId"]
        history.sync_science(self.conn, self.record)
        a, b, _ = self.read()["ruins"]
        self.assign(b, a)
        self.a["ruins"]["civilisationId"] = 9
        history.sync_science(self.conn, self.record)
        self.assertEqual(self.body(102)["civilisationKey"], self.body(101)["civilisationKey"])
        self.assertEqual(a["lore"]["motif"], self.body(102)["lore"]["motif"])

    def test_no_cross_campaign_edits_unseen_sites_or_unconfirmed_removal(self):
        for site, action, request in [
            (self.construct, "assign", {"civilisationKey": self.alpha["civilisationKey"]}),
            (self.alpha, "assign", {"civilisationKey": "unknown"}),
            (self.alpha, "assign", {}),
            (self.alpha, "deleteSiteLore", {"confirmDeletion": "true"}),
            (self.alpha, "regenerateSiteLore", {}),
            (self.alpha, "deleteFragment", {"confirmDeletion": True,
                                            "fragmentId": self.beta["fragments"][0]["fragmentId"]}),
            (self.alpha, "deleteCivilisationLore", {"confirmDeletion": True,
                                                    "civilisationKey": self.beta["civilisationKey"]}),
            (self.alpha, "bogus", {"confirmDeletion": True}),
        ]:
            with self.subTest(action=action), self.assertRaises(ArchiveError):
                self.edit(site, action, **request)
        self.assertEqual(self.read(), self.initial)
        self.campaign["identity"]["raceId"] += 1
        with self.assertRaises(ArchiveError):
            self.assign(self.beta, self.alpha)
        history.sync_science(self.conn, self.record)
        with self.assertRaises(ArchiveError):
            self.assign(self.beta, self.alpha)
        self.campaign["identity"]["raceId"] -= 1
        self.a["surveyed"] = False
        with self.assertRaises(ArchiveError):
            self.assign(self.beta, self.alpha)
        with self.assertRaises(ArchiveError):
            self.assign(self.alpha, self.beta)
        self.assertNotIn("Taran", json.dumps(self.read()))

    def test_replace_and_delete_fragments_without_new_rolls(self):
        # A v2.27 fragment lacks an explicit stage. Its replacement must
        # not become a translated text when the original was a field find.
        raw = history._load(self.conn, self.campaign)
        for site in raw["sites"].values():
            for item in site["fragments"]:
                item.pop("foundAt", None)
        history._save(self.conn, self.campaign, raw)
        self.c["ruins"] = self.a["ruins"].copy()
        with patch.object(history, "_draw", return_value=False):
            history.sync_science(self.conn, self.record)
        with patch.object(history, "_draw", side_effect=AssertionError("extra draw")):
            old = self.unknown["fragments"][0]
            self.edit(self.unknown, "regenerateFragment", fragmentId=old["fragmentId"], confirmDeletion=True)
            updated = self.body(103)["fragments"][0]
            self.assertNotEqual(updated["text"], old["text"])
            self.assertEqual(updated["date"], old["date"])
            self.assertIn((updated["title"], updated["text"]), lore.FIELD_FINDS)
            self.edit(self.unknown, "deleteFragment", fragmentId=updated["fragmentId"], confirmDeletion=True)
            history.sync_science(self.conn, self.record)
            self.assertFalse(self.body(103)["fragments"])
        self.assertEqual(self.body(102), self.beta)

    def test_delete_and_replace_shared_history_and_site_independently(self):
        self.assign(self.beta, self.alpha)
        shared = {"confirmDeletion": True, "civilisationKey": self.alpha["civilisationKey"]}
        self.edit(self.beta, "deleteCivilisationLore", **shared)
        self.edit(self.alpha, "deleteSiteLore", confirmDeletion=True)
        history.sync_science(self.conn, self.record)
        a, b = self.body(101), self.body(102)
        self.assertTrue(a["siteLoreDeleted"])
        self.assertTrue(a["civilisationLoreDeleted"])
        self.assertEqual(a["lore"], {})
        self.assertNotIn("appearance", a)
        self.assertEqual(lore.art_direction({"ruins": [a]}), "")
        self.assertEqual(b["lore"], {})
        self.assertEqual(b["appearance"], self.beta["appearance"])
        section = archaeology_section({"ruins": self.a["ruins"]}, {}, "initial")
        lore.enrich_science_sections([section], {"ruins": [a]}, {})
        self.assertIn(a["fragments"][0]["text"], " ".join(section["paragraphs"]))
        self.assertNotIn(self.alpha["appearance"], " ".join(section["paragraphs"]))
        self.assertNotIn("Archive lore · ", " ".join(section["paragraphs"]))
        self.edit(self.alpha, "regenerateCivilisationLore", **shared)
        a, b = self.body(101), self.body(102)
        self.assertEqual(a["lore"], b["lore"])
        self.assertNotEqual(a["lore"]["culture"], self.alpha["lore"]["culture"])
        self.assertNotIn("appearance", a)
        self.edit(self.alpha, "regenerateSiteLore", confirmDeletion=True)
        self.assertNotEqual(self.body(101)["appearance"], self.alpha["appearance"])
        self.assertEqual(self.body(102), b)
        self.assign(b, None)
        self.assertEqual(self.body(102), self.beta)

    def test_direct_regeneration_changes_current_projection_only(self):
        old = history.body_science(self.conn, self.record, 101)
        old_art = lore.art_direction(old)
        self.edit(self.alpha, "regenerateSiteLore", confirmDeletion=True)
        self.edit(self.alpha, "regenerateCivilisationLore", confirmDeletion=True,
                  civilisationKey=self.alpha["civilisationKey"])
        changed = history.body_science(self.conn, self.record, 101)
        self.assertNotEqual(lore.art_direction(changed), old_art)
        self.assertEqual(lore.art_direction(old), old_art)
        self.assertNotEqual(changed["ruins"][0]["lore"]["culture"], self.alpha["lore"]["culture"])
        self.assertEqual(changed["ruins"][0]["fragments"], self.alpha["fragments"])
        self.assertEqual(self.body(102), self.beta)
        self.assertNotIn("legacy", changed["ruins"][0]["lore"])
        self.assertNotIn("civilisations", changed)
        self.assertNotIn("deletedLore", json.dumps(changed))

    def test_deleted_construct_retains_confirmed_activation_and_recovered_fragments(self):
        self.edit(self.construct, "deleteSiteLore", confirmDeletion=True)
        history.sync_science(self.conn, self.record)
        self.assertNotIn("SECRET", json.dumps(self.read()))
        self.c["constructs"][0].update(status="active", researchBonusPercent=35)
        history.sync_science(self.conn, self.record)
        current = self.body(103, "constructs")
        self.assertTrue(current["siteLoreDeleted"])
        self.assertEqual(current["researchBonusPercent"], 35)
        self.assertEqual(current["lore"], {})
        self.assertEqual(lore.art_direction({"constructs": [current]}), "")
        obs = {"constructs": self.c["constructs"]}
        parts = construct_sections(obs, {})
        lore.enrich_science_sections(parts, {"constructs": [current]}, obs)
        self.assertIn(current["fragments"][0]["text"], " ".join(parts[0]["paragraphs"]))
        self.assertNotIn(self.construct["lore"]["form"], " ".join(parts[0]["paragraphs"]))
        self.edit(current, "regenerateSiteLore", confirmDeletion=True)
        history.sync_science(self.conn, self.record)
        modified = self.body(103, "constructs")
        self.assertNotEqual(modified["lore"]["form"], self.construct["lore"]["form"])
        self.assertFalse(modified["siteLoreDeleted"])
        self.assertIn("response", modified["lore"])
        self.assertEqual(modified["timeline"], current["timeline"])
