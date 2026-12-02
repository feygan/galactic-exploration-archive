"""Class artwork and explicit class-wide visual standards."""

from hashlib import sha256
import json

import dossier
import fleet_artwork
from history import table_exists
import report_titles
import ship_artwork
from ship_hull_roles import hull_design
from source import ArchiveError, clean_text


STYLES = ship_artwork.STYLES
ARTWORK_TYPES = ship_artwork.ARTWORK_TYPES
LEGACY_TYPES = ship_artwork.LEGACY_TYPES
THEMES = ship_artwork.THEMES
theme_value = ship_artwork.theme_value


def target(conn, record, class_id):
    from ship_class_reports import target as report_target

    return report_target(conn, record, {"classId": class_id})


def saved_target(conn, scope):
    if not table_exists(conn, "record_artwork"):
        return None
    row = conn.execute("""SELECT details FROM record_artwork
        WHERE game_id = ? AND race_id = ? AND target_kind = 'ship-class' AND target_id = ? AND kind = 'artwork'
        ORDER BY created_at DESC, rowid DESC LIMIT 1""", (*scope[:2], str(scope[2]))).fetchone()
    return json.loads(row["details"]).get("shipClassArtworkTarget", {}) if row else None


def summary_label(detail):
    return {key: detail.get(key) for key in ("classId", "className", "gameDate")}


def report_options(conn, scope):
    from ship_class_reports import report_rows

    titles = report_titles.titles(conn, "ship-class")
    return [{"id": row["id"], "title": titles.get(row["id"]) or json.loads(row["document"])["title"]}
            for row in report_rows(conn, scope)]


def prepared_prompt(conn, record, selection, style, theme, source_id=None, *, visual_direction=None,
                    sci_fi_geometry=None, role_direction=None):
    from ship_class_reports import facts, report_document, report_rows

    scope, detail, current = selection
    document = None
    if source_id is None and current is None:
        latest = next(iter(report_rows(conn, scope)), None)
        source_id = latest["id"] if latest else None
    if source_id is not None:
        source_id = report_titles.report_id({"reportId": source_id})
        document = report_document(conn, scope, source_id)
        evidence = document["evidence"]
        source = {"id": source_id, "title": report_titles.titles(conn, "ship-class").get(source_id) or document["title"]}
    elif current is not None:
        evidence, source = facts(record, detail, current), None
    else:
        raise ArchiveError("report_unavailable", "Choose a synced ship class or a saved class report for artwork.")
    hull = hull_design(evidence)
    prompt = ship_artwork.scene_prompt(evidence, style, theme, visual_direction=visual_direction,
                                       sci_fi_geometry=sci_fi_geometry, role_direction=role_direction,
                                       hull=hull, representative=True, document=document)
    return prompt, source, evidence, hull


def standard_rows(conn, game_id, race_id):
    if not table_exists(conn, "ship_class_standards") or not table_exists(conn, "record_artwork"):
        return ()
    return conn.execute("""SELECT s.class_id, a.id, a.kind, a.name, a.mime_type, a.created_at, a.details
        FROM ship_class_standards s JOIN record_artwork a
          ON (a.game_id, a.race_id, a.target_kind, a.target_id, a.id, a.kind)
           = (s.game_id, s.race_id, 'ship-class', CAST(s.class_id AS TEXT), s.artwork_id, 'artwork')
        WHERE s.game_id = ? AND s.race_id = ?""", (game_id, race_id)).fetchall()


def standard_metadata(conn, identity, detail):
    game_id, race_id, target_kind, target_id = identity
    class_id = detail.get("classId")
    if type(class_id) is not int or class_id <= 0:
        return {}
    matching = next((row for row in standard_rows(conn, game_id, race_id) if row["class_id"] == class_id), None)
    result = {"classId": class_id, "classStandard": None, "classStandardArtworkId": None}
    if matching is None:
        return result
    details = json.loads(matching["details"])
    standard = dossier.asset_manifest(matching) | details | {
        "targetKind": "ship-class", "targetId": class_id, "classId": class_id,
    }
    source = details.get("classStandardSource") or {}
    item_id = matching["id"] if target_kind == "ship-class" else None
    if target_kind == "ship" and str(source.get("shipId")) == str(target_id):
        item_id = source.get("artworkId")
    return result | {"classStandard": standard, "classStandardArtworkId": item_id}


def exact_source_class(record, row, detail):
    snapshot = record["campaign"].get("shipDetails", {})
    classes = snapshot.get("classes", {})
    saved = json.loads(row["details"]).get("shipArtworkTarget", {})
    class_name = clean_text(saved.get("className")).casefold()
    matching = {design["classId"] for design in classes.values() if clean_text(design["name"]).casefold() == class_name}
    found, _legacy = fleet_artwork.ship_image_class(saved, row["target_id"], snapshot, {class_name: matching})
    if found is None or found != detail.get("classId"):
        raise ArchiveError("selection_invalid", "The ship image could not be matched to its current class design.")
    return found


def class_copy(conn, scope, source):
    import artwork

    game_id, race_id, class_id = scope
    identity = (game_id, race_id, "ship-class", str(class_id))
    existing = conn.execute("""SELECT id, details FROM record_artwork
        WHERE game_id = ? AND race_id = ? AND target_kind = ? AND target_id = ? AND kind = 'artwork'""", identity)
    for row in existing:
        origin = json.loads(row["details"]).get("classStandardSource") or {}
        if origin.get("artworkId") == source["id"] and str(origin.get("shipId")) == source["target_id"]:
            return row["id"]
    payload = source["payload"]
    source_details = json.loads(source["details"])
    asset = dossier.new_asset("artwork", source["name"], payload, source["mime_type"], source["suffix"],
                              prompt=source_details.get("prompt"), model=source_details.get("model"),
                              settings=source_details.get("settings") or {})
    if title := source_details.get("title"):
        asset["details"]["title"] = title
    ship_target = source_details.get("shipArtworkTarget") or {}
    asset["details"]["shipClassArtworkTarget"] = {"classId": class_id, "className": ship_target.get("className"),
                                                     "gameDate": ship_target.get("gameDate")}
    asset["details"]["classStandardSource"] = {"shipId": int(source["target_id"]), "artworkId": source["id"]}
    artwork.save(conn, identity, asset)
    return asset["id"]


def remove_standard(conn, identity, file_id):
    game_id, race_id, kind, class_id = identity
    if kind == "ship-class" and table_exists(conn, "ship_class_standards"):
        conn.execute("""DELETE FROM ship_class_standards
            WHERE game_id = ? AND race_id = ? AND class_id = ? AND artwork_id = ?""", (game_id, race_id, class_id, file_id))


def set_standard(conn, record, request):
    import artwork
    from ship_classes import detail as class_detail

    kind, identifier, enabled = request.get("targetKind"), request.get("targetId"), request.get("enabled")
    if kind not in ("ship", "ship-class") or type(enabled) is not bool:
        raise ArchiveError("input_invalid", "Select a ship or class illustration and choose whether it is the class standard.")
    identity, subject = artwork.context(conn, record, kind, identifier)
    row = artwork.scoped_file(conn, identity, request.get("fileId"))
    class_id = exact_source_class(record, row, subject) if kind == "ship" else identifier
    scope = (*identity[:2], class_id)
    if enabled:
        current = class_detail(conn, record, {"classId": class_id})
        if current["status"] != "ready":
            raise ArchiveError("sync_required", "Sync to load the current ship class before setting its visual standard.")
        if sha256(row["payload"]).hexdigest() != row["sha256"]:
            raise ArchiveError("file_unavailable", "The artwork failed its integrity check.")
        selected = class_copy(conn, scope, row) if kind == "ship" else row["id"]
        conn.execute("""CREATE TABLE IF NOT EXISTS ship_class_standards (
            game_id INTEGER NOT NULL, race_id INTEGER NOT NULL, class_id INTEGER NOT NULL,
            artwork_id TEXT NOT NULL, PRIMARY KEY (game_id, race_id, class_id)
        )""")
        conn.execute("""INSERT INTO ship_class_standards VALUES (?, ?, ?, ?)
            ON CONFLICT(game_id, race_id, class_id) DO UPDATE SET artwork_id = excluded.artwork_id""", (*scope, selected))
    elif table_exists(conn, "ship_class_standards"):
        standard = standard_metadata(conn, identity, {"classId": class_id})
        if standard["classStandardArtworkId"] == row["id"]:
            conn.execute("DELETE FROM ship_class_standards WHERE game_id = ? AND race_id = ? AND class_id = ?", scope)
    return artwork.manifest(conn, record, request)
