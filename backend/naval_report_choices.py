"""Report focus and writing formats for ships, classes, and fleets."""

from survey_report import display_date, section


DEFAULT = "archive-standard"
SHIP_THEMES = {
    DEFAULT: ("Archive standard", "Give a balanced account of the design and available service record."),
    "hull-architecture": ("Hull architecture", "Lead with hull type, displacement, and designed capacity. Relate the named fittings to their documented functions."),
    "propulsion-endurance": ("Propulsion and endurance", "Lead with propulsion, fuel, range, and deployment specifications. Distinguish design figures from stores on hand."),
    "protection-signatures": ("Protection and signatures", "Lead with armour, shields, and recorded signatures. Distinguish the class design from the condition of the individual hull."),
    "maintenance-readiness": ("Maintenance and readiness", "Lead with the available maintenance and damage evidence. Use current readings when present, and leave operational readiness unknown where no record supports it."),
    "logistics-capacity": ("Logistics and carrying capacity", "Lead with cargo, hangar, troop or colonist capacity and available supply records. Avoid inferring a load from a capacity."),
    "people-at-sea": ("Crew and command", "Lead with crew complement, recorded assignment and any named commander. Keep designed, actual and unknown figures distinct."),
    "sensors-survey": ("Sensors and survey", "Lead with recorded sensor and survey facilities. Tie observations to the documented design and avoid inventing discoveries."),
    "shipbuilding": ("Shipbuilding and refits", "Lead with class cost, purpose, fit, and recorded build or refit information. Discuss only documented build and service dates."),
    "campaign-technology": ("Campaign-designed equipment", "Lead with the named campaign-designed components and identify any prototype origin only when recorded."),
    "service-record": ("Service record", "Lead with the named ship's posting and recorded condition, or the class's visible roster for a class report. Keep prior service unknown when unsupported."),
}
FLEET_THEMES = {
    DEFAULT: ("Archive standard", "Give a balanced account of the fleet's command, composition and recorded orders."),
    "order-of-battle": ("Order of battle", "Lead with the recorded class mixture, fleet size and attached subfleets. Keep roles tied to documented hull types."),
    "movement-and-tasking": ("Movement and tasking", "Lead with current position and planned destinations, keeping recorded position and queued orders distinct."),
    "standing-orders": ("Standing orders", "Focus on the fleet's standing and conditional instructions. Clearly separate enabled, suppressed, and inherited instructions."),
    "formation": ("Formation and coordination", "Focus on recorded formation orders and grouping. Leave positions and tactics unspecified where the record does."),
    "command-network": ("Command network", "Focus on hierarchy, named commander, parent fleet, and dedicated subfleets."),
    "logistics-endurance": ("Logistics and endurance", "Focus on the recorded stores and fuel carrying capacity, speed, and supply-related orders. Avoid implying unsupported range or shortages."),
    "crew-complement": ("Crew complement", "Focus on observed crew totals, participating ships and named officers. Leave individual staffing unknown when the fleet record does not provide it."),
    "civil-operations": ("Civil operations", "Focus on documented commercial designs, public-service or freight assignments and the recorded operator where supplied."),
    "mission-readiness": ("Mission readiness", "Focus on what the recorded composition, stores and instructions show about preparation. Leave capability or readiness uncertain where evidence is unavailable."),
    "expedition-support": ("Expedition support", "Focus on recorded mission and survey-related orders and accompanying hulls, without inventing discoveries or outcomes."),
}
REPORT_STYLES = {
    DEFAULT: ("Archive report", "Use the standard concise in-universe report voice."),
    "command-brief": ("Command briefing", "Write for a commander. Put the main observation first in a short standalone paragraph, then give context in clipped sentences."),
    "engineering-memo": ("Engineering memorandum", "Use practical engineering language and direct statements. Give the technical basis first when relevant, distinguishing readings and specified limits."),
    "watch-log": ("Watch log", "Write concise entries for the single documented snapshot. Present observations in order without inventing times, witnesses, or earlier entries."),
    "service-register": ("Service register", "Write in terse registry language. Identify the subject, posting and dated state with consistent terminology."),
    "public-bulletin": ("Public information bulletin", "Use plain language for civilian readers and explain specialist terms on first use where relevant."),
    "documentary-profile": ("Documentary profile", "Use continuous, readable third-person prose with a well-grounded opening. Connect the facts without fictional scenes or dialogue in the account."),
    "catalogue-entry": ("Exhibition catalogue", "Write a short accessible catalogue entry that explains the context and calls attention to characteristic documented features."),
    "evidence-audit": ("Evidence audit", "Use precise, source-conscious language. Make the known observations and gaps in the records easy to distinguish."),
    "fact-sheet": ("Fact sheet", "Use short, self-contained statements that a reader can scan. Keep exact units where they are relevant."),
    "executive-digest": ("Executive digest", "Summarise only the most consequential evidence in two brief paragraphs, with details left to the report tables."),
}

STYLE_HEADINGS = {
    "command-brief": "Command briefing", "engineering-memo": "Engineering memorandum", "watch-log": "Recorded watch entry",
    "service-register": "Service register entry", "public-bulletin": "Public information bulletin",
    "documentary-profile": "Documentary profile", "catalogue-entry": "Catalogue note", "evidence-audit": "Evidence and coverage",
    "fact-sheet": "Key observations", "executive-digest": "Executive digest",
}
AUDIT_FIELDS = {
    "classDesign": "class design", "components": "component list", "componentNames": "component names",
    "hulls": "active hulls", "roster": "ship roster", "movementOrders": "movement orders",
    "standingOrders": "standing orders", "formationOrders": "formation orders",
}

SHIP_FOCUS = {
    "hull-architecture": ("Class design", "Other fitted components"),
    "propulsion-endurance": ("Propulsion and endurance", "Individual ship condition"),
    "protection-signatures": ("Protection, signatures, and sensors", "Damage and repair queue"),
    "maintenance-readiness": ("Damage and repair queue", "Individual ship condition", "Class design"),
    "logistics-capacity": ("Class design", "Individual ship condition", "Propulsion and endurance"),
    "people-at-sea": ("Individual ship condition", "Roster at time of sync", "Class design"),
    "sensors-survey": ("Protection, signatures, and sensors", "Campaign-designed components"),
    "shipbuilding": ("Class design", "Campaign-designed components", "Other fitted components"),
    "campaign-technology": ("Campaign-designed components", "Other fitted components"),
    "service-record": ("Individual ship condition", "Roster at time of sync", "Damage and repair queue"),
}
FLEET_FOCUS = {
    "order-of-battle": ("Fleet composition", "Attached subfleets", "Ship roster"),
    "movement-and-tasking": ("Movement queue", "Standing and conditional orders"),
    "standing-orders": ("Standing and conditional orders", "Movement queue"),
    "formation": ("Formation orders", "Attached subfleets", "Fleet composition"),
    "command-network": ("Attached subfleets", "Ship roster", "Fleet composition"),
    "logistics-endurance": ("Fleet composition", "Movement queue"),
    "crew-complement": ("Ship roster", "Fleet composition"),
    "civil-operations": ("Ship roster", "Fleet composition", "Movement queue"),
    "mission-readiness": ("Standing and conditional orders", "Movement queue", "Fleet composition"),
    "expedition-support": ("Movement queue", "Fleet composition", "Ship roster"),
}


def writing_instructions(instructions, choices):
    if choices["reportTheme"] != DEFAULT:
        instructions += f" Report focus: {choices['reportThemeDirection']}"
    if choices["reportStyle"] != DEFAULT:
        instructions += f" Writing style: {choices['reportStyleDirection']}"
    return instructions


def arranged_sections(title, paragraphs, recorded, evidence, choices, *, fleet=False, offline=False):
    theme, style = choices["reportTheme"], choices["reportStyle"]
    focus = (FLEET_FOCUS if fleet else SHIP_FOCUS).get(theme, ())
    order = {heading: index for index, heading in enumerate(focus)}
    recorded = sorted(recorded, key=lambda part: order.get(part["title"], len(order)))
    if offline:
        paragraphs = offline_format(paragraphs, evidence, style)
    title = STYLE_HEADINGS.get(style, title)
    if focus:
        title += " · " + choices["reportThemeLabel"]
    return [section(title, "account", *paragraphs), *recorded]


def offline_format(paragraphs, evidence, style):
    date = display_date(evidence["snapshotDate"])
    if style == "watch-log":
        return [f"{date or 'Date unavailable'} · {paragraphs[0]}", *paragraphs[1:]]
    if style == "service-register":
        header = " · ".join(filter(None, (evidence["name"], date)))
        return [header, *paragraphs]
    if style == "documentary-profile":
        return [" ".join(paragraphs)]
    if style == "public-bulletin":
        return ["This bulletin reflects the latest available archive snapshot.", *paragraphs]
    if style == "catalogue-entry":
        design = evidence.get("design") or {}
        category = design.get("hullType") or evidence.get("fleetKind") or "Ship design"
        return [f"Catalogue entry · {category.capitalize() if category.islower() else category}", " ".join(paragraphs)]
    if style == "engineering-memo":
        return [*paragraphs, "The supporting record gives the measurements and entries available for review."]
    if style == "evidence-audit":
        coverage = evidence.get("coverage", {})
        gaps = [label for key, label in AUDIT_FIELDS.items() if coverage.get(key) is False]
        return [*paragraphs, f"Unavailable records in this snapshot: {', '.join(gaps)}."] if gaps else paragraphs
    if style == "fact-sheet":
        return [f"• {paragraph}" for paragraph in paragraphs]
    if style == "command-brief" and len(paragraphs) > 1:
        return [paragraphs[0], " ".join(paragraphs[1:])]
    if style == "executive-digest":
        return paragraphs[:2]
    return paragraphs
