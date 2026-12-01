"""Approved source excerpts, named participants and dated event context."""

import re


TERRAFORMING_EVENTS = {
    76: ("Gas Removed", "Atmospheric gas removal reported", "gas-removal-report"),
    77: ("Terraforming Report", "Terraforming report recorded", "gas-addition-report"),
    81: ("Ice Sheet Melted", "Ice sheet melted", "ice-melted"),
    179: ("Breathable Atmosphere", "Atmosphere became breathable", "breathable-atmosphere"),
    316: ("Ice Sheet Frozen", "Ice sheet froze", "ice-frozen"),
}
_GAS_EVENTS = (
    (77, "gas-addition-target", "Gas addition reached the required level",
     r"Addition of ([^\r\n]{1,80}?) to the atmosphere of ([^\r\n]{1,160}?) has reached the required level"),
    (76, "gas-removal-target", "Gas removal reached the required level",
     r"Removal of ([^\r\n]{1,80}?) from the atmosphere of ([^\r\n]{1,160}?) has reached the required level"),
    (76, "gas-removed", "All traces of the gas were removed",
     r"All traces of ([^\r\n]{1,80}?) have been removed from the atmosphere of ([^\r\n]{1,160}?)"),
)
_ENVIRONMENT_SITES = {
    81: r"(?:The )?ice sheet (?:on|of) ([^\r\n]{1,160}?) (?:has )?melted",
    179: r"(?:The )?atmosphere of ([^\r\n]{1,160}?) (?:is now|has become) breathable",
    316: r"(?:The )?ice sheet (?:on|of) ([^\r\n]{1,160}?) (?:has )?frozen",
}
_RESEARCH_TEAM = re.compile(
    r"A science team led by ([^\r\n]{1,140}?) working on ([^\r\n]{1,140}?) "
    r"has completed research into ([^\r\n]{1,180}?)\.?",
    re.IGNORECASE,
)
_MINE_REMOVAL = re.compile(
    r"([^\r\n]{1,140}?) has exhausted all mineral deposits\. Therefore, the civilian mining complexes "
    r"at ([^\r\n]{1,160}?) have been disbanded and the colony has been removed\.?",
    re.IGNORECASE,
)
_MINE_EXPANSION = re.compile(
    r"([^\r\n]{1,160}?) on ([^\r\n]{1,140}?) has been expanded to (\d{1,7}) +mining complexes\.?",
    re.IGNORECASE,
)
_TERRAIN_CHANGE = re.compile(
    r"(?:(Due to a change in environmental conditions|Due to a loss of atmospheric pressure|"
    r"Due to terraforming|As a result of terraforming), +)?"
    r"(?:the )?dominant terrain on "
    r"([^\r\n]{1,140}?) has changed from ([^\r\n]{1,100}?) to ([^\r\n]{1,100}?)\.?",
    re.IGNORECASE,
)


def readable(value):
    return " ".join(value.split()) if isinstance(value, str) else ""


def fact(label, value):
    return {"label": label, "value": value}


def location_label(body, system):
    return ", ".join(value for value in (body, system) if value)


def terraforming_detail(source_id, message):
    catalogue_name, title, outcome = TERRAFORMING_EVENTS[source_id]
    details = {}
    report = readable(message)
    if not report.isprintable() or len(report) > 800:
        report = ""
    description = title
    for event_id, gas_outcome, gas_description, pattern in _GAS_EVENTS:
        if event_id == source_id and (match := re.fullmatch(pattern + r"[.!]?", report, re.I)):
            gas, colony = match.groups()
            details.update(terraformingGas=gas, reportedLocation=colony)
            outcome, description = gas_outcome, gas_description
            break
    if (pattern := _ENVIRONMENT_SITES.get(source_id)) and (match := re.fullmatch(pattern + r"[.!]?", report, re.I)):
        details["reportedLocation"] = match[1]
    facts = [fact("Recorded outcome", description)]
    if gas := details.get("terraformingGas"):
        facts.append(fact("Atmospheric gas", gas))
    if report:
        details["logText"] = report
    details.update(terraformingOutcome=outcome, recordDetails=facts)
    return report or f"The player log has an entry marked “{catalogue_name}”.", details


def scope_detail(kind, source_id, message, system):
    """Keep exact excerpts only from supported, strictly parsed log templates."""
    if not isinstance(message, str) or len(message) > 800:
        return None, {}
    message = message.strip()
    system_name = system["name"] if system else None
    if kind == "terrain" and source_id == 284:
        match = _TERRAIN_CHANGE.fullmatch(message)
        if match:
            cause, planet, former, later = map(readable, match.groups())
            terraforming_related = "terraforming" in cause.casefold()
            stated_cause = "Terraforming" if terraforming_related else cause.casefold().removeprefix("due to ").capitalize()
            facts = [
                fact("Previous dominant terrain", former), fact("New dominant terrain", later),
            ]
            if cause:
                facts.append(fact("Cause stated in the event log", stated_cause))
            return (
                f"The player log recorded a change in dominant terrain on {planet} from {former} to {later}.",
                {
                    "bodyName": planet, "locationLabel": location_label(planet, system_name), "logText": message,
                    "previousTerrain": former, "newTerrain": later, "recordDetails": facts,
                    **({"statedCause": stated_cause} if cause else {}),
                    **({"terraformingRelated": True} if terraforming_related else {}),
                },
            )
    if kind == "research":
        match = _RESEARCH_TEAM.fullmatch(message)
        if match:
            lead, planet, project = map(readable, match.groups())
            return (
                f"A science team led by {lead} completed {project} on {planet}.",
                {
                    "researchProject": project, "reportedLocation": planet, "logText": message,
                    "locationLabel": location_label(planet, system_name),
                    "participants": [{"role": "Science team lead", "name": lead}],
                    "recordDetails": [fact("Research project", project), fact("Activity", "Research completed")],
                },
            )
    if kind != "civilian-colony" or not system_name:
        return None, {}
    match = _MINE_REMOVAL.fullmatch(message) if source_id == 211 else None
    if match:
        body, operator = map(readable, match.groups())
        return (
            f"All mineral deposits on {body} were exhausted. {operator}'s mining complexes were disbanded and its colony was removed.",
            {
                "bodyName": body, "civilianOperator": operator, "civilianMiningActivity": "closure", "logText": message,
                "locationLabel": location_label(body, system_name),
                "participants": [{"role": "Civilian operator", "name": operator}],
                "recordDetails": [
                    fact("Recorded site", body), fact("Mineral deposits", "All exhausted"),
                    fact("Outcome", "Mining complexes disbanded and colony removed"),
                ],
            },
        )
    match = _MINE_EXPANSION.fullmatch(message) if source_id == 380 else None
    if match:
        operator, body, count = map(readable, match.groups())
        amount = int(count)
        return (
            f"{operator} expanded its mining operation on {body} to {amount:,} complexes.",
            {
                "bodyName": body, "civilianOperator": operator, "civilianMiningActivity": "expansion",
                "miningComplexes": amount, "logText": message,
                "locationLabel": location_label(body, system_name),
                "participants": [{"role": "Civilian operator", "name": operator}],
                "recordDetails": [fact("Recorded site", body), fact("Mining complexes after expansion", f"{amount:,}")],
            },
        )
    return None, {}


def related_record(event, *, provenance=None):
    return {
        "title": event["title"], "gameDate": event["gameDate"], "summary": event["summary"],
        "provenance": provenance or event["provenance"],
    }


def link_mining_history(events):
    """Relate matching player-log subjects within one already-approved system."""
    expansion = {}
    ordered = sorted(events.values(), key=lambda row: (row["sourceTime"], row["id"]))
    for event in ordered:
        evidence = event["evidence"]
        activity = evidence.get("civilianMiningActivity")
        key = (event["systemId"], evidence.get("civilianOperator"), evidence.get("bodyName"))
        if activity == "expansion":
            expansion[key] = event
        elif activity == "closure" and key in expansion:
            earlier = expansion[key]
            if earlier["sourceTime"] < event["sourceTime"]:
                evidence["relatedRecords"] = [related_record(earlier, provenance="same-player-log-subject")]


def link_terraforming_history(events):
    """Link records at the same known body and instant without inferring causation."""
    terraforming = {}
    terrain = []
    for event in events.values():
        evidence = event["evidence"]
        body_id = evidence.get("bodyId")
        if event["systemId"] is None or body_id is None:
            continue
        key = (event["systemId"], body_id, event["sourceTime"])
        if event["kind"] == "terraforming":
            terraforming.setdefault(key, []).append(event)
        elif event["kind"] == "terrain":
            terrain.append((key, evidence))
    for key, evidence in terrain:
        if related := terraforming.get(key):
            evidence["terraformingRelated"] = True
            evidence["relatedRecords"] = [
                related_record(event, provenance="same-time-body-log") | {
                    "title": TERRAFORMING_EVENTS[event["evidence"]["eventTypeId"]][0],
                }
                for event in sorted(related, key=lambda item: item["id"])
            ]


def research_site_context(colony, game_date):
    if not colony:
        return None
    profile = colony.get("profile") or {}
    facilities = [
        facility for facility in profile.get("facilities") or []
        if "research" in facility.get("roles", [])
    ]
    if not facilities:
        return None
    return {
        "gameDate": game_date,
        "facts": [fact("Site installations", f"{item['amount']:,.8g} × {item['name']}") for item in facilities],
    }


def terrain_site_context(body, colony, game_date):
    if not body or not isinstance(game_date, str):
        return None
    current = []
    name = body.get("dominantTerrain")
    if name:
        current.append(fact("Dominant terrain", name))
    numeric = (
        ("surfaceTemperatureC", "Mean surface temperature", ".2f", " °C"),
        ("atmospherePressureAtm", "Atmospheric pressure", ".4f", " atm"),
        ("hydrospherePercent", "Hydrosphere coverage", ".2f", "%"),
    )
    for key, label, digits, units in numeric:
        value = body.get(key)
        if value is not None:
            current.append(fact(label, f"{value:{digits}}{units}"))
    if body.get("hydrosphereType") not in (None, "None"):
        current.append(fact("Hydrosphere type", body["hydrosphereType"]))
    atmospheric = sorted(
        (gas for gas in (body.get("atmosphere") or {}).get("gases") or [] if gas["percentage"] is not None and gas["percentage"] > 0),
        key=lambda gas: gas["percentage"], reverse=True,
    )
    if atmospheric:
        current.append(fact("Recorded atmospheric composition",
                            ", ".join(f"{gas['name']} {gas['percentage']:.4g}%" for gas in atmospheric[:5])))
    if colony:
        facilities = (colony.get("profile") or {}).get("facilities") or []
        for item in facilities:
            if "terraforming" in item.get("roles", []):
                current.append(fact("Terraforming facilities", f"{item['amount']:,.8g} × {item['name']}"))
    return {"gameDate": game_date, "facts": current} if current else None


def discovery_context(campaign, system, source_events, source_time):
    system_id = system["systemId"]
    body_rows = [item for item in campaign["bodies"].values() if item["systemId"] == system_id]
    stars = [item for item in campaign.get("stars", {}).values() if item["systemId"] == system_id]
    latest = []
    if stars:
        latest.append(fact("Observed star types", ", ".join(
            star["spectralType"] for star in stars if star.get("spectralType")
        ) or f"{len(stars)} recorded stellar components"))
    latest.append(fact("Bodies visible in latest archive sync", (
        f"{sum(item['bodyClass'] == 1 for item in body_rows)} planets and "
        f"{sum(item['bodyClass'] == 2 for item in body_rows)} moons"
    )))
    if campaign["coverage"].get("jumps"):
        linked = set()
        for route in campaign["jumps"].values():
            if route["fromSystemId"] == system_id:
                linked.add(route["toName"])
            if route["toSystemId"] == system_id:
                linked.add(route["fromName"])
        if linked:
            latest.append(fact("Explored jump connection" if len(linked) == 1 else "Explored jump connections",
                               ", ".join(sorted(linked, key=str.casefold))))
        charted_only = sum(
            jump["systemId"] == system_id and jump["charted"] is True and jump["explored"] is False
            for jump in campaign["jumpPoints"].values()
        )
        if charted_only:
            latest.append(fact("Additional charted-only jump points", str(charted_only)))
    nearby = sorted((
        row for row in source_events.values()
        if row["systemId"] == system_id and row["sourceTime"] > source_time
        and row["kind"] in ("mineral-exhaustion", "civilian-colony", "archaeology")
    ), key=lambda item: (item["sourceTime"], item["id"]))
    return {
        "locationLabel": system["name"],
        "recordDetails": [fact("Discovery recorded by", campaign["identity"]["raceTitle"] or campaign["identity"]["raceName"])],
        "currentContext": {"gameDate": campaign["gameDate"], "facts": latest},
        **({"relatedRecords": [related_record(row) for row in nearby[:2]]} if nearby else {}),
    }
