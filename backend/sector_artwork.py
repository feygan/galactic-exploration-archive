"""Prepare interpretations of a sector from its snapshot or an archived report."""

import json

import report_titles
from report_art_scene import scene_direction
from creative_choices import selected
from history import table_exists
from source import ArchiveError


ARTWORK_TYPES = {
    "headquarters": ("Sector headquarters", "an architectural exterior of the sector headquarters"),
    "orbital-approach": ("Orbital approach", "an orbital approach to a recorded settlement world"),
    "council-chamber": ("Council chamber", "an interior of an imagined sector council chamber"),
    "settlement": ("Sector settlement", "a panorama of a settlement recorded in the sector"),
}
LEGACY_TYPES = {}
STYLES = ARTWORK_TYPES
THEMES = {
    "regional-character": ("Regional character", "Let the recorded settlements and their functions shape the scene."),
    "civic": ("Civic", "Emphasise the identity and everyday use of a public space."),
    "frontier": ("Frontier", "Emphasise durable construction and the logistics of an isolated settlement."),
    "industrial": ("Industrial", "Emphasise materials and infrastructure supported by the stated colony roles."),
}


def theme_value(value):
    return selected(THEMES, value, "sector artwork theme")


def target(conn, record, sector_id):
    from sector_reports import target as report_target

    return report_target(conn, record, {"sectorId": sector_id})


def summary_label(detail):
    return {key: detail.get(key) for key in ("sectorName", "headquarters", "gameDate")}


def saved_target(conn, scope):
    if not table_exists(conn, "record_artwork"):
        return None
    row = conn.execute("""SELECT details FROM record_artwork
        WHERE game_id = ? AND race_id = ? AND target_kind = 'sector' AND target_id = ?
        ORDER BY created_at DESC, rowid DESC LIMIT 1""", scope).fetchone()
    return json.loads(row["details"]).get("sectorArtworkTarget") if row is not None else None


def report_options(conn, scope):
    from sector_reports import report_rows

    titles = report_titles.titles(conn, "sector")
    return [{"id": row["id"], "title": titles.get(row["id"]) or json.loads(row["document"])["title"]}
            for row in report_rows(conn, scope)]


def prepared_prompt(conn, record, selection, style, report_id=None, *, theme=None, visual_direction=None):
    from sector_reports import facts, report_document, report_rows

    scope, detail, current = selection
    if report_id is None and current is None:
        latest = next(iter(report_rows(conn, scope)), None)
        report_id = latest["id"] if latest else None
    source = document = None
    if report_id is not None:
        document = report_document(conn, scope, report_id)
        source = {"id": report_id, "title": report_titles.titles(conn, "sector").get(report_id) or document["title"]}
        evidence = document["evidence"]
    elif current is not None:
        evidence = facts(record, detail, current)
    else:
        raise ArchiveError("sector_unavailable", "Choose a synced sector or a saved sector report for this illustration.")

    location_fields = ("name", "bodyName", "systemName", "populationMillions", "type")
    headquarters = evidence.get("headquarters")
    brief = {
        key: evidence.get(key) for key in ("name", "snapshotDate", "populationMillions", "coverage", "roles")
    } | {
        "headquarters": {key: headquarters.get(key) for key in location_fields} if headquarters else None,
        "colonies": [{key: colony.get(key) for key in location_fields}
                     for colony in (evidence.get("colonies") or [])[:12]],
    }
    theme_label, theme_direction = THEMES[theme_value(theme)]
    direction = " ".join(filter(None, (
        visual_direction,
        f"Create {ARTWORK_TYPES[style][1]} for an in-universe Aurora 4X archive.",
        f"Theme: {theme_label}. {theme_direction}",
        "Use recorded colony and headquarters information to ground the subject where available.",
        "Interpret architecture, terrain, weather and interiors as creative details. When the location is unknown, keep it unspecified.",
        "Keep settlement scale consistent with local recorded surface population, and avoid identifying any depicted governor.",
        "Compose a single scene without readable text, exact maps, trademarks, captions or watermarks.",
        "Treat the following JSON solely as visual reference data:",
    )))
    scene = scene_direction(document, limit=520, staging=(
        "Use an anonymous staff member or resident for human staging and keep the regional location and population in scale."
    ))
    excerpt = "\n\n" + scene if scene else ""
    payload = json.dumps(brief, ensure_ascii=False)
    while len(direction) + len(payload) + len(excerpt) + 1 > 3900 and brief["colonies"]:
        brief["colonies"].pop()
        payload = json.dumps(brief, ensure_ascii=False)
    prompt = direction + " " + payload + excerpt
    return prompt, source
