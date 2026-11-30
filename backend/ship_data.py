"""Read the selected civilisation's class designs and current hulls at Sync."""

from collections import defaultdict
from math import ceil

from naval import SHIP, dimension, flag, officer_fields, owned_rows, rank_and_officers, text
from source import ArchiveError, finite_number, game_day


SHIP_SNAPSHOT_VERSION = 1
CLASS_TABLE = "FCT_ShipClass"
FITTINGS_TABLE = "FCT_ClassComponent"
COMPONENT_TABLE = "FCT_ShipDesignComponents"
ARMOUR_TABLE = "FCT_ArmourDamage"
DAMAGE_TABLE = "FCT_DamagedComponent"
REPAIR_TABLE = "FCT_DamageControlQueue"

DESIGN_MEASUREMENTS = {
    "sizeHullSpaces": "Size",
    "designCrew": "Crew",
    "buildCost": "Cost",
    "speedKmS": "MaxSpeed",
    "fuelCapacityLitres": "FuelCapacity",
    "fuelLitresPerEnginePowerHour": "FuelEfficiency",
    "maintenanceCapacity": "MaintSupplies",
    "cargoCapacityTons": "CargoCapacity",
    "colonistCapacity": "ColonistCapacity",
    "troopCapacity": "TroopCapacity",
    "hangarCapacityTons": "ParasiteCapacity",
    "armourThickness": "ArmourThickness",
    "armourWidth": "ArmourWidth",
    "shields": "ShieldStrength",
    "enginePower": "EnginePower",
    "reactorPower": "ReactorPower",
    "thermalSignature": "ClassThermal",
    "crossSection": "ClassCrossSection",
    "emSensorStrength": "EMSensorStrength",
    "thermalSensorStrength": "PassiveSensorStrength",
    "activeSensorStrength": "ActiveSensorStrength",
    "surveyGeological": "GeoSurvey",
    "surveyGravitational": "GravSurvey",
    "jumpRating": "JumpRating",
    "jumpDistanceThousandsKm": "JumpDistance",
    "plannedDeploymentMonths": "PlannedDeployment",
    "crewDesignEfficiency": "CrewDesignEfficiency",
    "damageControlRating": "DCRating",
    "controlRating": "ControlRating",
}
HULL_MEASUREMENTS = {
    "hullNumber": "HullNumber",
    "currentCrew": "CurrentCrew",
    "fuelLitres": "Fuel",
    "maintenanceSupplies": "CurrentMaintSupplies",
    "currentShields": "CurrentShieldStrength",
    "crewMorale": "CrewMorale",
    "distanceTravelledKm": "DistanceTravelled",
}
COMPONENT_MEASUREMENTS = {
    "sizeHullSpaces": "Size",
    "crew": "Crew",
    "buildCost": "Cost",
    "rating": "ComponentValue",
    "hitsToKill": "HTK",
    "powerRequirement": "PowerRequirement",
    "fuelLitresPerEnginePowerHour": "FuelEfficiency",
    "explosionChancePercent": "ExplosionChance",
}


def measurements(row, columns):
    return {key: finite_number(row[column]) for key, column in columns.items()}


def multiply(value, multiplier):
    return finite_number(value * multiplier) if value is not None else None


def stock_or_campaign(source, game_id):
    """Use the game-local definition when any identifier overlaps stock records."""
    if not source.supports(COMPONENT_TABLE, "GameID SDComponentID Name"):
        return {}
    columns = source.optional_columns(
        COMPONENT_TABLE, "d", "ComponentTypeID Prototype ShippingLineSystem " + " ".join(COMPONENT_MEASUREMENTS.values()),
    )
    result = {}
    for row in source.db.execute(
        f"""SELECT d.GameID, d.SDComponentID, d.Name, {columns}
            FROM {COMPONENT_TABLE} d WHERE d.GameID IN (0, ?) ORDER BY d.GameID""", (game_id,),
    ):
        result[row["SDComponentID"]] = row
    return result


def component_descriptor(definitions, types, component_id, count):
    row = definitions.get(component_id)
    component = {
        "componentId": component_id, "name": text(row, "Name") or f"Component #{component_id}", "count": count,
    }
    if row is None:
        return component
    kind = types.get(row["ComponentTypeID"])
    specs = measurements(row, COMPONENT_MEASUREMENTS)
    return component | specs | {
        "type": text(kind, "TypeDescription"),
        "ratingLabel": text(kind, "RatingDescription"),
        "displayOrder": finite_number(kind["ClassDisplayOrder"]) if kind else None,
        "custom": row["GameID"] != 0 and not row["ShippingLineSystem"],
        "prototype": flag(row["Prototype"]),
        "sizeTons": multiply(specs["sizeHullSpaces"], 50),
    }


def fitted_components(source, game_id, classes, definitions):
    types = dimension(source, "DIM_ComponentType", "ComponentTypeID", "TypeDescription RatingDescription ClassDisplayOrder")
    components = defaultdict(list)
    if not source.supports(FITTINGS_TABLE, "GameID ClassID ComponentID NumComponent"):
        return components
    for row in source.db.execute(
        f"SELECT ClassID, ComponentID, NumComponent FROM {FITTINGS_TABLE} WHERE GameID = ?", (game_id,),
    ):
        if row["ClassID"] not in classes:
            continue
        count = finite_number(row["NumComponent"])
        if count is not None and count > 0:
            components[row["ClassID"]].append(component_descriptor(definitions, types, row["ComponentID"], count))
    for class_components in components.values():
        class_components.sort(key=lambda row: (
            not row.get("custom", False), row.get("displayOrder") is None, row.get("displayOrder") or 0,
            row["name"].casefold(), row["componentId"],
        ))
    return components


def class_designs(source, game_id, race_id):
    hulls = dimension(source, "FCT_HullDescription", "HullDescriptionID", "Description HullAbbr")
    fields = "HullDescriptionID Commercial Obsolete ClassShippingLineID Notes " + " ".join(DESIGN_MEASUREMENTS.values())
    classes = {}
    for row in owned_rows(source, CLASS_TABLE, "ShipClassID ClassName", fields, game_id, race_id):
        class_id = row["ShipClassID"]
        measures = measurements(row, DESIGN_MEASUREMENTS)
        hull = hulls.get(row["HullDescriptionID"])
        speed, fuel, power, fuel_rate = (
            measures[key] for key in ("speedKmS", "fuelCapacityLitres", "enginePower", "fuelLitresPerEnginePowerHour")
        )
        fuel_per_hour = finite_number(power * fuel_rate) if power is not None and fuel_rate is not None else None
        endurance_hours = finite_number(fuel / fuel_per_hour) if fuel is not None and fuel_per_hour else None
        tonnage = multiply(measures["sizeHullSpaces"], 50)
        classes[class_id] = measures | {
            "classId": class_id,
            "name": text(row, "ClassName") or f"Class #{class_id}",
            "hullType": text(hull, "Description"),
            "hullAbbreviation": text(hull, "HullAbbr"),
            "notes": (text(row, "Notes") or "")[:4000] or None,
            "commercial": flag(row["Commercial"]),
            "obsolete": flag(row["Obsolete"]),
            "shippingLineId": row["ClassShippingLineID"] or None,
            "tonnage": ceil(tonnage) if tonnage is not None else None,
            "jumpDistanceKm": multiply(measures["jumpDistanceThousandsKm"], 1000),
            "crewDesignEfficiencyPercent": multiply(measures["crewDesignEfficiency"], 100),
            "fullPowerRangeKm": multiply(endurance_hours, 3600 * speed) if speed is not None else None,
            "fullPowerEnduranceDays": finite_number(endurance_hours / 24) if endurance_hours is not None else None,
        }
    return classes


def ship_condition_rows(source, game_id, ships, table, columns):
    if not source.supports(table, "GameID ShipID " + columns):
        return ()
    select = ", ".join(columns.split())
    return (row for row in source.db.execute(f"SELECT ShipID, {select} FROM {table} WHERE GameID = ?", (game_id,))
            if row["ShipID"] in ships)


def damage_details(source, game_id, ships, definitions, coverage):
    armour, damage, queue = defaultdict(list), defaultdict(list), defaultdict(list)
    for row in ship_condition_rows(source, game_id, ships, ARMOUR_TABLE, "ArmourColumn Damage"):
        value = finite_number(row["Damage"])
        if value is not None and value > 0:
            armour[row["ShipID"]].append({"column": row["ArmourColumn"], "damage": value})
    for row in ship_condition_rows(source, game_id, ships, DAMAGE_TABLE, "ComponentID Number"):
        count = finite_number(row["Number"])
        if count is not None and count > 0:
            damage[row["ShipID"]].append(component_descriptor(definitions, {}, row["ComponentID"], count))
    for row in ship_condition_rows(source, game_id, ships, REPAIR_TABLE, "ComponentID RepairOrder"):
        component = component_descriptor(definitions, {}, row["ComponentID"], None)
        queue[row["ShipID"]].append({
            "componentId": component["componentId"], "name": component["name"], "sequence": row["RepairOrder"],
        })
    complete = coverage["armourDamage"] and coverage["componentDamage"]
    for ship_id, ship in ships.items():
        columns = sorted(armour[ship_id], key=lambda row: row["column"])
        components = sorted(damage[ship_id], key=lambda row: (row["name"].casefold(), row["componentId"]))
        repairs = sorted(queue[ship_id], key=lambda row: row["sequence"])
        ship["damage"] = {
            "status": "recorded" if columns or components else "clear" if complete else "unavailable",
            "armourColumns": len(columns) if coverage["armourDamage"] else None,
            "armourDamage": sum(row["damage"] for row in columns) if coverage["armourDamage"] else None,
            "armourDamageByColumn": columns,
            "components": [{key: row[key] for key in ("componentId", "name", "count")} for row in components],
            "repairQueue": repairs,
        }


def ship_rows(source, game_id, race_id, start_year, fleets):
    _ranks, officers = rank_and_officers(source, game_id, race_id)
    optional = ("SubFleetID Destroyed Constructed LastOverhaul LastShipDamageTime ShipNotes "
                + " ".join(HULL_MEASUREMENTS.values()))
    ships = {}
    for row in owned_rows(source, SHIP, "ShipID ShipName FleetID ShipClassID", optional, game_id, race_id):
        root_id = f"fleet:{row['FleetID']}"
        root = fleets.get(root_id)
        if root is None or row["Destroyed"]:
            continue
        ship_id = row["ShipID"]
        member = fleets.get(f"subfleet:{row['SubFleetID']}")
        fleet = member if member and member["rootFleetId"] == root_id else root
        values = measurements(row, HULL_MEASUREMENTS)
        ships[ship_id] = values | officer_fields(officers.get((1, ship_id))) | {
            "shipId": ship_id,
            "classId": row["ShipClassID"] or None,
            "name": text(row, "ShipName") or f"Ship #{ship_id}",
            "fleetId": fleet["fleetId"],
            "fleetName": fleet["name"],
            "rootFleetId": root_id,
            "locationName": fleet.get("locationName"),
            "systemId": fleet.get("systemId"),
            "systemName": fleet.get("systemName"),
            "moralePercent": multiply(values["crewMorale"], 100),
            "commissionedDate": game_day(start_year, row["Constructed"]),
            "lastOverhaulDate": game_day(start_year, row["LastOverhaul"]) if row["LastOverhaul"] else None,
            "lastDamageDate": game_day(start_year, row["LastShipDamageTime"]) if row["LastShipDamageTime"] else None,
            "notes": (text(row, "ShipNotes") or "")[:4000] or None,
        }
    return ships


def read_ship_snapshot(source, game_id, race_id, start_year, naval):
    coverage = {
        "hulls": source.supports(SHIP, "GameID RaceID ShipID ShipName FleetID ShipClassID"),
        "classDesign": source.supports(CLASS_TABLE, "GameID RaceID ShipClassID ClassName"),
        "components": source.supports(FITTINGS_TABLE, "GameID ClassID ComponentID NumComponent"),
        "componentNames": source.supports(COMPONENT_TABLE, "GameID SDComponentID Name"),
        "armourDamage": source.supports(ARMOUR_TABLE, "GameID ShipID ArmourColumn Damage"),
        "componentDamage": source.supports(DAMAGE_TABLE, "GameID ShipID ComponentID Number"),
        "repairQueue": source.supports(REPAIR_TABLE, "GameID ShipID ComponentID RepairOrder"),
    }
    ships = ship_rows(source, game_id, race_id, start_year, naval["fleets"]) if coverage["hulls"] else {}
    classes = class_designs(source, game_id, race_id)
    definitions = stock_or_campaign(source, game_id)
    components = fitted_components(source, game_id, classes, definitions)
    damage_details(source, game_id, ships, definitions, coverage)
    return {
        "version": SHIP_SNAPSHOT_VERSION,
        "catalogueComplete": True,
        "coverage": coverage,
        "ships": {str(key): value for key, value in ships.items()},
        "classes": {str(key): value for key, value in classes.items()},
        "components": {str(key): value for key, value in components.items()},
    }


def ship_detail(record, request):
    from naval import organisation

    ship_id = request.get("shipId")
    if type(ship_id) is not int or ship_id <= 0:
        raise ArchiveError("selection_invalid", "Choose a ship from a fleet roster.")
    campaign = record["campaign"]
    snapshot = campaign.get("shipDetails")
    metadata = {"gameDate": campaign["gameDate"], "syncedAt": record["latestSummary"]["syncedAt"]}
    if not snapshot or snapshot.get("version") != SHIP_SNAPSHOT_VERSION:
        return metadata | {"status": "syncRequired"}
    coverage = snapshot["coverage"]
    if not coverage["hulls"]:
        return metadata | {"status": "unavailable", "coverage": coverage}
    ship = snapshot["ships"].get(str(ship_id))
    if ship is None:
        raise ArchiveError("selection_invalid", "The selected ship is unavailable in the current naval view.")
    fleet_detail = organisation(record, {"fleetId": ship["fleetId"]})
    if fleet_detail["status"] != "ready" or not any(row["shipId"] == ship_id for row in fleet_detail["roster"]):
        raise ArchiveError("selection_invalid", "The selected ship is unavailable in the current naval view.")
    class_id = str(ship["classId"])
    design = snapshot["classes"].get(class_id)
    return metadata | {
        "status": "ready", "coverage": coverage, "ship": ship | {"className": design["name"] if design else None},
        "design": design, "components": snapshot["components"].get(class_id, []),
    }
