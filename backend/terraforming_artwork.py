"""Illustrate calculated terraforming scenarios without turning projections into observations."""

from hashlib import sha256
import json
from typing import NamedTuple

from creative_choices import selected
import dossier
from event_reports import text
from source import ArchiveError


ARTWORK_TYPES = {
    "planned-landscape": ("Projected landscape", "a wide landscape of the projected final environment"),
    "matched-comparison": ("Before and after", "a two-panel comparison from the same viewpoint and scale, with the current world at left and the proposed scene at right"),
    "orbital-survey": ("Orbital survey", "a spacecraft-window or satellite photograph of the body from above, using the selected atmosphere and hydrosphere at planetary scale"),
    "terraforming-works": ("Terraforming works", "a site photograph of the selected terraforming operation or its proposed equivalent"),
    "water-survey": ("Hydrosphere survey", "a view from above showing the relationship of the local water or ice to surrounding land"),
    "ice-transition": ("Ice and thaw study", "a close environmental study showing the ice or water phase compatible with the selected conditions"),
    "atmosphere-study": ("Atmospheric study", "a scene at the limb or horizon with air depth and illumination suited to the selected conditions"),
    "surface-survey": ("Surface survey", "an eye-level field photograph showing local terrain and any conditions that govern field access"),
    "engineer-overlook": ("Engineer’s overlook", "an environmental portrait of an imagined planetary engineer looking over the planned work from appropriate shelter"),
    "commissioning": ("Commissioning scene", "an imagined scene at a changeover between terraforming orders, with project conditions expressed visually"),
}
STYLES = ARTWORK_TYPES
LEGACY_TYPES = {}

THEMES = {
    "as-modelled": ("As modelled", "Let the selected climate and terrain guide the details."),
    "working-frontier": ("Working frontier", "Use spare, practical construction and portable equipment on the scale of the proposed work."),
    "planetary-works": ("Planetary public works", "Use legible industrial structures and orderly access routes where the scenario calls for facilities."),
    "aether-engineering": ("Aether engineering", "Give any imagined terraforming equipment enclosed feedstock chambers and restrained Trans-Newtonian engineering details."),
    "glacial-frontier": ("Glacial frontier", "Emphasise the frozen terrain and hardy field equipment if ice is supported."),
    "desert-transformation": ("Desert transformation", "Use the relationship between exposed ground and documented or projected water to guide the scene."),
    "shoreline-survey": ("Shoreline survey", "Give a real boundary between land and water or ice the clearest visual emphasis where conditions support it."),
    "scientific-expedition": ("Scientific expedition", "Frame activity through portable scientific instruments or signals from a remote observatory."),
    "habitat-transition": ("Habitat transition", "Use the colony's projected environmental limits to guide the transition from sealed to open working areas."),
    "long-view": ("Long-term restoration", "Let waterlines, weathered terrain and the extent of the projected change carry the scene. Keep new vegetation speculative."),
    "orbital-support": ("Orbital support", "Emphasise the working relationship between the surface and any documented or explicitly proposed orbital project."),
    "settlement-ready": ("Settlement readiness", "Observe the threshold conditions for a working colony and show suitable shelter and environmental equipment."),
}


class ArtworkBrief(NamedTuple):
    prompt: str
    scenario: dict
    reference: dict | None
    inputs: tuple
    orbit: dict | None


def theme_value(value=None):
    return selected(THEMES, value, "terraforming artwork theme")


def has_scenario(record, request):
    scenario = request.get("scenario")
    return isinstance(scenario, dict) and scenario.get("bodyId") == request.get("targetId") and bool(
        (record["campaign"].get("terraforming") or {}).get("available"),
    )


def import_context(record, request, game_date):
    settings = {"terraformingGameDate": game_date}
    if has_scenario(record, request):
        from terraforming_plan import ORBIT_LABELS, approval, planned_facility_count

        scenario = request["scenario"]
        targets = approval(scenario)
        approved = {
            "bodyId": request["targetId"], "targetCost": targets["colonyCost"],
            "targetHydro": targets["hydroPercent"], "atmospherePreference": targets["preference"],
        }
        if "targetTemperatureC" in scenario:
            approved["targetTemperatureC"] = targets.get("temperatureC")
        if "orbitMode" in scenario:
            mode = targets["orbitMode"]
            approved["orbitMode"] = mode
            settings["terraformingOrbit"] = {"mode": mode, "label": ORBIT_LABELS[mode]}
        planned = planned_facility_count(scenario)
        if planned is not None:
            approved["plannedGroundFacilities"] = planned
            if scenario.get("operatingColonyId") is not None:
                colony_id = scenario["operatingColonyId"]
                colony = (record["campaign"]["terraforming"].get("colonies") or {}).get(str(colony_id))
                if type(colony_id) is not int or not colony or colony["bodyId"] != request["targetId"]:
                    raise ArchiveError("selection_invalid", "Select an operating colony on this body.")
                approved["operatingColonyId"] = colony_id
        settings["terraformingScenario"] = approved
    return settings


def state_summary(state):
    if not isinstance(state, dict):
        return None
    readings = {
        "temperatureC": state.get("temperatureC"), "pressureAtm": state.get("atmosphereAtm"),
        "surface water coverage (%)": state.get("hydroPercent"),
        "hydrosphere phase": state.get("hydrosphereType"),
        "colony cost": state.get("colonyCost"),
        "worst colony cost across the orbit": state.get("wholeOrbitColonyCost"),
    }
    gases = [
        {"name": text(row.get("name"), 40), "atm": row.get("partialPressureAtm"), "frozen out": row.get("frozenOut")}
        for row in sorted(state.get("gases") or [], key=lambda row: -(row.get("partialPressureAtm") or 0))[:6]
    ]
    return {key: value for key, value in readings.items() if value is not None} | {"gases": gases}


def body_reference(conn, record, body_id, *, include_inputs):
    _campaign, _body, _star, _system, identity, _ready = dossier.context(record, body_id)
    for item in dossier.asset_rows(conn, body_id, identity):
        if item["kind"] != "artwork":
            continue
        row = dossier.file_row(conn, identity, item["id"])
        payload = row["payload"]
        if sha256(payload).hexdigest() != row["sha256"]:
            continue
        try:
            _suffix, mime, _width, _height = dossier.verify_art(payload)
        except ArchiveError as exc:
            if exc.code != "file_format":
                raise
            continue
        details = json.loads(row["details"] or "{}")
        label = {"artworkId": row["id"], "title": text(details.get("title") or row["name"], 120)}
        return label, ((payload, mime),) if include_inputs else ()
    return None, ()


def prepared_brief(conn, record, request, style, theme, visual_direction, *, include_inputs=False):
    from terraforming import calculate, context

    if not has_scenario(record, request):
        raise ArchiveError("plan_unavailable", "Calculate a plan for this body before preparing its artwork.")
    body_id = request["targetId"]
    _campaign, body, system, star, _data = context(record, body_id)
    calculated = calculate(record, request["scenario"])
    plan = calculated["plan"]
    if plan.get("status") == "unavailable" or not isinstance(plan.get("projected"), dict):
        raise ArchiveError("plan_unavailable", "A forecast is needed to illustrate this terraforming plan.")
    reference, inputs = body_reference(conn, record, body_id, include_inputs=include_inputs)
    orbit = plan.get("orbit") or {}
    orbit_details = {key: orbit[key] for key in ("mode", "label", "selectedPosition", "distanceAu", "fractionFromPeriapsis")
                     if orbit.get(key) is not None}
    evidence = {
        "body": text(calculated.get("bodyName") or body.get("name"), 110),
        "system": text(system.get("name"), 110),
        "star": text((star or {}).get("name"), 110),
        "record date": text(calculated.get("gameDate"), 32),
        "body type": text(body.get("bodyType"), 65),
        "observed terrain": text(body.get("dominantTerrain"), 75),
        "gravity in Earth units": body.get("gravityEarth"),
        "current conditions": state_summary(plan.get("current")),
        "modelled future conditions": state_summary(plan["projected"]),
        "targets reached by this forecast": plan.get("reached") is True,
    }
    if orbit_details:
        evidence["orbital planning basis"] = orbit_details
    planned = (plan.get("capacity") or {}).get("plannedGroundFacilities")
    if planned is not None:
        evidence["proposed fully staffed ground terraforming facilities"] = planned
    directions = (
        f"{visual_direction}\n\nCreate {ARTWORK_TYPES[style][1]} for the fictional Aurora 4X Galactic Exploration Archive. "
        f"Visual theme: {THEMES[theme][0]}. {THEMES[theme][1]} "
        "Use the recorded world for terrain identity. Treat the proposed environment as a future scenario and "
        "all architectures, facilities, equipment and characters as artwork interpretations unless documented. "
        "Use physical lighting, climate and atmospheric depth compatible with the state being depicted. "
        "Water coverage can include ice. Use the projected phase or temperature to guide its appearance. "
        "Keep people inside suitable shelters or protective equipment where the modelled conditions require life support. "
        "An unmet target stays unmet. Keep any open landscapes and structures consistent with the body's actual geography. "
        "Create an original campaign image without legible text, labels, watermarks or logos."
    )
    if reference:
        directions += (" Match the body artwork reference's compatible terrain, geography and location. "
                       "Apply projected atmosphere and water changes to the future view.")
    prefix = directions + "\n\nReference data: "
    gas_lists = [reading["gases"] for reading in (evidence["current conditions"], evidence["modelled future conditions"])
                 if reading]
    payload = json.dumps(evidence, ensure_ascii=False)
    while len(prefix) + len(payload) > 3800 and any(gas_lists):
        for gases in gas_lists:
            if gases:
                gases.pop()
        payload = json.dumps(evidence, ensure_ascii=False)
    return ArtworkBrief(prefix + payload, calculated["scenario"], reference, inputs, orbit_details or None)
