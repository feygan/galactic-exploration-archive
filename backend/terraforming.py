"""Scope terraforming forecasts to the selected campaign and body."""

from exploration import ensure_visible
from source import ArchiveError, finite_number


SCENARIO_FIELDS = (
    "targetCost", "targetHydro", "targetTemperatureC", "orbitMode", "atmospherePreference", "installations", "orbitalModules",
    "loreEnabled", "constructionTurnDays", "operatingColonyId", "plannedGroundFacilities",
)


def context(record, body_id):
    campaign = record["campaign"]
    body = ensure_visible(campaign["bodies"], body_id, "celestial body")
    system = ensure_visible(campaign["systems"], body["systemId"], "system")
    star = campaign.get("stars", {}).get(str(body.get("starId")))
    orbit = body.get("orbitalTemperatureContext")
    if body.get("bodyClass") == 2:
        parent = campaign["bodies"].get(str(body.get("parentBodyId")), {})
        period_hours = finite_number(parent.get("orbitalPeriodHours"))
        if period_hours is not None and period_hours > 0:
            body = body | {"parentOrbitalPeriodHours": period_hours}
            if orbit and orbit.get("periodYears") is None:
                body["orbitalTemperatureContext"] = orbit | {"periodYears": period_hours / 8760}
    return campaign, body, system, star, campaign.get("terraforming") or {}


def choices(rows, id_field):
    return sorted(({id_field: row[id_field], "name": row.get("name") or f"#{row[id_field]}"} for row in rows),
                  key=lambda row: (row["name"].casefold(), row[id_field]))


def picker_body(body, bodies):
    """Recover a moon's stellar host from its parent, including in existing snapshots."""
    if body.get("bodyClass") == 2 and body.get("starId") is None:
        parent = bodies.get(str(body.get("parentBodyId")))
        if parent and parent.get("bodyClass") == 1 and parent["systemId"] == body["systemId"]:
            return body | {"starId": parent.get("starId")}
    return body


def system_layout(rows, stars):
    """Walk each star's numbered planets and moons, then the system's minor bodies."""
    rows = list(rows)
    planets = {body["bodyId"]: body for body in rows if body.get("bodyClass") == 1}
    numbered_planets = {}
    for planet in planets.values():
        if planet.get("planetNumber"):
            key = (planet.get("starId"), planet["planetNumber"])
            # Incomplete saves can lack a ParentBodyID. Only infer an unambiguous parent.
            numbered_planets[key] = planet if key not in numbered_planets else None

    moons = {}
    roots = []
    for body in rows:
        if body.get("bodyClass") == 2:
            parent = planets.get(body.get("parentBodyId")) or numbered_planets.get(
                (body.get("starId"), body.get("planetNumber")))
            if parent is not None:
                moons.setdefault(parent["bodyId"], []).append(body)
                continue
        roots.append(body)

    def position(body):
        orbit = finite_number(body.get("orbitNumber"))
        planet = finite_number(body.get("planetNumber"))
        if body.get("bodyClass") == 1 and planet is not None and planet > 0:
            orbit = planet
        distance = finite_number(body.get("orbitalDistance"))
        return (orbit if orbit is not None and orbit > 0 else float("inf"),
                distance if distance is not None and distance > 0 else float("inf"), body["bodyId"])

    def root_position(body):
        star_id = body.get("starId")
        component = stars.get(str(star_id), {}).get("componentNumber")
        body_class = body.get("bodyClass")
        return ({3: 1, 5: 2}.get(body_class, 0), component or float("inf"),
                star_id if star_id is not None else float("inf"), body_class != 1, position(body))

    for body in sorted(roots, key=root_position):
        yield body
        yield from sorted(moons.get(body["bodyId"], ()), key=position)


def body_choices(rows, data):
    from terraforming_plan import body_colony_cost

    species_id = (data.get("species") or {}).get("speciesId")
    saved_costs = {}
    colonised_bodies = set()
    for colony in (data.get("colonies") or {}).values():
        colonised_bodies.add(colony.get("bodyId"))
        if species_id is not None and colony.get("speciesId") == species_id:
            saved_cost = finite_number(colony.get("colonyCost"))
            if saved_cost is not None:
                saved_costs.setdefault(colony.get("bodyId"), saved_cost)

    entries = []
    for row in rows:
        body_id = row["bodyId"]
        entry = {"bodyId": body_id, "name": row.get("name") or f"#{body_id}", "colonyCost": None}
        saved_cost = saved_costs.get(body_id)
        estimate = body_colony_cost(row, data, has_colony=body_id in colonised_bodies)
        current_cost = estimate["colonyCost"]
        entry.update(terraformable=estimate["terraformable"], terraformingReason=estimate["terraformingReason"],
                     colonyCostSuffix=estimate["colonyCostSuffix"])
        if saved_cost is not None and saved_cost >= 0:
            entry["recordedColonyCost"] = saved_cost
        if estimate["colonisable"] is False or (estimate["colonisable"] is None and saved_cost is not None and saved_cost < 0):
            reason = estimate["limitingFactor"] if estimate["colonisable"] is False else None
            entry.update(colonyCostStatus="not-colonisable", colonyCostSuffix=None,
                         colonyCostReason=reason or "Aurora marks this body as uninhabitable.")
        elif current_cost is not None:
            entry.update(colonyCost=current_cost, colonyCostStatus="known" if saved_cost == current_cost else "estimated")
        elif "recordedColonyCost" in entry:
            entry.update(colonyCost=saved_cost, colonyCostStatus="known")
        else:
            entry["colonyCostStatus"] = "unavailable"
        entries.append(entry)

    return entries


def manifest(record, request):
    from dossier import preferences, provider_manifest
    from terraforming_data import DATA_VERSION
    from terraforming_plan import capacity
    from terraforming_story import manifest as creative_options

    campaign = record["campaign"]
    systems, stars, bodies = campaign["systems"], campaign.get("stars", {}), campaign["bodies"]
    data = campaign.get("terraforming") or {}
    body_id, system_id, star_id = (request.get(key) for key in ("bodyId", "systemId", "starId"))
    body = None
    if body_id is not None:
        _campaign, body, _system, _star, _data = context(record, body_id)
        body = picker_body(body, bodies)
        if ((system_id is not None and system_id != body["systemId"]) or
                (star_id is not None and star_id != body.get("starId"))):
            raise ArchiveError("selection_invalid", "Select a body in the chosen system and star.")
        system_id, star_id = body["systemId"], body.get("starId")
    if star_id is not None:
        star = ensure_visible(stars, star_id, "star")
        if system_id is not None and system_id != star["systemId"]:
            raise ArchiveError("selection_invalid", "Select a star in the chosen system.")
        system_id = star["systemId"]
    if system_id is not None:
        ensure_visible(systems, system_id, "system")
    visible_systems = {item["systemId"] for item in bodies.values()}
    stars_here = [item for item in stars.values() if item["systemId"] == system_id]
    system_bodies = (picker_body(body, bodies) for body in bodies.values() if body["systemId"] == system_id)
    visible_bodies = (body for body in system_bodies if star_id is None or body.get("starId") == star_id)
    bodies_here = body_choices(system_layout(visible_bodies, stars), data)
    selection = None
    capacity_evidence = None
    if body:
        species = data.get("species") or {}
        capacity_evidence = capacity(body, data, {})
        colonies = capacity_evidence["colonies"]
        choice = next(item for item in bodies_here if item["bodyId"] == body_id)
        selection = choice | {key: body.get(key) for key in ("systemId", "starId", "hydrospherePercent", "gravityEarth",
                                                            "surfaceTemperatureC", "atmospherePressureAtm")}
        selection |= {"installations": total_known(colonies, "groundUnits"),
                      "orbitalModules": total_known(colonies, "orbitalUnits"),
                      "activeOrder": next(iter(capacity_evidence["orders"]), None), "speciesName": species.get("name"),
                      "capacitySyncRequired": bool(data) and data.get("version") != DATA_VERSION}
    return {
        "systems": choices((item for item in systems.values() if item["systemId"] in visible_systems), "systemId"),
        "stars": choices(stars_here, "starId"), "bodies": bodies_here,
        "systemId": system_id, "starId": star_id, "body": selection, "capacity": capacity_evidence,
        "gameDate": campaign.get("gameDate"), "syncRequired": not campaign.get("terraforming"),
        "creative": creative_options() | {"providers": provider_manifest(preferences(record["settings"]))},
    }


def total_known(colonies, key):
    values = [colony.get(key) for colony in colonies]
    return sum(values) if all(value is not None for value in values) else None


def calculate(record, request):
    from terraforming_plan import plan

    body_id = request.get("bodyId")
    campaign, body, _system, _star, data = context(record, body_id)
    scenario = {"bodyId": body_id} | {key: request[key] for key in SCENARIO_FIELDS if key in request}
    result = plan(body, data, scenario)
    return {"bodyId": body_id, "bodyName": body.get("name"), "gameDate": campaign.get("gameDate"),
            "speciesName": (data.get("species") or {}).get("name"), "scenario": scenario, "plan": result}
