"""Project the selected Aurora civilisation's terraforming inputs from a snapshot."""

from collections import defaultdict
from math import prod, sqrt

from colony_data import colony_sectors
from source import celsius_from_kelvin, clean_text, finite_number


DATA_VERSION = 1
GAS_TOXICITY_FIELDS = {10: "Oxygen", 3: "Methane", 15: "Sulphur", 4: "Ammonia"}
SPECIES_FIELDS = (
    "SpeciesName DerivedSpeciesID BreatheID Oxygen OxyDev PressMax Temperature TempDev Gravity GravDev PopulationDensityModifier"
)
COLONY_FIELDS = "SpeciesID Capital TerraformingGasID TerraformStatus MaxAtm Efficiency UnrestPoints PoliticalStatus LastColonyCost"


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
    columns = source.optional_columns("FCT_Game", "g", "TerraformingSpeed MinConstructionPeriod")
    return source.db.execute(f"SELECT {columns} FROM FCT_Game g WHERE g.GameID = ?", (game_id,)).fetchone()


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
    fields = source.optional_columns(catalogue, "d", "Name Workers InfrastructureValue")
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


def colony_installations(source, capacities, colony_id):
    if capacities is None:
        return {"groundUnits": None, "groundInstallations": None, "infrastructure": None}
    entries = capacities.get(colony_id, [])
    units = weighted_total(entries, "TerraformValue")
    infrastructure = (weighted_total(entries, "InfrastructureValue")
                      if source.supports("DIM_PlanetaryInstallation", "InfrastructureValue") else None)
    return {
        "infrastructure": infrastructure,
        "groundUnits": int(units) if units is not None else None,
        "groundInstallations": [
            {"installationId": row["PlanetaryInstallationID"], "name": clean_text(row["Name"]) or None,
             "count": number(row["Amount"]), "unitWeight": row["TerraformValue"],
             "workersMillionsPerUnit": number(row["Workers"])}
            for row in entries if (number(row["TerraformValue"]) or 0) > 0
        ],
    }


def officer_bonuses(source, game_id, race_id):
    if not (
        source.supports("FCT_Commander", "GameID RaceID CommanderID CommandType CommandID")
        and source.supports("FCT_CommanderBonuses", "GameID CommanderID BonusID BonusValue")
        and source.supports("DIM_CommanderBonusType", "BonusID Description")
    ):
        return None
    statuses = source.optional_columns("FCT_Commander", "c", "Deceased RetireStatus")
    rows = source.db.execute(
        f"""SELECT c.CommanderID, c.CommandType, c.CommandID, {statuses}, b.BonusValue FROM FCT_Commander c
            LEFT JOIN FCT_CommanderBonuses b ON (b.GameID, b.CommanderID) = (c.GameID, c.CommanderID)
             AND b.BonusID IN (SELECT BonusID FROM DIM_CommanderBonusType WHERE lower(Description) = 'terraforming')
            WHERE c.GameID = ? AND c.RaceID = ? AND c.CommandType IN (1, 3, 4, 12)""", (game_id, race_id),
    )
    posts = defaultdict(dict)
    for row in rows:
        if not row["Deceased"] and not row["RetireStatus"]:
            bonus = number(row["BonusValue"])
            posts[row["CommandType"], row["CommandID"]][row["CommanderID"]] = bonus if bonus is not None else 1
    return {post: next(iter(bonuses.values())) if len(bonuses) == 1 else None for post, bonuses in posts.items()}


def bonus_at(bonuses, command_type, command_id):
    return bonuses.get((command_type, command_id), 1) if bonuses is not None else None


def production_statuses(source):
    if not source.supports("DIM_PopPoliticalStatus", "StatusID ProductionMod"):
        return {}
    return {row["StatusID"]: number(row["ProductionMod"]) for row in source.db.execute(
        "SELECT StatusID, ProductionMod FROM DIM_PopPoliticalStatus",
    )}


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


def orbital_capacity(source, game_id, race_id, colonies, campaign, bonuses):
    requirements = {
        "FCT_Fleet": "GameID RaceID FleetID AssignedPopulationID",
        "FCT_Ship": "GameID RaceID FleetID ShipClassID ShipID Destroyed",
        "FCT_ShipClass": "GameID RaceID ShipClassID Terraformers",
    }
    if colonies is None or not all(source.supports(table, columns) for table, columns in requirements.items()):
        return None
    fleet_fields = source.optional_columns("FCT_Fleet", "f", "OrbitBodyID Xcor Ycor ParentCommandID")
    ship_fields = source.optional_columns("FCT_Ship", "s", "CurrentCrew")
    class_fields = source.optional_columns("FCT_ShipClass", "c", "Crew")
    rows = source.db.execute(
        f"""SELECT f.AssignedPopulationID, s.ShipID, c.Terraformers, {fleet_fields}, {ship_fields}, {class_fields}
            FROM FCT_Fleet f JOIN FCT_Ship s ON (s.GameID, s.RaceID, s.FleetID) = (f.GameID, f.RaceID, f.FleetID)
            JOIN FCT_ShipClass c ON (c.GameID, c.RaceID, c.ShipClassID) = (s.GameID, s.RaceID, s.ShipClassID)
            WHERE f.GameID = ? AND f.RaceID = ? AND f.AssignedPopulationID > 0 AND s.Destroyed = 0 AND c.Terraformers > 0""",
        (game_id, race_id),
    ).fetchall()
    ship_damage = module_damage(source, game_id, {row["ShipID"] for row in rows})
    owned = {row["PopulationID"]: row for row in colonies}
    result = defaultdict(list)
    known_admin = source.supports("FCT_Fleet", "ParentCommandID")
    for row in rows:
        colony = owned.get(row["AssignedPopulationID"])
        if colony is None:
            continue
        body_id = colony["SystemBodyID"]
        body = campaign["bodies"].get(str(body_id), {})
        coordinates = [finite_number(value) for value in (row["Xcor"], row["Ycor"], body.get("xKm"), body.get("yKm"))]
        if None not in coordinates:
            x, y, bx, by = coordinates
            if (x - bx) ** 2 + (y - by) ** 2 > 1:
                continue
        elif row["OrbitBodyID"] != body_id:
            continue
        units = number(row["Terraformers"])
        if units is None:
            continue
        damage = ship_damage.get(row["ShipID"], 0) if ship_damage is not None else None
        active_units = max(0, units - damage) if damage is not None else None
        complement, crew = number(row["Crew"]), number(row["CurrentCrew"])
        crew_modifier = 1 if complement == 0 else min(1, crew / complement) if complement and crew is not None else None
        bonus = bonus_at(bonuses, 1, row["ShipID"])
        effective = active_units * crew_modifier * bonus if None not in (active_units, crew_modifier, bonus) else None
        result[colony["PopulationID"]].append({
            "modules": units, "workingModules": active_units, "effectiveModules": effective,
            "navalAdminBonusUnknown": bool(row["ParentCommandID"]) or not known_admin,
        })
    return result


def orbital_units(orbital, colony_id):
    if orbital is None:
        return {"orbitalUnits": None, "orbitalWorkingUnits": None, "orbitalEffectiveUnits": None, "orbitalEstimatedUnits": None}
    ships = orbital.get(colony_id, [])

    def total(key):
        return sum(ship[key] for ship in ships) if all(ship[key] is not None for ship in ships) else None

    estimated = total("effectiveModules")
    fully_known = not any(ship["navalAdminBonusUnknown"] for ship in ships)
    return {"orbitalUnits": total("modules"), "orbitalWorkingUnits": total("workingModules"),
            "orbitalEffectiveUnits": estimated if fully_known else None, "orbitalEstimatedUnits": estimated}


def colony_projection(source, colonies, campaign, installations, orbital, politics, bonuses, sectors):
    records = {}
    for row in colonies or ():
        colony_id, body_id = row["PopulationID"], row["SystemBodyID"]
        body = campaign["bodies"].get(str(body_id), {})
        capacity = colony_installations(source, installations, colony_id)
        count = capacity["groundUnits"]
        governor = bonus_at(bonuses, 3, colony_id)
        sector_id = sectors.get(row["SystemID"], (None, None))[0]
        sector = bonus_at(bonuses, 4, sector_id)
        sector_modifier = 1 + (sector - 1) / 4 if sector is not None else None
        radiation = number(body.get("radiationLevel"))
        radiation_modifier = max(0, 1 - radiation / 10000) if radiation is not None else None
        unrest = finite_number(row["UnrestPoints"])
        stability = 1 - min(99, max(0, unrest)) / 100 if unrest is not None else None
        efficiency = number(row["Efficiency"])
        politics_modifier = politics.get(row["PoliticalStatus"])
        ground_modifiers = (governor, sector_modifier, efficiency, radiation_modifier, stability, politics_modifier)
        effective = count * prod(ground_modifiers) if None not in (count, *ground_modifiers) else None
        gas_id = row["TerraformingGasID"]
        if type(gas_id) is not int or gas_id <= 0:
            gas_id = None
        status = flag(row["TerraformStatus"])
        records[str(colony_id)] = capacity | orbital_units(orbital, colony_id) | {
            "colonyId": colony_id, "bodyId": body_id if body else None, "speciesId": row["SpeciesID"],
            "populationMillions": number(row["Population"]), "colonyCost": finite_number(row["LastColonyCost"]),
            "gasId": gas_id, "action": {True: "add", False: "remove"}.get(status) if gas_id is not None else None,
            "targetAtm": number(row["MaxAtm"]) if gas_id is not None else None,
            "efficiency": efficiency, "governorBonus": governor, "sectorGovernorBonus": sector,
            "radiationModifier": radiation_modifier, "stability": stability,
            "politicalProductionModifier": politics_modifier, "groundEffectiveUnits": 0 if count == 0 else effective,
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
    records = colony_projection(
        source, colonies, campaign, facility_capacity(source, game_id, race_id),
        orbital_capacity(source, game_id, race_id, colonies, campaign, bonuses),
        production_statuses(source), bonuses, colony_sectors(source, game_id, race_id),
    )
    add_orbit_extremes(campaign)
    missing = [label for unavailable, label in (
        (rate is None, "civilisation terraforming rate"), (speed is None, "campaign terraforming speed"),
        (not gases, "gas catalogue"), (not standard_species, "species tolerances"),
    ) if unavailable]
    return {
        "version": DATA_VERSION, "available": not missing, "missing": missing, "gameDate": campaign.get("gameDate"),
        "rateAtmPerUnitYear": rate, "gameSpeed": speed / 100 if speed is not None else None, "gameSpeedPercent": speed,
        "constructionCycleSeconds": number(game["MinConstructionPeriod"]),
        "colonizationSkill": number(race["ColonizationSkill"]), "researchedRates": researched_rates(source, game_id, race_id),
        "species": standard_species, "speciesSource": species_source, "speciesById": species,
        "gases": gases, "colonies": records,
    }
