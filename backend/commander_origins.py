"""Keep commander backgrounds as local lore grounded in inhabited colony observations."""

from datetime import date
from hashlib import sha256
from math import log1p
from secrets import choice, token_hex

from source import ArchiveError, finite_number


UPBRINGING = {
    "extraction": "Ore shipments and shift changes set the rhythm of the communities they knew.",
    "manufacturing": "The colony's workshops made production schedules and maintenance crews familiar parts of daily life.",
    "shipbuilding": "Shipyard launches marked the calendar of their early years.",
    "research": "Visiting scientists were a familiar part of life around the colony's research facilities.",
    "terraforming": "News of the world's changing environment was a fixture of local conversation.",
    "logistics": "Freight departures set the pace of life in the settlement.",
    "administration": "Public hearings and civil service postings were familiar features of colony life.",
    "residential-support": "The arrival of new settlers shaped the community they grew up in.",
}

TRAIT_NOTES = {
    "delegates easily": "Personnel notes describe them as comfortable delegating responsibility.",
    "superstitious": "Their personnel record notes a superstitious streak.",
    "vegetarian": "The personnel record notes that they are vegetarian.",
}


def calendar_year(value):
    try:
        return date.fromisoformat(value).year if value else None
    except (TypeError, ValueError):
        return None


def childhood_end(person, campaign):
    """Estimate the end of the commander's formative years in whole years."""
    career_year = calendar_year(person.get("careerStartDate"))
    graduation_age = person.get("graduationAge")
    if career_year is not None and type(graduation_age) is int and graduation_age > 0:
        return career_year - max(2, graduation_age // 5)
    observed = campaign.get("gameDate") if person.get("status") == "active" else (
        person.get("deathDate") or person.get("retirementDate")
    )
    year = calendar_year(observed)
    age = person.get("ageYears")
    if year is not None and type(age) is int and age >= 18:
        return min(year - age + 18, career_year) if career_year else year - age + 18
    return None


def inhabited_colonies(campaign):
    records = campaign.get("colonyDirectory", {}).get("records", {})
    return {
        key: colony for key, colony in records.items()
        if (population := finite_number(colony.get("populationMillions"))) is not None
        and population > 0 and colony.get("bodyId") and colony.get("bodyName")
    }


def record_habitations(observations, campaign, colonies):
    if not (day := campaign.get("gameDate")):
        return
    for key, colony in colonies.items():
        current = observations.get(key)
        body = colony["bodyId"]
        if not current or current["bodyId"] != body or day < current["observedOn"]:
            observations[key] = {"bodyId": body, "observedOn": day}


def possible_origins(campaign, colonies, observations, person):
    career_start = person.get("careerStartDate")
    formative_year = childhood_end(person, campaign)
    systems = campaign.get("systems", {})
    for key, colony in sorted(colonies.items()):
        system = systems.get(str(colony.get("systemId")), {})
        discovered = finite_number(system.get("discoveredTime"))
        system_date = system.get("gameDate")
        # Positive discovery times bound this civilisation's settlement.
        # Habitation observations date the Archive's evidence.
        if career_start and discovered is not None and discovered > 0 and system_date and system_date > career_start:
            continue
        first = observations.get(key)
        seen_on = first["observedOn"] if first else None
        seen_year = calendar_year(seen_on)
        childhood = formative_year is not None and seen_year is not None and seen_year <= formative_year
        before_service = career_start and seen_on and seen_on <= career_start
        known_later = formative_year is not None and discovered is not None and discovered > 0 and (
            (calendar_year(system_date) or 0) > formative_year
        )
        if childhood:
            factor, chronology = 3, "inhabited-in-childhood"
        elif before_service:
            factor, chronology = 2, "inhabited-before-service"
        else:
            factor, chronology = (0.5 if known_later else 1), "inhabited-at-sync"
        yield colony, (1 + log1p(colony["populationMillions"])) * factor, chronology


def choose_origin(campaign, candidates, person, *, salt=""):
    choices = list(candidates)
    if not choices:
        return None
    seed = "|".join(str(value) for value in (
        campaign.get("gameId"), campaign.get("identity", {}).get("raceId"), person["commanderId"],
        person["name"], person["branch"], person.get("educationColonyId"),
    ))
    draw = int.from_bytes(sha256((seed + salt).encode("utf-8")).digest()[:8], "big") / (1 << 64)
    draw *= sum(weight for _, weight, _ in choices)
    for colony, weight, chronology in choices:
        draw -= weight
        if draw <= 0:
            break
    roles = (role for facility in colony.get("typeEvidence", []) for role in facility.get("roles", []))
    upbringing = next((UPBRINGING[role] for role in roles if role in UPBRINGING), None)
    return {
        "colonyId": colony["colonyId"], "bodyId": colony["bodyId"], "world": colony["bodyName"],
        "systemId": colony["systemId"], "systemName": colony["systemName"],
        "source": "archive-lore", "chronology": chronology, "upbringing": upbringing,
    }


def identity(person):
    return {key: person.get(key) for key in ("name", "branch", "educationColonyId", "speciesId", "careerStartDate")}


def distinctive_events(person):
    return {
        (item["date"], item["description"]) for item in person.get("timeline", [])
        if item.get("date") and item.get("description") and not item["description"].casefold().startswith("promoted to ")
    }


def same_person(profile, person, prior):
    known = profile["identity"]
    current = identity(person)
    if known["branch"] != current["branch"]:
        return False
    for key in ("educationColonyId", "speciesId"):
        if known.get(key) is not None and current[key] is not None and known[key] != current[key]:
            return False
    if known["name"].casefold() == current["name"].casefold():
        return True
    # A name correction needs continuity beyond the commander ID or a generic rank event.
    return bool(
        prior and prior.get("name") == known["name"] and current["educationColonyId"]
        and prior.get("educationColonyId") == current["educationColonyId"]
        and current["careerStartDate"] and prior.get("careerStartDate") == current["careerStartDate"]
        and distinctive_events(prior) & distinctive_events(person)
    )


def biography(person, home, variant=0):
    childhood = home["chronology"] == "inhabited-in-childhood"
    name, world = person["name"], home["world"]
    opening = f"{name} grew up on {world}." if childhood else f"{name} calls {world} home."
    lines = [(
        opening,
        f"When asked about home, {name} remembers the view from the last bend in the road on {world}.",
        f"A battered street map of {world} has followed {name} from posting to posting.",
        f"{name} keeps the clocks at home set to local time on {world}.",
    )[variant]]
    if childhood and (detail := home.get("upbringing")):
        lines.append(detail)
    world, school = person.get("graduationWorld"), person.get("education")
    if school and world:
        lines.append(f"They graduated from {school} on {world}.")
    elif world:
        lines.append(f"The service register places their graduation on {world}.")
    elif school:
        lines.append(f"The service register lists {school} as their academy.")
    if person.get("assigned") is True and (posting := person.get("assignment")):
        lines.append(f"Their current posting is {posting}.")
    if person.get("medals") and (award := person["medals"][0].get("name")):
        lines.append(f"Their service honours include the {award}.")
    if traits := person.get("traits"):
        lines.append(next((TRAIT_NOTES[trait.casefold()] for trait in traits if trait.casefold() in TRAIT_NOTES),
                          f"Their personnel record lists “{traits[0]}” among their traits."))
    return " ".join(lines)


def _world_key(body_id):
    return sha256(str(body_id).encode()).hexdigest()


def update_origin(record, request):
    """Change one active commander's local background, leaving the service record intact."""
    if request.get("confirmDeletion") is not True:
        raise ArchiveError("deletion_confirmation_required", "Confirm the change to this commander's origin.")
    action = request.get("action")
    if action not in ("delete", "regenerate"):
        raise ArchiveError("input_invalid", "Choose Delete origin or Regenerate origin.")
    commander_id = request.get("commanderId")
    campaign = record["campaign"]
    key = str(commander_id)
    person = campaign.get("commanderDirectory", {}).get("records", {}).get(key)
    lore = record.get("commanderOrigins", {})
    profile = lore.get("people", {}).get(key)
    if (type(commander_id) is not int or not 0 < commander_id <= 2**53 - 1 or not person
            or person.get("status") != "active" or not profile or not same_person(profile, person, None)):
        raise ArchiveError("selection_invalid", "Choose an active commander with an Archive origin.")

    current = profile.get("home")
    if current and current.get("source") != "archive-lore":
        raise ArchiveError("selection_invalid", "Only Archive origins can be changed.")
    previous = _world_key(current["bodyId"]) if current else profile.get("deletedOrigin")
    if action == "delete":
        if not current:
            raise ArchiveError("selection_invalid", "This commander's origin is no longer available.")
        profile["deletedOrigin"] = previous
        profile.pop("home")
        person.pop("origin", None)
        person["originDeleted"] = True
        return

    candidates = list(possible_origins(campaign, inhabited_colonies(campaign), lore["inhabited"], person))
    alternatives = [candidate for candidate in candidates if _world_key(candidate[0]["bodyId"]) != previous]
    home = choose_origin(campaign, alternatives or candidates, person, salt=token_hex(16))
    if not home:
        raise ArchiveError("selection_invalid", "No inhabited world fits this commander's service history.")
    variant = choice([option for option in (1, 2, 3) if option != profile.get("variant")])
    profile.pop("deletedOrigin", None)
    profile.update(home=home, variant=variant)
    person.pop("originDeleted", None)
    person["origin"] = home | {"biography": biography(person, home, variant)}


def synchronise(record, campaign, previous=None):
    """Carry origins across Sync and backfill newly imported personnel."""
    people = campaign.get("commanderDirectory", {}).get("records", {})
    sites = inhabited_colonies(campaign)
    if not people and not sites:
        return
    lore = record.setdefault("commanderOrigins", {"inhabited": {}, "people": {}})
    previous_people = (previous or {}).get("commanderDirectory", {}).get("records", {})
    if previous:
        record_habitations(lore["inhabited"], previous, inhabited_colonies(previous))
    record_habitations(lore["inhabited"], campaign, sites)
    for key, person in people.items():
        profile = lore["people"].get(key)
        if profile and same_person(profile, person, previous_people.get(key)):
            profile["identity"].update({field: value for field, value in identity(person).items() if value is not None})
            if profile.get("deletedOrigin"):
                person.pop("origin", None)
                person["originDeleted"] = True
                continue
            home = profile["home"]
        else:
            home = choose_origin(campaign, possible_origins(campaign, sites, lore["inhabited"], person), person)
            if not home:
                if profile:
                    lore["people"].pop(key)
                continue
            profile = lore["people"][key] = {"identity": identity(person), "home": home}
        person.pop("originDeleted", None)
        person["origin"] = home | {"biography": biography(person, home, profile.get("variant", 0))}
