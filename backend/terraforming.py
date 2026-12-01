"""Scope terraforming forecasts to the selected campaign and body."""

from exploration import ensure_visible
from source import ArchiveError


SCENARIO_FIELDS = ("targetCost", "targetHydro", "atmospherePreference", "installations", "orbitalModules")


def context(record, body_id):
    campaign = record["campaign"]
    body = ensure_visible(campaign["bodies"], body_id, "celestial body")
    system = ensure_visible(campaign["systems"], body["systemId"], "system")
    star = campaign.get("stars", {}).get(str(body.get("starId")))
    return campaign, body, system, star, campaign.get("terraforming") or {}


def choices(rows, id_field):
    return sorted(({id_field: row[id_field], "name": row.get("name") or f"#{row[id_field]}"} for row in rows),
                  key=lambda row: (row["name"].casefold(), row[id_field]))


def manifest(record, request):
    from dossier import preferences, provider_manifest
    from terraforming_story import manifest as creative_options

    campaign = record["campaign"]
    systems, stars, bodies = campaign["systems"], campaign.get("stars", {}), campaign["bodies"]
    data = campaign.get("terraforming") or {}
    body_id, system_id, star_id = (request.get(key) for key in ("bodyId", "systemId", "starId"))
    body = None
    if body_id is not None:
        _campaign, body, _system, _star, _data = context(record, body_id)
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
    bodies_here = [item for item in bodies.values()
                   if item["systemId"] == system_id and (star_id is None or item.get("starId") == star_id)]
    selection = None
    if body:
        species = data.get("species") or {}
        colonies = [item for item in (data.get("colonies") or {}).values() if item["bodyId"] == body_id]
        same_species = [item for item in colonies if item.get("speciesId") == species.get("speciesId")]
        active_orders = [item for item in colonies if item.get("gasId")]
        active = next(iter(active_orders), None)
        if active:
            gas_name = next((gas["name"] for gas in data.get("gases") or () if gas["gasId"] == active["gasId"]), None)
            active = {key: active.get(key) for key in ("action", "gasId", "targetAtm", "colonyId")} | {"gas": gas_name}
        selection = {key: body.get(key) for key in ("bodyId", "name", "systemId", "starId", "hydrospherePercent",
                                                    "gravityEarth", "surfaceTemperatureC", "atmospherePressureAtm")}
        selection |= {"installations": total_known(colonies, "groundUnits"),
                      "orbitalModules": total_known(colonies, "orbitalUnits"),
                      "activeOrder": active, "speciesName": species.get("name"),
                      "colonyCost": next((colony["colonyCost"] for colony in same_species
                                          if colony.get("colonyCost") is not None), None)}
    return {
        "systems": choices((item for item in systems.values() if item["systemId"] in visible_systems), "systemId"),
        "stars": choices(stars_here, "starId"), "bodies": choices(bodies_here, "bodyId"),
        "systemId": system_id, "starId": star_id, "body": selection,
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
