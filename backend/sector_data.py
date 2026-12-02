"""Read sector geography, government and administration evidence from a save."""

from collections import Counter, defaultdict
from decimal import Decimal

from academy_data import SECTOR_GOVERNOR, valid_id
from colony_data import current_type, ranked_roles, visible_colonies
from colony_profiles import ROLE_LABELS
from governor_data import (
    ADMIN_BRANCH, administrator_ratings, identity_counts, installation_signatures,
    nonnegative, required_administration, shipyard_workers,
)
from naval import owned_rows
from source import ArchiveError, clean_text, finite_number


DIRECTORY_VERSION = 1
COLONY_FIELDS = ("colonyId", "name", "bodyId", "bodyName", "systemId", "systemName",
                 "populationMillions", "type", "governorId", "governor")
SECTOR_EFFECTS = {"production", "shipbuilding", "ground construction", "mining", "terraforming",
                  "wealth creation", "population growth", "logistics"}
NPR_OFFSET = Decimal("0.01")


def memberships(source, game_id, race_id, sector_ids, systems):
    if not source.supports("FCT_RaceSysSurvey", "GameID RaceID SystemID SectorID"):
        return {}, set(sector_ids)
    by_system = defaultdict(list)
    for system_id, sector_id in source.db.execute(
        "SELECT SystemID, SectorID FROM FCT_RaceSysSurvey WHERE GameID = ? AND RaceID = ?", (game_id, race_id),
    ):
        by_system[system_id].append(sector_id)
    by_sector = defaultdict(set)
    incomplete = set()
    for system_id, assignments in by_system.items():
        sector_id = assignments[0]
        if len(assignments) != 1 or not valid_id(system_id) or str(system_id) not in systems:
            incomplete.update(key for key in assignments if key in sector_ids)
        elif sector_id in sector_ids:
            by_sector[sector_id].add(system_id)
    return by_sector, incomplete


def sector_governors(source, game_id, race_id, commanders):
    fields = "CommanderID CommanderType CommandType CommandID Deceased RetireStatus"
    if not (commanders["available"] and source.supports("FCT_Commander", f"GameID RaceID {fields}")):
        return None
    counts = identity_counts(source, "FCT_Commander", "CommanderID", game_id)
    ratings = administrator_ratings(source, game_id, race_id)
    incumbents = defaultdict(list)
    for row in owned_rows(source, "FCT_Commander", fields, "", game_id, race_id):
        if row["CommandType"] != SECTOR_GOVERNOR or row["Deceased"] or row["RetireStatus"]:
            continue
        identity = row["CommanderID"]
        commander = commanders["records"].get(str(identity))
        if counts[identity] != 1 or row["CommanderType"] != ADMIN_BRANCH or not commander:
            incumbents[row["CommandID"]].append(None)
            continue
        bonuses = [bonus | {"effectiveValue": round(bonus["value"] / 4, 4)} for bonus in commander["skills"]
                   if bonus["unit"] == "%" and bonus["name"].casefold() in SECTOR_EFFECTS]
        incumbents[row["CommandID"]].append({"commanderId": identity, "name": commander["name"],
                                              "administrationRating": ratings.get(identity), "bonuses": bonuses})
    return incumbents


def orbital_population_bounds(source, game_id):
    """All saved cargo aboard a race's ships bounds its possible Ark passengers."""
    if not (source.supports("FCT_ShipCargo", "GameID ShipID Amount")
            and source.supports("FCT_Ship", "GameID ShipID RaceID")):
        return None
    bounds = defaultdict(Decimal)
    for race_id, amount in source.db.execute(
        """SELECT s.RaceID, c.Amount FROM FCT_ShipCargo c JOIN FCT_Ship s
             ON s.GameID = c.GameID AND s.ShipID = c.ShipID WHERE c.GameID = ?""", (game_id,),
    ):
        quantity = nonnegative(amount)
        if not valid_id(race_id):
            return None
        if quantity is None:
            bounds[race_id] = None
        elif bounds[race_id] is not None:
            bounds[race_id] += quantity / 1_000_000
    return bounds


def population_requirements(source, game_id, populations, counts):
    """Prove the sector level without persisting foreign population or ship data."""
    if not populations:
        return {}
    by_race = defaultdict(set)
    for identity, race_id, _, _ in populations:
        if valid_id(identity) and valid_id(race_id) and counts.get(identity) == 1:
            by_race[race_id].add(identity)
    installations = installation_signatures(source, game_id, {key for ids in by_race.values() for key in ids})
    workers = {key: value for race_id, ids in by_race.items()
               for key, value in shipyard_workers(source, game_id, race_id, ids).items()}
    npr_rows = defaultdict(list)
    for race_id, npr in source.db.execute("SELECT RaceID, NPR FROM FCT_Race WHERE GameID = ?", (game_id,)):
        npr_rows[race_id].append(finite_number(npr))
    orbital = orbital_population_bounds(source, game_id)
    requirements = {}
    for identity, race_id, _, population in populations:
        surface = nonnegative(population)
        if identity not in by_race.get(race_id, ()) or surface is None:
            continue
        markers = npr_rows.get(race_id, ())
        is_npr = markers[0] != 0 if len(markers) == 1 and markers[0] is not None else None
        signature, workforce = installations.get(identity), workers.get(identity)
        lower = required_administration(max(Decimal(0), surface - (NPR_OFFSET if is_npr is not False else 0)),
                                        signature or Decimal(0), workforce or Decimal(0))
        cargo = orbital.get(race_id, Decimal(0)) if orbital is not None else None
        upper = 5 if cargo is None else required_administration(
            max(Decimal(0), surface + cargo - (NPR_OFFSET if is_npr is True else 0)), signature, workforce,
        )
        requirements[identity] = (lower, 5 if upper is None else upper)
    return requirements


def colony_summary(colony, governor_directory):
    display = {field: colony.get(field) for field in COLONY_FIELDS}
    if governor_directory["available"]:
        incumbent = governor_directory["colonies"].get(str(colony["colonyId"]), {}).get("incumbentId")
        display["governorId"] = incumbent
        if incumbent is None:
            display["governor"] = None
    return display


def read_sector_directory(source, game, race_id, campaign):
    game_id = game["GameID"]
    sector_fields = "SectorCommandID SectorName"
    supported = source.supports("FCT_SectorCommand", f"GameID RaceID {sector_fields}")
    records = {}
    directory = {"version": DIRECTORY_VERSION, "available": supported, "records": records}
    if not supported:
        return directory
    rows = list(owned_rows(source, "FCT_SectorCommand", sector_fields, "PopulationID", game_id, race_id))
    sector_counts = Counter(row["SectorCommandID"] for row in rows)
    rows = [row for row in rows if valid_id(row["SectorCommandID"]) and sector_counts[row["SectorCommandID"]] == 1]
    if not rows:
        return directory
    systems = campaign["systems"]
    sector_ids = {row["SectorCommandID"] for row in rows}
    assigned, incomplete = memberships(source, game_id, race_id, sector_ids, systems)
    member_systems = {identity for members in assigned.values() for identity in members}
    population_fields = "GameID RaceID PopulationID SystemID Population"
    population_supported = source.supports("FCT_Population", population_fields)
    populations_by_system = defaultdict(list)
    population_counts = {}
    if population_supported:
        population_counts = identity_counts(source, "FCT_Population", "PopulationID", game_id)
        for person in source.db.execute(
            "SELECT PopulationID, RaceID, SystemID, Population FROM FCT_Population WHERE GameID = ?", (game_id,),
        ):
            if person["SystemID"] in member_systems:
                populations_by_system[person["SystemID"]].append(tuple(person))
    requirements = population_requirements(source, game_id, [row for rows in populations_by_system.values()
                                                              for row in rows], population_counts)
    colonies = campaign["colonyDirectory"]
    commanders = sector_governors(source, game_id, race_id, campaign["commanderDirectory"])
    for row in rows:
        identity, hq_id = row["SectorCommandID"], row["PopulationID"]
        name = clean_text(row["SectorName"]) or f"Sector {identity}"
        member_ids = assigned.get(identity, ())
        membership_known = identity not in incomplete
        headquarters = colonies["records"].get(str(hq_id)) if population_counts.get(hq_id) == 1 else None
        if headquarters and headquarters["systemId"] is None:
            headquarters = None
        occupants = commanders.get(identity, ()) if commanders is not None else ()
        governor = occupants[0] if len(occupants) == 1 else None
        governor_known = commanders is not None and (not occupants or governor is not None)
        if governor:
            commander = campaign["commanderDirectory"]["records"][str(governor["commanderId"])]
            commander["links"].append({"kind": "sector", "sectorId": identity, "label": name})
        coverage = {"membership": membership_known, "colonies": membership_known and colonies["available"],
                    "population": False, "governor": governor_known}
        members, sites, roles = [], [], Counter()
        lower, upper = 1, 1 if membership_known and population_supported else 5
        for system_id in member_ids:
            system = systems[str(system_id)]
            system_sites = []
            site_coverage = colonies["available"]
            for pop_id, owner, _, _ in populations_by_system[system_id]:
                low, high = requirements.get(pop_id, (0, 5))
                lower, upper = max(lower, low), max(upper, high)
                if owner != race_id:
                    continue
                colony = colonies["records"].get(str(pop_id))
                if not valid_id(pop_id) or population_counts[pop_id] != 1 or not colony:
                    site_coverage = False
                    continue
                colony["sectorId"] = identity
                system_sites.append(colony_summary(colony, campaign["governorDirectory"]))
                scores, _ = ranked_roles(colony["facilities"], colony["shipyards"])
                roles.update(key for key, score in scores.items() if score > 0 and key in ROLE_LABELS)
            coverage["colonies"] = coverage["colonies"] and site_coverage
            sites.extend(system_sites)
            members.append({"systemId": system_id, "name": system["name"],
                            "colonyCount": len(system_sites) if site_coverage else None})
        coverage["population"] = coverage["colonies"] and all(item["populationMillions"] is not None for item in sites)
        requirement = lower + 1 if lower == upper else None
        blocked = None
        if not headquarters:
            blocked = "Aurora's headquarters colony could not be verified."
        elif not governor_known:
            blocked = "Aurora's sector governor assignment could not be verified."
        elif requirement is None:
            blocked = "Aurora's sector administration requirement could not be verified."
        members.sort(key=lambda item: (item["name"].casefold(), item["systemId"]))
        sites.sort(key=lambda item: ((item["systemName"] or "").casefold(), item["name"].casefold(), item["colonyId"]))
        populations = [item["populationMillions"] for item in sites] if coverage["population"] else None
        records[str(identity)] = {
            "sectorId": identity, "name": name,
            "headquarters": colony_summary(headquarters, campaign["governorDirectory"]) if headquarters else None,
            "currentGovernor": governor, "incumbentId": governor["commanderId"] if governor else None,
            "systemCount": len(members) if membership_known else None,
            "colonyCount": len(sites) if coverage["colonies"] else None,
            "inhabitedColonyCount": sum(value > 0 for value in populations) if populations is not None else None,
            "populationMillions": finite_number(sum(populations)) if populations is not None else None,
            "systems": members, "colonies": sites, "coverage": coverage, "requirement": requirement, "blocked": blocked,
            "roles": [{"role": key, "label": ROLE_LABELS[key], "colonyCount": count}
                      for key, count in sorted(roles.items(), key=lambda entry: (-entry[1], entry[0]))],
        }
    return directory


def metadata(record):
    campaign = record["campaign"]
    directory = campaign.get("sectorDirectory", {})
    status = "syncRequired" if directory.get("version") != DIRECTORY_VERSION else (
        "ready" if directory.get("available") else "unavailable")
    return {"status": status, "gameDate": campaign["gameDate"], "syncedAt": record["latestSummary"]["syncedAt"]}, directory


def sector_id(request):
    identity = request.get("sectorId")
    if not valid_id(identity):
        raise ArchiveError("selection_invalid", "Choose a sector from the sector directory.")
    return identity


def display_colony(record, colony, link_ids):
    if colony is None:
        return None
    return current_type(record, colony) | {"linkAvailable": colony["colonyId"] in link_ids}


def sectors(record, request):
    stamp, directory = metadata(record)
    rows = sorted(directory.get("records", {}).values(), key=lambda item: (item["name"].casefold(), item["sectorId"]))
    links = {item["colonyId"] for item in visible_colonies(record)} if rows else set()
    summaries = [{key: value for key, value in item.items() if key not in ("systems", "colonies")}
                 | {"headquarters": display_colony(record, item["headquarters"], links)} for item in rows]
    return stamp | {"sectors": summaries}


def sector(record, request):
    identity = sector_id(request)
    stamp, directory = metadata(record)
    if stamp["status"] != "ready":
        return stamp
    item = directory["records"].get(str(identity))
    if item is None:
        return stamp | {"status": "notFound"}
    links = {colony["colonyId"] for colony in visible_colonies(record)}
    return stamp | {"sector": item | {"headquarters": display_colony(record, item["headquarters"], links),
                                     "colonies": [display_colony(record, colony, links) for colony in item["colonies"]]}}
