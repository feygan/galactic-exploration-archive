"""Project player-owned ship records alongside dated Aurora discoveries."""

from collections import defaultdict
from datetime import datetime, timedelta
from math import isfinite
import re


SHIP = "GameID RaceID ShipID ShipName"
FLEET = "GameID RaceID FleetID FleetName"
SHIP_HISTORY = "GameID ShipID GameTime Description"
FLEET_HISTORY = "GameID FleetID GameTime Description"
COMMAND = "GameID RaceID CommanderID Name CommandType CommandID GameTimeAssigned Deceased"
TRANSIT = re.compile(r"JP[0-9]{1,4}: Unex: (?:Standard|Squadron|Assault) Transit", re.IGNORECASE)
DISCOVERED = re.compile(r"Discovered new system: (.{1,160})", re.IGNORECASE)
APPOINTMENT = re.compile(r"(.{1,160}) assigned as Commanding Officer", re.IGNORECASE)
SURVEY = re.compile(r"(.{1,160}): Geological Survey", re.IGNORECASE)
MOVEMENT = re.compile(r"(JP[0-9]{1,4}): Unex: Move to Location", re.IGNORECASE)
MAX_SHIPS = 16
MAX_FLEETS = 16
SECONDS_PER_YEAR = 366 * 86400


def name(value):
    if not isinstance(value, str) or not value.isprintable():
        return ""
    return " ".join(value.split()) if len(value) <= 220 else ""


def time_value(value):
    return type(value) in (int, float) and isfinite(value) and value >= 0


def clock(campaign, elapsed):
    if time_value(elapsed):
        try:
            return (datetime(campaign["startYear"], 1, 1) + timedelta(seconds=elapsed)).isoformat(timespec="seconds")
        except (OverflowError, ValueError):
            pass
    return None


def fact(label, value):
    return {"label": label, "value": value}


def exact_histories(snapshot, game_id, race_id, systems_by_time, *, ships):
    entity, identity = ("Ship", SHIP) if ships else ("Fleet", FLEET)
    table, history = f"FCT_{entity}", f"FCT_{entity}History"
    if not snapshot.supports(table, identity) or not snapshot.supports(history, f"GameID {entity}ID GameTime Description"):
        return {}
    # Query by the selected civilisation's stored discovery ticks, then intersect
    # with normalized, race-visible systems in Python. A shared tick stays ambiguous.
    if not snapshot.supports("FCT_RaceSysSurvey", "GameID RaceID DiscoveredTime"):
        return {}
    prefix = "Discovered new system:%" if ships else "JP%: Unex: % Transit"
    rows = snapshot.db.execute(
        f"""SELECT DISTINCT h.{entity}ID AS id, e.{entity}Name AS name, h.GameTime AS time, h.Description AS description
              FROM {history} h JOIN {table} e ON e.GameID = h.GameID AND e.{entity}ID = h.{entity}ID
             WHERE h.GameID = ? AND e.RaceID = ? AND h.GameTime > 0 AND h.Description LIKE ?
               AND h.GameTime IN (
                   SELECT r.DiscoveredTime FROM FCT_RaceSysSurvey r WHERE r.GameID = ? AND r.RaceID = ?
               )
             ORDER BY h.GameTime, h.{entity}ID, h.Description""", (game_id, race_id, prefix, game_id, race_id),
    )
    result = defaultdict(list)
    for row in rows:
        label, description = name(row["name"]), name(row["description"])
        if row["time"] not in systems_by_time or not label:
            continue
        match = (DISCOVERED if ships else TRANSIT).fullmatch(description)
        if match:
            result[row["time"]].append((row["id"], label, description, match[1] if ships else None))
    return result


def retained_entries(snapshot, campaign, race_id, ship_id, discovery_time):
    """Return the latest retained CO appointment for the scoped vessel."""
    if not snapshot.supports("FCT_ShipHistory", SHIP_HISTORY):
        return None
    rows = snapshot.db.execute(
        """SELECT DISTINCT h.GameTime, h.Description FROM FCT_ShipHistory h
             JOIN FCT_Ship s ON s.GameID = h.GameID AND s.ShipID = h.ShipID
            WHERE h.GameID = ? AND s.RaceID = ? AND h.ShipID = ?
              AND h.GameTime >= 0 AND h.GameTime <= ? AND h.Description LIKE '%Commanding Officer%'
            ORDER BY h.GameTime DESC, h.Description""",
        (campaign["gameId"], race_id, ship_id, discovery_time),
    )
    latest = None
    appointments = set()
    for row in rows:
        if latest is None:
            latest = row["GameTime"]
        if row["GameTime"] != latest:
            break
        match = APPOINTMENT.fullmatch(name(row["Description"]))
        # A relief, unparsed record, or different same-tick appointment leaves
        # the latest role unclear. No older appointment should displace it.
        appointments.add(match[1] if match else "")
    if len(appointments) != 1:
        return None
    label = next(iter(appointments))
    dated = clock(campaign, latest)
    return {"name": label, "gameDate": dated[:10], "gameDateTime": dated} if label and dated else None


def fleet_timeline(snapshot, campaign, race_id, fleet_id, transit, discovery_time, body_names):
    rows = snapshot.db.execute(
        """SELECT DISTINCT h.GameTime, h.Description FROM FCT_FleetHistory h
             JOIN FCT_Fleet f ON f.GameID = h.GameID AND f.FleetID = h.FleetID
            WHERE h.GameID = ? AND f.RaceID = ? AND h.FleetID = ?
              AND h.GameTime BETWEEN ? AND ? AND (h.Description LIKE '%: Geological Survey' OR h.Description LIKE 'JP%: Unex: Move to Location')
            ORDER BY h.GameTime, h.Description""",
        (campaign["gameId"], race_id, fleet_id, max(0, discovery_time - 31 * 86400),
         min(discovery_time + SECONDS_PER_YEAR, campaign["gameTime"])),
    )
    earlier = None
    later = []
    for row in rows:
        elapsed, description = row["GameTime"], name(row["Description"])
        date_time = clock(campaign, elapsed)
        if not date_time:
            continue
        if elapsed < discovery_time:
            move = MOVEMENT.fullmatch(description)
            if move and move[1].casefold() == transit.split(":", 1)[0].casefold():
                earlier = {"gameDate": date_time[:10], "gameDateTime": date_time, "record": description}
        if elapsed > discovery_time and len(later) < 2:
            survey = SURVEY.fullmatch(description)
            if survey and (body := body_names.get(survey[1].casefold())):
                later.append({"bodyId": body["bodyId"], "bodyName": body["name"],
                              "gameDate": date_time[:10], "gameDateTime": date_time, "record": description})
    return earlier, later


def roster(snapshot, campaign, race_id, visible_ids):
    if not snapshot.supports("FCT_Ship", f"{SHIP} FleetID Destroyed") or not snapshot.supports("FCT_Fleet", f"{FLEET} SystemID"):
        return {}
    game_id = campaign["gameId"]
    by_system = {system_id: {"gameDate": campaign["gameDate"], "shipCount": 0, "fleetCount": 0,
                            "fleets": [], "omittedShips": 0, "omittedFleets": 0} for system_id in visible_ids}
    shown = {}
    fleet_by_id = {}
    rows = snapshot.db.execute(
        """SELECT DISTINCT f.SystemID, f.FleetID, f.FleetName, s.ShipID, s.ShipName
             FROM FCT_Ship s JOIN FCT_Fleet f ON f.GameID = s.GameID AND f.RaceID = s.RaceID AND f.FleetID = s.FleetID
            WHERE s.GameID = ? AND s.RaceID = ? AND s.Destroyed = 0
            ORDER BY f.SystemID, f.FleetName COLLATE NOCASE, f.FleetID, s.ShipName COLLATE NOCASE, s.ShipID""",
        (game_id, race_id),
    )
    for row in rows:
        system_id, fleet_id, ship_id = row["SystemID"], row["FleetID"], row["ShipID"]
        if system_id not in visible_ids:
            continue
        current = by_system[system_id]
        current["shipCount"] += 1
        if fleet_id not in fleet_by_id:
            current["fleetCount"] += 1
            fleet = {"fleetId": fleet_id, "fleetName": name(row["FleetName"]) or f"Fleet #{fleet_id}",
                     "shipCount": 0, "ships": []}
            fleet_by_id[fleet_id] = fleet
            if current["fleetCount"] <= MAX_FLEETS:
                current["fleets"].append(fleet)
        fleet = fleet_by_id[fleet_id]
        fleet["shipCount"] += 1
        if fleet["shipCount"] <= MAX_SHIPS and current["fleets"] and current["fleets"][-1] is fleet:
            fleet["ships"].append({"shipId": ship_id, "shipName": name(row["ShipName"]) or f"Ship #{ship_id}", "commanders": []})
    for current in by_system.values():
        detailed = 0
        fleets = current["fleets"]
        # Represent each displayed fleet before adding second and later ships.
        for index in range(MAX_SHIPS):
            for fleet in fleets:
                if detailed < MAX_SHIPS and index < len(fleet["ships"]):
                    ship = fleet["ships"][index]
                    shown[ship["shipId"]] = ship
                    detailed += 1
            if detailed >= MAX_SHIPS:
                break
        for fleet in fleets:
            fleet["ships"] = [ship for ship in fleet["ships"] if ship["shipId"] in shown]
        current["omittedShips"] = current["shipCount"] - detailed
        current["omittedFleets"] = current["fleetCount"] - len(fleets)
    if shown and snapshot.supports("FCT_Commander", COMMAND):
        ranks = snapshot.supports("FCT_Ranks", "GameID RaceID RankID RankName") and snapshot.supports("FCT_Commander", "RankID")
        rank_column = "r.RankName" if ranks else "NULL"
        rank_join = "LEFT JOIN FCT_Ranks r ON r.GameID = c.GameID AND r.RaceID = c.RaceID AND r.RankID = c.RankID" if ranks else ""
        retired = "AND c.RetireStatus = 0" if snapshot.supports("FCT_Commander", "RetireStatus") else ""
        prisoner = "AND c.Prisoner = 0" if snapshot.supports("FCT_Commander", "Prisoner") else ""
        # CommandType 1 is the ship CO assignment in Aurora's assignment catalogue.
        commanders = snapshot.db.execute(
            f"""SELECT DISTINCT c.CommandID, c.CommanderID, c.Name, c.GameTimeAssigned, {rank_column} AS RankName
                  FROM FCT_Commander c {rank_join}
                 WHERE c.GameID = ? AND c.RaceID = ? AND c.CommandType = 1 AND c.Deceased = 0 {retired} {prisoner}
                 ORDER BY c.CommandID, c.CommanderID""", (game_id, race_id),
        )
        for row in commanders:
            ship, label = shown.get(row["CommandID"]), name(row["Name"])
            if ship and label and len(ship["commanders"]) < 2:
                assigned = row["GameTimeAssigned"]
                dated = clock(campaign, assigned) if time_value(assigned) and assigned <= campaign["gameTime"] else None
                ship["commanders"].append({"commanderId": row["CommanderID"], "name": label,
                                           "rank": name(row["RankName"]) or None, "assignedDate": dated[:10] if dated else None})
    return by_system


def related(title, date, summary, source):
    return {"title": title, "gameDate": date, "summary": summary, "provenance": source}


def time_label(date_time):
    return date_time.replace("T", " ")


def historical_context(snapshot, campaign, race_id, system, systems_by_time, known_names, ship_hits, fleet_hits, body_names):
    elapsed = system.get("discoveredTime")
    dated = clock(campaign, elapsed)
    if not dated or not elapsed or elapsed > campaign["gameTime"]:
        return {}
    activity = {"eventTime": dated, "attributionStatus": "unverified", "contemporaneous": [], "laterSurvey": []}
    result = {"discoveryActivity": activity, "recordDetails": [fact("Discovery timestamp", time_label(dated))]}
    if len(systems_by_time[elapsed]) != 1:
        return result
    records = []
    confirmed = []
    for ship_id, ship_name, history, logged_system in ship_hits.get(elapsed, ())[:6]:
        system_ids = known_names.get(logged_system.casefold(), set())
        if not system_ids:
            continue
        direct = system_ids == {system["systemId"]}
        activity["contemporaneous"].append({
            "kind": "ship-discovery-marker", "gameDate": dated[:10], "gameDateTime": dated,
            "rosterId": ship_id, "name": ship_name, "record": history, "namesDiscoveredSystem": direct,
        })
        if direct:
            confirmed.append({"role": "Ship named in discovery history", "name": ship_name})
        note = "The record names this system." if direct else "The entry has the same timestamp and names a different system."
        records.append(related(f"Ship history for {ship_name}", dated[:10], f'{dated[11:]} · “{history}”. {note}', "own-ship-history"))
        appointment = retained_entries(snapshot, campaign, race_id, ship_id, elapsed)
        if appointment:
            activity["contemporaneous"][-1]["lastRecordedAppointment"] = appointment
            records.append(related(f"Command appointment in {ship_name}’s history", appointment["gameDate"],
                                   f'{appointment["name"]} was recorded as commanding officer at {appointment["gameDateTime"][11:]}. '
                                   "This records the appointment; command at the discovery time is unconfirmed.", "own-ship-history"))
    fleet_matches = fleet_hits.get(elapsed, ())
    if len(fleet_matches) == 1:
        fleet_id, fleet_name, transit, _ = fleet_matches[0]
        activity["contemporaneous"].append({"kind": "fleet-transit", "gameDate": dated[:10], "gameDateTime": dated,
                                             "rosterId": fleet_id, "name": fleet_name, "record": transit})
        records.append(related(f"Transit recorded by {fleet_name}", dated[:10],
                               f'{dated[11:]} · “{transit}”. The entry has the same timestamp as the discovery and carries no destination name.',
                               "own-fleet-history"))
        earlier, later = fleet_timeline(snapshot, campaign, race_id, fleet_id, transit, elapsed, body_names)
        if earlier:
            activity["priorMovement"] = {**earlier, "fleetId": fleet_id, "fleetName": fleet_name}
            records.append(related(f"Earlier movement by {fleet_name}", earlier["gameDate"],
                                   f'{earlier["gameDateTime"][11:]} · “{earlier["record"]}”.', "own-fleet-history"))
        for survey in later:
            activity["laterSurvey"].append({**survey, "fleetId": fleet_id, "fleetName": fleet_name})
            records.append(related(f"Later geological survey by {fleet_name}", survey["gameDate"],
                                   f'{survey["gameDateTime"][11:]} · “{survey["record"]}”.', "own-fleet-history"))
    if records:
        activity["attributionStatus"] = "ship-confirmed" if confirmed else "correlated"
        if confirmed:
            result["participants"] = confirmed
        result["relatedRecords"] = records
    return result


def presence_facts(current):
    facts = [fact("Own ships present at latest sync", f'{current["shipCount"]:,}')]
    if current["fleetCount"]:
        facts.append(fact("Own fleets present at latest sync", f'{current["fleetCount"]:,}'))
    for fleet in current["fleets"][:3]:
        examples = []
        for ship in fleet["ships"][:2]:
            commanders = ship["commanders"]
            if len(commanders) == 1:
                commander = commanders[0]
                title = " ".join(filter(None, [commander["rank"], commander["name"]]))
                examples.append(f'{ship["shipName"]} ({title}, commanding officer)')
            else:
                examples.append(ship["shipName"])
        if examples:
            facts.append(fact(f'{fleet["fleetName"]} · current roster sample', ", ".join(examples)))
    return facts


def build_discovery_evidence(snapshot, campaign, race_id):
    """Read optional corroboration for visible discoveries inside a read-only snapshot."""
    if not time_value(campaign.get("gameTime")):
        return {}
    systems = {row["systemId"]: row for row in campaign["systems"].values()}
    systems_by_time, known_names, body_names = defaultdict(list), defaultdict(set), defaultdict(dict)
    for system_id, row in systems.items():
        if label := name(row.get("name")):
            known_names[label.casefold()].add(system_id)
        if time_value(row.get("discoveredTime")) and 0 < row["discoveredTime"] <= campaign["gameTime"]:
            systems_by_time[row["discoveredTime"]].append(system_id)
    for body in campaign["bodies"].values():
        if name(body.get("name")) and body.get("bodyId") is not None:
            names = body_names[body["systemId"]]
            label = name(body["name"]).casefold()
            names[label] = None if label in names else body
    ships = exact_histories(snapshot, campaign["gameId"], race_id, systems_by_time, ships=True) if systems_by_time else {}
    fleets = exact_histories(snapshot, campaign["gameId"], race_id, systems_by_time, ships=False) if systems_by_time else {}
    current = roster(snapshot, campaign, race_id, systems)
    result = {}
    for system_id, system in systems.items():
        additions = historical_context(snapshot, campaign, race_id, system, systems_by_time, known_names, ships, fleets,
                                       body_names[system_id])
        if presence := current.get(system_id):
            additions["currentPresence"] = presence
            additions["currentContext"] = {"gameDate": campaign["gameDate"], "facts": presence_facts(presence)}
        if additions:
            result[str(system_id)] = additions
    return result
