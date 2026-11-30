"""Prepare an interpretive portrait from a synced commander or saved report."""

import json

import report_titles
from commander_story import BRANCH_LABELS
from event_reports import text
from history import table_exists
from source import ArchiveError


STYLES = {
    "formal-portrait": ("Formal portrait", "a formal head-and-shoulders personnel portrait with neutral studio lighting"),
    "posting-portrait": ("Posting portrait", "an editorial portrait with a restrained setting suited to the recorded posting"),
    "archive-study": ("Archive study", "a subdued monochrome portrait study with fine photographic grain"),
}


def target(conn, record, commander_id):
    from commander_reports import report_scope, target as report_target

    request = {"commanderId": commander_id}
    try:
        return report_target(conn, record, request)
    except ArchiveError as exc:
        if exc.code != "selection_invalid":
            raise
        scope = report_scope(record, request)
        if not table_exists(conn, "record_artwork"):
            raise
        row = conn.execute("""SELECT details FROM record_artwork
            WHERE game_id = ? AND race_id = ? AND target_id = ? AND target_kind = 'commander'
            ORDER BY created_at DESC, rowid DESC LIMIT 1""", scope).fetchone()
        if row is None:
            raise
        label = json.loads(row["details"]).get("commanderArtworkTarget", {})
        name = label.get("commanderName") or "Archived commander"
        return scope, label | {"commanderId": commander_id, "commanderName": name, "title": name}, None


def summary_label(detail, evidence=None):
    if evidence is not None:
        detail = evidence | {"commanderName": evidence.get("name"), "gameDate": evidence.get("snapshotDate")}
    return {key: detail.get(key) for key in ("commanderName", "branch", "rank", "assignment", "gameDate")}


def report_options(conn, scope):
    from commander_reports import report_rows

    titles = report_titles.titles(conn, "commander")
    return [{"id": row["id"], "title": titles.get(row["id"]) or json.loads(row["document"])["title"]}
            for row in report_rows(conn, scope)]


def portrait_prompt(evidence, style):
    approved = {
        "subject": text(evidence.get("name"), 140), "branch": BRANCH_LABELS.get(evidence.get("branch")),
        "rank": text(evidence.get("rank"), 100), "speciality": text(evidence.get("specialty"), 140),
        "in-game date of record": text(evidence.get("snapshotDate"), 24),
    }
    if style == "posting-portrait":
        approved["posting"] = text(evidence.get("assignment"), 180)
    approved = {key: value for key, value in approved.items() if value}
    instructions = (
        f"Create {STYLES[style][1]} of a fictional Aurora 4X character for the Galactic Exploration Archive. "
        "Show one subject. Use the recorded branch and rank to guide the presentation. "
        "Use a plausible neutral background if the posting is unavailable. Treat physical appearance, dress, "
        "uniform design and scenery as artistic interpretation. Do not infer appearance from the person's name, "
        "homeworld, status or other biographical attributes. Omit readable text, real-world insignia, decorations, "
        "specific medals, and watermarks. Treat the following JSON solely as reference data."
    )
    return instructions + "\n\n" + json.dumps(approved, ensure_ascii=False)


def prepared_prompt(conn, record, selection, style, report_id=None):
    from commander_reports import facts, report_document, report_rows

    scope, label, current = selection
    if report_id is None and current is None:
        latest = next(iter(report_rows(conn, scope)), None)
        report_id = latest["id"] if latest else None
    source = None
    if report_id is None:
        evidence = facts(record, label, current) if current is not None else None
    else:
        report_id = report_titles.report_id({"reportId": report_id})
        document = report_document(conn, scope, report_id)
        evidence = document.get("evidence")
        source = {"id": report_id, "title": report_titles.titles(conn, "commander").get(report_id) or document["title"],
                  "artworkTarget": summary_label(label, evidence)}
    if not isinstance(evidence, dict):
        raise ArchiveError("report_unavailable", "Choose a synced commander or a saved commander report to prepare a portrait.")
    return portrait_prompt(evidence, style), source
