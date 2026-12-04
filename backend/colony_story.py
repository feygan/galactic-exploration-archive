"""Compose a colony profile from one dated set of approved settlement records."""

import re

from ai_provider import AIProviderError, _model_id, _text_response
from civic_fiction import colony_scene
from colony_creative import DEFAULT_BIOSPHERE, DEFAULT_REPORT_STYLE, DEFAULT_THEME, REPORT_STYLES, selections, survey_summary
from event_reports import render_event_pdf, text
from fleet_story import limited, optional_text
from report_fiction import FICTION_INSTRUCTIONS, HOSTED_FICTION_OUTPUT, RECONSTRUCTION_TITLE, reconstruction, split_hosted_reply
from ship_story import quantity
from source import ArchiveError, finite_number
from survey_report import calendar, display_date, section


TEMPLATE = "colony-profile"
REPORT_TYPE = "Colony profile"
TYPE_SOURCE_LABELS = {
    "manual": "Player-entered classification",
    "recorded": "Aurora settlement classification",
    "inferred": "Inferred from recorded facilities and site details",
    "unavailable": "Classification unavailable",
}
APPOINTMENT_METHODS = {"election": "Public election", "council": "Council appointment", "emergency": "Emergency posting"}
NARRATIVE_INSTRUCTIONS = (
    "Write a concise factual in-universe profile for the account field, using the supplied Aurora 4X JSON only as data. "
    "Use its current colony type and distinguish the player's designation, Aurora's recorded designation, "
    "and a role inferred from the available installations. Describe what the facilities can support. "
    "Their presence alone does not show output, productivity, readiness or historical activity. "
    "Use a recorded zero only where the evidence explicitly provides it. Missing fields are unknown. "
    "In the account, avoid inventing personnel, population, infrastructure, events, surface details, forecasts or causes. "
    "Use the requested report presentation for tone and emphasis. Use the creative direction to influence tone only. "
    "Keep alternate biospheres and settlement aesthetics "
    "out of the factual assessment. Treat any saved biosphere assessment according to its stated provenance. "
    "Write two or three paragraphs in the factual account. For the separate reconstruction, take a recorded "
    "facility or settlement role and show one plausible interruption to how it serves the colony. Stay with "
    "that interruption through the outcome. Respect any explicit zero population and keep invented activity local in scope."
)


def names(values):
    return [name for value in values or () if (name := text(value, 100))]


def facility_rows(rows):
    if rows is None:
        return None
    return [{"name": optional_text(row, "name") or "Unidentified facility",
             "amount": finite_number(row.get("amount")), "roles": names(row.get("roles"))}
            for row in rows]


def approved_facts(label, snapshot, body=None, *, appointment=None):
    colony = snapshot["colony"]
    date = snapshot.get("gameDate")
    source = colony.get("typeSource")
    governor = colony.get("governor")
    if isinstance(governor, dict):
        governor = governor.get("name") or governor.get("commanderName")
    population = colony.get("populationMillions", colony.get("population"))
    body = body or {}
    evidence = {
        "name": label["colonyName"], "snapshotDate": date if calendar(date) else None,
        "systemId": label.get("systemId"), "bodyId": label.get("bodyId"),
        "systemName": optional_text(colony, "systemName"), "bodyName": optional_text(colony, "bodyName"),
        "type": optional_text(colony, "type"), "automaticType": optional_text(colony, "automaticType"),
        "recordedType": optional_text(colony, "recordedType"),
        "typeSource": source if source in TYPE_SOURCE_LABELS else "unavailable",
        "typeDescription": optional_text(colony, "typeDescription", 1200),
        "typeEvidence": facility_rows(colony.get("typeEvidence")) or [],
        "secondaryRoles": names(colony.get("secondaryRoles")),
        "populationMillions": finite_number(population),
        "installationTotal": finite_number(colony.get("installationTotal")),
        "capital": colony.get("capital") if type(colony.get("capital")) is bool else None,
        "governor": text(governor, 180) or None, "sectorName": optional_text(colony, "sectorName"),
        "sectorGovernor": optional_text(colony, "sectorGovernor"), "speciesName": optional_text(colony, "speciesName"),
        "politicalStatus": optional_text(colony, "politicalStatus"), "colonyCost": finite_number(colony.get("colonyCost")),
        "infrastructure": finite_number(colony.get("infrastructure")),
        "environment": {key: value for key, value in {
            "terrain": optional_text(colony, "terrainName") or optional_text(body, "dominantTerrain"),
            "bodyType": optional_text(body, "bodyType"), "gravityG": finite_number(body.get("gravityEarth")),
            "surfaceTemperatureC": finite_number(body.get("surfaceTemperatureC")),
            "atmospherePressureAtm": finite_number(body.get("atmospherePressureAtm")),
            "hydrospherePercent": finite_number(body.get("hydrospherePercent")),
        }.items() if value is not None},
        "facilities": facility_rows(colony.get("facilities")),
        "stockpiles": colony.get("stockpiles"), "shipyards": colony.get("shipyards"),
    }
    if appointment and (name := optional_text(appointment, "name")):
        day = appointment.get("date")
        evidence["governorAppointment"] = {
            "source": "archive-lore", "name": name, "date": day if calendar(day) else None,
            "method": APPOINTMENT_METHODS.get(appointment.get("method")),
            "previousColony": optional_text(appointment.get("sourceColony") or {}, "name"),
            "narrative": optional_text(appointment, "narrative", 1800),
            "reasons": names(appointment.get("reasons"))[:3],
        }
    return evidence


def place(evidence):
    return ", ".join(dict.fromkeys(value for value in (evidence["bodyName"], evidence["systemName"]) if value))


def population_label(population):
    if population < 0.1:
        return quantity(population * 1_000_000, "residents")
    return quantity(population, "million residents")


def offline_assessment(evidence, style):
    name = evidence["name"]
    location = place(evidence)
    first = f"The colonial register lists {name} at {location}." if location else f"The colonial register lists {name}."
    if style.opening:
        first = style.opening.format(name=name)
        if location:
            first += f" The recorded site is {location}."
    if role := evidence["type"]:
        first += f" Its current classification is {role}."
    pop = evidence["populationMillions"]
    if pop is not None:
        first += f" The recorded population is {population_label(pop)}."
    if evidence["facilities"] is None:
        second = "Facility information is unavailable in this snapshot."
    elif not evidence["facilities"]:
        second = "The facility inventory records no installations at this site."
    else:
        relevant = (evidence["typeEvidence"] or evidence["facilities"])[:4]
        second = "The recorded installation inventory includes " + ", ".join(row["name"] for row in relevant) + "."
        if evidence["typeSource"] != "manual" and (description := evidence["typeDescription"]):
            second += f" {description}"
    return [first, second]


def hosted_assessment(evidence, model, creative, style):
    prompt = {key: value for key, value in evidence.items()
              if key not in ("systemId", "bodyId", "stockpiles", "shipyards", "governorAppointment")}
    if prompt["facilities"] is not None:
        prompt["facilities"] = prompt["facilities"][:32]
    prompt["typeEvidence"] = prompt["typeEvidence"][:16]
    prompt["creativeTone"] = {key: creative[key] for key in ("themeLabel", "themeDirection")}
    prompt["reportPresentation"] = {"style": style.label, "direction": style.direction}
    try:
        instructions = " ".join((NARRATIVE_INSTRUCTIONS, FICTION_INSTRUCTIONS, HOSTED_FICTION_OUTPUT))
        reply = _text_response(prompt, instructions, model=_model_id(model), timeout=60, transport=None,
                               output_tokens=1700, output_characters=9500)
    except AIProviderError as exc:
        raise ArchiveError(exc.code, str(exc)) from exc
    account, scene = split_hosted_reply(reply["text"])
    paragraphs = [cleaned for block in re.split(r"\n\s*\n", account) if (cleaned := text(block, 1600))][:4]
    if not paragraphs:
        raise ArchiveError("ai_response_invalid", "OpenAI returned an empty colony assessment. Try again or choose offline writing.")
    return paragraphs, scene, {"model": reply["model"], "requestId": reply.get("request_id"), "responseId": reply.get("response_id")}


def facility_line(row):
    amount = row["amount"]
    return row["name"] if amount is None else f"{row['name']} · {quantity(amount)}"


def evidence_sections(evidence):
    source = TYPE_SOURCE_LABELS[evidence["typeSource"]]
    classification = [f"Current classification · {evidence['type']}" if evidence["type"] else "Current classification unavailable", source]
    if evidence["typeSource"] == "manual" and (automatic := evidence["automaticType"]):
        classification.append(f"Automatic classification · {automatic}")
    if type_description := evidence["typeDescription"]:
        classification.append(type_description)
    if secondary := evidence["secondaryRoles"]:
        classification.append("Additional roles · " + ", ".join(secondary))
    classification += [facility_line(row) for row in evidence["typeEvidence"]]
    summary = [f"{label} · {value}" for label, value in (
        ("Governor in Aurora", evidence["governor"]), ("Sector", evidence["sectorName"]),
        ("Sector governor", evidence["sectorGovernor"]),
        ("Species", evidence["speciesName"]), ("Political status", evidence["politicalStatus"]),
    ) if value]
    if (population := evidence["populationMillions"]) is not None:
        summary.append(f"Recorded population · {population_label(population)}")
    if (infrastructure := evidence["infrastructure"]) is not None:
        summary.append(f"Infrastructure · {quantity(infrastructure)}")
    if evidence["capital"]:
        summary.append("Recorded as the civilisation capital")
    facilities = evidence["facilities"]
    if facilities is None:
        facility_lines = ["Facility information is unavailable."]
    else:
        facility_lines = [facility_line(row) for row in facilities] or ["No facilities recorded."]
    sections = [section("Colony classification", "record", *limited(classification, 24)),
                section("Settlement record", "record", *(summary or ["Additional settlement details are unavailable."])),
                section("Facility inventory", "record", *limited(facility_lines, 46))]
    environment = evidence["environment"]
    conditions = [f"{label} · {environment[key]}" for key, label in (("terrain", "Dominant terrain"), ("bodyType", "Body type"))
                  if environment.get(key)]
    conditions.extend(f"{label} · {quantity(environment[key], unit)}" for key, label, unit in (
        ("gravityG", "Surface gravity", "g"), ("surfaceTemperatureC", "Surface temperature", "°C"),
        ("atmospherePressureAtm", "Atmosphere pressure", "atm"), ("hydrospherePercent", "Hydrosphere", "%"),
    ) if key in environment)
    if (cost := evidence["colonyCost"]) is not None:
        conditions.append(f"Colony cost · {quantity(cost)}")
    if conditions:
        sections.append(section("Environment", "record", *conditions))
    shipyards = []
    for yard in evidence["shipyards"] or []:
        fields = [optional_text(yard, "name") or "Unnamed shipyard", optional_text(yard, "type")]
        fields.extend(quantity(value, unit) for key, unit in (("capacity", "t capacity"), ("slipways", "slipways"))
                      if (value := finite_number(yard.get(key))) is not None)
        shipyards.append(" · ".join(filter(None, fields)))
    if shipyards:
        sections.append(section("Shipyards", "record", *limited(shipyards, 24)))
    stocks = [f"{name} · {quantity(amount, optional_text(row, 'unit') or '')}"
              for row in evidence["stockpiles"] or []
              if (name := optional_text(row, "name")) and (amount := finite_number(row.get("amount"))) is not None]
    if stocks:
        sections.append(section("Stockpiles", "record", *limited(stocks, 28)))
    return sections


def presentation_sections(evidence, creative):
    survey = evidence.get("surveyBiosphere")
    lines = [survey_summary(survey)]
    if survey:
        if ecology := survey.get("functionalEcology"):
            lines.append(f"Ecological interpretation from the survey — {ecology}")
        if uncertainty := survey.get("uncertainty"):
            lines.append(f"Survey uncertainty — {uncertainty}")
        lines.extend(f"Previously documented introduction — {item['description']} ({item['source']}). Current status unverified."
                     for item in survey.get("introductions", ()))
    sections = [section("Planetary survey context", "record", *lines)]
    fictional = []
    if creative["theme"] != DEFAULT_THEME:
        fictional.append(f"Settlement theme — {creative['themeLabel']}. {creative['themeDirection']}")
    if creative["biosphere"] != DEFAULT_BIOSPHERE:
        fictional.append(f"Alternate biosphere treatment — {creative['biosphereLabel']}. {creative['biosphereDirection']}")
    if fictional:
        sections.append(section("Creative interpretation", "interpretation",
                                "These choices describe an imagined presentation of the colony.", *fictional))
    if appointment := evidence.get("governorAppointment"):
        details = [f"{label} · {value}" for label, value in (
            ("Archive selection", appointment["name"]), ("Appointment method", appointment["method"]),
            ("Simulation date", display_date(appointment["date"])), ("Transfer from", appointment["previousColony"]),
        ) if value]
        reasons = ", ".join(appointment["reasons"])
        sections.append(section("Simulated governor appointment", "interpretation", *details,
                                f"Selection factors · {reasons}" if reasons else None, appointment["narrative"]))
    return sections


def compose(evidence, imprint, provider, model, generated_at, *, creative=None, report_style=DEFAULT_REPORT_STYLE):
    brand, identity = imprint["branding"], imprint["civilisationIdentity"]
    creative = creative or selections()
    style = REPORT_STYLES[report_style]
    provenance = {"observations": "Synced Aurora colony and facility records", "composition": "Offline template",
                  "classificationSource": TYPE_SOURCE_LABELS[evidence["typeSource"]]}
    scene = None
    if provider == "openai":
        assessment, scene, ai = hosted_assessment(evidence, model, creative, style)
        model = ai["model"]
        provenance.update({"composition": "AI-assisted colony assessment", "ai": ai})
    else:
        assessment = offline_assessment(evidence, style)
    provenance["fiction"] = {"label": RECONSTRUCTION_TITLE, "method": "openai" if scene else "local"}
    briefing = [{"label": label, "value": value} for label, value in (
        ("Snapshot", display_date(evidence["snapshotDate"])), ("Location", place(evidence)), ("Colony type", evidence["type"]),
    ) if value]
    sections = evidence_sections(evidence) + presentation_sections(evidence, creative)
    priority = {title: index for index, title in enumerate(style.priorities)}
    sections.sort(key=lambda part: priority.get(part["title"], len(priority)))
    sections.append(reconstruction(*(scene or colony_scene(evidence, creative, report_style))))
    return imprint | {
        "schemaVersion": 1, "kind": "colony", "targetKind": "colony", "gameDate": evidence["snapshotDate"],
        "colonyName": evidence["name"], "template": TEMPLATE, "reportType": REPORT_TYPE,
        "title": f"{evidence['name']} · {REPORT_TYPE}", "headline": evidence["name"],
        "subtitle": " · ".join(filter(None, (evidence["type"], place(evidence)))) or "Colony record",
        "issuer": brand.get("name") or identity.get("raceTitle") or "Galactic Exploration Archive",
        "directorate": brand.get("department") or brand.get("organisation") or "Colonial Administration",
        "generatedAtUtc": generated_at, "evidence": evidence, "briefing": briefing, "provenance": provenance,
        "creativeDirection": creative | {"reportStyle": report_style, "reportStyleLabel": style.label},
        "provider": provider, "model": model, "artworkTitle": "Colony artwork",
        "artworkCaption": "Illustration from the colony's artwork collection.",
        "sections": [section(style.heading, "account", *assessment), *sections],
    }


def render(document, picture, emblem):
    try:
        return render_event_pdf(document, artwork=picture, emblem=emblem)
    except ArchiveError as exc:
        if exc.code == "report_render_failed":
            raise ArchiveError(exc.code, "The colony report could not be rendered.") from exc
        raise
