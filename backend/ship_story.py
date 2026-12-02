"""Compose a ship profile from a class design and one dated hull record."""

import re

from ai_provider import AIProviderError, _model_id, _text_response
from creative_choices import report_selection
from event_reports import render_event_pdf, text
from fleet_story import limited, optional_text
import naval_art_roles
import naval_report_choices as presets
from report_fiction import FICTION_INSTRUCTIONS, HOSTED_FICTION_OUTPUT, reconstruction, split_hosted_reply, variant
from source import ArchiveError, finite_number
from survey_report import calendar, display_date, section


TEMPLATE = "ship-profile"
REPORT_TYPE = "Ship technical and service report"
DESIGN_GROUPS = {
    "Class design": {
        "tonnage": ("Displacement", "t"), "designCrew": ("Design crew", ""), "buildCost": ("Build cost", "BP"),
        "plannedDeploymentMonths": ("Intended deployment", "months"),
        "crewDesignEfficiencyPercent": ("Crew design efficiency", "%"),
        "maintenanceCapacity": ("Maintenance supply capacity", "MSP"), "controlRating": ("Control rating", ""),
        "cargoCapacityTons": ("Cargo capacity", "t"), "colonistCapacity": ("Colonist capacity", ""),
        "troopCapacity": ("Troop capacity", ""), "hangarCapacityTons": ("Hangar capacity", "t"),
    },
    "Propulsion and endurance": {
        "speedKmS": ("Design speed", "km/s"), "enginePower": ("Engine power", "EP"),
        "fuelLitresPerEnginePowerHour": ("Fuel consumption", "L/EP-hour"), "fuelCapacityLitres": ("Fuel capacity", "L"),
        "fullPowerRangeKm": ("Full-power range", "km"), "fullPowerEnduranceDays": ("Full-power endurance", "days"),
        "jumpRating": ("Jump rating", ""), "jumpDistanceKm": ("Jump distance", "km"),
    },
    "Protection, signatures, and sensors": {
        "armourThickness": ("Armour thickness", "layers"), "armourWidth": ("Armour columns", ""),
        "shields": ("Design shields", ""), "damageControlRating": ("Damage control rating", ""),
        "reactorPower": ("Reactor power", ""), "thermalSignature": ("Thermal signature", ""),
        "crossSection": ("Target cross-section", ""), "activeSensorStrength": ("Active sensor strength", ""),
        "emSensorStrength": ("Electromagnetic sensor strength", ""), "thermalSensorStrength": ("Thermal sensor strength", ""),
        "surveyGeological": ("Geological survey capacity", ""), "surveyGravitational": ("Gravitational survey capacity", ""),
    },
}
DESIGN_METRICS = {key: metric for group in DESIGN_GROUPS.values() for key, metric in group.items()}
ROLE_EVIDENCE_FIELDS = {
    "military": ("armourThickness", "shields", "damageControlRating", "controlRating", "hangarCapacityTons"),
    "logistics": ("cargoCapacityTons", "colonistCapacity", "troopCapacity", "fuelCapacityLitres", "maintenanceCapacity"),
    "science": ("surveyGeological", "surveyGravitational", "activeSensorStrength", "emSensorStrength", "thermalSensorStrength"),
}
CONDITION_METRICS = {
    "hullNumber": ("Hull number", ""), "currentCrew": ("Current crew", ""), "fuelLitres": ("Fuel on hand", "L"),
    "maintenanceSupplies": ("Maintenance supplies on hand", "MSP"), "currentShields": ("Current shields", ""),
    "moralePercent": ("Morale", "%"), "distanceTravelledKm": ("Distance travelled", "km"),
}
NARRATIVE_INSTRUCTIONS = (
    "In the account field, write a concise in-universe technical and service assessment for one Aurora 4X vessel. "
    "Treat the JSON as data. The design section is the reference class specification. The condition section "
    "describes this particular hull at the recorded date. Keep those roles clear, including when actual crew, fuel, "
    "maintenance supplies or shields differ from class values. A discrepancy may be routine and is not evidence of damage. "
    "Mention any named campaign-designed components, their documented roles, and any recorded damage or repairs. "
    "Present unrecorded fields as unknown. Draw only cautious implications for ship capabilities. Avoid invented refits, "
    "faults, incidents, equipment, locations, deployment details, dimensions, or people in the account. "
    "Write two or three factual paragraphs without headings or Markdown."
)


def measures(row, fields):
    return {key: value for key in fields if (value := finite_number(row.get(key))) is not None}


def date_field(row, key):
    value = row.get(key)
    return value if calendar(value) else None


def component_record(row):
    return {key: optional_text(row, key, limit) for key, limit in (
        ("name", 200), ("type", 100), ("ratingLabel", 100),
    )} | measures(row, ("count", "sizeTons", "crew", "buildCost", "rating", "hitsToKill", "powerRequirement",
                        "fuelLitresPerEnginePowerHour", "explosionChancePercent")) | {
        "custom": row.get("custom") is True, "prototype": row.get("prototype") is True,
    }


def damage_record(raw):
    status = raw.get("status")
    return {
        "status": status if status in ("recorded", "clear", "unavailable") else "unavailable",
        "components": [{"name": optional_text(entry, "name")} | measures(entry, ("count",))
                       for entry in raw.get("components", [])],
        "repairQueue": [{"name": optional_text(entry, "name")} | measures(entry, ("sequence",))
                        for entry in raw.get("repairQueue", [])],
        "armourDamageByColumn": [measures(entry, ("column", "damage")) for entry in raw.get("armourDamageByColumn", [])],
    } | measures(raw, ("armourColumns", "armourDamage"))


def approved_facts(label, snapshot):
    hull = snapshot["ship"]
    raw_design = snapshot.get("design") or {}
    design = {key: optional_text(raw_design, key) for key in ("name", "hullType", "hullAbbreviation")}
    for fields in DESIGN_GROUPS.values():
        design.update(measures(raw_design, fields))
    commercial = raw_design.get("commercial")
    if type(commercial) is bool:
        design["commercial"] = commercial
    components = [component_record(row) for row in snapshot.get("components", [])]
    custom_components = [item for item in components if item["custom"]]
    return {
        "name": label["shipName"], "snapshotDate": date_field(label, "gameDate"),
        "classId": hull.get("classId"),
        "className": optional_text(hull, "className") or design["name"],
        "fleetName": optional_text(hull, "fleetName"), "commanderName": optional_text(hull, "commanderName"),
        "commanderRankName": optional_text(hull, "commanderRankName"),
        "systemName": optional_text(hull, "systemName"), "locationName": optional_text(hull, "locationName"),
        "design": design, "components": components, "majorComponents": custom_components,
        "coverage": {key: value for key, value in snapshot.get("coverage", {}).items() if type(value) is bool},
        "condition": measures(hull, CONDITION_METRICS) | {
            "commissionedDate": date_field(hull, "commissionedDate"), "lastOverhaulDate": date_field(hull, "lastOverhaulDate"),
            "lastDamageDate": date_field(hull, "lastDamageDate"),
            "damage": damage_record(hull.get("damage") or {}),
        },
    }


def place(evidence):
    return ", ".join(value for value in dict.fromkeys((evidence["locationName"], evidence["systemName"])) if value)


def quantity(value, unit=""):
    amount = f"{value:,.3f}".rstrip("0").rstrip(".")
    return f"{amount}{unit}" if unit == "%" else " ".join(filter(None, (amount, unit)))


def metric_lines(values, fields):
    return [f"{label} · {quantity(values[key], unit)}" for key, (label, unit) in fields.items() if key in values]


def component_line(item):
    name = item["name"] or "Unidentified component"
    parts = [f"{quantity(item['count'])} × {name}" if "count" in item else name, item["type"]]
    if "rating" in item and item["ratingLabel"]:
        parts.append(f"{item['ratingLabel']} {quantity(item['rating'])}")
    if "sizeTons" in item:
        parts.append(f"{quantity(item['sizeTons'], 't')} per unit")
    return " · ".join(filter(None, parts))


def damage_lines(damage):
    lines = []
    if damage["status"] == "clear":
        lines.append("No damage is recorded for this hull in the available damage tables.")
    elif damage["status"] == "unavailable":
        lines.append("Damage records are unavailable for this hull.")
    if (damage.get("armourColumns") or damage.get("armourDamage") or 0) > 0:
        values = []
        if "armourColumns" in damage:
            values.append(f"{quantity(damage['armourColumns'])} damaged columns")
        if "armourDamage" in damage:
            values.append(f"{quantity(damage['armourDamage'])} recorded damage points")
        lines.append(f"Armour · {', '.join(values)}")
    for component in damage["components"]:
        entry = component["name"] or "Unidentified damaged component"
        count = component.get("count")
        lines.append(f"Damaged components · {quantity(count)} × {entry}" if count is not None else f"Damaged component · {entry}")
    for repair in damage["repairQueue"]:
        entry = repair["name"] or "Unidentified component"
        sequence = repair.get("sequence")
        lines.append(f"Repair queue · {quantity(sequence)} · {entry}" if sequence is not None else f"Repair queue · {entry}")
    return lines or ["The save marks damage on this hull. Further detail is unavailable."]


def offline_assessment(evidence):
    name, design, hull = (evidence[key] for key in ("name", "design", "condition"))
    class_name = evidence["className"]
    intro = f"The register identifies the hull as {name}."
    if class_name:
        intro += f" Its recorded class is {class_name}."
    if where := place(evidence):
        intro += f" Its recorded location is {where}."
    if fleet := evidence["fleetName"]:
        intro += f" The current fleet assignment is {fleet}."
    protection = hull["damage"]["status"]
    observations = {
        "recorded": "The current hull has recorded damage. The condition record lists the available details below.",
        "clear": "The available damage tables contain no damage entries for this hull.",
        "unavailable": "Damage evidence is unavailable for this hull in the current snapshot.",
    }[protection]
    if "currentCrew" in hull and "designCrew" in design:
        observations += f" The ship has {quantity(hull['currentCrew'])} crew aboard. The class design allows for {quantity(design['designCrew'])}."
    paragraphs = [intro, observations]
    if evidence["majorComponents"]:
        names = [item["name"] for item in evidence["majorComponents"] if item["name"]]
        if names:
            paragraphs.append(f"The class design includes campaign-designed systems such as {', '.join(names[:4])}.")
    return paragraphs


def offline_reconstruction(evidence, choices):
    name, design, hull = (evidence[key] for key in ("name", "design", "condition"))
    where = place(evidence)
    aboard = f"Aboard {name} in {where}" if where else f"Aboard {name}"
    commander = evidence["commanderName"] or "The officer of the watch"
    damage = hull["damage"]
    named = [item for item in evidence["majorComponents"] if item["name"]]
    component = variant({"ship": name, "date": evidence["snapshotDate"]}, named, salt="fitting") if named else None
    if damage["status"] == "recorded":
        damaged = next((row["name"] for row in damage["components"] if row["name"]), None)
        first_repair = next((row["name"] for row in damage["repairQueue"] if row["name"]), None)
        if damaged:
            work = f"the damaged {damaged}"
        elif (damage.get("armourColumns") or damage.get("armourDamage") or 0) > 0:
            work = "the damaged armour"
        else:
            work = "the damage inspection"
        if first_repair and first_repair != damaged:
            competing = (f"The repair card for {first_repair} was next in the queue. Its team needed the same passage "
                         "kept clear.")
        else:
            competing = "The next watch needed the passage clear to carry supplies through."
        return [
            f"{aboard}, the repair lead sent her apprentice ahead to check access to {work}. "
            "His first measurement said the lifting frame would go through. The outline on the deck told a "
            "different story once he accounted for the brackets that stuck out past the frame. "
            "He was still looking for somewhere to put the tape when the rest of the team came up behind him.",
            f"{competing} {commander} let the apprentice mark the bad turn on the deck before the two crews "
            "took their places. He asked to run the rehearsal himself. The repair lead pulled the lifting frame "
            "back to the junction and let him call every turn, including the one he had missed on paper.",
            "The frame cleared the corner. It still had to be unloaded before the other team could pass, so the "
            "crew arranged a space right there and put the smallest team member where both groups could see her "
            "signals. When the new watch took over, the apprentice explained the route without looking at his "
            "notes. The damage itself was still on the repair board.",
        ]
    theme = choices["reportTheme"]
    survey = any(design.get(key, 0) > 0 for key in ("surveyGeological", "surveyGravitational")) or "survey" in (
        design.get("hullType") or "").casefold()
    if survey and theme in (presets.DEFAULT, "sensors-survey", "campaign-technology"):
        fleet = evidence.get("fleetName")
        posting = f" The plotting board had a space for the next watch from {fleet}." if fleet else ""
        return [
            f"{aboard}, the survey lead handed a junior observer the reference trace and asked her to call the "
            f"next reading before she saw the plot.{posting} She disagreed with a number that had been carried "
            "through two watches. The difference was slight, but she might have had to spend years looking at "
            "such traces before anyone took her objection seriously.",
            f"{commander} asked the team to repeat the pass against the same reference with the previous reading "
            "covered. One operator called the new mark while another wrote it down out of sight. "
            "The watch lead heard the disagreement a second time and went to check the reference before restoring the old number.",
            "The reference cut away just where the line had started to split. They saved both traces for training "
            "and left the survey board clear of an unconfirmed result. The observer had come on shift expecting to "
            "carry other people's numbers. On the next pass she was the one the watch lead asked to read them.",
        ]
    fuel, capacity = hull.get("fuelLitres"), design.get("fuelCapacityLitres")
    show_fuel = fuel is not None and capacity and 0 <= fuel < capacity
    if show_fuel and theme in (presets.DEFAULT, "propulsion-endurance", "logistics-capacity", "maintenance-readiness"):
        actual, maximum = quantity(fuel, "litres"), quantity(capacity, "litres")
        return [
            f"{aboard}, a new stores clerk brought {commander if evidence['commanderName'] else 'the watch officer'} "
            f"two slips to sign. One put fuel on hand at {actual}. The other gave {maximum}. "
            "The larger figure had been copied out of the class book by the clerk's own instructor. "
            "He had to decide whether to challenge it before the next watch opened its planning sheet.",
            "The clerk laid the slips side by side and asked his instructor to show him where the larger figure "
            "had been measured. They found it under the heading for tank capacity, two rows above the space "
            "meant for the reading. The instructor gave the clerk his pen and asked him to correct both copies "
            "before they left the berth where they'd been working.",
            "The next watch could now plan from the stores aboard and see separately what the tanks were designed to "
            "hold. The instructor left his own initials on the correction and took the first question about it "
            "from the relief officer. That afternoon the new clerk brought him a third slip without waiting to be asked.",
        ]
    descriptor = (f"the {component['name']}" if component else "the equipment")
    posting = f" during a handover for {evidence['fleetName']}" if evidence.get("fleetName") else ""
    return [
        f"{aboard}, an incoming technician found {descriptor} covered by a check sheet she could read only "
        f"from the wrong side of the working space{posting}. The last watch could take the reading without the sheet. "
        "She was close to repeating their number from memory so they could all be done.",
        f"{commander} asked her to run the whole check aloud while the departing watch stood clear. "
        "She reached the step that needed a second pair of hands and had to say where she wanted them. "
        "The other technician took the position and could at once see why the written instruction had been hard to follow.",
        "The two technicians marked the standing position where the next relief could get to it. The departing "
        "watch lost a few minutes at the end of the shift and the new watch gained a check its least experienced "
        "person could lead. The senior technician let her sign it first.",
    ]


def role_prompt(prompt, evidence, instructions, naval_roles):
    focus = naval_art_roles.direction(naval_roles, "report")
    if not focus:
        return instructions
    prompt["fittedSystems"] = [{key: item[key] for key in ("name", "type", "count") if key in item}
                              for item in evidence["components"][:24]]
    return (f"{instructions} Use this requested operational focus to guide the assessment. "
            f"Ground each capability or service claim in the recorded design and hull evidence. {focus}")


def role_sections(sections, evidence, naval_roles, role_labels):
    focus = naval_art_roles.report_focus(naval_roles)
    roles = []
    for group, label in role_labels.items():
        paragraphs = [f"Review scope includes {', '.join(focus[group])}."]
        fields = {key: DESIGN_METRICS[key] for key in ROLE_EVIDENCE_FIELDS[group]}
        if readings := metric_lines(evidence["design"], fields):
            paragraphs.extend(["Recorded design measurements available for this review", *readings])
        else:
            paragraphs.append("The design snapshot leaves the relevant measurements open.")
        roles.append(section(f"{group.capitalize()} review · {label}", "account", *paragraphs))
    return [sections[0], *roles, *sections[1:]]


def hosted_assessment(evidence, model, choices, naval_roles):
    prompt = {key: value for key, value in evidence.items() if key not in ("classId", "components", "coverage")}
    prompt["majorComponents"] = prompt["majorComponents"][:12]
    damage = prompt["condition"]["damage"]
    prompt["condition"] = prompt["condition"] | {
        "damage": damage | {key: damage[key][:10] for key in ("components", "repairQueue", "armourDamageByColumn")},
    }
    instructions = role_prompt(prompt, evidence, presets.writing_instructions(NARRATIVE_INSTRUCTIONS, choices), naval_roles)
    instructions += (" " + FICTION_INSTRUCTIONS + " Follow this specific hull, crew, posting and date. "
                     "Use recorded damage, stores, crew or design equipment to drive a plausible decision and consequence. "
                     "A class specification is neither a measured condition nor evidence that a deployment took place. "
                     + HOSTED_FICTION_OUTPUT)
    try:
        reply = _text_response(prompt, instructions, model=_model_id(model), timeout=60, transport=None,
                               output_tokens=1800, output_characters=11000)
    except AIProviderError as exc:
        raise ArchiveError(exc.code, str(exc)) from exc
    account, scene = split_hosted_reply(reply["text"])
    paragraphs = [cleaned for block in re.split(r"\n\s*\n", account) if (cleaned := text(block, 1600))][:4]
    if not paragraphs:
        raise ArchiveError("ai_response_invalid", "OpenAI returned an empty ship assessment. Try again or choose offline writing.")
    return paragraphs, {"provider": "openai", "model": reply["model"],
                        "requestId": reply.get("request_id"), "responseId": reply.get("response_id")}, scene


def briefing(evidence):
    commander = " ".join(filter(None, (evidence["commanderRankName"], evidence["commanderName"])))
    panels = (("Snapshot", display_date(evidence["snapshotDate"])), ("Class", evidence["className"]),
              ("Fleet", evidence["fleetName"]), ("Recorded location", place(evidence)), ("Commander", commander))
    return [{"label": label, "value": value} for label, value in panels if value]


def evidence_sections(evidence):
    design, hull = evidence["design"], evidence["condition"]
    design_lines = metric_lines(design, DESIGN_GROUPS["Class design"])
    if hull_type := design.get("hullType"):
        abbreviation = design.get("hullAbbreviation")
        design_lines.insert(0, f"Hull type · {hull_type} ({abbreviation})" if abbreviation else f"Hull type · {hull_type}")
    if "commercial" in design:
        design_lines.append("Commercial design for maintenance" if design["commercial"] else "Military design for maintenance")
    hull_lines = metric_lines(hull, CONDITION_METRICS)
    hull_lines.extend(f"{label} · {day}" for key, label in (("commissionedDate", "Commissioned"),
                      ("lastOverhaulDate", "Last overhaul"), ("lastDamageDate", "Last recorded damage"))
                      if (day := display_date(hull.get(key))))
    sections = [section("Class design", "record", *(design_lines or ["Class specifications are unavailable."]))]
    for heading, fields in DESIGN_GROUPS.items():
        if heading != "Class design" and (lines := metric_lines(design, fields)):
            sections.append(section(heading, "record", *lines))
    if custom_components := evidence["majorComponents"]:
        sections.append(section("Campaign-designed components", "record", *limited([component_line(item) for item in custom_components], 32)))
    else:
        coverage = evidence["coverage"]
        message = ("No campaign-designed components are identified in the available records." if coverage.get("components") and coverage.get("componentNames")
                   else "Component provenance is unavailable in this snapshot.")
        sections.append(section("Campaign-designed components", "record", message))
    sections.extend([section("Individual ship condition", "record", *(hull_lines or ["No current condition readings are available."])),
                     section("Damage and repair queue", "record", *limited(damage_lines(hull["damage"]), 26))])
    return sections


def compose(evidence, imprint, provider, model, generated_at, *, choices=None, naval_roles=None):
    if choices is None:
        choices = report_selection({}, presets.SHIP_THEMES, presets.REPORT_STYLES)
    if naval_roles is None:
        naval_roles = naval_art_roles.selection({})
    role_labels = naval_art_roles.labels(naval_roles)
    brand = imprint["branding"]
    identity = imprint["civilisationIdentity"]
    provenance = {"observations": "Synced Aurora ship design and hull records", "composition": "Offline template"}
    scene = None
    if provider == "openai":
        assessment, ai, scene = hosted_assessment(evidence, model, choices, naval_roles)
        model = ai["model"]
        provenance.update({"composition": "AI-assisted assessment", "ai": ai})
    else:
        assessment = offline_assessment(evidence)
    provenance["fiction"] = {"label": "Dramatised reconstruction", "method": "openai" if scene else "local"}
    scene = scene or offline_reconstruction(evidence, choices)
    sections = presets.arranged_sections("Technical and service assessment", assessment, evidence_sections(evidence),
                                         evidence, choices, offline=provider == "local")
    sections.append(reconstruction(*scene))
    return imprint | choices | {
        "schemaVersion": 1, "kind": "ship", "targetKind": "ship", "gameDate": evidence["snapshotDate"],
        "shipName": evidence["name"], "template": TEMPLATE, "reportType": REPORT_TYPE,
        "title": f"{evidence['name']} · {REPORT_TYPE}", "headline": evidence["name"],
        "subtitle": " · ".join(filter(None, (evidence["className"], place(evidence)))) or "Ship record",
        "issuer": brand.get("name") or identity.get("raceTitle") or "Galactic Exploration Archive",
        "directorate": brand.get("department") or brand.get("organisation") or "Naval Operations",
        "generatedAtUtc": generated_at, "evidence": evidence, "briefing": briefing(evidence),
        "provenance": provenance, "provider": provider, "model": model,
        "navalRoles": naval_roles, "navalRoleLabels": role_labels,
        "artworkTitle": "Ship artwork", "artworkCaption": "Illustration from the ship's artwork collection.",
        "sections": role_sections(sections, evidence, naval_roles, role_labels),
    }


def render(document, picture, emblem):
    try:
        return render_event_pdf(document, artwork=picture, emblem=emblem)
    except ArchiveError as exc:
        if exc.code == "report_render_failed":
            raise ArchiveError(exc.code, "The ship report could not be rendered.") from exc
        raise
