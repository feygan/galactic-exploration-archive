"""Reconstruct a colony's resident ark passengers from an Aurora save."""

from collections import defaultdict

from source import finite_number


def orbital_population_by_colony(source, game_id, race_id, colonies, campaign):
    """Return millions, or None where an occupied fleet cannot be attributed reliably."""
    requirements = {
        "FCT_ShipCargo": "GameID ShipID CargoTypeID SpeciesID Amount",
        "FCT_Species": "GameID SpeciesID",
        "FCT_Ship": "GameID RaceID ShipID ShipClassID FleetID Destroyed",
        "FCT_Fleet": "GameID RaceID FleetID SystemID AssignedPopulationID CivilianFunction Xcor Ycor",
        "FCT_MoveOrders": "GameID FleetID",
        "FCT_ClassComponent": "GameID ClassID ComponentID NumComponent",
        "FCT_ShipDesignComponents": "GameID SDComponentID ComponentTypeID SpecialFunction ComponentValue",
        "FCT_DamagedComponent": "GameID ShipID ComponentID Number",
    }
    if not all(source.supports(table, fields) for table, fields in requirements.items()):
        return {row["PopulationID"]: None for row in colonies}

    # Some earlier schemas omit the cached ArkShip flag. The fitted ark berths
    # below identify the same capability in that case.
    ark_flag = ""
    if source.supports("FCT_ShipClass", "GameID ShipClassID ArkShip"):
        ark_flag = """AND EXISTS (SELECT 1 FROM FCT_ShipClass sc WHERE sc.GameID = s.GameID
                            AND sc.ShipClassID = s.ShipClassID AND sc.ArkShip = 1)"""

    # Resolve the active game's component definition before considering the
    # shared default. Count colonist cargo and damage separately so multiple
    # fittings or species on board cannot multiply the passenger count.
    fleets = source.db.execute(f"""
        WITH residents AS (
            SELECT c.ShipID, SUM(c.Amount) AS people FROM FCT_ShipCargo c
            WHERE c.GameID = :game AND c.CargoTypeID = 1 AND c.Amount > 0
              AND EXISTS (SELECT 1 FROM FCT_Species sp WHERE sp.GameID = c.GameID AND sp.SpeciesID = c.SpeciesID)
            GROUP BY c.ShipID
        ), ark_modules AS (
            SELECT cc.ClassID, cc.ComponentID, cc.NumComponent, d.ComponentValue
            FROM FCT_ClassComponent cc JOIN FCT_ShipDesignComponents d ON d.SDComponentID = cc.ComponentID
            WHERE cc.GameID = :game AND d.GameID IN (0, :game) AND d.ComponentTypeID = 17 AND d.SpecialFunction = 7
              AND (d.GameID = :game OR NOT EXISTS (SELECT 1 FROM FCT_ShipDesignComponents custom
                  WHERE custom.SDComponentID = d.SDComponentID AND custom.GameID = :game))
        ), occupied_arks AS (
            SELECT s.ShipID, s.FleetID, MIN(r.people, SUM(a.ComponentValue *
                MAX(0, CAST(a.NumComponent AS INTEGER) - COALESCE(damage.Number, 0)))) AS people
            FROM residents r JOIN FCT_Ship s ON s.ShipID = r.ShipID AND s.GameID = :game
            JOIN ark_modules a ON a.ClassID = s.ShipClassID
            LEFT JOIN FCT_DamagedComponent damage ON damage.GameID = s.GameID
                AND damage.ShipID = s.ShipID AND damage.ComponentID = a.ComponentID
            WHERE s.RaceID = :race AND s.Destroyed = 0 {ark_flag}
            GROUP BY s.ShipID, s.FleetID, r.people
        )
        SELECT f.SystemID, f.AssignedPopulationID, f.Xcor, f.Ycor,
            CAST(SUM(a.people) AS INTEGER) AS residents
        FROM occupied_arks a JOIN FCT_Fleet f ON f.FleetID = a.FleetID
        WHERE f.GameID = :game AND f.RaceID = :race AND f.CivilianFunction = 0
          AND NOT EXISTS (SELECT 1 FROM FCT_MoveOrders m WHERE m.GameID = f.GameID AND m.FleetID = f.FleetID)
        GROUP BY f.FleetID, f.SystemID, f.AssignedPopulationID, f.Xcor, f.Ycor
        HAVING residents > 0
    """, {"game": game_id, "race": race_id})

    result = {}
    positions = defaultdict(list)
    for row in colonies:
        identity = row["PopulationID"]
        result[identity] = 0
        body = campaign["bodies"].get(str(row["SystemBodyID"]), {})
        positions[row["SystemID"]].append((identity, finite_number(body.get("xKm")), finite_number(body.get("yKm"))))

    for fleet in fleets:
        # Coordinates are local to a star system. If the save has lost
        # the system or an axis, never infer zero for a possible match.
        system = fleet["SystemID"]
        locations = positions[system] if system else (site for group in positions.values() for site in group)
        x, y = finite_number(fleet["Xcor"]), finite_number(fleet["Ycor"])
        candidates, unknown = [], set()
        for identity, bx, by in locations:
            dx = abs(x - bx) if None not in (x, bx) else None
            dy = abs(y - by) if None not in (y, by) else None
            if (dx is not None and dx >= 1) or (dy is not None and dy >= 1):
                continue
            if not system or dx is None or dy is None:
                unknown.add(identity)
            else:
                candidates.append(identity)
        assigned = fleet["AssignedPopulationID"]
        if assigned in candidates:
            recipient = assigned
        elif len(candidates) == 1 and not unknown:
            recipient = candidates[0]
        else:
            # An unassigned fleet beside multiple population records is
            # claimed by whichever one Aurora processes first.
            for identity in set(candidates) | unknown:
                result[identity] = None
            continue
        if result[recipient] is not None:
            result[recipient] += fleet["residents"] / 1_000_000
    return result
