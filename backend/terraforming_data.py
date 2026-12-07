"""Project the selected Aurora civilisation's terraforming inputs from a snapshot."""

from collections import defaultdict
from math import isclose, prod, sqrt

from colony_data import colony_sectors
from naval import dimension, owned_rows
from source import celsius_from_kelvin, clean_text, finite_number
from terraforming_orbital import orbital_population_by_colony
from terraforming_workforce import orbital_staffing


DATA_VERSION = 4
GAS_TOXICITY_FIELDS = {10: "Oxygen", 3: "Methane", 15: "Sulphur", 4: "Ammonia"}
SPECIES_FIELDS = (
    "SpeciesName DerivedSpeciesID BreatheID Oxygen OxyDev PressMax Temperature TempDev Gravity GravDev PopulationDensityModifier"
)
COLONY_FIELDS = (
    "PopName SpeciesID Capital TerraformingGasID TerraformStatus MaxAtm Efficiency UnrestPoints PoliticalStatus LastColonyCost"
)


def number(value, *, minimum=0):
    value = finite_number(value)
    return value if value is not None and value >= minimum else None


def flag(value):
    if value in (1, "1", "TRUE", "True", "true"):
        return True
    if value in (0, "0", "FALSE", "False", "false"):
        return False
    return None


def campaign_setting(source, game_id):
    columns = source.optional_columns("FCT_Game", "g", "TerraformingSpeed MinConstructionPeriod GameTime LastGrowthTime")
    return source.db.execute(f"SELECT {columns} FROM FCT_Game g WHERE g.GameID = ?", (game_id,)).fetchone()


def construction_timing(source, game_id, game):
    current = number(game["GameTime"])
    last_construction = number(game["LastGrowthTime"])
    minimum = number(game["MinConstructionPeriod"])
    elapsed = current - last_construction if None not in (current, last_construction) and last_construction <= current else None
    recent_increment = None
    recent_construction = None
    if current is not None and source.supports("FCT_Increments", "GameID GameTime Length"):
        rows = source.db.execute(
            """SELECT GameTime, Length FROM FCT_Increments WHERE GameID = ? AND Length > 0 AND GameTime + Length <= ?
               ORDER BY GameTime DESC LIMIT 200""", (game_id, current),
        ).fetchall()
        previous_end = None
        boundary = None
        for row in reversed(rows):
            start, length = number(row["GameTime"]), number(row["Length"])
            if start is None or length is None:
                continue
            end = start + length
            if previous_end is None or not isclose(start, previous_end, rel_tol=0, abs_tol=0.001):
                boundary = 0 if start == 0 else None
            previous_end = end
            if isclose(end, current, rel_tol=0, abs_tol=0.001):
                recent_increment = length
            if minimum is None:
                continue
            if boundary is None:
                # This long increment certifies an update at its end, though not how much time was carried into it.
                if length > minimum:
                    boundary = end
                continue
            if end - boundary > minimum:
                if last_construction is not None and isclose(end, last_construction, rel_tol=0, abs_tol=0.001):
                    recent_construction = end - boundary
                boundary = end
    return {
        "gameTimeSeconds": current, "lastConstructionTimeSeconds": last_construction,
        "constructionCycleSeconds": minimum, "constructionElapsedSeconds": elapsed,
        "recentIncrementSeconds": recent_increment, "actualConstructionTurnSeconds": recent_construction,
    }


def race_rates(source, game_id, race_id):
    columns = source.optional_columns("FCT_Race", "r", "TerraformingRate ColonizationSkill PrimarySpeciesID SpeciesID")
    return source.db.execute(
        f"SELECT {columns} FROM FCT_Race r WHERE r.GameID = ? AND r.RaceID = ?", (game_id, race_id),
    ).fetchone()


def researched_rates(source, game_id, race_id):
    if not (
        source.supports("FCT_TechSystem", "TechSystemID Name GameID RaceID TechTypeID AdditionalInfo")
        and source.supports("FCT_RaceTech", "GameID RaceID TechID")
    ):
        return None
    rows = source.db.execute(
        """SELECT DISTINCT t.TechSystemID, t.Name, t.AdditionalInfo FROM FCT_TechSystem t
           JOIN FCT_RaceTech r ON r.TechID = t.TechSystemID
           WHERE r.GameID = ? AND r.RaceID = ? AND t.GameID IN (0, r.GameID)
             AND t.RaceID IN (0, r.RaceID) AND t.TechTypeID = 57
           ORDER BY t.AdditionalInfo, t.TechSystemID""", (game_id, race_id),
    )
    return [{"techId": row["TechSystemID"], "name": clean_text(row["Name"]), "rateAtmPerUnitYear": rate}
            for row in rows if (rate := number(row["AdditionalInfo"])) is not None]


def gas_catalogue(source):
    if not source.supports("DIM_Gases", "GasID Name"):
        return None
    danger_fields = " ".join(f"Dangerous{suffix} DangerousPPM{suffix}" for suffix in GAS_TOXICITY_FIELDS.values())
    fields = source.optional_columns(
        "DIM_Gases", "g",
        f"Symbol Weight BoilingPoint FreezingPoint GHGas AntiGHGas BreathableGas LiquidWaterPossible "
        f"IceHydrospherePossible Dangerous DangerousLevel {danger_fields}",
    )
    gases = []
    for row in source.db.execute(f"SELECT g.GasID, g.Name, {fields} FROM DIM_Gases g ORDER BY g.GasID"):
        gas_id, name = row["GasID"], clean_text(row["Name"])
        if type(gas_id) is not int or gas_id <= 0 or not name:
            continue
        toxicity = {}
        for breath_id, suffix in GAS_TOXICITY_FIELDS.items():
            rating, ppm = number(row[f"Dangerous{suffix}"]), number(row[f"DangerousPPM{suffix}"])
            if breath_id == 10:
                rating = number(row["Dangerous"]) if rating is None else rating
                ppm = number(row["DangerousLevel"]) if ppm is None else ppm
            if rating is not None and (ppm is not None or rating == 0):
                toxicity[str(breath_id)] = {"rating": rating, "ppm": ppm,
                                            "cutoffPercent": ppm / 10000 if ppm is not None else None}
        gases.append({
            "gasId": gas_id, "name": name, "symbol": clean_text(row["Symbol"]) or None,
            "weight": number(row["Weight"]),
            "freezingPointK": number(row["FreezingPoint"]), "freezingPointC": celsius_from_kelvin(row["FreezingPoint"]),
            "boilingPointK": number(row["BoilingPoint"]), "boilingPointC": celsius_from_kelvin(row["BoilingPoint"]),
            "greenhouse": flag(row["GHGas"]), "antiGreenhouse": flag(row["AntiGHGas"]),
            "breathable": flag(row["BreathableGas"]), "liquidWaterPossible": flag(row["LiquidWaterPossible"]),
            "iceHydrospherePossible": flag(row["IceHydrospherePossible"]), "toxicity": toxicity,
        })
    return gases


def colony_rows(source, game_id, race_id):
    if not source.supports("FCT_Population", "GameID RaceID PopulationID SystemID SystemBodyID Population"):
        return None
    fields = source.optional_columns("FCT_Population", "p", COLONY_FIELDS)
    return source.db.execute(
        f"""SELECT p.PopulationID, p.SystemID, p.SystemBodyID, p.Population, {fields} FROM FCT_Population p
            WHERE p.GameID = ? AND p.RaceID = ? ORDER BY p.PopulationID""", (game_id, race_id),
    ).fetchall()


def species_profiles(source, game_id, colonies, race_species_id):
    if not source.supports("FCT_Species", "GameID SpeciesID"):
        return {}
    species_ids = {row["SpeciesID"] for row in colonies or () if type(row["SpeciesID"]) is int and row["SpeciesID"] > 0}
    if race_species_id is not None:
        species_ids.add(race_species_id)
    if not species_ids:
        return {}
    fields = source.optional_columns("FCT_Species", "s", SPECIES_FIELDS)
    rows = source.db.execute(f"SELECT s.SpeciesID, {fields} FROM FCT_Species s WHERE s.GameID = ?", (game_id,))
    return {str(row["SpeciesID"]): {
        "speciesId": row["SpeciesID"], "name": clean_text(row["SpeciesName"]) or None,
        "derivedFromSpeciesId": row["DerivedSpeciesID"] if row["DerivedSpeciesID"] else None,
        "breathingGasId": row["BreatheID"] if type(row["BreatheID"]) is int and row["BreatheID"] > 0 else None,
        "breathingTargetAtm": number(row["Oxygen"]), "breathingToleranceAtm": number(row["OxyDev"]),
        "maxPressureAtm": number(row["PressMax"]), "temperatureC": celsius_from_kelvin(row["Temperature"]),
        "temperatureK": number(row["Temperature"]), "temperatureToleranceC": number(row["TempDev"]),
        "gravityG": number(row["Gravity"]), "gravityToleranceG": number(row["GravDev"]),
        "populationDensityModifier": number(row["PopulationDensityModifier"]),
    } for row in rows if row["SpeciesID"] in species_ids}


def primary_species(colonies, species, race_species_id):
    if str(race_species_id) in species:
        return species[str(race_species_id)], "civilisation"
    inhabited = [row for row in colonies or () if str(row["SpeciesID"]) in species]
    if not inhabited:
        return None, None
    colony = max(inhabited, key=lambda row: (flag(row["Capital"]) is True, number(row["Population"]) or 0,
                                             -row["PopulationID"]))
    basis = "capital colony" if flag(colony["Capital"]) is True else "largest colony"
    return species[str(colony["SpeciesID"])], basis


def facility_capacity(source, game_id, race_id):
    installation = "FCT_PopulationInstallations"
    catalogue = "DIM_PlanetaryInstallation"
    if not (
        source.supports(installation, "GameID PopID PlanetaryInstallationID Amount")
        and source.supports(catalogue, "PlanetaryInstallationID TerraformValue")
    ):
        return None
    fields = source.optional_columns(catalogue, "d", "Name Workers InfrastructureValue NavalHeadquartersValue")
    rows = source.db.execute(
        f"""SELECT pi.PopID, pi.PlanetaryInstallationID, pi.Amount, d.TerraformValue, {fields}
            FROM {installation} pi JOIN FCT_Population p ON (p.GameID, p.PopulationID) = (pi.GameID, pi.PopID)
            LEFT JOIN {catalogue} d ON d.PlanetaryInstallationID = pi.PlanetaryInstallationID
            WHERE pi.GameID = ? AND p.RaceID = ? AND pi.Amount > 0
            ORDER BY pi.PopID, pi.PlanetaryInstallationID""", (game_id, race_id),
    )
    entries = defaultdict(list)
    for row in rows:
        entries[row["PopID"]].append(row)
    return entries


def weighted_total(facilities, field):
    weights = [(number(item["Amount"]), number(item[field])) for item in facilities]
    return sum(count * weight for count, weight in weights) if all(
        count is not None and weight is not None for count, weight in weights
    ) else None


def standard_ground_facility_weight(source):
    table = "DIM_PlanetaryInstallation"
    if not source.supports(table, "TerraformValue"):
        return None
    label = source.optional_columns(table, "d", "Name")
    rows = source.db.execute(f"SELECT {label}, d.TerraformValue FROM {table} d WHERE d.TerraformValue IS NOT NULL")
    named, possible = set(), set()
    for row in rows:
        weight = number(row["TerraformValue"])
        if weight is None:
            continue
        if clean_text(row["Name"]).casefold() in ("terraforming installation", "terraforming facility"):
            named.add(weight)
        if weight > 0:
            possible.add(weight)
    weights = named or possible
    return next(iter(weights)) if len(weights) == 1 else None


def shipyard_workforce(source, game_id, race_id):
    if not source.supports("FCT_Shipyard", "GameID RaceID PopulationID ParentShipID SYType Slipways Capacity"):
        return None
    result = defaultdict(list)
    for row in owned_rows(source, "FCT_Shipyard", "PopulationID ParentShipID SYType Slipways Capacity", "", game_id, race_id):
        if row["ParentShipID"]:
            continue
        slipways, size = number(row["Slipways"]), number(row["Capacity"])
        workers = None
        if slipways is not None and size is not None and row["SYType"] in (1, 2, 3, 4):
            # Aurora's naval (1) and light (4) yards share the higher labour rate.
            workers = slipways * size * (0.00025 if row["SYType"] in (1, 4) else 0.000025)
        result[row["PopulationID"]].append(workers)
    return {identity: sum(workers) if None not in workers else None
            for identity, workers in result.items()}


def colony_installations(source, capacities, shipyard_workers, colony_id, efficiency):
    workforce = dict.fromkeys(("demandMillions", "availableMillions", "terraformingDemandMillions",
                               "terraformingStaffedMillions", "installationDemandMillions", "shipyardDemandMillions"))
    if capacities is None:
        return {"groundUnits": None, "groundFacilityCount": None, "groundInstallations": None,
                "infrastructure": None, "workforce": workforce}
    entries = capacities.get(colony_id, [])
    units = weighted_total(entries, "TerraformValue")
    infrastructure = (weighted_total(entries, "InfrastructureValue")
                      if source.supports("DIM_PlanetaryInstallation", "InfrastructureValue") else None)
    ground = [row for row in entries if (number(row["TerraformValue"]) or 0) > 0]
    installation_demand = weighted_total(entries, "Workers")
    terraforming_demand = weighted_total(ground, "Workers")
    shipyard_demand = shipyard_workers.get(colony_id, 0) if shipyard_workers is not None else None
    demand = installation_demand + shipyard_demand if None not in (installation_demand, shipyard_demand) else None
    workforce = {
        "demandMillions": demand,
        "availableMillions": demand * efficiency if demand is not None and efficiency is not None and efficiency < 1 else None,
        "terraformingDemandMillions": terraforming_demand,
        "terraformingStaffedMillions": terraforming_demand * efficiency if None not in (terraforming_demand, efficiency) else None,
        "installationDemandMillions": installation_demand, "shipyardDemandMillions": shipyard_demand,
    }
    return {
        "infrastructure": infrastructure,
        "groundUnits": int(units) if units is not None else None,
        "groundFacilityCount": sum(number(row["Amount"]) or 0 for row in ground),
        "groundInstallations": [installation_staffing(row, efficiency) for row in ground],
        "workforce": workforce,
    }


def installation_staffing(row, efficiency):
    count, per_unit = number(row["Amount"]), number(row["Workers"])
    demand = count * per_unit if None not in (count, per_unit) else None
    return {"installationId": row["PlanetaryInstallationID"], "name": clean_text(row["Name"]) or None,
            "count": count, "unitWeight": number(row["TerraformValue"]), "workersMillionsPerUnit": per_unit,
            "workersDemandMillions": demand,
            "staffedWorkersMillions": demand * efficiency if None not in (demand, efficiency) else None}


def officer_bonuses(source, game_id, race_id):
    if not (
        source.supports("FCT_Commander", "GameID RaceID CommanderID CommandType CommandID")
        and source.supports("FCT_CommanderBonuses", "GameID CommanderID BonusID BonusValue")
        and source.supports("DIM_CommanderBonusType", "BonusID Description")
    ):
        return None
    details = source.optional_columns("FCT_Commander", "c", "Name RankID Deceased RetireStatus")
    rows = source.db.execute(
        f"""SELECT c.CommanderID, c.CommandType, c.CommandID, {details}, b.BonusValue FROM FCT_Commander c
            LEFT JOIN FCT_CommanderBonuses b ON (b.GameID, b.CommanderID) = (c.GameID, c.CommanderID)
             AND b.BonusID IN (SELECT BonusID FROM DIM_CommanderBonusType WHERE lower(Description) = 'terraforming')
            WHERE c.GameID = ? AND c.RaceID = ? AND c.CommandType IN (1, 3, 4, 12)""", (game_id, race_id),
    )
    posts = defaultdict(dict)
    for row in rows:
        if not row["Deceased"] and not row["RetireStatus"]:
            bonus = number(row["BonusValue"])
            posts[row["CommandType"], row["CommandID"]][row["CommanderID"]] = {
                "commanderId": row["CommanderID"], "name": clean_text(row["Name"]) or None, "rankId": row["RankID"],
                "bonus": bonus if bonus is not None else 1,
            }
    return {post: next(iter(bonuses.values())) if len(bonuses) == 1 else None for post, bonuses in posts.items()}


def bonus_at(bonuses, command_type, command_id):
    officer = bonuses.get((command_type, command_id), {"bonus": 1}) if bonuses is not None else None
    return officer["bonus"] if officer is not None else None


def production_statuses(source):
    if not source.supports("DIM_PopPoliticalStatus", "StatusID ProductionMod"):
        return {}
    return {identity: {"modifier": number(row["ProductionMod"]), "name": clean_text(row["StatusName"]) or None}
            for identity, row in dimension(source, "DIM_PopPoliticalStatus", "StatusID", "ProductionMod StatusName").items()}


def module_damage(source, game_id, ship_ids):
    if not (
        source.supports("FCT_DamagedComponent", "GameID ShipID ComponentID Number")
        and source.supports("FCT_ShipDesignComponents", "GameID SDComponentID ComponentTypeID")
    ):
        return None
    rows = source.db.execute(
        """SELECT d.ShipID, d.Number FROM FCT_DamagedComponent d WHERE d.GameID = ? AND d.Number > 0
            AND EXISTS (SELECT 1 FROM FCT_ShipDesignComponents c WHERE c.SDComponentID = d.ComponentID
                        AND c.GameID IN (0, d.GameID) AND c.ComponentTypeID = 33)""", (game_id,),
    )
    damage = defaultdict(int)
    for row in rows:
        if row["ShipID"] in ship_ids and (count := number(row["Number"])) is not None:
            damage[row["ShipID"]] += count
    return damage


def command_rank_requirements(commands, bonuses, ranks, ship_posts):
    """Resolve Aurora's strict construction-cycle rank test from assignments."""
    requirements = {}
    if bonuses is None or not ranks or ship_posts is None:
        return requirements
    priorities = sorted(set(ranks.values()))
    children = defaultdict(list)
    captains = defaultdict(list)
    for identity, command in commands.items():
        if command["ParentAdminCommandID"]:
            children[command["ParentAdminCommandID"]].append(identity)
    for ship_id, (_, command_id) in ship_posts.items():
        captain_post = (1, ship_id)
        if captain_post in bonuses:
            captain = bonuses[captain_post]
            captains[command_id].append(ranks.get(captain["rankId"]) if captain else None)

    def higher(priority):
        if priority is None:
            return None
        return next((value for value in reversed(priorities) if value < priority), priorities[0])

    def required(identity, trail):
        if identity in requirements:
            return requirements[identity]
        if identity in trail:
            return None
        command = commands[identity]
        direct = captains[identity]
        limit = number(command["MinimumRankPriority"])
        if None in direct or limit is None:
            return None
        levels = [higher(min(direct, default=priorities[-1])), limit]
        for child in children[identity]:
            assigned = (12, child)
            officer = bonuses.get(assigned)
            if assigned in bonuses:
                levels.append(higher(ranks.get(officer["rankId"]) if officer else None))
            levels.append(higher(required(child, trail | {identity})))
        requirements[identity] = min(levels) if None not in levels else None
        return requirements[identity]

    for identity in commands:
        required(identity, set())
    return requirements


def naval_administration(source, game_id, race_id, colonies, campaign, installations, bonuses):
    commands = {
        row["NavalAdminCommandID"]: row for row in owned_rows(
            source, "FCT_NavalAdminCommand", "NavalAdminCommandID",
            "ParentAdminCommandID AdminCommandName PopulationID ShipID AdminCommandTypeID MinimumRankPriority",
            game_id, race_id,
        )
    }
    types = dimension(source, "DIM_NavalAdminCommandType", "CommandTypeID", "Industrial Radius")
    roots = [identity for identity, command in commands.items() if not command["ParentAdminCommandID"]]
    root = roots[0] if len(roots) == 1 else None

    def fleet_command(command_id):
        # The next increment assigns a fleet with a missing or invalid parent to the race's root.
        return command_id if command_id in commands else root or command_id

    ranks = {
        row["RankID"]: row["Priority"] for row in owned_rows(
            source, "FCT_Ranks", "RankID RankType Priority", "", game_id, race_id,
        ) if row["RankType"] == 0 and number(row["Priority"]) is not None
    }
    ship_posts = None
    if (source.supports("FCT_Fleet", "GameID RaceID FleetID SystemID ParentCommandID")
            and source.supports("FCT_Ship", "GameID RaceID FleetID ShipID Destroyed")):
        ship_posts = {row["ShipID"]: (row["SystemID"], fleet_command(row["ParentCommandID"])) for row in source.db.execute(
            """SELECT s.ShipID, f.SystemID, f.ParentCommandID FROM FCT_Ship s
               JOIN FCT_Fleet f ON (f.GameID, f.RaceID, f.FleetID) = (s.GameID, s.RaceID, s.FleetID)
               WHERE s.GameID = ? AND s.RaceID = ? AND s.Destroyed = 0""", (game_id, race_id),
        )}
    required = command_rank_requirements(commands, bonuses, ranks, ship_posts)
    colony_systems = {row["PopulationID"]: row["SystemID"] for row in colonies}
    links = defaultdict(set)
    for jump in campaign.get("jumps", {}).values():
        links[jump["fromSystemId"]].add(jump["toSystemId"])
    complete_navigation = campaign.get("coverage", {}).get("jumps") is True
    distances_by_origin = {}

    def jump_distance(origin, target):
        if origin not in distances_by_origin:
            jumps = {origin: 0}
            frontier = [origin]
            for system in frontier:
                for destination in links[system] - jumps.keys():
                    jumps[destination] = jumps[system] + 1
                    frontier.append(destination)
            distances_by_origin[origin] = jumps
        return distances_by_origin[origin].get(target)

    def headquarters(command, definition, requested_system):
        colony = command["PopulationID"]
        base = colony_systems.get(colony)
        if command["ShipID"]:
            ship_system = (ship_posts or {}).get(command["ShipID"], (None, None))[0]
            # Ship HQ supplies its own local range. Parent queries prefer the child's population location.
            return base or ship_system, (int(requested_system != ship_system) if ship_system else None), 0
        if not base or requested_system is None:
            return base, None, None
        radius = number(definition["Radius"]) if definition is not None else None
        level = weighted_total(installations.get(colony, []), "NavalHeadquartersValue") if installations is not None else None
        jump_range = int(int(level).bit_length() * radius) if None not in (radius, level) else None
        return base, jump_distance(base, requested_system), jump_range

    def factors(command_id, system, path=frozenset()):
        if not command_id:
            return 1, []
        if command_id in path:
            return None, []
        command = commands.get(command_id)
        if command is None:
            return None, [{"commandId": command_id, "status": "unknown"}]
        definition = types.get(command["AdminCommandTypeID"])
        weight = number(definition["Industrial"]) if definition is not None else None
        post = (12, command_id)
        officer = bonuses.get(post) if bonuses is not None else None
        rank = ranks.get(officer["rankId"]) if officer else None
        need = required.get(command_id)
        base, distance, radius = headquarters(command, definition, system)
        if command["ShipID"] == 0 and not command["PopulationID"]:
            in_range = False
        elif distance == 0:
            in_range = True
        elif None in (radius, system, base) or (distance is None and not complete_navigation):
            in_range = None
        else:
            in_range = distance is not None and distance <= radius
        status = "unknown"
        multiplier = None
        if in_range is False:
            status, multiplier = "out-of-range", 1
        elif bonuses is not None and post not in bonuses:
            status, multiplier = "vacant", 1
        elif in_range and None not in (rank, need) and rank > need:
            status, multiplier = "ineffective", 1
        elif in_range and officer and None not in (rank, need, weight):
            status, multiplier = "applied", 1 + (officer["bonus"] - 1) * weight
        detail = {
            "commandId": command_id, "name": clean_text(command["AdminCommandName"]) or None,
            "commander": officer, "weight": weight, "requiredRankPriority": need, "commanderRankPriority": rank,
            "jumpDistance": distance, "jumpRange": radius, "modifier": multiplier, "status": status,
        }
        if status != "applied" or base is None:
            return multiplier, [detail]
        parent, parents = factors(command["ParentAdminCommandID"], base, path | {command_id})
        return (multiplier * parent if parent is not None else None), [detail, *parents]

    def fleet_factors(command_id, system):
        effective_command = fleet_command(command_id)
        if not effective_command and commands:
            return None, []
        return factors(effective_command, system)

    return fleet_factors


def fleet_near_colony(fleet, colony, campaign):
    body_id = colony["SystemBodyID"]
    body = campaign["bodies"].get(str(body_id), {})
    coordinates = [finite_number(value) for value in (fleet["Xcor"], fleet["Ycor"], body.get("xKm"), body.get("yKm"))]
    if None in coordinates:
        return fleet["OrbitBodyID"] == body_id
    x, y, bx, by = coordinates
    return (x - bx) ** 2 + (y - by) ** 2 <= 1


def orbital_capacity(source, game_id, race_id, colonies, campaign, bonuses, administration):
    requirements = {
        "FCT_Fleet": "GameID RaceID FleetID AssignedPopulationID",
        "FCT_Ship": "GameID RaceID FleetID ShipClassID ShipID Destroyed",
        "FCT_ShipClass": "GameID RaceID ShipClassID Terraformers",
    }
    if colonies is None or not all(source.supports(table, columns) for table, columns in requirements.items()):
        return None
    fleet_fields = source.optional_columns("FCT_Fleet", "f", "FleetName SystemID OrbitBodyID Xcor Ycor ParentCommandID")
    ship_fields = source.optional_columns("FCT_Ship", "s", "ShipName CurrentCrew")
    class_fields = source.optional_columns("FCT_ShipClass", "c", "Crew")
    rows = source.db.execute(
        f"""SELECT f.FleetID, f.AssignedPopulationID, s.ShipID, c.Terraformers, {fleet_fields}, {ship_fields}, {class_fields}
            FROM FCT_Fleet f JOIN FCT_Ship s ON (s.GameID, s.RaceID, s.FleetID) = (f.GameID, f.RaceID, f.FleetID)
            JOIN FCT_ShipClass c ON (c.GameID, c.RaceID, c.ShipClassID) = (s.GameID, s.RaceID, s.ShipClassID)
            WHERE f.GameID = ? AND f.RaceID = ? AND s.Destroyed = 0 AND c.Terraformers > 0 ORDER BY f.FleetID, s.ShipID""",
        (game_id, race_id),
    ).fetchall()
    ship_damage = module_damage(source, game_id, {row["ShipID"] for row in rows})
    owned = {row["PopulationID"]: row for row in colonies}
    result = defaultdict(list)
    known_admin = source.supports("FCT_Fleet", "ParentCommandID")
    fleet_inputs = {}
    for row in rows:
        fleet_id = row["FleetID"]
        if fleet_id not in fleet_inputs:
            assigned_id = row["AssignedPopulationID"]
            colony = owned.get(assigned_id)
            if assigned_id:
                candidates = [(colony, "assigned")] if colony is not None and fleet_near_colony(row, colony, campaign) else []
            else:
                nearby = [colony for colony in colonies if fleet_near_colony(row, colony, campaign)]
                assignment = "eligible" if len(nearby) == 1 else "unconfirmed"
                candidates = [(colony, assignment) for colony in nearby]
            system = row["SystemID"]
            admin, commands = administration(row["ParentCommandID"], system) if known_admin else (None, [])
            fleet_inputs[fleet_id] = candidates, admin, commands
        candidates, admin, commands = fleet_inputs[fleet_id]
        if not candidates:
            continue
        units = number(row["Terraformers"])
        if units is None:
            continue
        damage = ship_damage.get(row["ShipID"], 0) if ship_damage is not None else None
        active_units = max(0, units - damage) if damage is not None else None
        complement, crew = number(row["Crew"]), number(row["CurrentCrew"])
        crew_modifier = 1 if complement == 0 else min(1, crew / complement) if complement and crew is not None else None
        bonus = bonus_at(bonuses, 1, row["ShipID"])
        effective = active_units * crew_modifier * bonus * admin if None not in (active_units, crew_modifier, bonus, admin) else None
        admin_estimate = admin if admin is not None else prod(
            command["modifier"] for command in commands if command.get("modifier") is not None
        )
        estimated = (active_units if active_units is not None else units) * prod(
            value for value in (crew_modifier, bonus, admin_estimate) if value is not None
        )
        for colony, assignment in candidates:
            result[colony["PopulationID"]].append({
                "shipId": row["ShipID"], "name": clean_text(row["ShipName"]) or None,
                "fleetId": fleet_id, "fleetName": clean_text(row["FleetName"]) or None,
                "assignment": assignment, "modules": units, "workingModules": active_units, "damagedModules": damage,
                "crew": crew, "requiredCrew": complement, "crewModifier": crew_modifier,
                "commander": bonuses.get((1, row["ShipID"])) if bonuses is not None else None, "commanderModifier": bonus,
                "navalAdminModifier": admin, "navalAdminEstimatedModifier": admin_estimate, "navalAdminCommands": commands,
                "effectiveModules": effective if assignment != "unconfirmed" else None,
                "estimatedModules": estimated if assignment != "unconfirmed" else None,
            })
    return result


def orbital_units(orbital, colony_id):
    if orbital is None:
        return {"orbitalUnits": None, "orbitalWorkingUnits": None, "orbitalEffectiveUnits": None,
                "orbitalEstimatedUnits": None, "orbitalShips": None}
    ships = orbital.get(colony_id, [])
    confirmed = [ship for ship in ships if ship["assignment"] != "unconfirmed"]

    def total(key):
        return sum(ship[key] for ship in confirmed) if all(ship[key] is not None for ship in confirmed) else None

    return {"orbitalUnits": total("modules"), "orbitalWorkingUnits": total("workingModules"),
            "orbitalEffectiveUnits": total("effectiveModules") if len(confirmed) == len(ships) else None,
            "orbitalEstimatedUnits": total("estimatedModules"), "orbitalShips": ships}


def colony_projection(source, colonies, campaign, installations, shipyard_workers, orbital, politics, bonuses, sectors,
                      orbital_residents):
    records = {}
    for row in colonies or ():
        colony_id, body_id = row["PopulationID"], row["SystemBodyID"]
        body = campaign["bodies"].get(str(body_id), {})
        efficiency = number(row["Efficiency"])
        capacity = colony_installations(source, installations, shipyard_workers, colony_id, efficiency)
        capacity["workforce"]["orbitalStaffing"] = orbital_staffing(
            number(row["Population"]), orbital_residents.get(colony_id), number(row["LastColonyCost"], minimum=-1),
            capacity["workforce"], capacity["groundFacilityCount"] if capacity["groundUnits"] is not None else None,
        )
        count = capacity["groundUnits"]
        governor = bonus_at(bonuses, 3, colony_id)
        sector_id = sectors.get(row["SystemID"], (None, None))[0]
        sector = bonus_at(bonuses, 4, sector_id)
        sector_modifier = 1 + (sector - 1) / 4 if sector is not None else None
        radiation = number(body.get("radiationLevel"))
        radiation_modifier = max(0, 1 - radiation / 10000) if radiation is not None else None
        unrest = finite_number(row["UnrestPoints"])
        stability = 1 - min(99, max(0, unrest)) / 100 if unrest is not None else None
        political_status = politics.get(row["PoliticalStatus"])
        politics_modifier = political_status["modifier"] if political_status else None
        ground_modifiers = (governor, sector_modifier, efficiency, radiation_modifier, stability, politics_modifier)
        effective = count * prod(ground_modifiers) if None not in (count, *ground_modifiers) else None
        estimated = count * prod(factor for factor in ground_modifiers if factor is not None) if count is not None else None
        gas_id = row["TerraformingGasID"]
        if type(gas_id) is not int or gas_id <= 0:
            gas_id = None
        status = flag(row["TerraformStatus"])
        records[str(colony_id)] = capacity | orbital_units(orbital, colony_id) | {
            "colonyId": colony_id, "bodyId": body_id if body else None, "speciesId": row["SpeciesID"],
            "name": clean_text(row["PopName"]) or None,
            "populationMillions": number(row["Population"]), "colonyCost": finite_number(row["LastColonyCost"]),
            "gasId": gas_id, "action": {True: "add", False: "remove"}.get(status) if gas_id is not None else None,
            "targetAtm": number(row["MaxAtm"]) if gas_id is not None else None,
            "efficiency": efficiency, "governorBonus": governor, "sectorGovernorBonus": sector,
            "sectorGovernorModifier": sector_modifier,
            "governor": bonuses.get((3, colony_id)) if bonuses is not None else None,
            "sectorGovernor": bonuses.get((4, sector_id)) if bonuses is not None else None,
            "radiationLevel": radiation, "radiationModifier": radiation_modifier, "unrest": unrest, "stability": stability,
            "politicalStatus": political_status["name"] if political_status else None,
            "politicalProductionModifier": politics_modifier, "groundEffectiveUnits": 0 if count == 0 else effective,
            "groundEstimatedUnits": estimated,
        }
    return records


def add_orbit_extremes(campaign):
    bodies, stars = campaign["bodies"], campaign["stars"]
    for body in bodies.values():
        orbit = bodies.get(str(body.get("parentBodyId")), {}) if body.get("bodyClass") == 2 else body
        if orbit.get("orbitalDistanceUnit") != "AU":
            continue
        semimajor = number(orbit.get("orbitalDistance"))
        eccentricity = number(orbit.get("eccentricity"))
        luminosity = number(stars.get(str(orbit.get("starId")), {}).get("luminositySolar"))
        if not semimajor or eccentricity is None or eccentricity >= 1 or not luminosity:
            continue
        periapsis = semimajor * (1 - eccentricity)
        apoapsis = semimajor * (1 + eccentricity)
        temperature_scale = 255 * sqrt(sqrt(luminosity))
        period_hours = number(orbit.get("orbitalPeriodHours"))
        body.update(periapsisBaseTemperatureC=celsius_from_kelvin(max(4, temperature_scale / sqrt(periapsis))),
                    apoapsisBaseTemperatureC=celsius_from_kelvin(max(4, temperature_scale / sqrt(apoapsis))))
        body["orbitalTemperatureContext"] = {"periapsisAu": periapsis, "apoapsisAu": apoapsis,
                                             "starLuminositySolar": luminosity,
                                             "periodYears": period_hours / 8760 if period_hours else None}


def read_terraforming(source, game_id, race_id, campaign):
    game, race = campaign_setting(source, game_id), race_rates(source, game_id, race_id)
    rate, speed = number(race["TerraformingRate"]), number(game["TerraformingSpeed"])
    gases = gas_catalogue(source)
    colonies = colony_rows(source, game_id, race_id)
    race_species_id = next((race[name] for name in ("PrimarySpeciesID", "SpeciesID")
                            if type(race[name]) is int and race[name] > 0), None)
    species = species_profiles(source, game_id, colonies, race_species_id)
    standard_species, species_source = primary_species(colonies, species, race_species_id)
    bonuses = officer_bonuses(source, game_id, race_id)
    installations = facility_capacity(source, game_id, race_id)
    administration = naval_administration(source, game_id, race_id, colonies or (), campaign, installations, bonuses)
    sectors = colony_sectors(source, game_id, race_id)
    sector_modifiers = {}
    for system_id, (sector_id, _) in sectors.items():
        bonus = bonus_at(bonuses, 4, sector_id)
        if bonus is not None:
            sector_modifiers[str(system_id)] = 1 + (bonus - 1) / 4
    records = colony_projection(
        source, colonies, campaign, installations, shipyard_workforce(source, game_id, race_id),
        orbital_capacity(source, game_id, race_id, colonies, campaign, bonuses, administration),
        production_statuses(source), bonuses, sectors,
        orbital_population_by_colony(source, game_id, race_id, colonies or (), campaign),
    )
    add_orbit_extremes(campaign)
    missing = [label for unavailable, label in (
        (rate is None, "civilisation terraforming rate"), (speed is None, "campaign terraforming speed"),
        (not gases, "gas catalogue"), (not standard_species, "species tolerances"),
    ) if unavailable]
    return {
        "version": DATA_VERSION, "available": not missing, "missing": missing, "gameDate": campaign.get("gameDate"),
        "rateAtmPerUnitYear": rate, "gameSpeed": speed / 100 if speed is not None else None, "gameSpeedPercent": speed,
        **construction_timing(source, game_id, game),
        "colonizationSkill": number(race["ColonizationSkill"]), "researchedRates": researched_rates(source, game_id, race_id),
        "species": standard_species, "speciesSource": species_source, "speciesById": species,
        "gases": gases, "colonies": records, "standardGroundFacilityWeight": standard_ground_facility_weight(source),
        "sectorGovernorModifiers": sector_modifiers,
    }
