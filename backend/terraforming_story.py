"""Describe a verified terraforming forecast in an optional campaign report."""

import json
import re

from ai_provider import AIProviderError, _model_id, _text_response
from creative_choices import options, report_options, report_selection, selected
from event_reports import text
from source import ArchiveError, finite_number
from survey_report import section


REPORT_TYPE = "Planetary Engineering Report"
THEMES = {
    "atmospheric-design": ("Atmospheric design", "Follow the work of replacing and mixing the atmosphere."),
    "water-and-climate": ("Water and climate", "Give the movement of water and changes of phase a sense of place."),
    "settlement-readiness": ("Settlement readiness", "Explore what the forecast means for the first day of open-air work."),
    "native-atmosphere": ("Native atmosphere", "Treat the inherited atmosphere as a feature worth understanding and preserving where possible."),
    "orbital-operations": ("Orbital operations", "Focus on the coordination of surface instruments and orbital work."),
}
STYLES = {
    "engineering-brief": ("Engineering brief", "Write as a practical recommendation for the project authority."),
    "scientific-memorandum": ("Scientific memorandum", "Describe a testable interpretation and what would warrant a change of plan."),
    "field-dispatch": ("Field dispatch", "Write from the perspective of an observer following the project on the ground or from orbit."),
    "commissioning-review": ("Commissioning review", "Write for the people who will accept the work and assume responsibility for the site."),
}
VOICES = {
    "planetary-engineer": ("Planetary engineer", "Use the first-person voice of a planetary engineer accountable for the work and its handover."),
    "scientist": ("Planetary scientist", "Use the first-person voice of a planetary scientist responsible for observations and interpretation."),
}
STORY_PARTS = ("recommendation", "sequence", "handover")
STORY_HEADINGS = {
    "engineering-brief": ("Recommendation from the project office", "Sequence and control", "Handover recommendation"),
    "scientific-memorandum": ("Memo from the survey team", "Proposed observations", "Assessment at handover"),
    "field-dispatch": ("From the survey station", "Following the change", "The last watch"),
    "commissioning-review": ("Basis for acceptance", "Commissioning sequence", "Decision for the receiving team"),
}
STATE_FIELDS = {
    "colonyCost": ("Colony cost", ""),
    "wholeOrbitColonyCost": ("Worst colony cost across the orbit", ""),
    "hydroPercent": ("Water coverage", "%"),
    "temperatureC": ("Surface temperature", "°C"),
    "atmosphereAtm": ("Atmospheric pressure", "atm"),
    "populationCapacityMillions": ("Planetary population capacity", "million"),
    "supportedPopulationMillions": ("Population supported by infrastructure", "million"),
}
THEME_COPY = {
    "atmospheric-design": (
        "I would fly the first survey along the edge of the release plume. Aether-fed works can deliver the specified gas to the "
        "distribution heads with impressive precision. From our observation deck, it is the boundary between the old and new air "
        "that matters. The sounding crews will use that boundary to find places where the blend settles slowly and where a "
        "local reading needs to be checked against the planetary average.",
        "We should make room in the final watch for a pair of flights through the same column, one on either side of the dawn line. "
        "If the trace returns differ, I want the distribution crew to keep its sampling programme going until we can account for "
        "both readings. A modelled pressure sets the course of the work. It will be the survey watch that tells us whether the "
        "air has reached the places we care about.",
    ),
    "water-and-climate": (
        "I would mark today's shoreline or ice limit on the survey mosaic before the first release. A line of proposed gravimetric "
        "receivers could follow weight settling out of the air long after the release heads have moved to their next assignment. Reading "
        "those instruments alongside the orbital map would show how much of our work is still in the sky and how much the "
        "surface has already taken up.",
        "The hydrosphere will have its own acceptance watch. A cloud bank or a bright margin on an ice sheet can look decisive from "
        "orbit. I would want a second pass after the next change in illumination, when we can compare the outline of the basins "
        "against the earlier mosaic. The settlement office can plan surveys of its proposed coastal sites using that sequence "
        "of observations.",
    ),
    "settlement-readiness": (
        "I would have the settlement office keep a chart of its preferred sites alongside the flight crew's survey map. The first "
        "decision about outdoor work concerns specific places and people. Local pressure beacons on a future access route would "
        "give the receiving crews a way to check the conditions they actually meet. I recommend that the commissioning crews "
        "place those beacons as they survey each proposed access route.",
        "A community can plan around a population forecast before it can move anyone. I would have the receiving team walk through "
        "the sequence with its habitat managers and publish the points at which a new round of measurements is due. That gives "
        "the people fitting out shelter and utilities a shared timetable and a clear explanation if a later step has to wait.",
    ),
    "native-atmosphere": (
        "I recommend a set of sealed reference samples before works begin. I propose long-baseline Aether spectrometers using "
        "the native gas signatures as a map of where the original atmosphere persists. Any compatible gas we retain gives those "
        "surveyors a candidate tracer. The proposal would use the observed blend to tell the story of this particular world's "
        "conversion, one pass of the spectrometer at a time.",
        "I would keep the first reference canisters on the handover manifest. The original atmosphere will be a useful comparison "
        "for later surveys, particularly if the pressure pattern changes again as the planet moves in its orbit. Those samples "
        "would let a later field party compare what it finds with the same archive that informed the engineering route.",
    ),
    "orbital-operations": (
        "I would have the project office schedule the next relay pass before the distribution heads change gas. I propose an "
        "Aether-phase reference beacon to travel with the orbital watch and a ground receiver to log the arrival of each "
        "release front. The two records would give later shifts a common point of comparison if a local sounding ran ahead of "
        "the rest of the planet.",
        "At handover I would ask the orbital watch to leave a clean set of dated sounding tracks for the next crew. A weather pass "
        "on either side of local dawn can catch a reading that differs from the daily mean. Keeping those tracks with the field "
        "notes gives the receiving officer a place to start if a seasonal change sends the survey teams out again.",
    ),
}


def manifest():
    return report_options(THEMES, STYLES) | {"voices": options(VOICES), "defaultVoice": next(iter(VOICES))}


def creative_settings(request):
    selection = report_selection(request, THEMES, STYLES)
    voice = selected(VOICES, request.get("voice"), "report voice")
    label, direction = VOICES[voice]
    return selection | {"voice": voice, "voiceLabel": label, "voiceDirection": direction}


def reading(value, unit="", precision=3):
    if finite_number(value) is None or isinstance(value, bool):
        return "unavailable"
    number = f"{value:,.{precision}f}"
    if "." in number:
        number = number.rstrip("0").rstrip(".")
    if value and number in ("0", "-0"):
        number = f"{value:.4g}"
    return f"{number} {unit}" if unit else number


def state_lines(state):
    lines = [f"{label} — {reading(state[key], unit)}" for key, (label, unit) in STATE_FIELDS.items()
             if state.get(key) is not None]
    point_temperature = state.get("pointTemperatureC")
    if point_temperature is not None and point_temperature != state.get("temperatureC"):
        lines.append(f"Temperature at the orbital reference point - {reading(point_temperature, '°C')}")
    if factor := text(state.get("limitingFactor"), 140):
        lines.append(f"Colony cost limiting factor — {factor}")
    if (orbital_factor := text(state.get("wholeOrbitLimitingFactor"), 140)) and orbital_factor != factor:
        lines.append(f"Whole-orbit limiting factor - {orbital_factor}")
    for gas in state.get("gases") or ():
        name = text(gas.get("name"), 100)
        if name and gas.get("partialPressureAtm") is not None:
            phase = " (frozen out)" if gas.get("frozenOut") else ""
            lines.append(f"{name} — {reading(gas['partialPressureAtm'], 'atm', 8)}{phase}")
    return lines


def action_label(step):
    action = step.get("action")
    gas = text(step.get("gas"), 100) or "the selected gas"
    if action == "wait":
        return "Allow the atmosphere and surface water to settle"
    return f"{'Add' if action == 'add' else 'Remove'} {gas}"


def step_line(index, step, mode=None):
    order = [action_label(step)]
    if (target_atm := step.get("targetAtm")) is not None and step.get("action") != "wait":
        limit = " (no automatic stop)" if target_atm == 0 else ""
        order.append(f"Maximum Atm {reading(target_atm, 'atm', 8)}{limit}")
    water_mode = step.get("waterOrderMode")
    if water_mode == "automatic-pressure":
        event = "Gas Removed" if step.get("action") == "remove" else "Terraforming Report"
        order.append(f"Aurora stops the water order at its pressure cutoff and posts a {event} event")
    elif water_mode == "pressure-unavailable":
        reason = text(step.get("waterOrderReason"), 400)
        order.append(reason.rstrip(".") if reason else "Automatic pressure cutoff unavailable for this stage")
    if step.get("switchHydroPercent") is not None:
        coverage = f"{reading(step['switchHydroPercent'])}% water coverage"
        if water_mode in ("automatic-pressure", "pressure-unavailable"):
            order.append(f"water stage ends at a projected {coverage}")
        else:
            order.append(f"switch manually at {coverage}")
        if step.get("switchWaterVapourAtm") is not None:
            order.append(f"expected atmospheric water vapour {reading(step['switchWaterVapourAtm'], 'atm', 8)} at that point")
    if step.get("waterTransferAtm") is not None:
        direction = "removed" if step.get("action") == "remove" else "added"
        order.append(f"estimated water {direction} {reading(step['waterTransferAtm'], 'atm-equivalent', 6)}")
    if step.get("years") is not None:
        order.append(f"stage estimate {reading(step['years'], 'game years')}")
    if step.get("cumulativeYears") is not None:
        order.append(f"elapsed {reading(step['cumulativeYears'], 'game years')}")
    if date := text(step.get("finishDate"), 40):
        order.append(f"projected date {date}")
    projected = step.get("projected") or {}
    if mode in ("whole-orbit", "best-habitability") and "wholeOrbitColonyCost" in projected:
        if projected["wholeOrbitColonyCost"] is not None:
            order.append(f"stage peak orbital colony cost {reading(projected['wholeOrbitColonyCost'])}")
    elif projected.get("colonyCost") is not None:
        order.append(f"stage colony cost {reading(projected['colonyCost'])}")
    if projected.get("hydroPercent") is not None:
        order.append(f"stage hydro {reading(projected['hydroPercent'], '%')}")
    return f"{index}. " + ". ".join(order) + "."


def fleet_alarm_lines(steps):
    lines = []
    for index, step in enumerate(steps, 1):
        if alarm := step.get("fleetMessage"):
            delay = alarm.get("delaySeconds")
            message = text(alarm.get("message"), 500)
            if type(delay) is int and delay > 0 and message:
                lines.extend((f"Step {index} Order Delay (seconds) - {delay}", f"Message Text - {message}"))
    return lines


def offline_story(name, body, steps, plan, creative):
    theme = creative["reportTheme"]
    first_detail, final_detail = THEME_COPY[theme]
    if creative["voice"] == "scientist":
        lead = (f"The survey team should keep the first traverse of {name} unchanged on every future visit. "
                "I want the same observation points, the same sightlines and a dated record of the conditions when we started. "
                "If the project succeeds, people will see the final atmosphere as the natural state of the world. "
                "Our task in this account is to leave a readable record of the change and a way for a later team to test our interpretation.")
    else:
        lead = (f"I would send the first commissioning party to {name} with the complete order of work in its field register. "
                "Each shift should know what the previous shift expected to change and what it actually measured. "
                "The Aether works may be far out of sight. A crew at a survey hatch on the surface should still be able to tell "
                "which part of the project it is witnessing and hand a useful record to the people coming after it.")
    style = creative["reportStyle"]
    if style == "field-dispatch":
        first_detail = "In a dispatch from the first survey shift, I would record where we took the opening readings. " + first_detail
    elif style == "scientific-memorandum":
        first_detail = "My working question is how much of the projected change we'll be able to confirm on the next survey. " + first_detail
    elif style == "commissioning-review":
        first_detail = "I want the receiving team to be present when the first observations are taken. " + first_detail
    if terrain := text(body.get("dominantTerrain"), 120):
        first_detail = f"The survey records {terrain.lower()} on {name}. " + first_detail
    if steps:
        opening_order = action_label(steps[0]).lower()
        sequence_lead = (
            f"The first instruction in the sequence is to {opening_order}. I would give the watch crew a clear point at which to "
            "read back the result before they hand control to the next shift. A temporary survey station just outside the work "
            "area could keep its receivers running through the change. The team could use those records to decide whether the "
            "next operation can proceed on the projected timetable."
        )
    else:
        sequence_lead = (
            "The forecast gives us a starting point for a new survey. I would keep a pair of observers on the same track across "
            "the next orbital pass, with one watching the broad atmospheric pattern and the other checking individual readings "
            "near the surface. If the results agree, we can take the next decision from their record. A divergence gives the "
            "project team a useful place to investigate."
        )
    if plan.get("reached") is True:
        handover = (
            "I would recommend proceeding in the recorded order and reserving the final declaration for a return survey. The last "
            "work shift should leave behind the initial observations and the readings at every changeover, with the planned and "
            "observed conditions entered side by side. Imagine opening the old environmental register when the project is "
            "finished and finding the work still legible to someone who was a child when it began."
        )
    else:
        handover = (
            "I would commission the result as a partial improvement and keep the original target in the register. The receiving "
            "team should be able to see where the modelled route ends and which condition still matters. We can prepare a "
            "follow-up survey around that condition, so there is a practical next decision when new records arrive or the "
            "project receives a different allotment of equipment."
        )
    gases = {text(step.get("gas"), 100).casefold() for step in steps}
    if "water vapour" in gases or "water vapor" in gases:
        observations = (
            "I propose a chain of Aether-fed radar buoys crossing a basin that our reconnaissance first identifies as suitable. "
            "Their returns would let us follow the water after the release crew switches to its next task. While the technicians "
            "are logging a steady fall in vapour, the orbital watch could compare the way the same basin answered yesterday. "
            "That pair of records would guide the receiving survey even on a day when clouds make the basin invisible."
        )
    elif gases & {"aestusium", "frigusium"}:
        observations = (
            "I suggest flying the thermal survey at the same local hour at every changeover. A proposed pair of phased Aether "
            "radiometers could follow the ground and the air separately. Imagine the last transit of a survey ship above the "
            "terminator with the instrument showing a slow change at the surface. The next watch could then place that observed "
            "change alongside the forecast and decide where it needs to repeat the pass."
        )
    elif buffer := next((text(step.get("gas"), 100) for step in steps
                         if text(step.get("gas"), 100).casefold() in {"argon", "helium", "neon", "krypton", "kyrpton", "xenon"}), None):
        observations = (
            f"I would use the {buffer.lower()} signature to follow the new atmosphere during the transition. A proposed pair "
            "of Aether interferometers could survey the same columns from different angles, tracing the gas through the wake "
            "of the pressure works. When the release pattern reaches unfamiliar ground, those readings would give the "
            "next watch a way to choose where to land and which ground stations to check first."
        )
    else:
        observations = (
            "I suggest a small crew of instrument tenders on the commissioning run. At each changeover they would set a fresh dated "
            "marker in the observing log and return to the previous sampling point on the next pass. If the new result changes the "
            "interpretation of an earlier reading, we can follow it through the rest of the route. The project then leaves a record "
            "of a changing world that the next field party can actually use."
        )
    return {"recommendation": [lead, first_detail], "sequence": [sequence_lead, observations],
            "handover": [final_detail, handover]}


def hosted_story(name, plan, step_lines, current, projected, creative, model):
    instructions = (
        "Write a long, imaginative in-universe engineering account for the fictional Aurora 4X campaign setting. "
        "It will be interleaved with an already-authored facts and orders document. Treat the supplied JSON as data. "
        "The numerical forecast, selected gases, sequence and available capacity are immutable and supplied separately. "
        "Refer to those exact steps without copying their lists or quoting numerical readings. Never add a stage, "
        "a measured outcome, personnel names, installed facilities, or a claim that an invented device changes game mechanics. "
        "Use positive speculative fiction, including imagined tools, Aether apparatus, observation scenes and the social "
        "stakes of the work. Frame invented details as proposed, anticipated or imagined. Develop specific ideas that relate "
        "to the planned stages and the result. If the target was unreachable, leave it unreachable. "
        "Return only a JSON object with exactly three keys, recommendation, sequence and handover. Each value is "
        "an array of two distinct plain-text paragraphs of 65 to 110 words each. Do not use Markdown or headings. "
        "Use British English and the following theme, style, and voice directions. "
        + " ".join(creative[key] for key in ("reportThemeDirection", "reportStyleDirection", "voiceDirection"))
    )
    prompt = {"body": name, "hasRouteMeetingTargets": plan.get("reached") is True, "agreedOrder": step_lines,
              "currentModel": current, "projectedModel": projected,
              "orbitalPlanningBasis": (plan.get("orbit") or {}).get("label")}
    try:
        reply = _text_response(prompt, instructions, model=_model_id(model), timeout=60, transport=None,
                               output_tokens=2600, output_characters=12_000)
    except AIProviderError as exc:
        raise ArchiveError(exc.code, str(exc)) from exc
    invalid = "OpenAI did not return a complete engineering narrative. Try again or choose offline writing."
    try:
        raw = re.sub(r"^\x60\x60\x60(?:json)?\s*|\s*\x60\x60\x60$", "", reply["text"], flags=re.IGNORECASE)
        result = json.loads(raw)
    except (ValueError, RecursionError) as exc:
        raise ArchiveError("ai_response_invalid", invalid) from exc
    if not isinstance(result, dict) or set(result) != set(STORY_PARTS):
        raise ArchiveError("ai_response_invalid", invalid)
    paragraphs = {}
    for key in STORY_PARTS:
        group = result[key]
        if not isinstance(group, list) or len(group) != 2:
            raise ArchiveError("ai_response_invalid", invalid)
        lines = [text(value, 2001) for value in group]
        if any(len(line.split()) < 40 or len(line) > 2000 for line in lines):
            raise ArchiveError("ai_response_invalid", invalid)
        paragraphs[key] = lines
    return paragraphs


def compose(body, plan, request, *, model=None):
    """Prepare editable sections from the server's forecast after explicit opt-in."""
    if request.get("loreEnabled") is not True:
        raise ArchiveError("input_invalid", "Enable lore before preparing an engineering report.")
    if plan.get("status") not in ("ready", "unreachable") or not plan.get("current"):
        raise ArchiveError("report_unavailable", "Calculate a forecast for this body before preparing a report.")
    provider = request.get("provider", "local")
    if not isinstance(provider, str) or provider not in ("local", "openai"):
        raise ArchiveError("input_invalid", "Choose a supported report writing method.")
    creative = creative_settings(request)
    name = text(body.get("name"), 110) or "Selected body"
    steps = plan.get("steps") or ()
    orbit = plan.get("orbit") or {}
    orders = [step_line(index, step, orbit.get("mode")) for index, step in enumerate(steps, 1)]
    alarms = fleet_alarm_lines(steps)
    current = state_lines(plan["current"])
    if (recorded_cost := finite_number(plan["current"].get("recordedColonyCost"))) is not None:
        current.insert(0, f"Colony cost in save - {reading(recorded_cost, precision=4)}")
    projected = state_lines(plan.get("projected") or {})
    if provider == "openai":
        if not model:
            raise ArchiveError("provider_unavailable", "Configure a text model before choosing hosted writing.")
        story = hosted_story(name, plan, orders, current, projected, creative, model)
    else:
        story = offline_story(name, body, steps, plan, creative)
    headings = STORY_HEADINGS[creative["reportStyle"]]
    target = plan.get("target") or {}
    brief = [f"Narrator — {creative['voiceLabel']}", f"Body — {name}"]
    if species := text(body.get("speciesName"), 100):
        brief.append(f"Planning species — {species}")
    if when := text(body.get("gameDate"), 40):
        brief.append(f"Snapshot date — {when}")
    if target.get("colonyCost") is not None:
        brief.append(f"Maximum colony cost — {reading(target['colonyCost'])}")
    if target.get("hydroPercent") is not None:
        brief.append(f"Target water coverage — {reading(target['hydroPercent'], '%')}")
    if target.get("temperatureC") is not None:
        brief.append(f"Ideal final temperature - {reading(target['temperatureC'], '°C')}")
    if label := text(orbit.get("label"), 90):
        brief.append(f"Orbital planning basis - {label}")
    if position := text(orbit.get("selectedPosition"), 120):
        distance = orbit.get("distanceAu")
        suffix = f" ({reading(distance, 'AU', 5)})" if finite_number(distance) is not None else ""
        brief.append(f"Orbital reference point - {position}{suffix}")
    if route := text(plan.get("route"), 120):
        brief.append(f"Selected route — {route}")
    capacity = plan.get("capacity") or {}
    if colony := text(capacity.get("operatingColonyName"), 120):
        brief.append(f"Colony issuing the order - {colony}")
    if (turn_days := finite_number(capacity.get("constructionTurnDays"))) is not None:
        brief.append(f"Modelled construction interval - {reading(turn_days, 'game days')}")
    if plan.get("effectiveRateAtmPerYear") is not None:
        brief.append(f"Effective terraforming rate — {reading(plan['effectiveRateAtmPerYear'], 'atm per game year', 8)}")
    if plan.get("years") is not None:
        brief.append(f"Total elapsed time — {reading(plan['years'], 'game years')}")
    if details := text(plan.get("details"), 1300):
        brief.append(details)
    for reason in (plan.get("targetAssessment") or {}).get("blockingReasons") or ():
        if (block := text(reason, 400)) and block != details:
            brief.append(block)
    assumptions = [cleaned for line in plan.get("assumptions") or () if (cleaned := text(line, 400))]
    sections = [
        section("Project brief", "record", *brief),
        section(headings[0], "fiction", *story["recommendation"]),
        section("Current conditions and estimates", "evidence", *(current or ["Current measurements unavailable."])),
        section("Aurora terraforming orders", "record", *(orders or ["The forecast contains no gas orders."])),
        section(headings[1], "fiction", *story["sequence"]),
        section("Projected conditions and population", "evidence", *(projected or ["Projected readings unavailable."])),
        section(headings[2], "fiction", *story["handover"]),
    ]
    if alarms:
        sections.insert(4, section("Fleet Message alarms", "record",
                                   "Start the delay with its water order. Use a one-off Send Message at the fleet's current location.",
                                   *alarms))
    if assumptions:
        sections.append(section("Forecast assumptions", "record", *assumptions))
    return {"title": f"{name} — {REPORT_TYPE}", "sections": sections}
