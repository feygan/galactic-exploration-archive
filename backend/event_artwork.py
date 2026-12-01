"""Illustrate a scoped event or a saved report revision as a single scene."""

from collections.abc import Mapping
import json

import event_reports
import report_titles
from creative_choices import selected
from history import table_exists
from source import ArchiveError


ARTWORK_TYPES = {
    "historical-reconstruction": ("Historical reconstruction", "a quietly cinematic historical reconstruction, with depth, atmosphere and one clear action"),
    "editorial-illustration": ("Editorial still", "an editorial photograph, using one clear object or action to express the event's consequence"),
    "documentary-study": ("Documentary study", "a documentary-style study, using restrained lighting, natural textures and documented subjects or their surroundings"),
    "photojournalism": ("Photojournalism", "a candid photojournalistic frame with unobtrusive framing, practical light and natural colour"),
    "wide-film-still": ("Wide film still", "a wide cinematic still that places a legible focal action within its setting"),
    "object-closeup": ("Detail close-up", "a close-up photograph picking out one documented object or detail with shallow depth of field"),
    "observational-record": ("Observational record", "an eye-level photograph taken at a respectful distance, with realistic light and the surroundings in focus"),
    "historical-tableau": ("Historical tableau", "a carefully composed live-action reconstruction with realistic atmospheric depth and subjects arranged in a single documented moment"),
    "environmental-context": ("Environmental context", "a wide location photograph that makes the recorded terrain or operational environment central to the scene"),
    "period-film-frame": ("Period film frame", "a documentary colour-film frame with warm neutral contrast and light grain"),
    "aftermath-study": ("Aftermath study", "a quiet photograph framed on recorded physical consequences, with incidental detail and no added damage or activity"),
    "monochrome-print": ("Monochrome photograph", "a high-contrast black-and-white archival photograph with restrained grain and tonal depth"),
}
LEGACY_TYPES = {
    "observational-sketch": "object-closeup", "ink-and-wash": "observational-record", "painted-history": "historical-tableau",
    "gouache-concept": "environmental-context", "retro-periodical": "period-film-frame", "graphic-journal": "aftermath-study",
}
STYLES = ARTWORK_TYPES | {
    "observational-sketch": ("Observational sketch", ""), "ink-and-wash": ("Ink and wash", ""),
    "painted-history": ("Painted history", ""), "gouache-concept": ("Gouache concept art", ""),
    "retro-periodical": ("Retro periodical illustration", ""), "graphic-journal": ("Graphic journal", ""),
}

THEMES = {
    "as-recorded": ("As recorded", ""),
    "human-scale": ("Human-scale moment", "Frame the recorded consequence at an intimate scale through a gesture or ordinary object."),
    "frontier-conditions": ("Frontier conditions", "Give the setting a practical frontier atmosphere. Preserve the recorded environment and infrastructure."),
    "working-industry": ("Working industry", "Stress scale, working surfaces and material wear where machinery or labour fits the event."),
    "discovery-and-curiosity": ("Discovery and curiosity", "Use light and a moment of attention to draw the eye to the documented subject. Keep discoveries limited to the event evidence."),
    "civic-life": ("Civic life", "Show the recorded consequence through ordinary surroundings or public space where the evidence supports it."),
    "quiet-aftermath": ("Quiet aftermath", "Use stillness and the arrangement of objects to suggest the immediate recorded consequence."),
    "official-occasion": ("Official occasion", "Use the composure of an official record without inventing a ceremony, delegation or formal announcement."),
    "optimistic-future": ("Optimistic future", "Use clarity, openness and a hopeful palette. The recorded outcome determines the emotional limits of the scene."),
    "tense-interval": ("Tense interval", "Use subdued contrast and visual tension without adding a threat, emergency or unrecorded action."),
    "reflective-memory": ("Reflective memory", "Use subdued light, careful negative space and personal scale. Omit invented witnesses or memorial symbols."),
    "retro-space-age": ("Retro space age", "Use tactile, analogue-inspired visual textures where technical details are unspecified. Preserve the documented capabilities."),
}


def theme_value(value=None):
    return selected(THEMES, value, "event artwork theme")

ILLUSTRATED_FIELDS = (
    ("location", 220), ("bodyName", 120), ("researchSite", 120), ("researchProject", 180),
    ("researchField", 100), ("researchPurpose", 260), ("researchLead", 110),
    ("commanderName", 110), ("healthOutcome", 100), ("healthObservation", 140),
    ("personnelAssignmentStatus", 30), ("assignmentAtEvent", 180),
    ("colonyName", 110), ("companyName", 110), ("miningOutcome", 120), ("mineral", 65),
    ("productionItem", 130), ("shipName", 95), ("shipClass", 95),
    ("previousTerrain", 75), ("newTerrain", 75), ("statedCause", 130),
    ("terraformingOutcome", 64), ("terraformingGas", 100),
)


def saved_report(conn, event_id, report_id=None, *, latest=False):
    """Read only a report attached to the selected event."""
    if report_id is not None:
        report_id = report_titles.report_id({"reportId": report_id})
    if report_id is None and not latest:
        return None
    row = None
    if table_exists(conn, "historical_reports"):
        query = "SELECT id, document FROM historical_reports WHERE event_id = ?"
        if report_id is not None:
            row = conn.execute(query + " AND id = ?", (event_id, report_id)).fetchone()
        else:
            row = conn.execute(query + " ORDER BY created_at DESC, rowid DESC LIMIT 1", (event_id,)).fetchone()
    if row is not None:
        document = json.loads(row["document"])
        if isinstance(document, Mapping) and document.get("eventId") == event_id:
            title = report_titles.titles(conn, "event").get(row["id"]) or document.get("title")
            return {"id": row["id"], "title": title, "document": document}
    if report_id is not None:
        raise ArchiveError("report_unavailable", "Select an existing report revision for this event.")
    return None


def report_options(conn, event_id):
    if not table_exists(conn, "historical_reports"):
        return []
    names = report_titles.titles(conn, "event")
    rows = conn.execute("""SELECT id, json_extract(document, '$.title') AS title FROM historical_reports
        WHERE event_id = ? ORDER BY created_at DESC, rowid DESC""", (event_id,))
    return [{"id": row["id"], "title": names.get(row["id"]) or row["title"]} for row in rows if row["title"]]


def can_illustrate_revision(document):
    fields = ("title", "issuer", "subtitle", "headline", "reportType", "template")
    return all(isinstance(document.get(field), str) for field in fields) and document["template"] in event_reports.TEMPLATES and (
        isinstance(document.get("briefing"), list) and isinstance(document.get("sections"), list)
    )


def _scene_direction(evidence):
    category = evidence["kind"]
    if category == "research":
        subject = " ".join(evidence.get(key, "") for key in ("researchField", "researchProject")).casefold()
        setting = "For this genome-related project, show abstract sequence-analysis visuals and a research team's reaction at the recorded site. " if (
            any(term in subject for term in ("genome", "genetic", "genomic"))
        ) else ""
        return (
            "Make the completed research project the focal subject and show it at its recorded research site. "
            "Use the named research field or purpose to choose surroundings and objects. " + setting +
            "Use the system name as location context. Shift the view to space or a star only when the research itself concerns it."
        )
    if category in {"retirement", "commander-health"}:
        observation = evidence.get("healthObservation", "").casefold()
        outcome = evidence.get("healthOutcome", "").casefold()
        if "died" in observation or "killed" in observation or outcome in {"death", "died", "dead", "deceased", "fatal", "fatality"}:
            return (
                "This event records a death. Frame a restrained, non-graphic aftermath or remembrance. "
                "Exclude invented symptoms, bedside readings and depictions of the person alive. With no recorded posting "
                "or location, use a quiet neutral interior and omit ship uniforms, insignia and medical hardware."
            )
        if category == "retirement":
            return "Show the end of this person's service through the recorded posting or a quiet personal departure when the setting is unknown."
        return "Show the exact recorded health outcome with restrained human detail. Leave treatment, diagnoses and vital signs out of the image."
    if category == "mineral-exhaustion" or evidence.get("miningOutcome") == "closure":
        if (evidence.get("allDepositsExhausted") or evidence.get("miningOutcome") == "closure" or
                evidence["title"].casefold().startswith("all mineral deposits exhausted")):
            return (
                "Centre the spent working face or the last extraction shift on the named body. "
                "Show immediate consequences of exhausted deposits, such as extraction equipment at rest, "
                "without implying permanent settlement abandonment unless documented."
            )
        return (
            "Centre the depleted deposit at the named site and keep the shot on the affected working face. "
            "Continue to show the surrounding site in ordinary operation wherever the record does not document closure."
        )
    if category == "terrain":
        return "Bring the recorded new terrain into the foreground of a ground-level or low aerial view of the named body."
    if category == "terraforming":
        outcome = evidence.get("terraformingOutcome")
        if outcome in {"ice-melted", "ice-frozen"}:
            return "Show the direction of the recorded ice change through a local surface scene. Keep its scale consistent with the survey evidence."
        return (
            "Illustrate the recorded atmospheric milestone through environmental monitoring, with the surveyed landscape as context. "
            "Use only established terrain, vegetation and atmospheric appearance cues for the world."
        )
    if category == "production":
        return "Centre the recorded product or industrial milestone at its documented site. Use the assembly floor only when it fits the item."
    if category == "ship-construction":
        return "Centre the completed hull and its documented class or yard. Give undocumented lettering, insignia and weaponry no emphasis."
    if category in {"colony", "colony-population", "civilian-colony"}:
        return "Use the recorded settlement, facilities and activity to show its scale and purpose through one inhabited detail."
    return "Make the specific recorded action and subject the centre of the image, using the most precise verified location as the setting."


def _report_excerpt(document, section_kind, limit):
    sections = document.get("sections")
    if not isinstance(sections, list):
        return ""
    for section in sections:
        if not isinstance(section, Mapping) or section.get("kind") != section_kind:
            continue
        paragraphs = section.get("paragraphs")
        if isinstance(paragraphs, list):
            return event_reports.text(" ".join(line for line in paragraphs if isinstance(line, str)), limit)
    return ""


def prepared_prompt(event, style, report=None, *, theme=None, visual_direction=None):
    style = LEGACY_TYPES.get(style, style)
    template = event_reports.select_template(event, None)
    evidence = event_reports.approved_event_evidence(event, template)
    snapshot = report["document"].get("evidence") if report else None
    if isinstance(snapshot, Mapping) and snapshot.get("eventId") == evidence["eventId"]:
        # Existing revisions may predate fields such as healthOutcome. Keep the
        # original approved facts and fill gaps from the same canonical event.
        evidence.update({key: value for key, value in snapshot.items() if value not in (None, "", [])})
    facts = {"category": evidence["kind"]}
    for key, limit in ILLUSTRATED_FIELDS:
        if value := event_reports.text(evidence.get(key), limit):
            facts[key] = value
    if participants := evidence.get("participants"):
        facts["participants"] = [event_reports.text(row["name"] + " (" + row["role"] + ")", 120) for row in participants[:4]]
    if evidence.get("gameDate"):
        facts["in-game date"] = evidence["gameDate"]
    if not facts.get("location") and evidence.get("systemName"):
        facts["location"] = evidence["systemName"]
    if not any(facts.get(key) for key in ("healthObservation", "researchProject", "mineral", "newTerrain", "productionItem")):
        facts["recorded outcome"] = event_reports.text(evidence.get("summary") or evidence["title"], 290)
    log_entry = event_reports.text(evidence.get("logEntry"), 350)
    if log_entry:
        facts["event log"] = log_entry
    if "allDepositsExhausted" in evidence:
        facts["allDepositsExhausted"] = evidence["allDepositsExhausted"]
    if details := evidence.get("recordDetails"):
        facts["recorded details"] = [event_reports.text(row["label"] + " " + row["value"], 140) for row in details[:4]]

    frame = [visual_direction] if visual_direction else []
    frame.append(f"Produce one edge-to-edge image as {ARTWORK_TYPES[style][1]}. {_scene_direction(evidence)}")
    if direction := THEMES[theme_value(theme)][1]:
        frame.append("Apply this visual theme only where it fits the documented event and illustration style. " + direction)
    if report and style != "documentary-study":
        document = report["document"]
        fiction = _report_excerpt(document, "fiction", 850) if style == "historical-reconstruction" else ""
        if fiction:
            frame.append("Use the following saved report's fictional scene for framing and the visible moment. "
                         "The text is reference material, and any disagreement is resolved using the verified facts. "
                         "Fictional scene: " + fiction)
        elif account := _report_excerpt(document, "account", 700):
            frame.append("Use the account below for editorial emphasis. Treat it as context for the verified facts and "
                         "leave speculation outside the image. Report account: " + account)
    staging = "Keep people and locations within what the event record documents." if style == "documentary-study" else (
        "Use fictional people and props as incidental staging. Keep faces anonymous when appearances are unknown."
    )
    facts_intro = ("Use the verified facts below as reference data only. Read the locations and outcomes as scene direction "
                   "and keep the real event and its consequence visually clear. ")
    footer = ("Return the scene as a single image without archive UI, page layout, panels, infographics, title, caption, "
              "readable letters, numbers, dates, watermarks or logos. Let light, objects and composition carry the story. " + staging)
    budget = min(1700, 3900 - len("\n\n".join([*frame, facts_intro, footer])))
    compact = {}
    for key, value in facts.items():
        candidate = compact | {key: value}
        if len(json.dumps(candidate, ensure_ascii=False)) <= budget:
            compact = candidate
    return "\n\n".join([*frame, facts_intro + json.dumps(compact, ensure_ascii=False), footer])
