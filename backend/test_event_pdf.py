"""Regression coverage for pagination of event accounts and fictional scenes."""

from io import BytesIO
import unittest

from event_reports import render_event_pdf


SCENE_START = "In the imagined briefing room, a cursor blinked beside the old survey entry."
SCENE_END = "The two versions of the chart stayed open side by side."
SCENE = " ".join([
    SCENE_START,
    "The room was quiet enough for the change to feel smaller than it was. Someone slid the amended copy forward.",
    "Along the edge of the display, the existing terrain categories held their places while the updated one settled into the legend.",
    "The classification gave the morning shift a different description to work with. It left the cause to those with measurements in hand.",
    SCENE_END,
])


def terrain_document():
    return {
        "title": "Mars's terrain is reclassified as Cold Desert", "headline": "Mars's terrain is reclassified as Cold Desert",
        "reportType": "Scientific Report", "subtitle": "Mars, Sol", "issuer": "United Earth Coalition",
        "directorate": "Historical Registry", "classification": "Archive access", "reportIdentifier": "GEA-0137",
        "briefing": [
            {"label": "Event date", "value": "23 September 2254"}, {"label": "Location", "value": "Mars, Sol"},
            {"label": "Civilisation", "value": "United Earth Coalition"},
            {"label": "Participants", "value": "No participants named in the retained entry"},
            {"label": "Source", "value": "Player event log"},
        ],
        "sections": [
            {"kind": "account", "title": "Science account", "paragraphs": [
                "Mars moved from Regolith Plains to Cold Desert in the updated Aurora record. The event log attributes the change to environmental conditions.",
                "The reassessment preserves the previous terrain class alongside the current one. It gives analysts a dated point of comparison for future surveys.",
            ]},
            {"kind": "record", "title": "Archive context", "paragraphs": ["Previous terrain: Regolith Plains", "New terrain: Cold Desert"]},
            {"kind": "fiction", "title": "Dramatised reconstruction", "paragraphs": [SCENE]},
        ],
    }


class EventPdfTests(unittest.TestCase):
    def pages(self, document):
        try:
            from pypdf import PdfReader
        except ImportError:
            self.skipTest("PDF runtime dependencies unavailable")
        return [" ".join(page.extract_text().split()) for page in PdfReader(BytesIO(render_event_pdf(document))).pages]

    def test_typical_briefing_and_scene_fit_on_one_page(self):
        [page] = self.pages(terrain_document())
        self.assertIn("Event date 23 September 2254", page)
        self.assertIn("Participants No participants named in the retained entry", page)
        self.assertIn("FICTIONAL SCENE Dramatised reconstruction", page)
        self.assertIn(SCENE_START, page)
        self.assertIn(SCENE_END, page)

    def test_narrative_first_layout_keeps_the_fact_panel_after_the_scene(self):
        try:
            from pypdf import PdfReader
        except ImportError:
            self.skipTest("PDF runtime dependencies unavailable")
        document = terrain_document()
        account, evidence, scene = document["sections"]
        document["sections"] = [account, scene, evidence]
        pdf = render_event_pdf(document, narrative_first=True)
        text = " ".join(" ".join((page.extract_text() or "") for page in PdfReader(BytesIO(pdf)).pages).split())
        self.assertLess(text.index("Science account"), text.index(SCENE_START))
        self.assertLess(text.index(SCENE_END), text.index("From the archive"))
        self.assertLess(text.index("From the archive"), text.index("Event date"))

    def test_scene_heading_and_text_move_to_next_page_together(self):
        document = terrain_document()
        document["sections"][1]["paragraphs"].extend(
            f"Observation {index}. The recorded terrain classification remains visible in the dated archive entry."
            for index in range(26)
        )
        first, second = self.pages(document)
        self.assertNotIn("Dramatised reconstruction", first)
        self.assertIn("FICTIONAL SCENE Dramatised reconstruction", second)
        self.assertIn(SCENE_START, second)
        self.assertIn(SCENE_END, second)

    def test_a_short_run_of_supporting_records_balances_the_scene_page(self):
        document = terrain_document()
        document["sections"][0]["paragraphs"].extend([
            "Surveyors can use readings gathered before the recorded change to compare the affected terrain. "
            "The classification alone does not fix a date for the underlying environmental process. "
            "Reconciling surveys therefore depends on keeping track of both the measurements and their dates."
        ] * 3)
        document["sections"][1]["paragraphs"].extend(
            f"Observation {index}. The recorded terrain classification remains visible in the dated archive entry."
            for index in range(11)
        )
        first, second = self.pages(document)
        self.assertIn("Science account", first)
        self.assertNotIn("Archive context", first)
        self.assertIn("Archive context", second)
        self.assertIn("FICTIONAL SCENE Dramatised reconstruction", second)
        self.assertIn(SCENE_END, second)


if __name__ == "__main__":
    unittest.main()
