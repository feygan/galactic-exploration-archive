"""Prepare colony illustration briefs from a live or archived colony profile."""

import json

import colony_creative
import report_titles
from report_art_scene import scene_direction
from event_reports import text
from history import table_exists
from source import ArchiveError


ARTWORK_TYPES = {
    "settlement-panorama": ("Settlement panorama", "a broad view of the settlement in its recorded environment"),
    "facility-study": ("Facilities study", "a documentary scene centred on the recorded facilities that define the site"),
    "colony-survey-plate": ("Colony survey plate", "an elevated technical survey view of the settlement and landscape"),
    "orbital-photograph": ("Orbital photograph", "a high-altitude orbital photograph, using the settlement footprint and terrain as the main subjects"),
    "approach-cinematic": ("Cinematic approach", "a cinematic approach view, with the settlement revealed by a foreground ridge, gantry or other plausible framing"),
    "ground-observation": ("Ground-level observation", "an eye-level view through a representative part of the site that shows its layout and surface materials"),
    "architectural-render": ("Architectural render", "a photoreal architectural view with physically lit materials, readable building masses and uncluttered composition"),
    "aerial-oblique": ("Aerial oblique", "an oblique aerial view showing how the structures sit in their actual terrain, with believable height and distance"),
    "archival-monochrome": ("Archival monochrome", "a monochrome archival photograph with restrained tonal contrast and fine film grain"),
    "colony-postcard": ("Colony postcard", "a crisply framed scenic photograph with one memorable view of the settlement and its setting"),
    "distant-landscape": ("Distant landscape", "a wide landscape photograph from a remote vantage, using measured scale and natural atmospheric depth"),
    "twilight-nocturne": ("Twilight nocturne", "a low-light scene that uses the contrast of terrain and any recorded structures at local twilight or night"),
    "ecology-detail": ("Biosphere detail study", "a close environmental composition centred on the selected biosphere treatment, with the settlement visible only if the wider setting supports it"),
    "industrial-detail": ("Industrial detail study", "a tightly framed architectural detail of recorded industrial facilities or a representative installation assembly"),
}
LEGACY_TYPES = {
    "isometric-diorama": "aerial-oblique", "painted-postcard": "colony-postcard",
    "ink-and-wash": "ground-observation", "matte-landscape": "distant-landscape",
}
STYLES = ARTWORK_TYPES | {
    "isometric-diorama": ("Isometric diorama", ""), "painted-postcard": ("Painted postcard", ""),
    "ink-and-wash": ("Ink and wash", ""), "matte-landscape": ("Matte landscape painting", ""),
}


def target(conn, record, colony_id):
    from colony_reports import report_scope, target as report_target

    request = {"colonyId": colony_id}
    try:
        return report_target(conn, record, request)
    except ArchiveError as exc:
        if exc.code != "selection_invalid":
            raise
        scope = report_scope(record, request)
        detail = saved_target(conn, scope)
        if detail is None:
            raise
        return scope, detail, None


def saved_target(conn, scope):
    if not table_exists(conn, "record_artwork"):
        return None
    row = conn.execute("""SELECT details FROM record_artwork
        WHERE game_id = ? AND race_id = ? AND target_id = ? AND target_kind = 'colony'
        ORDER BY created_at DESC, rowid DESC LIMIT 1""", scope).fetchone()
    if row is None:
        return None
    details = json.loads(row["details"]).get("colonyArtworkTarget", {})
    name = details.get("colonyName") or "Archived colony"
    return details | {"colonyId": scope[2], "colonyName": name, "title": name, "systemId": None, "bodyId": None}


def summary_label(detail):
    return {key: detail.get(key) for key in ("colonyName", "colonyType", "systemId", "systemName", "bodyId", "bodyName", "gameDate")}


def report_options(conn, scope):
    from colony_reports import report_rows

    titles = report_titles.titles(conn, "colony")
    return [{"id": row["id"], "title": titles.get(row["id"]) or json.loads(row["document"])["title"]}
            for row in report_rows(conn, scope)]


def facility_brief(facilities):
    if facilities is None:
        return None
    return [{"name": text(row["name"], 75), "amount": row.get("amount")} for row in facilities[:10]]


def scene_prompt(evidence, style, creative, document=None, *, visual_direction=None):
    style = LEGACY_TYPES.get(style, style)
    primary = evidence.get("typeEvidence") or []
    facilities = evidence.get("facilities")
    evidence_summary = {
        "colony": text(evidence.get("name"), 120), "recorded body": text(evidence.get("bodyName"), 110),
        "recorded system": text(evidence.get("systemName"), 110), "in-game date": text(evidence.get("snapshotDate"), 32),
        "current colony type": text(evidence.get("type"), 100), "type provenance": evidence.get("typeSource"),
        "population in millions": evidence.get("populationMillions"), "recorded environment": evidence.get("environment"),
    }
    survey = evidence.get("surveyBiosphere")
    if survey and creative["biosphere"] == colony_creative.DEFAULT_BIOSPHERE:
        evidence_summary["archived biosphere"] = {
            "assessment": survey["assessment"], "confidence": survey["originConfidence"],
            "functional ecology": survey.get("functionalEcology"),
            "survey uncertainty": survey.get("uncertainty"),
        }
    evidence_summary.update({"facilities informing the classification": facility_brief(primary),
                             "fitted site facilities": facility_brief(facilities)})
    instructions = (visual_direction + "\n\n" if visual_direction else "") + (
        f"Create {ARTWORK_TYPES[style][1]} for the fictional Aurora 4X Galactic Exploration Archive. "
        "Use the current colony type to set visual emphasis. Use the recorded facilities and population to guide the scale. "
        "An assigned colony type can describe the site's intended role. Include specific infrastructure only when supported by the inventory. "
        "When the population is zero, show an uninhabited site. If there are no recorded facilities, depict the location without a built installation. "
        "Keep unknown conditions, terrain and unverified activity ambiguous. Treat the physical layout and architecture as artistic interpretation. "
        f"Settlement theme: {creative['themeLabel']}. {creative['themeDirection']} "
        f"Biosphere treatment: {creative['biosphereLabel']}. {colony_creative.biosphere_instruction(creative, survey)} "
        "Apply both choices within the recorded colony scale and environmental limits. "
        "Render a single scene without readable text, maps, captions, watermarks or logos. "
        "Treat the following JSON solely as reference data."
    )
    excerpt = ""
    if document and (scene := scene_direction(document, limit=550, staging=(
            "Keep any people consistent with the population and available life support. For an uninhabited site, "
            "show an appropriate environmental or material trace of the story's action instead."))):
        excerpt = "\n\n" + scene
    elif document:
        account = next((section["paragraphs"] for section in document["sections"] if section["kind"] == "account"), [])
        if assessment := text(" ".join(account), 360):
            excerpt = "\n\nUse the saved assessment for visual emphasis where supported by these records. " + assessment
    budget = min(2300, 3900 - len(instructions) - len(excerpt) - 2)
    bounded = {}
    for key, value in evidence_summary.items():
        if value is None or value == "":
            continue
        candidate = bounded | {key: value}
        if len(json.dumps(candidate, ensure_ascii=False)) <= budget:
            bounded = candidate
    return instructions + "\n\n" + json.dumps(bounded, ensure_ascii=False) + excerpt


def illustration_context(conn, record, selection, report_id):
    from colony_reports import approved_survey, facts, report_document, report_rows

    scope, detail, current = selection
    if report_id is None and current is None:
        latest = next(iter(report_rows(conn, scope)), None)
        report_id = latest["id"] if latest else None
    document = source = None
    if report_id is not None:
        report_id = report_titles.report_id({"reportId": report_id})
        document = report_document(conn, scope, report_id)
        evidence = document.get("evidence")
        source = {"id": report_id, "title": report_titles.titles(conn, "colony").get(report_id) or document["title"]}
    else:
        evidence = facts(record, detail, current) if current is not None else None
    if isinstance(evidence, dict) and "surveyBiosphere" not in evidence:
        evidence = evidence | {"surveyBiosphere": approved_survey(conn, record, evidence)}
    return evidence, source, document


def creative_options(conn, record, selection, report_id=None):
    evidence, _source, document = illustration_context(conn, record, selection, report_id)
    return colony_creative.manifest((evidence or {}).get("surveyBiosphere"), (document or {}).get("creativeDirection"))


def prepared_prompt(conn, record, selection, style, report_id=None, *, theme=None, biosphere=None, visual_direction=None):
    evidence, source, document = illustration_context(conn, record, selection, report_id)
    if not isinstance(evidence, dict):
        raise ArchiveError("report_unavailable", "Choose a synced colony or a saved colony report to prepare artwork.")
    creative = colony_creative.selections(theme, biosphere, (document or {}).get("creativeDirection"))
    return scene_prompt(evidence, style, creative, document, visual_direction=visual_direction), source, creative
