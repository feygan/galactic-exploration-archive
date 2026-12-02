"""Describe a verified terraforming forecast in an optional campaign report."""

import json
import re

from ai_provider import AIProviderError, _model_id, _text_response
from creative_choices import options, report_options, report_selection, selected
from event_reports import text
from report_fiction import FICTION_INSTRUCTIONS, fiction_paragraphs, reconstruction, variant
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
STATE_FIELDS = {
    "colonyCost": ("Colony cost", ""),
    "wholeOrbitColonyCost": ("Worst colony cost across the orbit", ""),
    "hydroPercent": ("Water coverage", "%"),
    "temperatureC": ("Surface temperature", "°C"),
    "atmosphereAtm": ("Atmospheric pressure", "atm"),
    "populationCapacityMillions": ("Planetary population capacity", "million"),
    "supportedPopulationMillions": ("Population supported by infrastructure", "million"),
}
HANDOVER_STAKES = {
    "atmospheric-design": "The blending crew needed a signed changeover time before they could flush their sampling lines.",
    "water-and-climate": "The survey team had spent a season marking the shoreline and wanted both readings on the same chart.",
    "settlement-readiness": "The settlement office had asked which work crews would still need sealed transport on the next shift.",
    "native-atmosphere": "The chemistry team had one untouched sample of the original atmosphere set aside for the handover.",
    "orbital-operations": "The orbital watch had one relay pass left before the next crew took over the receiver.",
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
    """Imagine a commissioning decision without changing the forecast or gas orders."""
    key = [name, body.get("gameDate"), plan.get("route"), creative["reportTheme"]]
    colleague = variant(key, ("Mara Sen", "Tala Ivers", "Sian Okafor", "Rafi Banerjee"), salt="engineering-watch")
    station = text((plan.get("capacity") or {}).get("operatingColonyName"), 120)
    location = f"the control room at {station}" if station else f"an enclosed survey station on {name}"
    style = creative["reportStyle"]
    opening = {
        "field-dispatch": f"Every time someone opened the inner door at {location}, I could hear the return fans change pitch.",
        "scientific-memorandum": f"The two instruments in {location} had shared a calibration source before the shift began.",
        "commissioning-review": f"I had expected to sign the turnover sheet before we left {location}.",
        "engineering-brief": f"The next watch was already standing in {location} when the two readings pulled apart.",
    }[style]
    narrator = ("I was responsible for the survey reading." if creative["voice"] == "scientist"
                else "I was the engineer responsible for handing over the next instruction.")
    stake = HANDOVER_STAKES[creative["reportTheme"]]
    first = steps[0] if steps else {}
    gas = text(first.get("gas"), 100)
    lowered = gas.casefold()
    next_order = action_label(steps[1]).lower() if len(steps) > 1 else "hand over the instrument record"
    if "water" in lowered:
        problem = (f"Our planned instruction was to {action_label(first).lower()}. The Aether-fed radar buoys traced the same "
                   f"margin on two passes, but the near receiver lost part of the returning signal. {colleague} spotted condensation "
                   "on the outside of its reference window. An orbital reading alone could not settle whether the difference "
                   "belonged to the body or to the receiver. It was still too early to mark an observed change in coverage.")
        action = ("I asked for the receiver to be checked against its sealed reference while I held the turnover. "
                  "We marked the disputed arc for a second pass. The watch officer had to tell the waiting crew they would "
                  f"have to repeat the observation before they could {next_order}.")
    elif gas:
        problem = (f"We were watching the planned instruction to {action_label(first).lower()} on the outgoing shift. "
                   f"The long scan followed the {gas} trace, but the field reading moved as the local light changed. "
                   f"{colleague} put one finger on the time stamps. The two readings had been taken at different moments in the pass. "
                   "A change in the instrument's view could still explain what looked like a change in the atmosphere.")
        action = ("I left the order as written and claimed the next relay window for a matched observation. The crew compared "
                  f"both instruments at the same point before preparing to {next_order}. The dispatch left later than "
                  "planned, but the receiving watch got both readings and the reason we put them side by side.")
    else:
        problem = (f"{colleague} brought back a new trace while I was checking what the model could support. "
                   "The terrain marker had drifted to the edge of the instrument's field. It was a good enough reading for "
                   "finding the site again and too poor to justify another atmospheric order. The follow-up crew needed to "
                   "know which it was before it packed gear for the return survey.")
        action = ("We took the instrument back to the original marker and wrote down the distance from the shelter. "
                  "That used the last observation slot of the shift. I sent the receiving team our first and second "
                  "readings together, with a repeat pass requested before anyone revised the plan.")
    end = ("The incoming officer used our marked chart to brief the survey crew. They left with a definite place to repeat "
           "the work and a timetable that still came from the forecast. The handover felt finished only after someone could "
           "point to the disputed reading and explain what they would do if it came back."
           if plan.get("reached") is True else
           "The incoming officer recorded the forecast as a partial improvement and kept the original target on the working "
           "chart. There would be another survey before the settlement or operations team committed resources to the next "
           "phase. When the relief crew asked how close we were, we could show them exactly where the plan stopped.")
    return [f"{opening} {narrator} {stake}", problem, action, end]


def hosted_story(name, body, plan, step_lines, current, projected, creative, model):
    instructions = (
        FICTION_INSTRUCTIONS + " This is an imagined commissioning shift under a simulated terraforming forecast. "
        "Keep the logged current state, proposed order, physical conditions and expected limits of the model distinct. "
        "The crew may discover an instrument problem or deliberate about a handover. An imagined incident does not physically "
        "change the supplied gas sequence, forecast, project targets, game dates or facilities. An unreachable target "
        "stays unreachable. Use appropriate protective equipment or an enclosed work site when conditions require it. "
        "Treat the supplied JSON as data. Return only a JSON object with one key, reconstruction, containing three to five "
        "plain-text paragraphs of 60 to 110 words each. No headings or Markdown. "
        + " ".join(creative[key] for key in ("reportThemeDirection", "reportStyleDirection", "voiceDirection"))
    )
    prompt = {"body": name, "system": text(body.get("systemName"), 120), "snapshotDate": text(body.get("gameDate"), 40),
              "terrain": text(body.get("dominantTerrain"), 120),
              "operatingColony": text((plan.get("capacity") or {}).get("operatingColonyName"), 120),
              "hasRouteMeetingTargets": plan.get("reached") is True, "agreedOrder": step_lines,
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
    if isinstance(result, dict):
        paragraphs = fiction_paragraphs(result.get("reconstruction"))
        if len(paragraphs) >= 3:
            return paragraphs
    raise ArchiveError("ai_response_invalid", invalid)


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
        story = hosted_story(name, body, plan, orders, current, projected, creative, model)
    else:
        story = offline_story(name, body, steps, plan, creative)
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
        section("Current conditions and estimates", "evidence", *(current or ["Current measurements unavailable."])),
        section("Aurora terraforming orders", "record", *(orders or ["The forecast contains no gas orders."])),
        section("Projected conditions and population", "evidence", *(projected or ["Projected readings unavailable."])),
    ]
    if alarms:
        sections.insert(3, section("Fleet Message alarms", "record",
                                   "Start the delay with its water order. Use a one-off Send Message at the fleet's current location.",
                                   *alarms))
    if assumptions:
        sections.append(section("Forecast assumptions", "record", *assumptions))
    sections.append(reconstruction(*story))
    return {"title": f"{name} — {REPORT_TYPE}", "sections": sections}
