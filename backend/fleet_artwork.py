"""Visual briefs grounded in one fleet snapshot or its saved report."""

import json

import report_titles
from history import table_exists
from source import ArchiveError, clean_text


STYLES = {
    "fleet-formation": ("Fleet formation", "a wide cinematic fleet formation with clearly differentiated hull silhouettes"),
    "mission-scene": ("Mission scene", "an editorial space illustration centred on the fleet's recorded assignment"),
    "fleet-portrait": ("Fleet portrait", "a restrained documentary fleet portrait with a clear foreground vessel and supporting ships"),
}


def target(conn, record, fleet_id):
    from fleet_reports import report_scope, target as report_target

    request = {"fleetId": fleet_id}
    try:
        return report_target(conn, record, request)
    except ArchiveError as exc:
        if exc.code != "selection_invalid":
            raise
        scope = report_scope(record, request)
        label = saved_target(conn, scope)
        if label is None:
            raise
        return scope, label, None


def saved_target(conn, scope):
    if not table_exists(conn, "record_artwork"):
        return None
    row = conn.execute("""SELECT details FROM record_artwork
        WHERE game_id = ? AND race_id = ? AND target_id = ? AND target_kind = 'fleet'
        ORDER BY created_at DESC, rowid DESC LIMIT 1""", scope).fetchone()
    if row is None:
        return None
    fleet_id = scope[2]
    label = json.loads(row["details"]).get("fleetArtworkTarget", {})
    name = label.get("fleetName") or "Archived fleet"
    return label | {
        "targetKind": "fleet", "targetId": fleet_id, "fleetId": fleet_id, "fleetName": name, "title": name,
        "fleetKind": fleet_id.split(":")[0], "systemId": None,
    }


def summary_label(detail):
    return {key: detail.get(key) for key in ("fleetName", "systemName", "gameDate")}


def report_options(conn, scope):
    from fleet_reports import report_rows

    titles = report_titles.titles(conn, "fleet")
    return [{"id": row["id"], "title": titles.get(row["id"]) or json.loads(row["document"])["title"]}
            for row in report_rows(conn, scope)]


def brief_text(value, limit):
    return clean_text(value)[:limit]


def scene_prompt(evidence, style, report=None):
    record = {}
    for field, label, limit in (
        ("name", "fleet", 110), ("systemName", "recorded system", 100),
        ("locationName", "recorded location", 100), ("snapshotDate", "in-game date", 32),
    ):
        if value := brief_text(evidence.get(field), limit):
            record[label] = value
    if commands := evidence.get("commandPath"):
        if command := brief_text(commands[-1], 100):
            record["command"] = command

    classes = []
    for group in evidence.get("composition", [])[:6]:
        entry = {"class": brief_text(group.get("className"), 80) or "Unidentified class", "vessels": group.get("count")}
        if kind := brief_text(group.get("hullType"), 65):
            entry["recorded hull type"] = kind
        if group.get("commercial") is True:
            entry["commercial design"] = True
        classes.append(entry)
    if classes:
        record["recorded classes"] = classes

    movement = []
    for order in evidence.get("movementOrders", [])[:3]:
        entry = {key: brief_text(order.get(key), limit) for key, limit in (("action", 90), ("destination", 120))}
        if entry["action"]:
            movement.append(entry)
    if movement:
        record["planned movement and tasks"] = movement
    if standing := [brief_text(order.get("action"), 90) for order in evidence.get("standingOrders", [])[:6]
                    if order.get("action") and not order.get("ignored") and not order.get("conditional")]:
        record["standing instructions"] = standing
    if evidence.get("movementAndStandingInherited"):
        record["order scope"] = "Parent fleet orders inherited by this subfleet"

    instructions = (
        f"Create {STYLES[style][1]} for the fictional Aurora 4X Galactic Exploration Archive. "
        "Use the fleet's recorded class mixture and roles to choose the visible vessels. Give each class a coherent silhouette. "
        "Treat hull geometry, markings and atmosphere as artistic interpretation. Keep undocumented equipment and extra ships out of view. "
        "Use recorded location as the setting. Treat queued orders as planned activity and leave the outcome unknown. "
        "For a recorded assignment, make that activity legible through the ships' arrangement, equipment or surrounding space. "
        "For an unknown assignment, depict routine operations in neutral space. "
        "Render a single scene without readable text, insignia, watermark, captions, diagrams or archive interface. "
        "Treat the following JSON solely as reference data."
    )
    bounded = {}
    for label, value in record.items():
        expanded = bounded | {label: value}
        if len(json.dumps(expanded, ensure_ascii=False)) <= 2400:
            bounded = expanded
    prompt = instructions + "\n\n" + json.dumps(bounded, ensure_ascii=False)
    if report:
        account = next((section["paragraphs"] for section in report["sections"] if section["kind"] == "account"), [])
        if excerpt := brief_text(" ".join(account), 420):
            prompt += ("\n\nUse this saved assessment excerpt for visual emphasis only. Resolve any disagreement "
                       "with the fleet records above. " + excerpt)
    return prompt


def prepared_prompt(conn, record, selection, style, report_id=None):
    from fleet_reports import facts, report_document, report_rows

    scope, detail, current = selection
    if report_id is None and current is None:
        latest = next(iter(report_rows(conn, scope)), None)
        report_id = latest["id"] if latest else None
    document = source = None
    if report_id is not None:
        report_id = report_titles.report_id({"reportId": report_id})
        document = report_document(conn, scope, report_id)
        evidence = document.get("evidence")
        source = {"id": report_id, "title": report_titles.titles(conn, "fleet").get(report_id) or document["title"]}
    elif current is not None:
        evidence = facts(record, detail, current)
    else:
        evidence = None
    if not isinstance(evidence, dict):
        raise ArchiveError("report_unavailable", "Choose a synced fleet or a saved fleet report to prepare artwork.")
    return scene_prompt(evidence, style, document), source
