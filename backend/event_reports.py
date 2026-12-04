"""Compose grounded historical reports from a player-visible event."""

from collections.abc import Mapping
from datetime import datetime, timezone
from io import BytesIO

from ai_provider import AIProviderError, EVENT_EVIDENCE_SOURCES, generate_event_narrative
from creative_choices import report_options, report_selection
from event_story import documented_lead, offline_reconstruction, offline_story
from report_fiction import fiction_paragraphs, reconstruction
from source import ArchiveError
from survey_report import calendar, display_date, section


SCHEMA = 3
TEMPLATES = {
    "scientific": "Scientific Report",
    "military": "Military Briefing",
    "diplomatic": "Diplomatic Intelligence Record",
    "colonial": "Colonial Report",
    "exploration": "Exploration Log",
}
REPORT_THEMES = {
    "as-recorded": ("As recorded", ""),
    "people-and-duty": ("People and duty", "Bring documented people, their assignments, and any change to those responsibilities to the foreground."),
    "frontier-exploration": ("Frontier exploration", "Centre the named place, the reach of the activity and what the known record contributes to exploration."),
    "discovery-and-research": ("Discovery and research", "Focus on the named project, observation or finding, and what exactly was established."),
    "settlement-life": ("Settlement life", "Focus on the place people inhabit and the documented change in everyday activity."),
    "industry-and-logistics": ("Industry and logistics", "Emphasise documented production, extraction, infrastructure, transport or allocation."),
    "ships-and-operations": ("Ships and operations", "Emphasise any vessels, assignments and concrete movement or activity in the event record."),
    "environmental-change": ("Environmental change", "Prioritise documented surveys, terrain, or changes to the conditions at the named place."),
    "civic-and-diplomatic": ("Civic and diplomatic affairs", "Give documented organisations, parties and changes in status priority and attribute decisions carefully."),
    "consequence-and-recovery": ("Consequence and recovery", "Give the recorded outcome priority and distinguish only the documented follow-up or later context."),
    "archival-provenance": ("Archival provenance", "Trace the supporting log, discovery entry or observation date and any corroborating records."),
}
REPORT_STYLES = {
    "archive-account": ("Archive account", ""),
    "news-brief": ("News brief", "Use concise newsroom paragraphs and put the verified outcome first."),
    "public-bulletin": ("Public bulletin", "Use plain language and state what changed and who or what is affected when known."),
    "operations-dispatch": ("Operations dispatch", "Use a concise duty-office voice. Prioritise the action, location and recorded state."),
    "incident-review": ("Incident review", "Use an evidence-first review that attributes the outcome and only reports a follow-up when supported."),
    "research-note": ("Research note", "Distinguish observations from catalogue background and use precise technical terms from the evidence."),
    "timeline-brief": ("Timeline brief", "Arrange the account around verified dates and preserve the date distinction for later related entries."),
    "annotated-record": ("Annotated record", "Take the retained entry as the starting point and explain the verified context around it."),
    "historian-retrospective": ("Historian's retrospective", "Write with historical distance, tracing dated connections in the record without forcing a causal link."),
    "museum-caption": ("Museum catalogue", "Write a short, concrete interpretation of this recorded milestone for a general audience."),
    "documentary-feature": ("Documentary feature", "Use a measured narrative voice, a specific opening image in the fictional section, and brief verified commentary."),
}
REPORT_FOCUS = {
    "people-and-duty": (("Personnel", "commanderName"), ("Assignment at the event", "assignmentAtEvent"), ("Science team lead", "researchLead")),
    "frontier-exploration": (("Place", "location"), ("World", "bodyName"), ("Recorded activity", "observationType")),
    "discovery-and-research": (("Project", "researchProject"), ("Research field", "researchField"), ("Catalogue purpose", "researchPurpose")),
    "settlement-life": (("Colony", "colonyName"), ("World", "bodyName"), ("Recorded activity", "observationType")),
    "industry-and-logistics": (("Output", "productionItem"), ("Operator", "companyName"), ("Mining outcome", "miningOutcome")),
    "ships-and-operations": (("Vessel", "shipName"), ("Class", "shipClass"), ("Duty", "assignmentAtEvent")),
    "environmental-change": (("World", "bodyName"), ("Previous terrain", "previousTerrain"), ("Updated terrain", "newTerrain"), ("Atmospheric gas", "terraformingGas"), ("Recorded milestone", "logEntry")),
    "civic-and-diplomatic": (("Civilisation", "civilisationName"), ("Settlement", "colonyName"), ("Civilian organisation", "companyName")),
    "consequence-and-recovery": (("Recorded outcome", "summary"), ("Health outcome", "healthObservation"), ("Mining outcome", "miningOutcome")),
    "archival-provenance": (("Retained entry", "logEntry"), ("Contemporary account", "eventLead")),
}
REPORT_FORMATS = {
    "news-brief": ("The verified story", "compact"), "public-bulletin": ("What changed", "compact"),
    "operations-dispatch": ("Operational summary", "compact"), "incident-review": ("Findings", "record"),
    "research-note": ("Observation and interpretation", "record"), "timeline-brief": ("Sequence of events", "record"),
    "annotated-record": ("Registrar's commentary", "record"), "historian-retrospective": ("Historical account", "feature"),
    "museum-caption": ("Catalogue account", "compact"), "documentary-feature": ("The documented account", "feature"),
}
DEFAULT_STYLES = {
    "research": "scientific", "terrain": "scientific", "terraforming": "scientific", "archaeology": "scientific",
    "construct": "scientific", "survey": "scientific", "planetary-survey": "scientific",
    "combat": "military", "battle": "military", "ship-loss": "military", "ship-destruction": "military",
    "first-contact": "diplomatic", "contact": "diplomatic", "diplomatic": "diplomatic",
    "colony": "colonial", "civilian-colony": "colonial", "colony-observed": "colonial",
    "colony-established": "colonial", "colony-change": "colonial",
    "colony-population": "colonial", "production": "colonial", "mineral-exhaustion": "colonial",
    "retirement": "military", "commander-health": "military", "ship-construction": "military",
}
SOURCE_LABELS = {
    "save-log": "Player event log",
    "race-discovery": "Civilisation discovery record",
    "sync-observation": "Archive synchronisation observation",
}
ACCOUNT_TITLES = {
    "scientific": "Science account", "military": "Operations dispatch", "diplomatic": "Diplomatic record",
    "colonial": "From the settlements", "exploration": "From the charts",
}
EVENT_FIELDS = (
    "researchProject", "researchLead", "researchSite", "bodyName", "colonyName", "observationType",
    "companyName", "miningOutcome", "productionItem", "shipName", "shipClass", "commanderName",
    "healthObservation", "mineral", "previousTerrain", "newTerrain", "statedCause", "assignmentAtEvent", "researchField",
    "terraformingOutcome", "terraformingGas",
)
ASSIGNMENT_LABELS = {"assignment at retirement", "assignment prior to death", "assignment prior to retirement",
                     "assignment recorded in the health entry", "current assignment"}
RESEARCH_CATALOGUE_LABELS = {
    "researchField": "Research field in the technology catalogue",
    "researchPurpose": "Project description in the technology catalogue",
}
PARTICIPANT_FIELDS = (
    ("researchLead", "Science team lead"), ("companyName", "Civilian operator"),
    ("commanderName", "Commander"), ("shipName", "Vessel"),
)


def text(value, limit):
    if not isinstance(value, str):
        return ""
    normalized = " ".join(value.split())
    return "".join(char for char in normalized if char.isprintable())[:limit]


def event_report_templates(event):
    return {
        "templates": [{"id": key, "label": label} for key, label in TEMPLATES.items()],
        "defaultTemplate": select_template(event, None),
    } | report_options(REPORT_THEMES, REPORT_STYLES)


def report_preset(request):
    return report_selection(request, REPORT_THEMES, REPORT_STYLES)


def projected_rows(value, fields, limit):
    if not isinstance(value, (tuple, list)):
        return []
    rows = []
    for item in value[:limit]:
        if not isinstance(item, Mapping):
            continue
        row = {key: text(item.get(key), length) for key, length in fields}
        if not all(row.values()):
            continue
        rows.append(row)
    return rows


def approved_discovery_activity(value):
    if not isinstance(value, Mapping):
        return None
    clock_fields = (("gameDate", 10), ("gameDateTime", 32), ("record", 500))
    activity_fields = (("kind", 100), ("name", 180), *clock_fields)
    contemporaneous = []
    entries = value.get("contemporaneous")
    for item in entries[:10] if isinstance(entries, (tuple, list)) else ():
        rows = projected_rows([item], activity_fields, 1)
        if not rows:
            continue
        row = rows[0]
        where = item.get("namesDiscoveredSystem")
        if type(where) is bool:
            row["namesDiscoveredSystem"] = where
        appointment = projected_rows([item.get("lastRecordedAppointment")],
                                     (("name", 180), ("gameDate", 10), ("gameDateTime", 32)), 1)
        if appointment and calendar(appointment[0]["gameDate"]):
            row["lastRecordedAppointment"] = appointment[0]
        contemporaneous.append(row)
    activity = {
        "eventTime": text(value.get("eventTime"), 32),
        "attributionStatus": text(value.get("attributionStatus"), 80),
        "contemporaneous": contemporaneous,
        "laterSurvey": projected_rows(value.get("laterSurvey"), (("fleetName", 180), ("bodyName", 160), *clock_fields), 4),
    }
    return activity if any(activity.values()) else None


def approved_ship_presence(value):
    if not isinstance(value, Mapping) or not calendar(value.get("gameDate")):
        return None
    raw_fleets = value.get("fleets")
    total = value.get("shipCount")
    if not isinstance(raw_fleets, list) or type(total) is not int or not 0 <= total <= 1_000_000:
        return None
    fleets = []
    for fleet in raw_fleets[:16]:
        if not isinstance(fleet, Mapping) or not isinstance(fleet.get("ships"), list):
            continue
        ships = []
        for ship in fleet["ships"][:32]:
            if not isinstance(ship, Mapping) or not (name := text(ship.get("shipName"), 180)):
                continue
            commanders = [{"name": text(person.get("name"), 180), "rank": text(person.get("rank"), 80)}
                          for person in (ship.get("commanders") or [])[:4] if isinstance(person, Mapping) and text(person.get("name"), 180)]
            ships.append({"shipName": name, "commanders": commanders})
        if ships:
            fleets.append({"fleetName": text(fleet.get("fleetName"), 150), "ships": ships})
    return {"gameDate": value["gameDate"], "shipCount": total, "fleets": fleets,
            "omittedShips": max(0, total - sum(len(fleet["ships"]) for fleet in fleets))}


def project_event_outcome(details, source_evidence, kind):
    if kind in {"retirement", "commander-health"}:
        if "assignmentAtEvent" not in details:
            for row in details.get("recordDetails", []):
                if row["label"].casefold() in ASSIGNMENT_LABELS:
                    details["assignmentAtEvent"] = row["value"]
                    break
        status = source_evidence.get("personnelAssignmentStatus")
        assignment = details.get("assignmentAtEvent")
        if status in ("assigned", "unassigned", "unknown"):
            details["personnelAssignmentStatus"] = status
        elif assignment:
            details["personnelAssignmentStatus"] = "unassigned" if assignment.casefold().rstrip(".") == "unassigned" else "assigned"
        outcome = source_evidence.get("healthOutcome")
        if kind == "commander-health" and outcome in ("death", "forced-retirement", "ongoing-health-impact", "medical-problem"):
            details["healthOutcome"] = outcome
    elif kind == "mineral-exhaustion":
        all_deposits = source_evidence.get("allDepositsExhausted")
        if type(all_deposits) is bool:
            details["allDepositsExhausted"] = all_deposits
        elif source_evidence.get("eventTypeId") in (66, 376):
            details["allDepositsExhausted"] = source_evidence["eventTypeId"] == 376
    elif kind == "research":
        catalogue = {row["label"]: row["value"] for row in details.get("currentContext", {}).get("facts", [])}
        for key, label in RESEARCH_CATALOGUE_LABELS.items():
            if value := text(source_evidence.get(key), 420) or catalogue.get(label):
                details[key] = value


def approved_event_evidence(event, template, civilisation_name=None):
    source_evidence = event.get("evidence")
    source_evidence = source_evidence if isinstance(source_evidence, Mapping) else {}
    source = text(source_evidence.get("source"), 40)
    if source not in EVENT_EVIDENCE_SOURCES:
        source = text(event.get("provenance"), 40)
    identifier, kind, title = (text(event.get(key), limit) for key, limit in (
        ("id", 180), ("kind", 80), ("title", 240),
    ))
    if not identifier or not kind or not title or source not in EVENT_EVIDENCE_SOURCES:
        raise ArchiveError("event_evidence_missing", "This event has no verified archive record for report generation.")
    day = event.get("gameDate")
    system_name = text(event.get("systemName"), 160) or None
    details = {key: value for key in EVENT_FIELDS if (value := text(source_evidence.get(key), 180))}
    for key, source_key in (("researchSite", "reportedLocation"), ("companyName", "civilianOperator"),
                            ("miningOutcome", "civilianMiningActivity")):
        if key not in details and (value := text(source_evidence.get(source_key), 180)):
            details[key] = value
    if kind in {"colony", "colony-population"} and source == "sync-observation":
        profile = colony_profile_evidence(source_evidence.get("colonyProfile"))
        if profile:
            details["colonyProfile"] = profile
    if source == "save-log":
        age = source_evidence.get("ageYears")
        if kind == "retirement" and type(age) is int and 0 <= age <= 999:
            details["ageYears"] = age
        complexes = source_evidence.get("miningComplexes")
        if kind == "civilian-colony" and type(complexes) is int and 0 <= complexes <= 1_000_000:
            details["miningComplexes"] = complexes
        log_entry = text(source_evidence.get("logText"), 900)
        if log_entry:
            details["logEntry"] = log_entry
    participants = projected_rows(source_evidence.get("participants"), (("name", 180), ("role", 100)), 12)
    names = {item["name"] for item in participants}
    participants.extend({"name": details[key], "role": role} for key, role in PARTICIPANT_FIELDS if key in details and details[key] not in names)
    if participants:
        details["participants"] = participants
    fact_fields = (("label", 110), ("value", 420))
    rows = projected_rows(source_evidence.get("recordDetails"), fact_fields, 16)
    if rows:
        details["recordDetails"] = rows
    related = projected_rows(source_evidence.get("relatedRecords"), (
        ("title", 240), ("gameDate", 10), ("summary", 500), ("provenance", 70),
    ), 8)
    related = sorted([row for row in related if calendar(row["gameDate"])], key=lambda row: row["gameDate"])
    if related:
        details["relatedRecords"] = related
    latest = source_evidence.get("currentContext")
    if isinstance(latest, Mapping) and calendar(latest.get("gameDate")):
        rows = projected_rows(latest.get("facts"), fact_fields, 14)
        if rows:
            details["currentContext"] = {"gameDate": latest["gameDate"], "facts": rows}
    if source == "save-log":
        project_event_outcome(details, source_evidence, kind)
    if source == "race-discovery":
        if activity := approved_discovery_activity(source_evidence.get("discoveryActivity")):
            details["discoveryActivity"] = activity
        if presence := approved_ship_presence(source_evidence.get("currentPresence")):
            details["currentPresence"] = presence
    body = details.get("bodyName") or details.get("researchSite")
    location = text(source_evidence.get("locationLabel"), 240) or ", ".join(dict.fromkeys(value for value in (body, system_name) if value))
    if location:
        details["location"] = location
    if name := text(civilisation_name, 180):
        details["civilisationName"] = name
    evidence = {
        "eventId": identifier, "kind": kind, "title": title, "source": source,
        "gameDate": day if calendar(day) else None,
        "systemName": system_name, "summary": text(event.get("summary"), 600) or None,
        "template": template,
    } | details
    if lead := documented_lead(evidence):
        evidence["eventLead"] = lead
    return evidence


def colony_profile_evidence(profile):
    if not isinstance(profile, Mapping):
        return None
    label = text(profile.get("label"), 100)
    if not label:
        return None
    population = profile.get("populationMillions")
    if type(population) not in (int, float) or not 0 <= population < float("inf"):
        population = None
    listed = profile.get("facilities")
    facilities = None
    if isinstance(listed, list):
        facilities = []
        for item in listed[:36]:
            if not isinstance(item, Mapping):
                continue
            name, amount = text(item.get("name"), 160), item.get("amount")
            if name and type(amount) in (int, float) and 0 < amount < float("inf"):
                facilities.append({"name": name, "amount": amount})
    return {
        "label": label, "description": text(profile.get("description"), 500),
        "populationMillions": population, "facilities": facilities,
    }


def colony_profile_lines(profile):
    population = profile["populationMillions"]
    return [
        f"Facility-based profile   {profile['label']}",
        profile["description"],
        f"Population   {population:,.8g} million" if population is not None else None,
        *(f"{facility['name']}   {facility['amount']:,.8g}" for facility in profile["facilities"] or []),
    ]


def select_template(event, template):
    if template is None:
        return DEFAULT_STYLES.get(text(event.get("kind"), 80), "exploration")
    if not isinstance(template, str) or template not in TEMPLATES:
        raise ArchiveError("input_invalid", "Choose a supported event report template.")
    return template


def date_heading(source):
    return "Observation date" if source == "sync-observation" else "Event date"


def briefing_facts(evidence):
    source = evidence["source"]
    people = evidence.get("participants", [])
    involved = [f"{item['name']} ({item['role'].lower()})" for item in people]
    issuer = evidence.get("civilisationName")
    when = display_date(evidence["gameDate"]) or "Unrecorded"
    facts = [{"label": date_heading(source), "value": when},
             {"label": "Location", "value": evidence.get("location") or "Unrecorded"}]
    if issuer:
        facts.append({"label": "Civilisation", "value": issuer})
    if involved or source != "sync-observation":
        missing = "Discovering ship and crew unrecorded" if source == "race-discovery" else "No participants named in the retained entry"
        if source == "race-discovery" and evidence.get("discoveryActivity", {}).get("contemporaneous"):
            missing = "Discoverer unconfirmed. Related activity is dated below."
        facts.append({"label": "Participants", "value": ", ".join(involved) if involved else missing})
    if terrain := evidence.get("newTerrain"):
        before = evidence.get("previousTerrain")
        facts.append({"label": "Terrain", "value": f"{before} to {terrain}" if before else terrain})
    facts.append({"label": "Source", "value": SOURCE_LABELS[source]})
    return facts


def record_sections(evidence, account):
    source = evidence["source"]
    sections = []
    account_text = " ".join(account).casefold()
    if details := evidence.get("recordDetails"):
        in_brief = {item["value"].casefold() for item in briefing_facts(evidence)} | {evidence["title"].casefold()}
        facts = [f"{row['label']}  ·  {row['value']}" for row in details
                 if row["value"].casefold() not in in_brief and row["value"].casefold() not in account_text]
        if facts:
            sections.append(section("Details from the record", "record", *facts))
    if evidence.get("colonyProfile"):
        sections.append(section("Facility and population record", "record", *colony_profile_lines(evidence["colonyProfile"])))
    if related := evidence.get("relatedRecords"):
        sections.append(section("Related records", "record", *(
            f"{display_date(row['gameDate'])}  ·  {row['title']}. {row['summary']}" for row in related
        )))
    if latest := evidence.get("currentContext"):
        facts = [
            f"{row['label']}  ·  {row['value']}" for row in latest["facts"]
            if row["label"] not in RESEARCH_CATALOGUE_LABELS.values() or row["value"].casefold() not in account_text
        ]
        if facts:
            sections.append(section(f"Archive context · {display_date(latest['gameDate'])}", "record", *facts))
    current = evidence.get("currentContext") or {}
    has_ship_register = any(row["label"] == "Own ships present at latest sync" for row in current.get("facts", []))
    if (presence := evidence.get("currentPresence")) and presence["shipCount"] and not has_ship_register:
        counts = [f"{presence['shipCount']:,} owned ships recorded in this system at the snapshot date."]
        for fleet in presence["fleets"][:3]:
            # Prefer a named ship with assigned command when there are several hulls.
            ship = next((known for known in fleet["ships"] if known["commanders"]), fleet["ships"][0])
            commanders = ", ".join(" ".join(value for value in (person["rank"], person["name"]) if value)
                                   for person in ship["commanders"])
            vessel = ship["shipName"] + (f", commanded by {commanders}" if commanders else "")
            counts.append(f"{fleet['fleetName']}  ·  {vessel}" if fleet["fleetName"] else vessel)
        sections.append(section(f"Ship register · {display_date(presence['gameDate'])}", "record", *counts))
    if source == "sync-observation":
        sections.append(section("Date of record", "record", "The observation date marks the first sync that recorded the change. The foundation or arrival date is unknown."))
    line = evidence.get("logEntry")
    if line and line not in account:
        sections.append(section("From the Aurora event log", "source", line))
    return sections


def prepare_event_report(*, event, campaign, branding=None, report_metadata=None, template=None,
                         narrative=None, now=None, preset=None):
    """Keep the evidence ledger distinct from the account and the imagined scene."""
    template = select_template(event, template)
    report_metadata = report_metadata or {}
    identity = report_metadata.get("civilisationIdentity", campaign.get("identity") or {})
    branding = report_metadata.get("branding", branding or {})
    civilisation = identity.get("raceTitle") or identity.get("raceName")
    evidence = approved_event_evidence(event, template, civilisation)
    issuer = text(branding.get("name") or civilisation, 180)
    directorate = text(branding.get("department") or branding.get("organisation"), 120)
    source, day = evidence["source"], evidence["gameDate"]
    headline, account = offline_story(evidence)
    provider, model = "local", None
    provenance = {"observations": source, "composition": "offline historical account", "account": {"method": "local"}}
    scene = offline_reconstruction(evidence)
    fiction_provider = "local"
    if narrative:
        hosted_account = narrative.get("account")
        hosted_scene = fiction_paragraphs(narrative.get("vignette"))
        requested_model = text(narrative.get("model"), 128) or None
        provenance["ai"] = {
            "provider": "openai", "model": requested_model,
            "requestId": narrative.get("request_id"), "responseId": narrative.get("response_id"),
        }
        if hosted_account or hosted_scene:
            provider, model = "openai", requested_model
        if hosted_account:
            account = ([evidence["eventLead"]] if evidence.get("eventLead") else []) + hosted_account
            provenance["account"]["method"] = "openai"
            provenance["composition"] = "AI-assisted historical account"
        if hosted_scene:
            scene = hosted_scene
            fiction_provider = "openai"
        if not hosted_account and not hosted_scene:
            provenance["writingNotice"] = "OpenAI returned no usable report text. The Archive wrote this report offline from the event evidence."
        elif not hosted_account:
            provenance["writingNotice"] = "The Archive wrote the factual account offline. OpenAI supplied the reconstruction."
        elif not hosted_scene and scene:
            provenance["writingNotice"] = "OpenAI supplied the factual account. The Archive wrote the reconstruction offline."
    preset = preset if preset is not None else report_preset({})
    account_title, layout = REPORT_FORMATS.get(preset["reportStyle"], (ACCOUNT_TITLES[template], "archive"))
    supporting = record_sections(evidence, account)
    focus = [f"{label} · {value}" for label, key in REPORT_FOCUS.get(preset["reportTheme"], ())
             if (value := text(evidence.get(key), 350))]
    if focus:
        supporting.insert(0, section(preset["reportThemeLabel"], "record", *focus))
    if preset["reportStyle"] == "annotated-record":
        supporting.sort(key=lambda part: part["kind"] != "source")
    if preset["reportStyle"] == "timeline-brief":
        supporting.sort(key=lambda part: part["title"] not in ("Related records", "Date of record"))
    assessed = section(account_title, "account", *account)
    sections = [*supporting, assessed] if layout == "record" else [assessed, *supporting]
    if scene:
        fiction = reconstruction(*scene)
        sections.append(fiction)
        provenance["fiction"] = {"label": fiction["title"], "method": fiction_provider, "scope": "incident"}
    label = TEMPLATES[template]
    presentation = {"presentationLayout": layout} if layout != "archive" or preset["reportThemeDirection"] else {}
    return {
        "schemaVersion": SCHEMA, "eventId": evidence["eventId"],
        "gameId": campaign.get("gameId"), "raceId": campaign.get("raceId"),
        "kind": evidence["kind"], "template": template, "reportType": label,
        "title": f"{headline} · {label}", "headline": headline,
        "subtitle": evidence.get("location") or "Historical Archive",
        "issuer": issuer or "Galactic Exploration Archive",
        "directorate": directorate or "Historical Registry", "gameDate": day,
        "generatedAtUtc": now if isinstance(now, str) else (now or datetime.now(timezone.utc)).isoformat(),
        "provenance": provenance, "evidence": evidence, "briefing": briefing_facts(evidence), "sections": sections,
        "provider": provider, "model": model,
    } | report_metadata | preset | presentation


def fact_panel(document, styles, width):
    from reportlab.lib import colors
    from reportlab.platypus import Table, TableStyle
    from survey_pdf import RULE, para

    facts = [item for item in document["briefing"] if item["label"] != "Participants"]
    participants = [item for item in document["briefing"] if item["label"] == "Participants"]
    wide = []
    for item in participants:
        value = para(item["value"], styles["fact_value"])
        if value.wrap(width / 2 - 22, 100)[1] > 2 * styles["fact_value"].leading:
            wide.append(item)
        else:
            facts.append(item)
    groups = [facts[index:index + 2] for index in range(0, len(facts), 2)]
    groups.extend([item] for item in wide)
    rows = []
    spans = []
    for index, group in enumerate(groups):
        row = [[para(item["label"], styles["fact_label"]), para(item["value"], styles["fact_value"])] for item in group]
        if len(row) == 1:
            row.append("")
            spans.append(("SPAN", (0, index), (1, index)))
        rows.append(row)

    table = Table(rows, colWidths=[width / 2, width / 2], hAlign="LEFT", splitInRow=1)
    table.setStyle(TableStyle(spans + [
        ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#132F3D")),
        ("LINEBEFORE", (0, 0), (0, -1), 1.2, RULE),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LEFTPADDING", (0, 0), (-1, -1), 11),
        ("RIGHTPADDING", (0, 0), (-1, -1), 11),
        ("TOPPADDING", (0, 0), (-1, -1), 5),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
        ("INNERGRID", (0, 0), (-1, -1), 0.35, colors.HexColor("#254552")),
    ]))
    return table


def render_event_pdf(document, *, artwork=None, emblem=None, narrative_first=False):
    """Typeset a selectable-text field report with the existing archive styles."""
    try:
        from reportlab.lib import colors
        from reportlab.lib.pagesizes import A4, landscape
        from reportlab.lib.styles import ParagraphStyle
        from reportlab.platypus import BaseDocTemplate, KeepTogether, Spacer, Table, TableStyle
        from reportlab.platypus.doctemplate import LayoutError
        from survey_pdf import FOOTER, HEADER, MARGIN, RULE, append_plate, page_template, para, title_branding, type_styles

        layout = document.get("presentationLayout")
        compact = layout == "compact"
        narrative_first = narrative_first or layout == "feature"
        styles = type_styles(document)
        styles["title"] = ParagraphStyle("event-title", parent=styles["title"], fontSize=27 if compact else 30,
                                         leading=30 if compact else 33, spaceAfter=7)
        styles["section"] = ParagraphStyle(
            "event-section", parent=styles["section"], fontSize=15.5, leading=19, spaceBefore=11, spaceAfter=4,
        )
        styles["body"] = ParagraphStyle(
            "event-body", parent=styles["body"], leading=13.6 if compact else 15.4,
            spaceAfter=4 if compact else 6, allowWidows=0, allowOrphans=0,
        )
        styles["reading"] = ParagraphStyle(
            "event-reading", parent=styles["reading"], leading=13.6, spaceAfter=3, allowWidows=0, allowOrphans=0,
        )
        styles["source"] = ParagraphStyle(
            "event-source", parent=styles["caption"], leading=13, spaceBefore=0, allowWidows=0, allowOrphans=0,
        )
        styles["fact_label"] = ParagraphStyle(
            "event-fact-label", parent=styles["subheading"], spaceBefore=0, spaceAfter=1, fontSize=9.5, leading=11,
        )
        if layout == "record":
            styles["fact_label"].fontName = "Courier"
        styles["fact_value"] = ParagraphStyle(
            "event-fact-value", parent=styles["body"], spaceBefore=0, spaceAfter=0, fontSize=10.5, leading=13,
        )
        title_kicker = ParagraphStyle("event-title-kicker", parent=styles["eyebrow"], spaceAfter=4, keepWithNext=True)
        scene_label = ParagraphStyle("event-scene-label", parent=styles["eyebrow"], spaceAfter=3, keepWithNext=True)
        scene_title = ParagraphStyle("event-scene-title", parent=styles["section"], spaceBefore=0)
        width = A4[0] - 2 * MARGIN
        frame_height = A4[1] - HEADER - FOOTER
        buffer = BytesIO()
        pdf = BaseDocTemplate(
            buffer, pagesize=A4, title=document["title"], author=document["issuer"],
            subject=document["subtitle"], allowSplitting=True,
        )
        pdf.addPageTemplates([page_template("event", A4, document, emblem)])
        elements = [
            Spacer(1, 7), para(document["reportType"].upper(), title_kicker),
            para(document["headline"], styles["title"]), *title_branding(document, styles),
        ]
        if layout:
            labels = " · ".join(filter(None, (document.get("reportThemeLabel"), document.get("reportStyleLabel"))))
            if labels:
                elements.append(para(labels, styles["subtitle"]))
        facts = fact_panel(document, styles, width)
        if not narrative_first:
            elements.extend([Spacer(1, 6), facts])
        supporting = []
        for part in document["sections"]:
            kind = part["kind"]
            style = styles[{"record": "reading", "source": "source"}.get(kind, "body")]
            paragraphs = [para(line, style) for line in part["paragraphs"]]
            if not paragraphs:
                continue
            if kind in ("record", "source"):
                supporting.extend([para(part["title"], styles["section"]), *paragraphs])
                continue
            if kind != "fiction":
                elements.extend([*supporting, para(part["title"], styles["section"]), *paragraphs])
                supporting.clear()
                continue

            scene = [para("FICTIONAL SCENE", scene_label), para(part["title"], scene_title), *paragraphs]
            panel = Table([[scene]], colWidths=[width], hAlign="LEFT", spaceBefore=11, style=TableStyle([
                ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#132F3D")),
                ("LINEBEFORE", (0, 0), (0, -1), 1.2, RULE),
                ("LEFTPADDING", (0, 0), (-1, -1), 12),
                ("RIGHTPADDING", (0, 0), (-1, -1), 12),
                ("TOPPADDING", (0, 0), (-1, -1), 9),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 8),
            ]))
            scene_height = panel.wrap(width, frame_height)[1] + panel.getSpaceBefore()
            # Keep a modest amount of surrounding evidence with a scene that moves to page two.
            supporting_height = sum(
                block.wrap(width, frame_height)[1] + block.getSpaceBefore() + block.getSpaceAfter()
                for block in supporting
            )
            if supporting and supporting_height + scene_height <= frame_height * 0.65:
                elements.append(KeepTogether([*supporting, panel]))
            elif scene_height <= frame_height:
                elements.extend([*supporting, KeepTogether([panel])])
            else:
                elements.extend([*supporting, *scene])
            supporting.clear()
        if narrative_first:
            elements.extend([para("From the archive", styles["section"]), facts])
        elements.extend(supporting)
        if artwork:
            pdf.addPageTemplates([
                page_template("plate-portrait", A4, document, emblem),
                page_template("plate-landscape", landscape(A4), document, emblem),
            ])
            append_plate(elements, styles, {
                "bytes": artwork, "kind": "custom", "title": document.get("artworkTitle", "Event artwork"),
                "caption": document.get("artworkCaption", "This illustration provides context for the recorded event."),
            }, following_template="event")
        pdf.build(elements)
        return buffer.getvalue()
    except ImportError as exc:
        raise ArchiveError("pdf_unavailable", "The PDF runtime is missing. Reapply the application update.") from exc
    except (OSError, ValueError, LayoutError) as exc:
        raise ArchiveError("report_render_failed", "The event report could not be rendered.") from exc


def compose_event_report(*, event, campaign, branding=None, report_metadata=None, template=None,
                         provider="local", model=None, artwork=None, emblem=None, now=None, preset=None):
    """Prepare PDF and document bytes before the transaction that saves them."""
    if provider not in ("local", "openai"):
        raise ArchiveError("input_invalid", "Choose local or OpenAI event report generation.")
    chosen = select_template(event, template)
    preset = preset if preset is not None else report_preset({})
    narrative = None
    if provider == "openai":
        identity = (report_metadata or {}).get("civilisationIdentity", campaign.get("identity") or {})
        evidence = approved_event_evidence(event, chosen, identity.get("raceTitle") or identity.get("raceName"))
        try:
            direction = " ".join(filter(None, (preset["reportThemeDirection"], preset["reportStyleDirection"])))
            narrative = generate_event_narrative(evidence, model=model, preset_direction=direction)
        except AIProviderError as exc:
            raise ArchiveError(exc.code, str(exc)) from exc
    document = prepare_event_report(
        event=event, campaign=campaign, branding=branding, report_metadata=report_metadata,
        template=chosen, narrative=narrative, now=now, preset=preset,
    )
    return {"document": document, "pdf": render_event_pdf(document, artwork=artwork, emblem=emblem), "model": document["model"]}
