"""Create comparable in-universe surveys from an approved Aurora archive body."""

from copy import deepcopy
from datetime import date, datetime, timezone
from math import isfinite
from pathlib import Path
import re
import sys

from source import ArchiveError
from survey_ecology import assess_native, habitat_for, solvent_strength


SCHEMA = 1
BASELINE_METHODS = {"aurora-dossier-d100-v1", "survey-record-import-v1"}
NATIVE_STATUS = {
    "native-life": "Native biosphere indicated in the original working assessment.",
    "sterile": "No native biosphere indicated in the original working assessment.",
    "undetermined": "Native biosphere status remains undetermined.",
}
SCOPE_FIELDS = ("gameId", "raceId", "systemId", "starId", "bodyId")
MEASUREMENTS = (
    ("surfaceTemperatureC", "Mean surface temperature", "°C"),
    ("baseTemperatureC", "Modelled base temperature", "°C"),
    ("atmospherePressureAtm", "Atmospheric pressure", "atm"),
    ("hydrospherePercent", "Hydrosphere coverage", "%"),
    ("gravityEarth", "Surface gravity", "g"),
    ("radiusKm", "Radius", "km"),
    ("densityEarth", "Mean density relative to Earth", ""),
    ("greenhouseFactor", "Modelled greenhouse factor", ""),
    ("antiGreenhouseFactor", "Modelled anti-greenhouse factor", ""),
    ("albedo", "Albedo", ""),
)
TECHNOLOGY = (
    "Conventional", "Nuclear Thermal", "Nuclear Pulse", "Ion", "Magneto-Plasma",
    "Internal Confinement Fusion", "Magnetic Confinement Fusion", "Inertial Confinement Fusion",
    "Solid-Core Antimatter", "Gas-Core Antimatter", "Plasma-Core Antimatter",
    "Beam Core Antimatter", "Photonic",
)
GIANT_TYPES = {"gas giant", "superjovian", "super-jovian"}
GIANT_MEASUREMENTS = {"surfaceTemperatureC": "Modelled mean temperature", "gravityEarth": "Modelled gravity"}


def num(value):
    if type(value) not in (int, float):
        return None
    try:
        return value if isfinite(value) else None
    except OverflowError:
        return None


def value_text(value):
    return "Unrecorded" if value is None else f"{value:,.7g}"


def reading(value, unit):
    return value_text(value) if value is None or not unit else f"{value_text(value)} {unit}".replace(" %", "%")


def clean_text(value):
    return value.strip() if isinstance(value, str) and value.strip() else None


def calendar(value):
    if not isinstance(value, str) or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", value):
        return None
    try:
        return date.fromisoformat(value)
    except ValueError:
        return None


def display_date(value):
    day = calendar(value)
    return f"{day.day} {day.strftime('%B %Y')}" if day else None


def validate_baseline(value):
    if not isinstance(value, dict) or type(value.get("schemaVersion")) is not int or value["schemaVersion"] != SCHEMA:
        return False
    method, native_status = value.get("assessmentMethod"), value.get("nativeStatus")
    if not isinstance(method, str) or method not in BASELINE_METHODS:
        return False
    if not isinstance(native_status, str) or native_status not in NATIVE_STATUS:
        return False
    if value.get("originConfidence") not in ("interpretive", "documented", "undetermined"):
        return False
    if value.get("initialDate") is not None and calendar(value.get("initialDate")) is None:
        return False
    ecology = value.get("ecologicalBaseline")
    return isinstance(ecology, dict) and isinstance(ecology.get("introductions"), list) and all(
        ecology.get(field) is None or isinstance(ecology[field], str)
        for field in ("terrain", "functionalEcology", "uncertainty")
    )


def matching_baseline(previous, evidence):
    if not isinstance(previous, dict) or not validate_baseline(previous.get("baseline")):
        raise ArchiveError("baseline_required", "A matching survey record is required for a resurvey.")
    prior_evidence = previous.get("evidence")
    if not isinstance(prior_evidence, dict) or any(prior_evidence.get(key) != evidence[key] for key in SCOPE_FIELDS):
        raise ArchiveError("baseline_required", "The previous survey belongs to a different body, stellar host or campaign.")
    old_date, current_date = calendar(prior_evidence.get("gameDate")), calendar(evidence["gameDate"])
    initial_date = calendar(previous["baseline"].get("initialDate"))
    if current_date and any(day and day > current_date for day in (initial_date, old_date)):
        raise ArchiveError("baseline_required", "The previous survey is dated after the current Aurora save.")
    return deepcopy(previous["baseline"])


def confirmed_constructs(items):
    records = []
    for item in items:
        if item.get("active") is True or (item.get("active") is None and item.get("status") == "active"):
            records.append(deepcopy(item))
        else:
            records.append({key: item[key] for key in ("constructId", "status", "active", "excavationStatus") if key in item})
    return records


def observations_for(body, star, system, colonies):
    atmosphere = body.get("atmosphere") or {}
    gases = []
    for gas in atmosphere.get("gases") or []:
        name = clean_text(gas.get("name"))
        if name:
            gases.append({
                "name": name,
                "percentage": num(gas.get("percentage")),
                "partialPressureAtm": num(gas.get("partialPressureAtm")),
                "frozenOut": gas.get("frozenOut") is True,
            })
    gases.sort(key=lambda gas: (gas["partialPressureAtm"] or 0, gas["percentage"] or 0), reverse=True)
    colony_records = list(colonies.values()) if isinstance(colonies, dict) else colonies or []
    result = {field: num(body.get(field)) for field, _, _ in MEASUREMENTS}
    body_type = clean_text(body.get("bodyType"))
    giant = (body_type or "").casefold() in GIANT_TYPES
    if result["atmospherePressureAtm"] is None:
        result["atmospherePressureAtm"] = num(atmosphere.get("pressureAtm"))
    if giant:
        # Aurora's giant bodies have no solid surface or pressure reference level.
        result["atmospherePressureAtm"] = None
        result["hydrospherePercent"] = None
    orbital_distance = num(body.get("orbitalDistance"))
    orbital_unit = clean_text(body.get("orbitalDistanceUnit"))
    luminosity = num(star.get("luminositySolar"))
    flux = None
    if orbital_unit == "AU" and orbital_distance and orbital_distance > 0 and luminosity is not None:
        squared_distance = orbital_distance * orbital_distance
        if squared_distance:
            flux = num(luminosity / squared_distance)
    return result | {
        "systemAgeGyr": num(system.get("ageGyr")),
        "dominantTerrain": None if giant else clean_text(body.get("dominantTerrain")),
        "hydrosphereType": None if giant else clean_text(body.get("hydrosphereType")),
        "bodyType": body_type,
        "gaseousBody": giant,
        "isMoon": body.get("bodyClass") == 2 or orbital_unit == "km",
        "orbitalDistance": orbital_distance,
        "orbitalDistanceUnit": orbital_unit,
        "eccentricity": num(body.get("eccentricity")),
        "tidallyLocked": body.get("tidallyLocked"),
        "stellarFluxEarth": flux,
        "spectralType": clean_text(star.get("spectralType")),
        "gases": gases,
        "gasInventoryAvailable": isinstance(atmosphere.get("gases"), list),
        "geologicalSurvey": body.get("surveyed"),
        "minerals": deepcopy(body.get("minerals")) if body.get("surveyed") is True else None,
        "colonies": [
            {"name": record["name"], "population": num(record.get("population"))}
            | ({"terraformingStatus": record["terraformingStatus"]} if record.get("terraformingStatus") is not None else {})
            for record in colony_records if clean_text(record.get("name"))
            and record.get("bodyId", body["bodyId"]) == body["bodyId"]
            and record.get("systemId", body["systemId"]) == body["systemId"]
        ],
        "ruins": deepcopy(body.get("ruins")),
        "constructs": confirmed_constructs(body.get("constructs") or []),
    }


def section(title, kind, *paragraphs):
    return {"title": title, "kind": kind, "paragraphs": [p for p in paragraphs if p]}


def priorities(observations):
    temperature = observations["surfaceTemperatureC"]
    pressure = observations["atmospherePressureAtm"]
    terrain = observations["dominantTerrain"]
    if observations["gaseousBody"]:
        return (
            "Atmospheric circulation and vertical structure",
            "Measure angular and day-to-day differences in the atmospheric spectrum. Compare latitude bands and "
            "the illuminated limb to identify which variations warrant higher-resolution observations from orbit.",
        )
    if pressure is not None and pressure >= 8:
        return (
            "Atmospheric structure and thermal balance",
            "The pressure regime warrants vertical profiles before any surface interpretation. "
            "Compare the modelled thermal envelope with conditions at different elevations and test how "
            "composition, loading and exposure constrain surface operations.",
        )
    if pressure == 0:
        if temperature is not None and temperature < -75:
            return (
                "Vacuum exposure and cold traps",
                "Compare sunlit material with sheltered depressions to test whether the low mean temperature "
                "is accompanied by local volatile retention. Map the thermal conditions before proposing a composition for deposits.",
            )
        return (
            "Surface exposure in vacuum",
            "Compare exposed and sheltered material directly. Prioritise contrasts in texture and temperature "
            "that can be tested without assuming atmospheric transport or weathering.",
        )
    if temperature is not None and temperature > 85:
        return (
            "Thermal limits and surface stability",
            "Prioritise contrasts between the most exposed surfaces and shielded material. "
            "The recorded mean sets a starting point for instrument tolerances. Local thermal extremes require direct observations.",
        )
    if temperature is not None and temperature < -75:
        return (
            "Frozen volatiles and protected environments",
            "The temperature regime favours a phase inventory. Compare exposed and sheltered material "
            "to separate trapped volatiles from any present transport or mobile solvent.",
        )
    if terrain and solvent_strength(observations) >= 20:
        return (
            "Surface exchange and habitat continuity",
            "The combined pressure, temperature and volatile inventory warrant a regional survey of "
            "surface exchange. Determine whether candidate habitats remain connected across seasons and relief.",
        )
    return (
        "Surface exposure and protected material",
        "Map exposed and sheltered areas in the same campaign. Comparing those settings provides a way "
        "to separate widespread environmental limits from the conditions within individual protected niches.",
    )


def survey_scope(evidence):
    observations = evidence["observations"]
    body, host, system = (evidence[key] for key in ("bodyName", "hostName", "systemName"))
    who = f"This survey covers {body} in the {system} system."
    if evidence["parentBodyName"]:
        who += f" The recorded parent body is {evidence['parentBodyName']}."
    if host in {"Host star unrecorded", "Stellar component unrecorded"}:
        who += " The archive does not identify the stellar host."
    else:
        who += f" The recorded stellar host is {host}."
    terrain = observations["dominantTerrain"]
    if observations["gaseousBody"]:
        who += f" The archive classifies it as a {observations['bodyType'].lower()}."
    elif terrain:
        who += f" The archive classifies its dominant terrain as {terrain}."
    readings = []
    temperature = observations["surfaceTemperatureC"]
    if temperature is not None:
        readings.append(f"a mean temperature of {reading(temperature, '°C')}")
    pressure = observations["atmospherePressureAtm"]
    if pressure is not None:
        readings.append(f"an atmospheric pressure of {reading(pressure, 'atm')}")
    environment = "The recorded environment has " + " and ".join(readings) + "." if readings else None
    colonies = ", ".join(colony["name"] for colony in observations["colonies"])
    status = f"The visible colony register includes {colonies}." if colonies else None
    if observations["geologicalSurvey"] is False:
        status = " ".join(filter(None, (status, "The geological survey remains pending.")))
    return section("Survey scope", "evidence", who, environment, status)


def expedition_context(observations):
    if observations["gaseousBody"]:
        return section(
            "Expedition context", "interpretation",
            "The archive provides no reference altitude for pressure readings. Compare spectra from orbit before "
            "assigning conditions to particular atmospheric layers.",
        )
    context = []
    pressure = observations["atmospherePressureAtm"]
    oxygen = next((gas for gas in observations["gases"] if gas["name"].casefold() == "oxygen"), None)
    if pressure == 0:
        context.append(
            "The archive records zero surface pressure. The survey should prioritise exposed solid material and "
            "the immediate environment of volatile traps. Direct sampling is required before drawing conclusions about local shelter."
        )
    elif oxygen and oxygen["partialPressureAtm"] is not None:
        context.append(
            f"The recorded oxygen partial pressure is {reading(oxygen['partialPressureAtm'], 'atm')}. "
            "Assess it alongside total pressure and other gases before making any determination about suit use or habitability."
        )
    elif pressure and not observations["gasInventoryAvailable"]:
        context.append(
            "The archive records an atmosphere. Without a composition reading, gas chemistry and the suitability of exposure remain open."
        )
    hydrosphere = observations["hydrospherePercent"]
    if hydrosphere is not None and hydrosphere > 0:
        context.append(
            f"The recorded hydrosphere coverage is {reading(hydrosphere, '%')}. "
            "Compare persistence and mobility across representative environments. Surface coverage alone establishes neither depth nor the presence of liquid."
        )
    if observations["tidallyLocked"] is True:
        context.append("The record indicates tidal locking. A moon's synchronisation with its parent does not by itself "
                       "establish permanent stellar illumination or darkness. Compare sites over a local illumination cycle."
                       if observations["isMoon"] else
                       "The record indicates tidal locking. Establish which regions receive persistent stellar illumination "
                       "before comparing surface changes across different exposure regimes.")
    if observations["colonies"]:
        context.append(
            "The scientific baseline describes the present save, with colony activity already recorded on this body. "
            "Keep colony history separate from the evidence for native origin and surface development."
        )
    return section("Expedition context", "interpretation", *context) if context else None


def changes_since(previous, current):
    result = []
    labels = GIANT_MEASUREMENTS if current["gaseousBody"] else {}
    for field, label, unit in MEASUREMENTS:
        earlier, recent = num(previous.get(field)), num(current.get(field))
        if earlier is None or recent is None or abs(recent - earlier) <= 1e-9:
            continue
        delta = recent - earlier
        change = reading(abs(delta), "percentage points" if unit == "%" else unit)
        result.append(f"{labels.get(field, label)} changed from {reading(earlier, unit)} to {reading(recent, unit)}, "
                      f"{'up' if delta > 0 else 'down'} {change}.")
    for field, label in (("dominantTerrain", "Dominant terrain"), ("hydrosphereType", "Hydrosphere type")):
        old, new = clean_text(previous.get(field)), clean_text(current.get(field))
        if old and new and old != new:
            result.append(f"{label} shifted from {old} to {new}.")
    if previous.get("gasInventoryAvailable") and current["gasInventoryAvailable"] and previous.get("gases") != current["gases"]:
        result.append("The recorded atmospheric inventory changed. Compare the current gas readings with the earlier survey record.")
    if "colonies" in previous and previous.get("colonies") != current["colonies"]:
        result.append("The recorded colony context changed. This establishes no introduction or change in native life.")
    earlier_survey, current_survey = previous.get("geologicalSurvey"), current["geologicalSurvey"]
    if type(earlier_survey) is bool and type(current_survey) is bool and earlier_survey != current_survey:
        result.append("The geological survey is now marked complete." if current_survey else
                      "The current record no longer marks the geological survey complete.")
    if isinstance(previous.get("minerals"), list) and isinstance(current["minerals"], list) and previous["minerals"] != current["minerals"]:
        result.append("The visible mineral inventory changed. The Survey Record lists the currently recorded deposits.")
    if previous.get("ruins") and current["ruins"] is None:
        result.append("The previous survey's ruin entry is absent from the current record. Its present state remains unconfirmed.")
    if previous.get("constructs") and not current["constructs"]:
        result.append("The previously listed constructs are absent from the current record. Their present state remains unconfirmed.")
    return result


def current_status(baseline):
    status = baseline["nativeStatus"]
    if status == "undetermined":
        return NATIVE_STATUS[status]
    if baseline["originConfidence"] == "documented":
        return NATIVE_STATUS[status] + " This carries forward an archived finding."
    return NATIVE_STATUS[status] + " This is an interpretive survey scenario, distinct from the measured environment."


def ecology_sections(observations, baseline, mode, previous_observations):
    if observations["gaseousBody"]:
        return section(
            "Biosphere assessment", "interpretation", current_status(baseline),
            "A biological interpretation would require evidence of a persistent atmospheric environment with a credible "
            "energy source and compatible chemistry. Seek repeated, independent observations before proposing one.",
        )
    habitat = habitat_for(observations["dominantTerrain"])
    ecology = baseline["ecologicalBaseline"]
    status = current_status(baseline)
    reconstruction = ecology.get("functionalEcology")
    test_plan = f"The first investigation should address {habitat.constraint}. {habitat.investigation}"
    if mode == "resurvey":
        prior = "The earlier assessment remains the historical reference."
        prior_habitat = habitat_for(previous_observations.get("dominantTerrain") or ecology.get("terrain"))
        if prior_habitat != habitat:
            forecast = (
                f"The earlier habitat enquiry focused on {prior_habitat.distribution}. Current conditions shift "
                f"the search towards {habitat.distribution}. Persistence or loss across those habitats requires direct comparison."
            )
        elif reconstruction:
            forecast = (
                f"Revisit {habitat.distribution} and compare their suitability against the earlier observations. "
                "The present record provides a basis for assessing persistence, contraction or new refugia."
            )
        else:
            forecast = f"The current candidate habitats are {habitat.distribution}. Confirm their chemistry and time stability first."
    else:
        prior = None
        forecast = (
            f"Even under this assessment, {habitat.distribution} warrant examination. "
            f"Test whether any chemical signatures are attributable to {habitat.mechanism} or can be explained by the substrate alone."
        ) if not reconstruction else None
    introductions = [
        record["description"] for record in ecology["introductions"]
        if isinstance(record, dict) and clean_text(record.get("description")) and clean_text(record.get("source"))
    ]
    continuity = (
        "Previously documented introductions include " + ", ".join(introductions) + ". Their present status remains to be established."
        if introductions else "The survey record contains no documented introduction. Habitat suitability and colony activity alone do not establish one."
    )
    return section("Biosphere assessment", "interpretation", status, prior, reconstruction, forecast, continuity, test_plan)


def measurement_lines(observations):
    labels = GIANT_MEASUREMENTS if observations["gaseousBody"] else {}
    readings = [
        f"{labels.get(field, label)}   {reading(observations[field], unit)}"
        for field, label, unit in MEASUREMENTS if observations[field] is not None
    ]
    terrain = observations["dominantTerrain"]
    if terrain:
        readings.append(f"Dominant terrain   {terrain}")
    if observations["hydrosphereType"]:
        readings.append(f"Hydrosphere type   {observations['hydrosphereType']}")
    if observations["orbitalDistance"] is not None and observations["orbitalDistanceUnit"]:
        distance = reading(observations["orbitalDistance"], observations["orbitalDistanceUnit"])
        readings.append(f"Recorded orbital distance   {distance}")
    if observations["gases"]:
        gases = []
        for gas in observations["gases"]:
            parts = [gas["name"]]
            if gas["percentage"] is not None:
                parts.append(reading(gas["percentage"], "%"))
            if gas["partialPressureAtm"] is not None:
                parts.append(reading(gas["partialPressureAtm"], "atm"))
            if gas["frozenOut"]:
                parts.append("recorded as frozen out")
            gases.append(" · ".join(parts))
        readings.extend(gases)
    if observations["colonies"]:
        names = ", ".join(colony["name"] for colony in observations["colonies"])
        readings.append(f"Known colony presence   {names}")
    survey = observations["geologicalSurvey"]
    if survey is not None:
        readings.append("Geological survey   " + ("Completed" if survey else "Pending"))
    deposits = [
        f"{deposit['name']} {reading(num(deposit.get('amount')), '')}"
        for deposit in (observations["minerals"] or []) if clean_text(deposit.get("name"))
    ]
    if deposits:
        readings.append("Recorded deposits   " + ", ".join(deposits))
    return readings


def ruin_count(value):
    if not isinstance(value, dict):
        return None
    for field in ("remainingSites", "remainingRecoverySites", "remainingRecoverySiteCount"):
        number = num(value.get(field))
        if number is not None and number >= 0 and number == int(number):
            return int(number)
    return None


def archaeology_section(observations, previous_observations, mode):
    ruin, prior_ruin = observations["ruins"], previous_observations.get("ruins")
    if not isinstance(ruin, dict) or not clean_text(ruin.get("description")):
        return None
    old_count, count = ruin_count(prior_ruin), ruin_count(ruin)
    same = isinstance(prior_ruin, dict) and all(
        prior_ruin.get(field) == ruin.get(field) for field in ("description", "civilisation", "knownCivilisation")
    )
    if mode == "resurvey" and same and count is not None and old_count == count:
        return None
    civilisation = clean_text(ruin.get("knownCivilisation") or ruin.get("civilisation"))
    tier = ruin.get("civilisationTechLevel", ruin.get("techLevel"))
    if type(tier) is int and 1 <= tier <= len(TECHNOLOGY):
        tier = TECHNOLOGY[tier - 1]
    tier = clean_text(tier)
    current = f"The archive records the site as {ruin['description']}."
    if civilisation:
        current += f" The known civilisation is {civilisation}."
    if count is not None:
        current += f" Remaining recovery sites recorded   {count:,}."
    if same and old_count is not None and count is not None and count < old_count:
        current += f" The count is {old_count - count:,} lower than the earlier survey. Individual recoveries remain unspecified."
    return section(
        "Archaeological Report", "archaeology",
        "Site Survey", current,
        "Start with site extent, preservation and surface context. Independent survey lines and exposed control "
        "areas can separate structural regularities from the surrounding ground.",
        "Government and Daily Life",
        "The archive does not establish how the builders organised authority or daily life. A comparative study "
        "of domestic and communal arrangements would help distinguish recurring institutions from local practice.",
        "Technology and Wider Reach",
        (f"The recorded technology era is {tier}. " if tier else "") +
        "Assess material manufacture, supply dependencies and transport separately. Reach remains unresolved until corroborating sites or records can be compared.",
        "Decline and Disappearance",
        "Test gradual withdrawal and environmental deterioration as working alternatives. Compare preservation across dated "
        "contexts before attributing the vacancy to a single cause or extending the interpretation beyond the locality.",
    )


def construct_sections(observations, previous_observations):
    result = []
    earlier = {item.get("constructId"): item for item in previous_observations.get("constructs", [])
               if item.get("constructId") is not None}
    for construct in observations["constructs"]:
        name = clean_text(construct.get("name")) or "Ancient Construct"
        active = construct.get("active")
        if active is None and construct.get("status") in ("active", "dormant"):
            active = construct["status"] == "active"
        status = "Active" if active is True else ("Dormant" if active is False else "Unrecorded")
        previous = earlier.get(construct.get("constructId"))
        changed = " The recorded operational status differs from the earlier survey." if previous and (
            previous.get("status") != construct.get("status") or previous.get("active") != construct.get("active")
        ) else ""
        if active is not True:
            research, bonus = "Unrevealed", "Unrevealed"
            excavation = clean_text(construct.get("excavationStatus")) or "Unconfirmed"
        else:
            research = clean_text(construct.get("researchField") or construct.get("research")) or "Unrecorded"
            magnitude = num(construct.get("researchBonusPercent", construct.get("bonusPercent")))
            bonus = f"{magnitude:+g}%" if magnitude is not None else "Unrecorded"
            excavation = clean_text(construct.get("excavationStatus")) or "Fully Excavated (study-planning assumption)"
        result.append(section(
            "Xenotechnology Dossier", "construct",
            "1. Site Summary", f"Recorded artefact   {name}. Operational status   {status}.{changed}",
            "2. Construct Description", "Physical form, composition and original builders are unresolved. Survey the construct and the surrounding terrain as distinct records.",
            "3. Excavation Notes", "Begin with non-invasive mapping of boundaries, disrupted substrate and background readings. Preserve comparative samples outside the immediate site.",
            "4. Interpretation", "Consider whether the surroundings could explain any apparent signature before attributing it to the construct. Distinguish present response from original function.",
            "5. Research Dividend", f"Research field   {research}", f"Bonus magnitude   {bonus}", f"Excavation status   {excavation}",
            "Use the recorded field to prioritise observations. Any application remains subject to repeatable measurements.",
            "6. Recommendation", "Establish a controlled baseline, then repeat the most distinctive measurement with a matched external reference.",
        ) | {"constructId": construct.get("constructId")})
    return result


def prepare_survey(*, campaign, body, star, system, mode="initial", previous=None, branding=None,
                   report_metadata=None, now=None):
    """Freeze observations, make or preserve the native assessment and compose a report."""
    if mode not in ("initial", "resurvey"):
        raise ArchiveError("input_invalid", "Choose an initial survey or a resurvey.")
    if body["systemId"] != system["systemId"] or body.get("starId") != star.get("starId") or (
        star.get("systemId") is not None and star["systemId"] != system["systemId"]
    ):
        raise ArchiveError("selection_invalid", "The selected body’s stellar host could not be confirmed.")
    game_date = campaign.get("gameDate")
    game_date = game_date if calendar(game_date) else None
    report_metadata = report_metadata or {}
    branding = report_metadata.get("branding", branding or {})
    identity = report_metadata.get("civilisationIdentity", campaign.get("identity") or {})
    issuer = (clean_text(branding.get("name")) or clean_text(identity.get("raceTitle"))
              or clean_text(identity.get("raceName")) or "Planetary Survey Directorate")
    observations = observations_for(body, star, system, campaign.get("colonies"))
    host = clean_text(star.get("name")) or "Host star unrecorded"
    if re.match(r"^Star ID \d+$", host):
        host = "Stellar component unrecorded"
    evidence = {
        "gameId": campaign["gameId"], "raceId": campaign["raceId"],
        "systemId": system["systemId"], "starId": star.get("starId"), "bodyId": body["bodyId"],
        "bodyName": body["name"], "systemName": system["name"],
        "hostName": host, "parentBodyName": clean_text(body.get("parentBodyName")),
        "issuer": issuer, "gameDate": game_date, "observations": observations,
    }
    previous_observations = {}
    if mode == "resurvey" or previous is not None:
        baseline = matching_baseline(previous, evidence)
        previous_observations = previous["evidence"].get("observations") or {}
    else:
        baseline = assess_native(observations, game_date)

    report_type = "Planetary Resurvey" if mode == "resurvey" else "Initial Planetary Survey Report"
    lead_title, lead = priorities(observations)
    location = f"{body['name']}, {evidence['hostName']}, {system['name']} system"
    sections = [
        survey_scope(evidence),
        section(lead_title, "interpretation", lead),
    ]
    operations = expedition_context(observations)
    if operations:
        sections.append(operations)
    if mode == "resurvey":
        earlier_day = previous["evidence"].get("gameDate")
        earlier_date, recent_date = calendar(earlier_day), calendar(game_date)
        elapsed = (
            f"The two records are {(recent_date - earlier_date).days:,} in-game days apart."
            if earlier_date and recent_date else "The interval between the records cannot be established."
        )
        provenance = f"The previous survey of {body['name']} is dated {display_date(earlier_day)}." if earlier_date else None
        deltas = changes_since(previous_observations, observations)
        if not deltas:
            deltas = ["Comparable recorded fields show no material change, or the earlier reading was unavailable."]
        sections.insert(1, section("Comparison with the previous survey", "evidence", provenance, elapsed, *deltas))
    sections.append(ecology_sections(observations, baseline, mode, previous_observations))
    sections.append(section("Survey Record", "record", *measurement_lines(observations)))
    ecological_record = baseline["ecologicalBaseline"]
    notes = [current_status(baseline), ecological_record.get("functionalEcology")]
    if ecological_record.get("uncertainty"):
        notes.append(f"Original uncertainty   {ecological_record['uncertainty']}.")
    if observations["dominantTerrain"]:
        notes.append(f"Current habitat classification   {observations['dominantTerrain']}.")
    notes.extend(
        f"Documented introduction   {record['description']} ({record['source']})."
        for record in ecological_record["introductions"] if isinstance(record, dict)
        and clean_text(record.get("description")) and clean_text(record.get("source"))
    )
    if observations["ruins"]:
        count = ruin_count(observations["ruins"])
        notes.append("Known ruins   " + (clean_text(observations["ruins"].get("description")) or "Description unrecorded"))
        if count is not None:
            notes.append(f"Remaining recovery sites   {count:,}")
    sections.append(section("Ecological baseline", "record", *notes))
    sections.append(section(
        "Survey Archive", "record",
        f"Survey date   {display_date(game_date)}" if game_date else None,
        f"Survey location   {location}",
    ))
    archaeology = archaeology_section(observations, previous_observations, mode)
    if archaeology:
        sections.append(archaeology)
    sections.extend(construct_sections(observations, previous_observations))

    return {
        "schemaVersion": SCHEMA, "mode": mode, "title": f"{body['name']} · {report_type}",
        "reportType": report_type, "subtitle": location, "issuer": issuer,
        "directorate": clean_text(branding.get("department") or branding.get("organisation"))
        or "Planetary Survey Directorate",
        "baseline": baseline, "evidence": evidence, "sections": sections,
        "generatedAtUtc": now if isinstance(now, str) else (now or datetime.now(timezone.utc)).isoformat(),
        "provenance": {"observations": "player-visible Aurora archive", "composition": "offline survey rules"},
    } | report_metadata


def render_survey_pdf(document, *, artwork=None, emblem=None):
    """Render a selectable-text PDF and embed the supplied verified plates."""
    vendor = Path(__file__).with_name("vendor")
    if vendor.is_dir() and str(vendor) not in sys.path:
        sys.path.insert(0, str(vendor))
    try:
        from survey_pdf import render
        return render(document, artwork, emblem=emblem)
    except ImportError as exc:
        raise ArchiveError("pdf_unavailable", "The PDF runtime is missing. Reapply the application update.") from exc
    except (OSError, ValueError) as exc:
        raise ArchiveError("pdf_failed", "The report or its selected artwork could not be rendered.") from exc
