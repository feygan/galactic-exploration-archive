"""Offline Xenology writing, frozen evidence and the hosted projection."""

import json
import os
import unittest
from unittest.mock import patch

import report_authoring
from source import ArchiveError
from test_ai_provider import FakeTransport
import xeno_creative as desk


RECORD = {
    "campaign": {"gameDate": "2235-01-02", "unexplored": "HIDDEN PLANET"},
    "settings": {"databasePath": "HIDDEN PATH", "dossier": {"useOpenAI": True, "textModel": "fixture"}},
}


def contact(code="major"):
    return {
        "kind": "race", "id": "race:5", "classification": code, "name": "Aran Reach",
        "classificationLabel": code.title(), "automatic": "HIDDEN CLASS", "assigned": True,
        "sections": [
            {"title": "Identity and contact", "rows": [
                {"label": "First detection", "value": "2233-03-03", "systemId": 64321, "path": "HIDDEN FILE"},
                {"label": "Communications", "value": "Attempting", "status": "Observed"},
                {"label": "Home system", "value": "HIDDEN SYSTEM", "status": "Unknown"},
            ]},
        ],
        "timeline": [
            {"date": "2234-12-09", "text": "Receiving a reply."},
            {"date": "2233-03-03", "text": "An unfamiliar signal."},
            {"date": "2234-08-07", "text": "Aurora identification changed to HIDDEN CLASS."},
        ],
        "lore": {
            "Architecture and materials": {"text": "Mauve glass tiles.", "review": False},
            "Government and law": {"text": "HIDDEN PRIOR GOVERNMENT", "review": True},
        },
        "related": [{
            "name": "Kuori", "kind": "species", "classification": "species", "id": "species:3",
            "classificationLabel": "Species", "portraitFile": "HIDDEN PORTRAIT",
            "lore": {
                "Anatomy and senses": {"text": "Long, crested whiskers."},
                "Life cycle and longevity": {"text": "HIDDEN LIFE EXPECTANCY", "review": True},
            },
        }],
    }


def observed_class(kind):
    ship = kind == "ship-class"
    fields = ([("Observed signature", "5,500 tons"), ("Fastest observed", "4,300 km/s")] if ship else
              [("Hits", "9"), ("Penetrations", "3"), ("Units lost", "0")])
    parent = contact() | {"lore": {"Design": {"text": "HIDDEN parent lore"}},
                          "biology": [{"label": "Origin", "value": "HIDDEN parent record"}]}
    return {
        "kind": kind, "classification": kind, "id": f"{kind}:5:76321", "version": "v1", "stale": False,
        "parentId": parent["id"], "name": "Longwing" if ship else "Reedguard",
        "classificationLabel": "Observed ship class" if ship else "Observed ground class",
        "related": [parent, {"id": "ship-class:5:21", "name": "HIDDEN other class"}],
        "sections": [{"title": "Class profile" if ship else "Ground observations",
                      "rows": [{"label": k, "value": v, "sourceId": "HIDDEN source"} for k, v in fields] + [
                          {"label": "Origin", "status": "Unknown", "value": "HIDDEN origin"},
                      ]}],
        "timeline": [{"date": "2234-01-01", "text": "First sighting in Veil.", "path": "HIDDEN path"},
                     {"date": "2234-02-24", "text": "New contact."}] if ship else [],
    }


class TestXenologyWriting(unittest.TestCase):
    def test_class_catalogue_uses_only_the_selected_design(self):
        for kind, expected in [("ship-class", "5,500 tons"), ("ground-class", "loss count for Reedguard was 0")]:
            entry = observed_class(kind)
            self.assertEqual(desk.topics(entry), [])
            self.assertEqual(desk.report_types(entry), [desk.CLASS_DOSSIERS[kind], "Technical assessment",
                                                         "Encounter history"])
            self.assertEqual("Historical scene" in desk.art_types(entry), bool(entry["timeline"]))
            for invalid in [desk.FIRST, desk.INTEL, desk.CLASS_DOSSIERS[
                    "ground-class" if kind == "ship-class" else "ship-class"]]:
                with self.assertRaises(ArchiveError):
                    desk.report_prompt(RECORD, entry, invalid)
            with self.assertRaises(ArchiveError):
                desk.art_prompt(RECORD, entry, "Species portrait")
            editions = {}
            for form in desk.report_types(entry):
                prompt = desk.report_prompt(RECORD, entry, form)
                facts = json.loads(prompt.split("\n\n")[-1])
                self.assertEqual(facts["relatedEntries"], ["Aran Reach · Major"])
                self.assertFalse(facts["archiveLore"])
                local = desk.generate_report(RECORD, entry, form, "local")
                editions[form] = next(s["text"] for s in local["sections"] if s["kind"] == "interpretation")
                with patch.object(desk, "_hosted", return_value="Short reading.") as hosted:
                    desk.generate_report(RECORD, entry, form, "openai")
                    self.assertEqual(hosted.call_args.args[1], facts)
                    self.assertIn("tactical advice", hosted.call_args.args[2])
                for private in ("HIDDEN", "76321", "race:5"):
                    self.assertNotIn(private, str(local) + prompt)
            self.assertIn(expected, editions[desk.CLASS_DOSSIERS[kind]])
            self.assertIn("4,300 km/s" if entry["timeline"] else "penetration count was 3", editions[desk.TECHNICAL])
            self.assertIn("2234-02-24" if entry["timeline"] else "No dated sighting", editions[desk.CLASS_HISTORY])
            entry["stale"] = True
            entry["sections"][0]["rows"] += [{"label": str(i), "value": '"' * 2000} for i in range(80)]
            prompt = desk.report_prompt(RECORD, entry, desk.TECHNICAL, '"' * 500)
            self.assertLessEqual(len(prompt), 30000)
            self.assertIn("Outdated", prompt)
            for art in desk.art_types(entry):
                image = desk.art_prompt(RECORD, entry, art, "Sepia wash")
                self.assertIn("Sepia wash", image)
                self.assertIn("Outdated", image)
                self.assertNotIn("76321", image)
                self.assertNotIn("HIDDEN", image)
                self.assertLessEqual(len(image), 4000)

    def test_sparse_class_measurements_and_same_day_sightings(self):
        ship = observed_class("ship-class")
        ship["timeline"][1]["date"] = ship["timeline"][0]["date"]
        ship["sections"] = [{"title": "Sensor observations", "rows": [
            {"label": "HIDDEN SENSOR", "status": "Unknown", "value": "HIDDEN SOURCE"},
            {"label": "Amber Array", "status": "Observed", "value": "Reported"},
        ]}]
        history = desk.generate_report(RECORD, ship, desk.CLASS_HISTORY, "local")
        self.assertIn("order within that day is unknown", str(history))
        technical = desk.generate_report(RECORD, ship, desk.TECHNICAL, "local")
        reading = next(s["text"] for s in technical["sections"] if s["kind"] == "interpretation")
        self.assertIn("Amber Array", reading)
        self.assertIn("no measured speed", reading)
        self.assertNotIn("HIDDEN", str(technical))
        ground = observed_class("ground-class") | {"sections": []}
        report = desk.generate_report(RECORD, ground, "Ground unit dossier", "local")
        self.assertIn("remain unrecorded", str(report))

    def test_archive_entry_date_is_not_a_ground_encounter(self):
        entry = observed_class("ground-class")
        entry["timeline"].append({"date": "2234-04-08", "kind": "archive", "text": "First recorded in the archive."})
        prompt = json.loads(desk.report_prompt(RECORD, entry, desk.CLASS_HISTORY).split("\n\n")[-1])
        self.assertEqual(prompt["archiveUpdates"], ["2234-04-08 · First recorded in the archive."])
        self.assertFalse(prompt["chronology"])
        report = desk.generate_report(RECORD, entry, desk.CLASS_HISTORY, "local")
        sections = {s["title"]: s["text"] for s in report["sections"]}
        self.assertNotIn("Dated entries", sections)
        self.assertIn("2234-04-08", sections["Archive updates"])
        self.assertIn("No dated sighting", sections["Archive interpretation"])
        self.assertNotIn("Historical scene", desk.art_types(entry))

    def test_eight_race_reports_preserve_independent_assessments_and_observations(self):
        entry = contact("unknown")
        entry.update(name="Aliens #17", assigned=False, encounters={
            "first": "2233-01-01", "last": "2234-09-01", "count": 3,
            "systems": ["Veil", "Calyx"], "summary": ["One ship seen twice."],
            "history": [{"date": "2234-08-01", "text": "Reappeared in Calyx.", "id": "HIDDEN hull"}],
            "debug": "HIDDEN source",
        }, assessment={
            "status": "Probable", "label": "Star Swarm", "candidate": "HIDDEN ID",
            "alternatives": ["Precursors"], "limits": ["Only one class observed."],
            "requirements": ["Identify the ship seen in Calyx."],
            "references": ["Player comparison with the Jade contact."],
            "profiles": [{"code": "HIDDEN internal code", "label": "Star Swarm", "score": 48,
                          "support": ["Shared class measurements."], "against": ["A translated exchange."],
                          "verdict": "Probable"},
                         {"label": "Precursors", "score": -6, "verdict": "Weak", "support": ["Tomb sighting."]}],
        })
        entry["timeline"].extend([
            {"date": "2234-08-23", "kind": "assessment", "text": "Suspected → Probable · Star Swarm",
             "basis": "Updated comparison.", "debug": "HIDDEN rating"},
            {"date": "2233-07-01", "kind": "assessment", "text": "Suspected · Star Swarm"},
        ])
        self.assertEqual(len(desk.INTELLIGENCE_FORMS), 8)
        for kind in ("species", "ruin"):
            self.assertTrue(set(desk.INTELLIGENCE_FORMS).isdisjoint(desk.report_types(entry | {"kind": kind})))
        versions = set()
        for kind in desk.INTELLIGENCE_FORMS:
            with self.subTest(kind=kind):
                self.assertIn(kind, desk.report_types(entry))
                local = desk.generate_report(RECORD, entry, kind, "local")
                text = {s["title"]: s["text"] for s in local["sections"]}
                versions.add(text["Archive interpretation"])
                self.assertIn("Probable · Star Swarm", text["Identity assessment"])
                self.assertIn("Ship sighting episodes · 3", text["Encounter record"])
                self.assertIn("Identify the ship", text["Outstanding intelligence requirements"])
                self.assertNotIn("Star Swarm", text["Selected observations and assessments"])
                if kind in desk.RETROSPECTIVE:
                    self.assertIn("Updated comparison.", text["Dated judgements"])
                if kind == desk.HYPOTHESES:
                    self.assertIn("48 points", text["Competing explanations"])
                    self.assertIn("-6 points", text["Competing explanations"])
                    self.assertIn("A translated exchange.", text["Competing explanations"])
                if kind == desk.COMPARISON:
                    self.assertIn("Player comparison", text["Comparison records"])
                if kind == desk.BEHAVIOUR:
                    self.assertIn("Reappeared in Calyx.", text["Selected encounter history"])
                prompt = desk.report_prompt(RECORD, entry, kind)
                self.assertNotIn("HIDDEN", prompt + str(local))
                self.assertIn("never percentages", prompt)
                facts = json.loads(prompt.split("\n\n")[-1])
                self.assertEqual(facts["assessment"]["profiles"][1]["score"], -6)
                self.assertNotIn("Suspected", str(facts["chronology"]))
                self.assertEqual("assessmentHistory" in facts, kind in desk.RETROSPECTIVE)
                self.assertEqual(facts["encounters"]["systems"], ["Veil", "Calyx"])
                with patch.object(desk, "_hosted", return_value="One judgement.") as hosted:
                    desk.generate_report(RECORD, entry, kind, "openai")
                    self.assertEqual(facts, hosted.call_args.args[1])
        self.assertEqual(len(versions), 8)

    def test_intelligence_brief_is_bounded_and_keeps_latest_decision(self):
        entry = contact("unknown")
        large = ['"long quotation" ' * 100] * 100
        entry["assessment"] = {"status": "Unidentified", "profiles": [
            {"label": f"Lead {n}", "score": 0, "support": large, "against": large} for n in range(7)
        ], "requirements": large, "limits": large, "references": large}
        entry["encounters"] = {"summary": large, "history": [{"date": "2234-07-01", "text": large[0]}] * 80}
        entry["timeline"] += [{"date": "2234-02-20", "text": large[0], "kind": "assessment"}] * 25
        entry["timeline"].append({"date": "2234-02-20", "text": "Final decision", "kind": "assessment"})
        result = desk.report_prompt(RECORD, entry, desk.REVISED)
        self.assertLessEqual(len(result), 30000)
        facts = json.loads(result.split("\n\n")[-1])
        self.assertEqual(len(facts["assessment"]["profiles"]), 7)
        self.assertIn("Final decision", facts["assessmentHistory"][-1])
        self.assertTrue(facts["observations"])

    def test_inquiry_does_not_conclude_an_error_from_a_change_in_confidence(self):
        entry = contact("unknown")
        entry["timeline"] = [{"kind": "assessment", "text": "Suspected → Player confirmed", "date": "2234-09-02"}]
        entry["assessment"] = {"status": "Player confirmed", "label": "Star Swarm"}
        text = desk.generate_report(RECORD, entry, desk.INQUIRY, "local")
        self.assertIn("cannot independently establish", str(text))
        self.assertNotIn("Dated entries", str(text))
        entry["timeline"] = []
        text = desk.generate_report(RECORD, entry, desk.INQUIRY, "local")
        self.assertIn("no documented decision", str(text))

    def test_offline_catalogue_works_and_reports_are_editable(self):
        all_topics, all_art, all_reports = set(), set(), set()
        with patch.object(desk.ai_provider, "_post", side_effect=AssertionError):
            for code in (
                "unknown", "npr", "major", "minor", "player", "industrial", "preindustrial",
                "species", "derived", "lost-colony", "ancient", "rakhas", "precursor", "swarm",
                "invader", "raider", "other", "custom", "ruin", "ship-class", "ground-class",
            ):
                entry = contact(code)
                entry.update(related=[], lore={})
                if code in ("species", "derived", "ruin"):
                    entry["kind"] = "ruin" if code == "ruin" else "species"
                elif code in desk.CLASS_DOSSIERS:
                    entry["kind"] = code
                for topic in desk.topics(entry):
                    all_topics.add(topic)
                    text = desk.generate_lore(RECORD, entry, topic, "local")
                    self.assertGreater(len(text), 60, topic)
                    entry["lore"][topic] = {"text": text}
                    self.assertNotEqual(text, desk.generate_lore(RECORD, entry, topic, "local"))
                for kind in desk.report_types(entry):
                    all_reports.add(kind)
                    result = desk.generate_report(RECORD, entry, kind, "local", "A recent observation.")
                    self.assertIn("Aran Reach", result["title"])
                    self.assertIn("2233-03-03", str(result))
                    self.assertIn("A recent observation.", str(result))
                    report_authoring.write_fields({
                        "title": result["title"],
                        "sections": [part | {"paragraphs": [part["text"]]} for part in result["sections"]],
                    })
                for art in desk.art_types(entry):
                    all_art.add(art)
                    prompt = desk.art_prompt(RECORD, entry, art)
                    self.assertIn("Aran Reach", prompt)
                    self.assertLessEqual(len(prompt), 4000)
        self.assertEqual(set(desk.LORE), all_topics)
        self.assertEqual(set(desk.BRIEFS), all_reports)
        self.assertEqual(set(desk.ART), all_art)

    def test_specialised_topics_respect_links_and_unknowns(self):
        entry = contact()
        self.assertNotIn("Anatomy and senses", desk.topics(entry))
        self.assertIn("Government and law", desk.topics(entry))
        for code, topic in (("swarm", "Hive consciousness"), ("precursor", "Machine memory")):
            self.assertIn(topic, desk.topics(contact(code)))
            self.assertNotIn("Government and law", desk.topics(contact(code)))
            self.assertNotIn("Diplomatic assessment", desk.report_types(contact(code)))
            self.assertNotIn("Government and leadership", desk.art_types(contact(code)))
            species = {"kind": "species", "classification": "species", "related": [contact(code)]}
            self.assertIn(topic, desk.topics(species))
        entry = contact("unknown")
        self.assertNotIn("Species portrait", desk.art_types(entry))
        for method, value in [
            (desk.generate_lore, "Civilisation history"),
            (desk.generate_report, "Diplomatic assessment"),
        ]:
            with self.assertRaises(ArchiveError):
                method(RECORD, entry, value, "openai")
        with self.assertRaises(ArchiveError):
            desk.art_prompt(RECORD, entry, "Species portrait")

    def test_archived_edition_and_projection(self):
        entry = contact()
        report = {"title": "Early sketch", "sections": [
            {"kind": "fiction", "paragraphs": ["A luminous dome."]},
        ]}
        image = desk.art_prompt(RECORD, entry, "Historical scene", "Quiet streets", report)
        self.assertIn("Quiet streets", image)
        self.assertIn("A luminous dome.", image)
        self.assertIn("Early sketch", image)
        report = desk.report_prompt(RECORD, entry, "Intelligence assessment")
        for draft in (image, report, str(desk.generate_report(RECORD, entry, "Xenobiological study", "local"))):
            self.assertIn("Long, crested whiskers.", draft)
            self.assertIn("Mauve glass tiles.", draft)
            self.assertNotIn("HIDDEN", draft)
            self.assertNotIn("64321", draft)
            self.assertNotIn("species:3", draft)
        facts = json.loads(report.split("\n\n")[-1])
        self.assertTrue(facts["playerAssignment"])
        self.assertTrue(facts["chronology"][0].startswith("2233-03-03"))
        self.assertTrue(facts["chronology"][-1].startswith("2234-12-09"))

    def test_large_records_and_manual_classification(self):
        entry = contact("custom")
        entry["customLabel"] = "Amber drift"
        entry["lore"] = {"Topic " + str(i): {"text": '“Line" ' * 1000} for i in range(25)}
        entry["sections"][0]["rows"] *= 80
        entry["timeline"] *= 30
        entry["stale"] = True
        text = desk.report_prompt(RECORD, entry, desk.report_types(entry)[0], '"' * 500)
        self.assertLessEqual(len(text), 30000)
        facts = json.loads(text.split("\n\n")[-1])
        self.assertEqual(facts["classification"], "Amber drift")
        self.assertTrue(facts["historicalOnly"])
        self.assertIn("Outdated", facts["observations"][0])
        self.assertNotIn("HIDDEN", text)
        self.assertTrue(facts["archiveLore"])
        self.assertLessEqual(len(desk.art_prompt(RECORD, entry, desk.art_types(entry)[0], "a" * 500)), 4000)

    def test_identity_assessment_is_never_an_observation(self):
        entry = contact("unknown")
        entry.update(assigned=False, name="Aliens #17", assessment={
            "status": "Probable", "candidate": "HIDDEN CODE", "label": "Star Swarm",
            "reasons": ["Two independently recorded encounters."], "limits": ["Communication remains impossible."],
            "alternatives": ["Precursors"], "debug": "HIDDEN INPUT",
        })
        entry["timeline"].append({"kind": "assessment", "date": "2234-12-02", "text": "HIDDEN OLD GUESS"})
        self.assertIn(desk.INTEL, desk.report_types(entry))
        self.assertNotIn("Hive ecology study", desk.report_types(entry))
        local = desk.generate_report(RECORD, entry, desk.INTEL, "local")
        identity = next(s for s in local["sections"] if s["title"] == "Identity assessment")
        self.assertEqual(identity["kind"], "interpretation")
        self.assertIn("Probable · Star Swarm", identity["text"])
        for field in ("reasons", "limits", "alternatives"):
            self.assertIn(entry["assessment"][field][0], identity["text"])
        prompt = desk.report_prompt(RECORD, entry, desk.INTEL)
        facts = json.loads(prompt.split("\n\n")[-1])
        self.assertEqual(facts["classification"], "Unknown")
        self.assertEqual(facts["assessment"]["label"], "Star Swarm")
        self.assertNotIn("Star Swarm", str(facts["observations"]))
        self.assertNotIn("HIDDEN", prompt + str(local))
        with patch.object(desk, "_hosted", return_value="First account.") as hosted:
            report = desk.generate_report(RECORD, entry, desk.INTEL, "openai")
            self.assertEqual(hosted.call_args.args[1], facts)
            self.assertIn("provisional", hosted.call_args.args[2])
            self.assertIn(identity, report["sections"])
            desk.generate_lore(RECORD, entry, desk.topics(entry)[0], "openai")
            self.assertNotIn("assessment", hosted.call_args.args[1])
        self.assertNotIn("Star Swarm", desk.art_prompt(RECORD, entry, desk.art_types(entry)[0]))

    def test_identity_status_is_preserved_even_when_unresolved_or_historical(self):
        for status in ("Unidentified", "Suspected", "Probable", "Highly probable", "Confirmed", "Player confirmed"):
            entry = contact("unknown")
            entry.update(assigned=status == "Player confirmed", assessment={
                "status": status, "label": "" if status == "Unidentified" else "Star Swarm",
            })
            report = desk.generate_report(RECORD, entry, desk.INTEL, "local")
            text = next(s["text"] for s in report["sections"] if s["title"] == "Identity assessment")
            self.assertTrue(text.startswith(status))
            if status == "Unidentified":
                self.assertNotIn("Star Swarm", str(report))
            if status in ("Suspected", "Probable", "Highly probable"):
                self.assertIn("provisional", str(report))
            entry["stale"] = True
            self.assertIn("last available record", str(desk.generate_report(RECORD, entry, desk.INTEL, "local")))

    def test_linked_biology_separate_and_archaeology_labelled(self):
        entry = contact()
        entry["related"][0]["biology"] = [
            {"label": "Breathing gas", "value": "Methane", "status": "Confirmed"},
            {"label": "Knowledge", "value": "Autopsied", "status": "Confirmed"},
            {"label": "Temperature", "value": "HIDDEN VALUE", "status": "Unknown"},
        ]
        entry["related"].append({
            "kind": "ruin", "name": "High Arch", "classificationLabel": "Lost civilisation",
            "archaeology": [{"label": "Motif", "value": "Paired brass pins", "status": "Suspected"}],
        })
        report = desk.generate_report(RECORD, entry, "Alien autopsy report", "local")
        self.assertIn("Kuori, the register gives methane", str(report))
        self.assertIn("a completed autopsy", str(report))
        self.assertIn("Paired brass pins (Suspected)", str(report))
        self.assertNotIn("HIDDEN", str(report))
        self.assertIn("Methane", desk.art_prompt(RECORD, entry, "Species portrait"))
        entry["stale"] = True
        old = desk.generate_report(RECORD, entry, "Alien autopsy report", "local")
        self.assertIn("Methane (Outdated)", str(old))
        self.assertNotIn("a completed autopsy", str(old))

    @patch.dict(os.environ, OPENAI_API_KEY="FIXTURE")
    def test_hosted_continuity_regeneration_and_no_extra_calls(self):
        mock = FakeTransport({"output": [{"type": "message", "content": [
            {"type": "output_text", "text": "An interpretation for this file."},
        ]}]})
        entry = contact()
        with patch.object(desk.ai_provider, "build_opener", return_value=type("Opener", (), {"open": mock})()):
            topic = "Architecture and materials"
            self.assertEqual(desk.generate_lore(RECORD, entry, topic, "openai"), "An interpretation for this file.")
            payload = mock.payload
            self.assertFalse(payload["store"])
            self.assertEqual(payload["model"], "fixture")
            self.assertIn("Long, crested whiskers.", payload["input"])
            self.assertNotIn("Mauve glass tiles.", payload["input"])
            self.assertNotIn("HIDDEN", payload["input"])
            report = desk.generate_report(RECORD, entry, "Intelligence assessment", "openai")
            self.assertIn("An interpretation for this file.", str(report["sections"]))
            self.assertIn("Mauve glass tiles.", json.loads(mock.calls[1][0].data)["input"])
            self.assertEqual(len(mock.calls), 2)

    def test_hosted_errors_do_not_replace_offline_text(self):
        with self.assertRaises(ArchiveError):
            desk.generate_report({"settings": {}, "campaign": {}}, contact(), "Intelligence assessment", "openai")
        error = desk.ai_provider.AIProviderError("ai_timeout", "Timed out.")
        with patch.object(desk.dossier, "provider_model", return_value="fixture"), \
                patch.object(desk.ai_provider, "_text_response", side_effect=error), \
                self.assertRaises(ArchiveError) as failed:
            desk.generate_lore(RECORD, contact(), "Language and names", "openai")
        self.assertEqual(failed.exception.code, "ai_timeout")


if __name__ == "__main__":
    unittest.main()
