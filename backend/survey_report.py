"""Create comparable in-universe surveys from an approved Aurora archive body."""

from copy import deepcopy
from datetime import date, datetime, timezone
from math import isfinite
from pathlib import Path
import re
import sys

import survey_choices
from creative_choices import report_selection
from report_fiction import reconstruction
from source import ArchiveError
from survey_ecology import assess_native, biosphere_paragraphs, habitat_for, solvent_strength
from survey_field_story import field_story, survey_reconstruction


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
    if isinstance(ecology, dict) and "biosphere" in ecology:
        profile = ecology["biosphere"]
        if (native_status != "native-life" or not isinstance(profile, dict)
                or not all(isinstance(profile.get(k), str) and len(profile[k]) <= 2400
                           for k in ("chemistry", "habitat", "complexity", "naturalHistory"))
                or not isinstance(profile.get("organisms"), list)
                or not 1 <= len(profile["organisms"]) <= 32
                or not all(isinstance(item, dict) and all(
                    isinstance(item.get(k), str) and len(item[k]) <= 1200
                    for k in ("name", "role", "appearance", "size", "behaviour")
                ) for item in profile["organisms"])):
            return False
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


def observations_for(body, star, system, colonies, companions=()):
    atmosphere = body.get("atmosphere") or {}
    body_type = clean_text(body.get("bodyType"))
    giant = body.get("bodyTypeId") in (4, 5) or (body_type or "").casefold() in GIANT_TYPES
    gases = []
    for gas in atmosphere.get("gases") or []:
        name = clean_text(gas.get("name"))
        if name:
            gases.append({
                "name": name,
                "percentage": num(gas.get("percentage")),
                "partialPressureAtm": None if giant else num(gas.get("partialPressureAtm")),
                "frozenOut": gas.get("frozenOut") is True,
            })
    gases.sort(key=lambda gas: (gas["partialPressureAtm"] or 0, gas["percentage"] or 0), reverse=True)
    colony_records = list(colonies.values()) if isinstance(colonies, dict) else colonies or []
    result = {field: num(body.get(field)) for field, _, _ in MEASUREMENTS}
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
        "orbitalPeriodHours": num(body.get("orbitalPeriodHours")),
        "rotationHours": num(body.get("rotationHours")),
        "axialTiltDegrees": num(body.get("axialTiltDegrees")),
        "massEarth": num(body.get("massEarth")),
        "magneticFieldEarth": num(body.get("magneticFieldEarth")),
        "tidallyLocked": body.get("tidallyLocked"),
        "stellarFluxEarth": flux,
        "hostLuminositySolar": luminosity,
        "spectralType": clean_text(star.get("spectralType")),
        "companionStars": [
            {"name": clean_text(companion.get("name")), "spectralType": clean_text(companion.get("spectralType")),
             "luminositySolar": num(companion.get("luminositySolar"))}
            for companion in companions if companion.get("systemId") == system["systemId"]
            and companion.get("starId") != star.get("starId")
            and not re.fullmatch(r"Star ID \d+", clean_text(companion.get("name")) or "")
        ],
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
        "ruins": visible_ruins(body),
        "constructs": confirmed_constructs(body.get("constructs") or []) if body.get("surveyed") is True else [],
    }


def visible_ruins(body):
    if body.get("surveyed") is True and isinstance(body.get("ruins"), dict):
        return {key: value for key, value in body["ruins"].items() if key != "civilisationId"}


def apply_attribution(observations, site):
    """Apply the player's local attribution to this edition, leaving the synced body untouched."""
    if not site.get("assigned") or not site.get("civilisation"):
        return
    observations["archiveAttribution"] = site["civilisation"]
    if observations.get("ruins"):
        ruin = dict(observations["ruins"])
        for key in ("civilisation", "knownCivilisation", "civilisationTechLevel", "techLevel"):
            ruin.pop(key, None)
        ruin["civilisation"] = site["civilisation"]
        if site.get("civilisationTechLevel") is not None:
            ruin["civilisationTechLevel"] = site["civilisationTechLevel"]
        observations["ruins"] = ruin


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
    old, new = previous.get("ruins"), current["ruins"]
    if old and not new:
        if current.get("recoveryCompleted"):
            result.append("Archaeological recovery is complete. No recovery sites remain at the recorded ruins.")
        else:
            result.append("The previous survey's ruin entry is absent from the current record. Its present state remains unconfirmed.")
    elif new and not old:
        result.append(f"New archaeological record — {new['description']}.")
    if new and isinstance(old, dict):
        before, after = ruin_count(old), ruin_count(new)
        if before is not None and after is not None and before != after:
            result.append(f"Remaining archaeological recovery sites changed from {before:,} to {after:,}.")
        if new.get("description") != old.get("description"):
            result.append(f"The ruin classification is now {new.get('description') or 'unconfirmed'}.")
    attribution = current.get("archiveAttribution")
    if attribution != previous.get("archiveAttribution"):
        if attribution:
            result.append(f"The Archive now attributes this site to {attribution}.")
        else:
            result.append("The Archive has returned to the original identification of this site.")
    elif new and not attribution:
        old = old if isinstance(old, dict) else {}
        if new.get("civilisation") and old.get("civilisation") != new["civilisation"]:
            result.append(f"The builders are now identified as {new['civilisation']}.")
        if new.get("civilisationTechLevel") and old.get("civilisationTechLevel") != new["civilisationTechLevel"]:
            result.append("The current survey records a new technology classification for the builders.")

    def inventory(items):
        return {item.get("constructId", index): item for index, item in enumerate(items or [])
                if isinstance(item, dict)}

    def state(item):
        if type(item.get("active")) is bool:
            return "active" if item["active"] else "dormant"
        return item.get("status") or "unknown"

    prior = inventory(previous.get("constructs"))
    recent = inventory(current["constructs"])
    for index, (key, item) in enumerate(recent.items(), 1):
        name = "Ancient Construct" + (f" {index}" if len(recent) > 1 else "")
        previous_item = prior.get(key)
        if previous_item is None:
            result.append(f"New {name} recorded. Operational status is {state(item)}.")
        elif state(previous_item) != state(item):
            result.append(f"{name} changed from {state(previous_item)} to {state(item)}.")
        elif previous_item.get("excavationStatus") != item.get("excavationStatus"):
            result.append(f"The recorded excavation status of the {name} has changed.")
        if state(item) == "active" and any((previous_item or {}).get(k) != item.get(k)
                                            for k in ("researchField", "researchBonusPercent")):
            bonus = num(item.get("researchBonusPercent"))
            field = clean_text(item.get("researchField")) or "field unrecorded"
            result.append(f"{name} research dividend updated — {field}" +
                          (f" ({bonus:+g}%)." if bonus is not None else "."))
    if prior.keys() - recent.keys():
        result.append("A previously listed construct is absent from this survey. Its present state remains unconfirmed.")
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
    return section("Biosphere assessment", "interpretation", status, prior, reconstruction,
                   *biosphere_paragraphs(baseline), forecast, continuity, test_plan)


def survey_record(observations):
    labels = GIANT_MEASUREMENTS if observations["gaseousBody"] else {}
    fields = {field: (labels.get(field, label), unit) for field, label, unit in MEASUREMENTS}

    def line(label, value, unit=""):
        if isinstance(value, str):
            return f"{label}   {value}"
        return f"{label}   {reading(value, unit)}" if value is not None else None

    def measured(*keys):
        return [line(fields[field][0], observations[field], fields[field][1]) for field in keys]

    orbital_unit = observations["orbitalDistanceUnit"]
    lock = observations["tidallyLocked"]
    groups = {
        "Physical profile": [
            line("Body type", observations["bodyType"]),
            *measured("radiusKm", "gravityEarth", "densityEarth"),
            line("Mass", observations["massEarth"], "Earth masses"),
            line("Magnetic field relative to Earth", observations["magneticFieldEarth"]),
            line("Dominant terrain", observations["dominantTerrain"]),
        ],
        "Atmosphere and hydrosphere": [
            *measured("atmospherePressureAtm", "hydrospherePercent"),
            line("Hydrosphere type", observations["hydrosphereType"]),
        ],
        "Thermal baseline": measured("surfaceTemperatureC", "baseTemperatureC", "albedo",
                                    "greenhouseFactor", "antiGreenhouseFactor"),
        "Orbit and rotation": [
            line("Recorded orbital distance", observations["orbitalDistance"], orbital_unit) if orbital_unit else None,
            line("Orbital eccentricity", observations["eccentricity"]),
            line("Orbital period", observations["orbitalPeriodHours"], "h"),
            line("Rotation period", observations["rotationHours"], "h"),
            line("Axial tilt", observations["axialTiltDegrees"], "°"),
            line("Tidal locking", {True: "Recorded", False: "Not recorded as locked"}.get(lock)),
        ],
        "Stellar environment": [
            line("Host spectral type", observations["spectralType"]),
            line("Host luminosity in solar units", observations["hostLuminositySolar"]),
            line("Estimated host irradiance at reference distance, Earth = 1", observations["stellarFluxEarth"]),
        ],
        "Survey and settlement": [],
    }
    for companion in observations["companionStars"]:
        luminosity = companion["luminositySolar"]
        identification = ", ".join(value for value in (companion["name"], companion["spectralType"]) if value)
        if identification:
            value = f"{identification} · {reading(luminosity, 'solar luminosities')}" if luminosity is not None else identification
            groups["Stellar environment"].append(line("Companion", value))

    for gas in observations["gases"]:
        parts = [gas["name"]]
        if gas["percentage"] is not None:
            parts.append(reading(gas["percentage"], "%"))
        if gas["partialPressureAtm"] is not None:
            parts.append(reading(gas["partialPressureAtm"], "atm"))
        if gas["frozenOut"]:
            parts.append("recorded as frozen out")
        groups["Atmosphere and hydrosphere"].append(" · ".join(parts))
    if observations["gaseousBody"] and not observations["gases"]:
        groups["Atmosphere and hydrosphere"].append("No gas composition or pressure reference altitude is available.")

    survey = observations["geologicalSurvey"]
    if survey is not None:
        groups["Survey and settlement"].append(line("Geological survey", "Completed" if survey else "Pending"))
    if observations["colonies"]:
        names = ", ".join(colony["name"] for colony in observations["colonies"])
        groups["Survey and settlement"].append(line("Known colony presence", names))
    deposits = [
        f"{deposit['name']} {reading(num(deposit.get('amount')), '')}"
        for deposit in (observations["minerals"] or []) if clean_text(deposit.get("name"))
    ]
    if deposits:
        groups["Survey and settlement"].append(line("Recorded deposits", ", ".join(deposits)))
    record = section("Survey Record", "record")
    record["subheadings"] = []
    for label, entries in groups.items():
        entries = [entry for entry in entries if entry]
        if entries:
            record["subheadings"].append(label)
            record["paragraphs"].extend([label, *entries])
    return record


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
    if (mode == "resurvey" and same and count is not None and old_count == count
            and prior_ruin.get("civilisationTechLevel") == ruin.get("civilisationTechLevel")):
        return None
    civilisation = clean_text(ruin.get("knownCivilisation") or ruin.get("civilisation"))
    tier = ruin.get("civilisationTechLevel", ruin.get("techLevel"))
    if type(tier) is int and 1 <= tier <= len(TECHNOLOGY):
        tier = TECHNOLOGY[tier - 1]
    tier = clean_text(tier)
    current = f"The archive records the site as {ruin['description']}."
    if observations.get("archiveAttribution"):
        current += f" The Archive attributes this settlement to {civilisation}."
    elif civilisation:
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
                   report_metadata=None, now=None, companions=(), report_choices=None, science_context=None):
    """Freeze observations, make or preserve the native assessment and compose a report."""
    if mode not in ("initial", "resurvey"):
        raise ArchiveError("input_invalid", "Choose an initial survey or a resurvey.")
    choices = report_choices or report_selection({}, survey_choices.THEMES, survey_choices.STYLES)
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
    observations = observations_for(body, star, system, campaign.get("colonies"), companions)
    sites = (science_context or {}).get("ruins") or []
    site = sites[0] if sites else {}
    apply_attribution(observations, site)
    if site.get("stage") == "completed" and not observations["ruins"]:
        observations["recoveryCompleted"] = True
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
        baseline = assess_native(observations, game_date, world_key=tuple(evidence[key] for key in SCOPE_FIELDS))

    report_type = "Planetary Resurvey" if mode == "resurvey" else "Initial Planetary Survey Report"
    location = f"{body['name']}, {evidence['hostName']}, {system['name']} system"
    fields = field_story(evidence, mode=mode, previous_observations=previous_observations)
    sections = [part | {"kind": "field"} for part in fields if part["key"] != "operations"]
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
        sections.insert(1, section("Comparison with the previous survey", "evidence", provenance, elapsed, *deltas)
                        | {"key": "comparison"})
    sections.append(ecology_sections(observations, baseline, mode, previous_observations))
    sections.extend(part | {"kind": "field"} for part in fields if part["key"] == "operations")
    sections.append(survey_record(observations))
    ecological_record = baseline["ecologicalBaseline"]
    notes = [current_status(baseline), ecological_record.get("functionalEcology")]
    if ecological_record.get("uncertainty") and not observations["gaseousBody"]:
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
    # The register can gain knowledge from a second site even while the local
    # recovery count stands still. Show it in a new edition, never edit an old one.
    archaeology = archaeology_section(observations, previous_observations, "initial" if site else mode)
    if observations.get("recoveryCompleted"):
        archived = {key: site[key] for key in ("description", "civilisation", "civilisationTechLevel") if site.get(key)}
        archived.setdefault("description", "Previously surveyed ruins")
        archived["remainingRecoverySites"] = 0
        archaeology = archaeology_section(observations | {"ruins": archived}, previous_observations, "initial")
        archaeology["paragraphs"].insert(1, "Recovery completed. The following reconstruction draws on the archived site record.")
    if archaeology:
        sections.append(archaeology)
    sections.extend(construct_sections(observations, previous_observations))
    if science_context:
        from science_lore import enrich_science_sections
        enrich_science_sections(sections, science_context, observations)
    if focus := survey_choices.focus_section(choices, observations):
        lead = 1 if mode == "initial" else 2
        emphasis = survey_choices.FOCUSED_SECTIONS.get(choices["reportTheme"], ())
        section_order = {key: index for index, key in enumerate(emphasis)}
        tail = sorted(sections[lead:], key=lambda part: section_order.get(part.get("key", part["title"]), len(emphasis)))
        sections = [*sections[:lead], focus, *tail]
    sections.append(reconstruction(*survey_reconstruction(evidence, mode=mode, previous_observations=previous_observations)))

    return {
        "schemaVersion": SCHEMA, "mode": mode, "title": f"{body['name']} · {report_type}",
        "reportType": report_type, "subtitle": location, "issuer": issuer,
        "directorate": clean_text(branding.get("department") or branding.get("organisation"))
        or "Planetary Survey Directorate",
        "baseline": baseline, "evidence": evidence, "sections": sections,
        "generatedAtUtc": now if isinstance(now, str) else (now or datetime.now(timezone.utc)).isoformat(),
        "provenance": {"observations": "player-visible Aurora archive", "composition": "offline survey rules",
                       "fiction": "Offline dramatisation from the archived evidence"},
    } | report_metadata | {key: choices[key] for key in (
        "reportTheme", "reportThemeLabel", "reportStyle", "reportStyleLabel",
    )}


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
