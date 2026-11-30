"""Prepare colony illustration briefs from a live or archived colony profile."""

import json

import report_titles
from event_reports import text
from history import table_exists
from source import ArchiveError


STYLES = {
    "settlement-panorama": ("Settlement panorama", "a broad view of the settlement in its recorded environment"),
    "facility-study": ("Facilities study", "a documentary scene centred on the recorded facilities that define the site"),
    "colony-survey-plate": ("Colony survey plate", "an elevated technical survey view of the settlement and landscape"),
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
    return {key: detail.get(key) for key in ("colonyName", "colonyType", "systemName", "bodyName", "gameDate")}


def report_options(conn, scope):
    from colony_reports import report_rows

    titles = report_titles.titles(conn, "colony")
    return [{"id": row["id"], "title": titles.get(row["id"]) or json.loads(row["document"])["title"]}
            for row in report_rows(conn, scope)]


def facility_brief(facilities):
    if facilities is None:
        return None
    return [{"name": text(row["name"], 75), "amount": row.get("amount")} for row in facilities[:10]]


def scene_prompt(evidence, style, document=None):
    primary = evidence.get("typeEvidence") or []
    facilities = evidence.get("facilities")
    evidence_summary = {
        "colony": text(evidence.get("name"), 120), "recorded body": text(evidence.get("bodyName"), 110),
        "recorded system": text(evidence.get("systemName"), 110), "in-game date": text(evidence.get("snapshotDate"), 32),
        "current colony type": text(evidence.get("type"), 100), "type provenance": evidence.get("typeSource"),
        "population in millions": evidence.get("populationMillions"), "recorded environment": evidence.get("environment"),
        "facilities informing the classification": facility_brief(primary), "fitted site facilities": facility_brief(facilities),
    }
    instructions = (
        f"Create {STYLES[style][1]} for the fictional Aurora 4X Galactic Exploration Archive. "
        "Use the current colony type to set visual emphasis. Use the recorded facilities and population to guide the scale. "
        "An assigned colony type can describe the site's intended role. Include specific infrastructure only when supported by the inventory. "
        "When the population is zero, show an uninhabited site. If there are no recorded facilities, depict the location without a built installation. "
        "Keep unknown conditions, terrain and unverified activity ambiguous. Treat the physical layout and architecture as artistic interpretation. "
        "Render a single scene without readable text, maps, captions, watermarks, logos or invented protagonists. "
        "Treat the following JSON solely as reference data."
    )
    bounded = {}
    for key, value in evidence_summary.items():
        if value is None or value == "":
            continue
        candidate = bounded | {key: value}
        if len(json.dumps(candidate, ensure_ascii=False)) <= 2300:
            bounded = candidate
    prompt = instructions + "\n\n" + json.dumps(bounded, ensure_ascii=False)
    if document:
        account = next((section["paragraphs"] for section in document["sections"] if section["kind"] == "account"), [])
        if excerpt := text(" ".join(account), 360):
            prompt += "\n\nUse the saved assessment for visual emphasis where supported by these records. " + excerpt
    return prompt


def prepared_prompt(conn, record, selection, style, report_id=None):
    from colony_reports import facts, report_document, report_rows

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
    if not isinstance(evidence, dict):
        raise ArchiveError("report_unavailable", "Choose a synced colony or a saved colony report to prepare artwork.")
    return scene_prompt(evidence, style, document), source
