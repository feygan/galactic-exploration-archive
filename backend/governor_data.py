"""Import the evidence needed to simulate Aurora colony governor appointments."""

from collections import Counter, defaultdict
from decimal import Decimal
from math import ceil

from academy_data import ACADEMY_POST, PLANET_GOVERNOR, SECTOR_GOVERNOR, valid_id
from commander_data import child_rows, dated
from naval import owned_rows
from source import finite_number


DIRECTORY_VERSION = 1
ASSIGNMENT_MODES = {0: "manual", 1: "automatic", 2: "none"}
ADMIN_BRANCH = 2
ADMIN_BONUS = 25
NAVAL_WORKERS = Decimal("0.00025")
OTHER_YARD_WORKERS = Decimal("0.000025")


def nonnegative(value):
    if isinstance(value, Decimal):
        return value if value.is_finite() and value >= 0 else None
    value = finite_number(value)
    return Decimal(str(value)) if value is not None and value >= 0 else None


def installation_signatures(source, game_id, colonies):
    """Return per-colony totals, leaving an incomplete catalogue or entry unknown."""
    if not (source.supports("FCT_PopulationInstallations", "GameID PopID PlanetaryInstallationID Amount")
            and source.supports("DIM_PlanetaryInstallation", "PlanetaryInstallationID ThermalSignature")):
        return {}
    definitions = defaultdict(list)
    for key, signature in source.db.execute(
        "SELECT PlanetaryInstallationID, ThermalSignature FROM DIM_PlanetaryInstallation"
    ):
        definitions[key].append(nonnegative(signature))
    totals = {key: Decimal(0) for key in colonies}
    seen = set()
    rows = source.db.execute(
        "SELECT PopID, PlanetaryInstallationID, Amount FROM FCT_PopulationInstallations WHERE GameID = ?",
        (game_id,),
    )
    for key, installation, amount in rows:
        if key not in totals or totals[key] is None:
            continue
        quantity = nonnegative(amount)
        if quantity == 0:
            continue
        signatures = definitions.get(installation, ())
        identity = (key, installation)
        if quantity is None or len(signatures) != 1 or signatures[0] is None or identity in seen:
            totals[key] = None
        else:
            totals[key] += quantity * signatures[0]
        seen.add(identity)
    return totals


def shipyard_workers(source, game_id, race_id, colonies):
    """Match Aurora's planetary workforce calculation, excluding ship-mounted yards."""
    fields = "ShipyardID PopulationID ParentShipID SYType Slipways Capacity"
    if not source.supports("FCT_Shipyard", f"GameID RaceID {fields}"):
        return {}
    totals = {key: Decimal(0) for key in colonies}
    rows = list(owned_rows(source, "FCT_Shipyard", fields, "", game_id, race_id))
    yard_ids = Counter(row["ShipyardID"] for row in rows)
    for row in rows:
        key, parent = row["PopulationID"], row["ParentShipID"]
        if key not in totals or totals[key] is None or valid_id(parent):
            continue
        slipways, capacity = nonnegative(row["Slipways"]), nonnegative(row["Capacity"])
        kind = row["SYType"]
        identity = row["ShipyardID"]
        if (parent != 0 or kind not in (1, 2, 3, 4) or not valid_id(identity)
                or yard_ids[identity] != 1 or slipways is None or capacity is None):
            totals[key] = None
        else:
            totals[key] += slipways * capacity * (NAVAL_WORKERS if kind == 1 else OTHER_YARD_WORKERS)
    return totals


def required_administration(population, installation_signature, workers):
    population = nonnegative(population)
    if population is None or installation_signature is None or workers is None:
        return None
    # The player colony thermal signature is 5 times this total. Aurora
    # rounds signature / 5000 up and caps a colony's requirement at A5.
    return min(5, ceil((population + installation_signature + 20 * workers) / 1000))


def identity_counts(source, table, field, game_id):
    """Side tables reference an ID within a game, so a collision makes the join ambiguous."""
    return dict(source.db.execute(
        f"SELECT {field}, COUNT(*) FROM {table} WHERE GameID = ? GROUP BY {field}", (game_id,),
    ))


def administrator_ratings(source, game_id, race_id):
    ratings = defaultdict(list)
    for row in child_rows(source, "FCT_CommanderBonuses", "CommanderID", "BonusID BonusValue", game_id, race_id):
        if row["BonusID"] == ADMIN_BONUS:
            ratings[row["CommanderID"]].append(finite_number(row["BonusValue"]))
    return {key: values[0] for key, values in ratings.items()
            if len(values) == 1 and values[0] is not None and values[0] >= 0}


def colony_governor_evidence(source, game_id, race_id, colonies, occupants):
    counts = identity_counts(source, "FCT_Population", "PopulationID", game_id)
    ids = {colony["colonyId"] for colony in colonies.values()}
    installations = installation_signatures(source, game_id, ids)
    workers = shipyard_workers(source, game_id, race_id, ids)
    modes = {row["PopulationID"]: row["AutoAssign"] for row in owned_rows(
        source, "FCT_Population", "PopulationID", "AutoAssign", game_id, race_id,
    )}
    evidence = {}
    for key, colony in colonies.items():
        identity = colony["colonyId"]
        occupants_at_site = occupants.get(identity, ())
        mode = ASSIGNMENT_MODES.get(modes.get(identity))
        requirement = required_administration(colony["population"], installations.get(identity), workers.get(identity))
        blocked = None
        if counts.get(identity) != 1:
            requirement = None
            blocked = "Conflicting Aurora population records"
        elif mode == "none":
            blocked = "Aurora marks this colony as No Commander Required"
        elif occupants_at_site and (len(occupants_at_site) != 1 or occupants_at_site[0] is None):
            blocked = "Conflicting Aurora governor assignments"
        evidence[key] = {"requirement": requirement, "assignmentMode": mode,
                         "incumbentId": occupants_at_site[0] if len(occupants_at_site) == 1 else None,
                         "blocked": blocked}
    return evidence


def candidate_evidence(commanders, ratings, records, colonies, rows, game):
    known_governed = [colony for colony in colonies.values()
                      if (post := records[str(colony["colonyId"])])["incumbentId"] is not None
                      and colony["population"] is not None]
    known_governed.sort(key=lambda colony: (-colony["population"], colony["colonyId"]))
    largest = {colony["colonyId"] for colony in known_governed[:3]}
    candidates = {}
    for row in rows:
        identity, post, location = row["CommanderID"], row["CommandType"], row["CommandID"]
        key = str(identity)
        qualification = ratings.get(identity)
        if (key not in commanders or qualification is None or row["CommanderType"] != ADMIN_BRANCH
                or commanders[key]["status"] != "active" or row["Prisoner"] or row["LifepodID"]):
            continue
        colony_id = None
        protected = None
        if post == 0 and location not in (None, 0):
            continue
        if post == PLANET_GOVERNOR:
            colony = colonies.get(str(location))
            site = records.get(str(location))
            if not site or site["incumbentId"] != identity:
                continue
            colony_id = location
            if location in largest:
                protected = "Governor of one of the three largest governed colonies"
            elif site["blocked"] or colony["population"] is None:
                protected = "Current governorship cannot be verified for a transfer"
        elif post == SECTOR_GOVERNOR:
            protected = "Sector governor"
        elif post == ACADEMY_POST:
            protected = "Already an academy commandant in Aurora"
        elif post != 0:
            continue
        assigned_time = finite_number(row["GameTimeAssigned"])
        if assigned_time is not None and assigned_time > game["GameTime"]:
            assigned_time = None
        candidates[key] = {
            "commanderId": identity, "qualification": qualification,
            "assigned": post != 0, "colonyId": colony_id, "protected": protected,
            "assignedDate": dated(game["StartYear"], assigned_time) if post == PLANET_GOVERNOR else None,
        }
    return candidates


def read_governor_directory(source, game, race_id, campaign):
    colony_index = campaign["colonyDirectory"]
    commander_index = campaign["commanderDirectory"]
    fields = "CommanderID CommanderType CommandType CommandID Deceased RetireStatus Prisoner LifepodID"
    available = (colony_index["available"] and commander_index["available"]
                 and source.supports("FCT_Commander", f"GameID RaceID {fields}"))
    if not available:
        return {"version": DIRECTORY_VERSION, "available": False, "colonies": {}, "candidates": {}}
    game_id = game["GameID"]
    colonies = {key: colony for key, colony in colony_index["records"].items() if valid_id(colony["colonyId"])}
    commanders = commander_index["records"]
    counts = identity_counts(source, "FCT_Commander", "CommanderID", game_id)
    current = []
    occupants = defaultdict(list)
    for row in owned_rows(source, "FCT_Commander", fields, "GameTimeAssigned", game_id, race_id):
        identity = row["CommanderID"]
        if row["Deceased"] or row["RetireStatus"]:
            continue
        known = valid_id(identity) and counts[identity] == 1
        if row["CommandType"] == PLANET_GOVERNOR:
            occupants[row["CommandID"]].append(
                identity if known and row["CommanderType"] == ADMIN_BRANCH and str(identity) in commanders else None,
            )
        if known:
            current.append(row)
    records = colony_governor_evidence(source, game_id, race_id, colonies, occupants)
    ratings = administrator_ratings(source, game_id, race_id)
    candidates = candidate_evidence(commanders, ratings, records, colonies, current, game)
    return {"version": DIRECTORY_VERSION, "available": True, "colonies": records, "candidates": candidates}
