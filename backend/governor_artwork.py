"""Find the exact dated colony setting behind a governor portrait."""

from hashlib import sha256
import json
from typing import NamedTuple

from colony_creative import survey_biosphere
from event_reports import text
from history import table_exists
from source import ArchiveError, finite_number
from survey_report import calendar


ROLES = {"planetary governor": "Planetary governor", "sector commander": "Sector headquarters"}
DETAILED_SCENES = {"settlement-panorama", "facility-study", "approach-cinematic", "ground-observation",
                   "architectural-render", "aerial-oblique", "colony-postcard", "twilight-nocturne"}


class GovernorContext(NamedTuple):
    setting: dict | None
    direction: str
    reference: dict | None = None
    inputs: tuple = ()


def posting_role(source):
    if source.get("branch") != "administrator":
        return None
    assignment = text(source.get("assignment"), 220)
    return ROLES.get(assignment.split(":", 1)[0].strip().casefold())


def identity(value):
    return value if type(value) is int and 0 < value <= 2**53 - 1 else None


def body_environment(body, colony):
    environment = {"terrain": text(body.get("dominantTerrain") or colony.get("terrainName"), 120),
                   "bodyType": text(body.get("bodyType"), 80)}
    for key, body_key, colony_key in (
        ("gravityG", "gravityEarth", "gravityG"), ("surfaceTemperatureC", "surfaceTemperatureC", "surfaceTemperatureC"),
        ("atmospherePressureAtm", "atmospherePressureAtm", None), ("hydrospherePercent", "hydrospherePercent", None),
    ):
        value = finite_number(body.get(body_key))
        if value is None and colony_key:
            value = finite_number(colony.get(colony_key))
        if value is not None:
            environment[key] = round(value, 5)
    atmosphere = body.get("atmosphere") or {}
    gases = []
    for gas in atmosphere.get("gases") or ():
        if not isinstance(gas, dict) or gas.get("frozenOut") is True:
            continue
        name = text(gas.get("name"), 50)
        amount = finite_number(gas.get("percentage"))
        if name and (amount is None or amount > 0):
            gases.append((name, round(amount, 5) if amount is not None else None))
    if gases:
        gases.sort(key=lambda item: (item[1] is None, -(item[1] or 0), item[0]))
        environment["atmosphericGases"] = [{"name": name, "percentage": amount} for name, amount in gases[:6]]
    return {key: value for key, value in environment.items() if value not in (None, "")}


def snapshot(record, commander, date):
    """Freeze the visible physical context of the colony actually linked to this posting."""
    role = posting_role(commander)
    if not role:
        return None
    campaign = record["campaign"]
    colonies = campaign.get("colonyDirectory", {}).get("records", {})
    links = {
        colony_id for link in commander.get("links") or () if isinstance(link, dict) and link.get("kind") == "colony"
        and (colony_id := identity(link.get("colonyId"))) and str(colony_id) in colonies
    }
    if len(links) != 1:
        return None
    colony_id = links.pop()
    colony = colonies[str(colony_id)]
    system_id, body_id = identity(colony.get("systemId")), identity(colony.get("bodyId"))
    body = campaign.get("bodies", {}).get(str(body_id)) or {}
    if not system_id or body.get("systemId") != system_id:
        body = {}
    return {"role": role, "colonyId": colony_id, "colonyName": text(colony.get("name"), 110),
            "systemId": system_id, "systemName": text(colony.get("systemName"), 110),
            "bodyId": body_id, "bodyName": text(colony.get("bodyName"), 110), "gameDate": date,
            "environment": body_environment(body, colony)}


def posting_snapshot(record, scope, evidence):
    archived = evidence.get("governorPosting")
    if isinstance(archived, dict) and identity(archived.get("colonyId")):
        return archived.copy()
    campaign = record["campaign"]
    if not evidence.get("snapshotDate") or evidence["snapshotDate"] != campaign.get("gameDate"):
        return None
    source = campaign.get("commanderDirectory", {}).get("records", {}).get(str(scope[2])) or {}
    if source.get("assignment") != evidence.get("assignment") or source.get("name") != evidence.get("name"):
        return None
    setting = snapshot(record, source, evidence["snapshotDate"])
    if setting and setting["role"] == "Planetary governor":
        colonies = campaign.get("colonyDirectory", {}).get("records", {})
        if sum(row.get("name") == setting["colonyName"] for row in colonies.values()) != 1:
            return None
    return setting


def safe_document(value):
    try:
        document = json.loads(value)
    except (TypeError, UnicodeDecodeError, ValueError):
        return {}
    return document if isinstance(document, dict) else {}


def matches_location(target, setting):
    for scope in ("body", "system"):
        id_key, name_key = scope + "Id", scope + "Name"
        if target_id := identity(target.get(id_key)):
            if target_id != setting.get(id_key):
                return False
        elif target.get(name_key) and target[name_key] != setting.get(name_key):
            return False
    return True


def reference_candidates(conn, scope, setting, *, historical):
    if not table_exists(conn, "record_artwork"):
        return ()
    slot = (*scope[:2], str(setting["colonyId"]))
    rows = conn.execute("""SELECT id, name, details FROM record_artwork
        WHERE game_id = ? AND race_id = ? AND target_id = ? AND target_kind = 'colony' AND kind = 'artwork'
        ORDER BY created_at DESC, rowid DESC""", slot)
    at = calendar(setting.get("gameDate"))
    candidates = []
    for row in rows:
        details = safe_document(row["details"])
        target = details.get("colonyArtworkTarget") or {}
        settings = details.get("settings") or {}
        if not isinstance(target, dict) or not isinstance(settings, dict):
            continue
        date = target.get("gameDate")
        if (report_id := settings.get("sourceReportId")) and table_exists(conn, "colony_reports"):
            report = conn.execute("""SELECT document FROM colony_reports
                WHERE id = ? AND game_id = ? AND race_id = ? AND colony_id = ?""", (report_id, *slot)).fetchone()
            if report is None:
                continue
            report = safe_document(report["document"])
            source = report.get("evidence") or {}
            if not isinstance(source, dict) or (source.get("bodyId"), source.get("systemId")) != (
                setting.get("bodyId"), setting.get("systemId"),
            ):
                continue
            date = report.get("gameDate")
        elif not matches_location(target, setting):
            continue
        when = calendar(date)
        if (historical and (not when or not at)) or (when and at and when > at):
            continue
        title = text(details.get("title") or row["name"], 150)
        metadata = {"artworkId": row["id"], "artworkName": title, "colonyId": setting["colonyId"],
                    "gameDate": when.isoformat() if when else None}
        style = settings.get("style")
        candidates.append((not isinstance(style, str) or style not in DETAILED_SCENES, metadata))
    return [metadata for _priority, metadata in sorted(candidates, key=lambda item: item[0])]


def portrait_reference(conn, scope, setting, *, historical, include_inputs):
    from dossier import verify_art

    for reference in reference_candidates(conn, scope, setting, historical=historical):
        row = conn.execute("""SELECT payload, sha256 FROM record_artwork WHERE id = ?
            AND game_id = ? AND race_id = ? AND target_kind = 'colony' AND target_id = ? AND kind = 'artwork'""",
            (reference["artworkId"], *scope[:2], str(setting["colonyId"]))).fetchone()
        if row is None or not isinstance(row["payload"], bytes) or sha256(row["payload"]).hexdigest() != row["sha256"]:
            continue
        try:
            _suffix, mime, _width, _height = verify_art(row["payload"])
        except ArchiveError as exc:
            if exc.code != "file_format":
                raise
            continue
        return reference, ((row["payload"], mime),) if include_inputs else ()
    return None, ()


def setting_direction(setting, reference):
    environment = (setting or {}).get("environment") or {}
    if not any(key in environment for key in ("terrain", "atmospherePressureAtm", "hydrospherePercent")):
        direction = ("Use a neutral enclosed government interior. If the portrait calls for window light, use frosted glass "
                     "or light from outside the frame. The host world's exterior is insufficiently documented for a visible window view.")
    else:
        direction = ("When the framing includes an outside view, show only the exact colony world in the setting data. Match its "
                     "recorded terrain, atmosphere, temperature and water coverage. Omit undocumented blue skies, greenery, mountains, "
                     "oceans and familiar Earth scenery. Use sealed windows or a fully enclosed interior where the conditions require it.")
        if environment.get("atmospherePressureAtm") == 0:
            direction += (" The recorded pressure is zero: use a black sky, hard sunlight and shadows where lit, and no ambient haze, "
                          "clouds, weather or exposed vegetation. Show the person inside a sealed, pressurised room.")
        if environment.get("hydrospherePercent") == 0:
            direction += " There is no recorded surface water coverage."
        if environment.get("bodyType") in ("Gas giant", "Superjovian"):
            direction += " This gaseous world has no documented solid surface. Avoid a planted, ground-level skyline."
        if "atmospherePressureAtm" not in environment:
            direction += " Keep the undocumented sky out of frame."
        if (setting.get("surveyBiosphere") or {}).get("nativeStatus") == "sterile":
            direction += " The archived survey provides no basis for a visible native biosphere."
    if reference:
        direction += (" Use the first attached image of this exact colony as background reference only for compatible architecture, "
                      "terrain, colours and horizon. Ignore its people, framing, lettering and graphics. The recorded atmosphere and "
                      "surface take precedence wherever they differ. Compose a new portrait of the named commander.")
    return direction


def context(conn, record, scope, evidence, *, include_inputs=False):
    if not posting_role(evidence):
        return None
    setting = posting_snapshot(record, scope, evidence)
    if not setting:
        return GovernorContext(None, setting_direction(None, None))
    if setting.get("bodyId") and setting.get("systemId") and setting.get("gameDate"):
        try:
            survey = survey_biosphere(conn, record, setting["bodyId"], setting["systemId"], setting["gameDate"])
        except ArchiveError as exc:
            if exc.code != "selection_invalid":
                raise
            survey = None
        if survey:
            setting["surveyBiosphere"] = {key: survey[key] for key in ("gameDate", "nativeStatus", "assessment")}
    historical = setting.get("gameDate") != record["campaign"].get("gameDate")
    reference, inputs = portrait_reference(conn, scope, setting, historical=historical, include_inputs=include_inputs)
    return GovernorContext(setting, setting_direction(setting, reference), reference, inputs)
