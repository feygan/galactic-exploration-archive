"""Import the player civilisation's naval organisation from an Aurora snapshot."""

from collections import defaultdict

from source import ArchiveError, clean_text, finite_number


ADMIN = "FCT_NavalAdminCommand"
FLEET = "FCT_Fleet"
SUBFLEET = "FCT_SubFleets"
MOVEMENT = "FCT_MoveOrders"
STANDING = "FCT_FleetStandingOrder"
CONDITIONAL = "FCT_FleetConditionalOrder"
SHIP = "FCT_Ship"
NAVAL_SNAPSHOT_VERSION = 1
FORMATION_FIELDS = (
    "AnchorFleetID SpecificThreatID AnchorFleetDistance AnchorFleetBearingOffset "
    "GuardNearestHostileContact GuardNearestKnownWarship UseAnchorDestination"
)
COVERAGE = {
    "commands": False, "fleets": False, "subfleets": False, "roster": False,
    "movementOrders": False, "standingOrders": False, "conditionalOrders": False,
    "formationOrders": False, "subfleetFormationOrders": False,
    "civilianShipping": False,
}
SHIP_SUMS = {
    "fuelLitres": "Fuel", "fuelCapacityLitres": "FuelCapacity",
    "maintenanceSupplies": "CurrentMaintSupplies", "maintenanceCapacity": "MaintSupplies",
    "cargoCapacityTons": "CargoCapacity", "crewCount": "CurrentCrew", "buildCost": "Cost",
}


def owned_rows(source, table, required, optional, game_id, race_id):
    if not source.supports(table, f"GameID RaceID {required}"):
        return ()
    columns = ", ".join(f"n.{column}" for column in required.split())
    if optional:
        columns += ", " + source.optional_columns(table, "n", optional)
    return source.db.execute(
        f"SELECT {columns} FROM {table} n WHERE n.GameID = ? AND n.RaceID = ?",
        (game_id, race_id),
    )


def dimension(source, table, key, fields):
    if not source.supports(table, key):
        return {}
    selected = source.optional_columns(table, "n", fields)
    return {row[key]: row for row in source.db.execute(f"SELECT n.{key}, {selected} FROM {table} n")}


def text(row, column):
    return (clean_text(row[column]) or None) if row is not None else None


def flag(value):
    return None if value is None else value != 0


def shipping_affiliation(value):
    line = finite_number(value)
    return line > 0 if line is not None else None


def known_location(system_id, systems):
    system = systems.get(system_id)
    return {"systemId": system_id if system else None, "systemName": system["name"] if system else None}


def rank_and_officers(source, game_id, race_id):
    ranks = {row["RankID"]: row for row in owned_rows(
        source, "FCT_Ranks", "RankID", "RankName RankAbbrev Priority RankType", game_id, race_id,
    )}
    naval_ranks = {row["Priority"]: row for row in ranks.values() if row["RankType"] == 0}
    officers = {}
    directory_available = source.supports("FCT_Commander", "CommanderType")
    rows = owned_rows(
        source, "FCT_Commander", "CommanderID CommandType CommandID Name",
        "RankID Seniority Deceased RetireStatus", game_id, race_id,
    )
    for row in rows:
        if row["CommandType"] not in (1, 12) or row["Deceased"] or row["RetireStatus"]:
            continue
        name = text(row, "Name")
        if not name:
            continue
        rank = ranks.get(row["RankID"])
        priority = finite_number(rank["Priority"]) if rank else None
        seniority = finite_number(row["Seniority"])
        # Aurora selects the fleet commander from ship captains by rank priority, then seniority.
        seniority_key = (priority is None, priority, seniority is None, seniority, row["CommanderID"])
        post = (row["CommandType"], row["CommandID"])
        commander_id = row["CommanderID"]
        officer = {
            "commanderName": name, "commanderRankName": text(rank, "RankName"),
            "commanderRankAbbreviation": text(rank, "RankAbbrev"),
            "commanderId": commander_id if directory_available and type(commander_id) is int and 0 < commander_id <= 2**53 - 1 else None,
        }
        if post not in officers or officers[post][0] > seniority_key:
            officers[post] = (seniority_key, officer)
    return naval_ranks, officers


def officer_fields(officer):
    if officer is None:
        return {"commanderName": None, "commanderRankName": None, "commanderRankAbbreviation": None, "commanderId": None}
    return officer[1]


def break_parent_cycles(entries, parent_key):
    visited = set()
    for key in entries:
        path = set()
        parent = key
        while parent in entries and parent not in visited:
            if parent in path:
                entries[parent][parent_key] = None
                break
            path.add(parent)
            parent = entries[parent][parent_key]
        visited.update(path)


class NavalImport:
    def __init__(self, source, game_id, race_id, systems, bodies):
        self.source = source
        self.game_id = game_id
        self.race_id = race_id
        self.systems = systems
        self.bodies = bodies
        self.coverage = COVERAGE.copy()
        self.naval_ranks, self.officers = rank_and_officers(source, game_id, race_id)

    def owned(self, table, required, optional="", coverage_key=None):
        if coverage_key:
            self.coverage[coverage_key] = self.source.supports(table, f"GameID RaceID {required}")
        return owned_rows(self.source, table, required, optional, self.game_id, self.race_id)

    def commands(self, populations, fleets, ships):
        types = dimension(self.source, "DIM_NavalAdminCommandType", "CommandTypeID", "Description Abbrev")
        bonuses = dimension(self.source, "DIM_CommanderBonusType", "BonusID", "Description")
        commands = {}
        rows = self.owned(
            ADMIN, "NavalAdminCommandID ParentAdminCommandID AdminCommandName",
            "PopulationID ShipID AdminCommandTypeID MinimumRankPriority CommandPriority AutoAssign BonusOne BonusTwo BonusThree",
            "commands",
        )
        for row in rows:
            command_id = row["NavalAdminCommandID"]
            command_type = types.get(row["AdminCommandTypeID"])
            rank = self.naval_ranks.get(row["MinimumRankPriority"])
            position = populations.get(row["PopulationID"])
            hq_ship = ships.get(row["ShipID"])
            if hq_ship:
                location = hq_ship["name"]
                system_id = fleets[hq_ship["rootFleetId"]]["systemId"]
            else:
                location = text(position, "PopName")
                system_id = position["SystemID"] if position else None
            commands[command_id] = {
                "commandId": command_id, "parentCommandId": row["ParentAdminCommandID"] or None,
                "name": text(row, "AdminCommandName") or f"Command #{command_id}",
                "commandType": text(command_type, "Description"), "commandAbbreviation": text(command_type, "Abbrev"),
                "locationName": location, **known_location(system_id, self.systems),
                "rankName": text(rank, "RankName"), "rankAbbreviation": text(rank, "RankAbbrev"),
                **officer_fields(self.officers.get((12, command_id))),
                "commandPriority": finite_number(row["CommandPriority"]), "autoAssign": flag(row["AutoAssign"]),
                "assignmentBonuses": [label for column in ("BonusOne", "BonusTwo", "BonusThree")
                                      if row[column] and (label := text(bonuses.get(row[column]), "Description"))],
            }
        for command in commands.values():
            if command["parentCommandId"] not in commands:
                command["parentCommandId"] = None
        break_parent_cycles(commands, "parentCommandId")
        return commands

    def fleets(self, populations):
        fleets = {}
        formations = {}
        self.coverage["formationOrders"] = self.source.supports(FLEET, "AnchorFleetID")
        self.coverage["subfleetFormationOrders"] = self.source.supports(SUBFLEET, "AnchorFleetID")
        rows = self.owned(
            FLEET, "FleetID FleetName ParentCommandID SystemID",
            f"Speed AssignedPopulationID OrbitBodyID TFTraining CycleMoves IgnoreStanding IgnoreConditional ShippingLine {FORMATION_FIELDS}",
            "fleets",
        )
        for row in rows:
            fleet_id = f"fleet:{row['FleetID']}"
            position = populations.get(row["AssignedPopulationID"])
            body = self.bodies.get(row["OrbitBodyID"])
            location = text(position, "PopName") if position and position["SystemID"] == row["SystemID"] else None
            if not location and body and body["systemId"] == row["SystemID"]:
                location = body["name"]
            fleets[fleet_id] = {
                "fleetId": fleet_id, "fleetKind": "fleet", "parentFleetId": None, "rootFleetId": fleet_id,
                "commandId": row["ParentCommandID"] or None,
                "name": text(row, "FleetName") or f"Fleet #{row['FleetID']}",
                "locationName": location, **known_location(row["SystemID"], self.systems),
                "speedKmS": finite_number(row["Speed"]), "training": flag(row["TFTraining"]),
                "cycleMoves": flag(row["CycleMoves"]), "ignoreStandingOrders": flag(row["IgnoreStanding"]),
                "ignoreConditionalOrders": flag(row["IgnoreConditional"]),
                "civilianShipping": shipping_affiliation(row["ShippingLine"]),
                "shippingLineId": row["ShippingLine"] if shipping_affiliation(row["ShippingLine"]) else None,
            }
            formations[fleet_id] = row

        rows = self.owned(
            SUBFLEET, "SubFleetID ParentFleetID ParentSubFleetID SubFleetName", FORMATION_FIELDS, "subfleets",
        )
        for row in rows:
            parent = fleets.get(f"fleet:{row['ParentFleetID']}")
            if parent is None:
                continue
            fleet_id = f"subfleet:{row['SubFleetID']}"
            fleets[fleet_id] = parent | {
                "fleetId": fleet_id, "fleetKind": "subfleet",
                "parentFleetId": f"subfleet:{row['ParentSubFleetID']}" if row["ParentSubFleetID"] else parent["fleetId"],
                "name": text(row, "SubFleetName") or f"Subfleet #{row['SubFleetID']}",
            }
            formations[fleet_id] = row
        for fleet in fleets.values():
            if fleet["fleetKind"] != "subfleet":
                continue
            parent = fleets.get(fleet["parentFleetId"])
            if parent is None or parent["rootFleetId"] != fleet["rootFleetId"]:
                fleet["parentFleetId"] = fleet["rootFleetId"]
        break_parent_cycles(fleets, "parentFleetId")
        for fleet in fleets.values():
            if fleet["fleetKind"] == "subfleet" and fleet["parentFleetId"] is None:
                fleet["parentFleetId"] = fleet["rootFleetId"]
        return fleets, formations

    def ships(self, fleets):
        classes = {row["ShipClassID"]: row for row in self.owned(
            "FCT_ShipClass", "ShipClassID ClassName", "FuelCapacity MaintSupplies CargoCapacity Cost Commercial HullDescriptionID",
        )}
        hulls = dimension(self.source, "FCT_HullDescription", "HullDescriptionID", "Description HullAbbr")
        ships, roster = {}, defaultdict(list)
        rows = self.owned(
            SHIP, "ShipID FleetID ShipName",
            "SubFleetID ShipClassID Destroyed Fuel CurrentMaintSupplies CurrentCrew ShippingLineID", "roster",
        )
        for row in rows:
            root_id = f"fleet:{row['FleetID']}"
            if root_id not in fleets or row["Destroyed"]:
                continue
            ship_id = row["ShipID"]
            ship_class = classes.get(row["ShipClassID"])
            hull = hulls.get(ship_class["HullDescriptionID"]) if ship_class else None
            officer = self.officers.get((1, ship_id))
            ship = {
                "shipId": ship_id, "name": text(row, "ShipName") or f"Ship #{ship_id}",
                "classId": row["ShipClassID"] or None,
                "className": text(ship_class, "ClassName"), **officer_fields(officer),
                "commercial": flag(ship_class["Commercial"]) if ship_class else None,
                "hullType": text(hull, "Description"),
                "civilianShipping": shipping_affiliation(row["ShippingLineID"]),
                "shippingLineId": row["ShippingLineID"] if shipping_affiliation(row["ShippingLineID"]) else None,
            }
            ships[ship_id] = ship | {"rootFleetId": root_id}
            values = dict(row)
            if ship_class:
                values.update(dict(ship_class))
            stats = {target: finite_number(values.get(column)) for target, column in SHIP_SUMS.items()}
            targets = [root_id]
            subfleet_id = f"subfleet:{row['SubFleetID']}"
            if subfleet_id in fleets and fleets[subfleet_id]["rootFleetId"] == root_id:
                targets.append(subfleet_id)
            for target in targets:
                roster[target].append((ship, stats, officer))
        return ships, roster

    def resolve_shipping_affiliation(self, fleets, roster):
        lines = {}
        if self.source.supports("FCT_ShippingLines", "GameID EmpireID ShippingLineID LineName"):
            rows = self.source.db.execute(
                "SELECT ShippingLineID, LineName FROM FCT_ShippingLines WHERE GameID = ? AND EmpireID = ?",
                (self.game_id, self.race_id),
            )
            lines = {row["ShippingLineID"]: text(row, "LineName") for row in rows}
        for fleet_id, fleet in fleets.items():
            if fleet["fleetKind"] != "fleet" or fleet["civilianShipping"] is not None:
                continue
            affiliations = {ship["civilianShipping"] for ship, _stats, _officer in roster[fleet_id]}
            if affiliations == {True}:
                fleet["civilianShipping"] = True
                line_ids = {ship["shippingLineId"] for ship, _stats, _officer in roster[fleet_id]}
                if len(line_ids) == 1:
                    fleet["shippingLineId"] = line_ids.pop()
            elif False in affiliations:
                fleet["civilianShipping"] = False
        for fleet in fleets.values():
            root = fleets[fleet["rootFleetId"]]
            fleet["civilianShipping"] = root["civilianShipping"]
            fleet["shippingLineId"] = root["shippingLineId"]
            fleet["shippingLineName"] = lines.get(root["shippingLineId"])

    def summarize_members(self, members):
        captain = min((officer for _ship, _stats, officer in members if officer),
                      key=lambda officer: officer[0], default=None)
        summary = officer_fields(captain) | {"shipCount": len(members) if self.coverage["roster"] else None}
        totals = {}
        for field in SHIP_SUMS:
            values = [stats[field] for _ship, stats, _officer in members]
            totals[field] = finite_number(sum(values)) if values and all(value is not None for value in values) else None
        roster = sorted((ship for ship, _stats, _officer in members), key=lambda ship: (ship["name"].casefold(), ship["shipId"]))
        return summary, {"roster": roster, "totals": totals}

    def movement(self, fleets):
        actions = dimension(self.source, "DIM_MoveAction", "MoveActionID", "Description")
        groups = defaultdict(list)
        rows = self.owned(
            MOVEMENT, "MoveOrderID FleetID MoveOrder Description",
            "MoveActionID Arrived OrderDelayRemaining", "movementOrders",
        )
        for row in rows:
            key = f"fleet:{row['FleetID']}"
            if key not in fleets:
                continue
            description = text(row, "Description")
            action = text(actions.get(row["MoveActionID"]), "Description")
            destination = details = None
            if description and action and description != action:
                destination, found, details = description.rpartition(": " + action)
                if not found:
                    details = description
            groups[key].append({
                "orderId": row["MoveOrderID"], "sequence": finite_number(row["MoveOrder"]),
                "action": action or description or "Movement order", "destination": clean_text(destination) or None,
                "details": clean_text(details).lstrip(": -") or None, "description": description,
                "arrived": flag(row["Arrived"]), "remainingDelaySeconds": finite_number(row["OrderDelayRemaining"]),
            })
        for orders in groups.values():
            orders.sort(key=lambda order: (order["sequence"] is None, order["sequence"] or 0, order["orderId"]))
        return groups

    def standing(self, fleets):
        actions = dimension(self.source, "DIM_StandingOrders", "OrderID", "Description")
        conditions = dimension(self.source, "DIM_Condition", "ConditionID", "Description")
        groups = defaultdict(list)
        for table, order_field, key, conditional in (
            (STANDING, "StandingOrderID", "standingOrders", False),
            (CONDITIONAL, "ConditionalOrderID", "conditionalOrders", True),
        ):
            fields = f"GameID FleetID {order_field} Priority" + (" ConditionID" if conditional else "")
            self.coverage[key] = self.source.supports(table, fields)
            if not self.coverage[key] or not fleets:
                continue
            condition_fields = (
                ", o.ConditionID, " + self.source.optional_columns(table, "o", "CreateFWP") if conditional else ""
            )
            rows = self.source.db.execute(
                f"""SELECT o.FleetID, o.{order_field}, o.Priority{condition_fields}
                      FROM {table} o JOIN {FLEET} f ON f.GameID = o.GameID AND f.FleetID = o.FleetID
                     WHERE o.GameID = ? AND f.RaceID = ?""",
                (self.game_id, self.race_id),
            )
            for row in rows:
                fleet_id = f"fleet:{row['FleetID']}"
                order_id = row[order_field]
                if fleet_id not in fleets or not order_id:
                    continue
                condition = None
                if conditional:
                    condition_id = row["ConditionID"]
                    condition = text(conditions.get(condition_id), "Description") or f"Condition #{condition_id}"
                    if row["CreateFWP"]:
                        condition += " · Create fleet waypoint"
                groups[fleet_id].append({
                    "sequence": finite_number(row["Priority"]),
                    "action": text(actions.get(order_id), "Description") or f"Order #{order_id}",
                    "destination": None, "details": condition, "conditional": conditional,
                    "ignored": fleets[fleet_id]["ignoreConditionalOrders" if conditional else "ignoreStandingOrders"],
                })
        for orders in groups.values():
            orders.sort(key=lambda order: (order["conditional"], order["sequence"] is None,
                                           order["sequence"] or 0, order["action"].casefold()))
        return groups

    @staticmethod
    def formation(row, fleets):
        anchor_id = row["AnchorFleetID"]
        if not anchor_id:
            return []
        anchor = fleets.get(f"fleet:{anchor_id}")
        details = []
        distance = finite_number(row["AnchorFleetDistance"])
        bearing = finite_number(row["AnchorFleetBearingOffset"])
        if distance is not None:
            formatted = f"{distance:,.2f}".rstrip("0").rstrip(".")
            details.append(f"{formatted} km from anchor")
        if bearing is not None:
            details.append(f"Bearing offset {bearing:g}°")
        for key, label in (
            ("SpecificThreatID", "Specific threat selected"),
            ("GuardNearestKnownWarship", "Guard nearest known warship"),
            ("GuardNearestHostileContact", "Guard nearest hostile contact"),
            ("UseAnchorDestination", "Use anchor destination"),
        ):
            if row[key]:
                details.append(label)
        return [{"sequence": 1, "action": "Follow anchor fleet", "destination": anchor["name"] if anchor else None,
                 "details": " · ".join(details) or None}]

    def snapshot(self):
        populations = {row["PopulationID"]: row for row in self.owned("FCT_Population", "PopulationID PopName SystemID")}
        fleets, formations = self.fleets(populations)
        ships, roster = self.ships(fleets)
        self.resolve_shipping_affiliation(fleets, roster)
        self.coverage["civilianShipping"] = self.source.supports(FLEET, "ShippingLine") or self.source.supports(SHIP, "ShippingLineID")
        commands = self.commands(populations, fleets, ships)
        movement = self.movement(fleets)
        standing = self.standing(fleets)
        details = {}
        for fleet_id, fleet in fleets.items():
            if fleet["commandId"] not in commands:
                fleet["commandId"] = None
            root_id = fleet["rootFleetId"]
            members = roster[fleet_id]
            summary, detail = self.summarize_members(members)
            fleet.update(summary)
            formation_orders = self.formation(formations[fleet_id], fleets)
            formation_coverage = self.coverage["formationOrders" if fleet_id == root_id else "subfleetFormationOrders"]
            fleet.update({
                "movementOrderCount": len(movement[root_id]) if self.coverage["movementOrders"] else None,
                "standingOrderCount": len(standing[root_id]) if self.coverage["standingOrders"] or self.coverage["conditionalOrders"] else None,
                "formationOrderCount": len(formation_orders) if formation_coverage else None,
            })
            details[fleet_id] = detail | {"formationOrders": formation_orders}
            if fleet["civilianShipping"] is False:
                player_members = [member for member in members if member[0]["civilianShipping"] is not True]
                if len(player_members) != len(members):
                    player_summary, player_detail = self.summarize_members(player_members)
                    details[fleet_id]["playerView"] = {"summary": player_summary, **player_detail}
        return {
            "version": NAVAL_SNAPSHOT_VERSION, "coverage": self.coverage,
            "commands": sorted(commands.values(), key=lambda item: (item["name"].casefold(), item["commandId"])),
            "fleets": fleets, "details": details, "movementOrders": dict(movement), "standingOrders": dict(standing),
        }


def read_naval_snapshot(source, game_id, race_id, systems, bodies):
    return NavalImport(source, game_id, race_id, systems, bodies).snapshot()


def organisation(record, request):
    campaign = record["campaign"]
    snapshot = campaign.get("naval")
    show_civilian = record["settings"].get("naval", {}).get("showCivilianShipping", False)
    metadata = {"gameDate": campaign["gameDate"], "syncedAt": record["latestSummary"]["syncedAt"],
                "showCivilianShipping": show_civilian}
    if not snapshot or snapshot.get("version") != NAVAL_SNAPSHOT_VERSION:
        return metadata | {"status": "syncRequired", "commands": [], "fleets": [], "coverage": COVERAGE.copy()}
    coverage = snapshot["coverage"]
    if not (coverage["commands"] or coverage["fleets"]):
        return metadata | {"status": "unavailable", "commands": [], "fleets": [], "coverage": coverage}

    result = metadata | {"status": "ready", "coverage": coverage}
    fleets = snapshot["fleets"]
    details = snapshot["details"]
    if "fleetId" not in request:
        visible = []
        for key, fleet in fleets.items():
            if show_civilian or fleet["civilianShipping"] is False:
                player = details[key].get("playerView") if not show_civilian else None
                visible.append(fleet | player["summary"] if player else fleet)
        return result | {
            "commands": snapshot["commands"],
            "fleets": sorted(visible, key=lambda fleet: (fleet["name"].casefold(), fleet["fleetId"])),
            "hiddenCivilianFleetCount": 0 if show_civilian else sum(
                fleet["civilianShipping"] is True and fleet["fleetKind"] == "fleet" for fleet in fleets.values()
            ),
            "unclassifiedFleetCount": sum(
                fleet["civilianShipping"] is None and fleet["fleetKind"] == "fleet" for fleet in fleets.values()
            ),
        }

    fleet_id = request["fleetId"]
    fleet = fleets.get(fleet_id) if isinstance(fleet_id, str) else None
    if fleet is None or (not show_civilian and fleet["civilianShipping"] is not False):
        raise ArchiveError("selection_invalid", "The selected fleet is unavailable in the current naval view.")
    root_id = fleet["rootFleetId"]
    detail = details[fleet_id]
    player = detail.get("playerView") if not show_civilian else None
    if player:
        fleet = fleet | player["summary"]
        detail = detail | player
    result["coverage"] = coverage | {
        "standingOrders": coverage["standingOrders"] or coverage["conditionalOrders"],
        "formationOrders": coverage["formationOrders" if fleet_id == root_id else "subfleetFormationOrders"],
    }
    return result | {
        "fleet": fleet | detail["totals"], "roster": detail["roster"], "formationOrders": detail["formationOrders"],
        "movementOrders": snapshot["movementOrders"].get(root_id, []),
        "standingOrders": snapshot["standingOrders"].get(root_id, []),
        "movementAndStandingInherited": fleet_id != root_id,
    }
