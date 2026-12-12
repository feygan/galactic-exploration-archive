"""Name academies and simulate appointments using a read-only campaign snapshot."""

from datetime import date
from math import isfinite
import random

from governor_service import confirm_deletion, reserved_governor_ids, reserved_sector_ids
from source import ArchiveError


TYPES = {
    "military": ("naval", "Naval", "naval rank grade"),
    "science": ("scientist", "Science", "Research Administration"),
    "civic": ("administrator", "Civic", "Colony Administration"),
}
FORMATS = {"academy": "Academy", "college": "College", "institute": "Institute"}
DEFAULT_FACTORS = {"source": "balanced", "character": "formal", "format": "academy"}
FACTORS = {
    "source": ("balanced", "local", "imagined"),
    "character": ("formal", "frontier", "heritage"),
    "format": tuple(FORMATS),
}
NAME_WORDS = {
    "formal": ("Meridian", "Concord", "Horizon", "Pinnacle", "Standard", "Aster"),
    "frontier": ("Pioneer", "Farwatch", "Vanguard", "Pathfinder", "Outrider", "Headland"),
    "heritage": ("Founders", "First Light", "Legacy", "Keystone", "Beacon", "Continuity"),
}
SOL_LANDMARKS = {
    "earth": ("Greenwich", "Pacific", "Andes", "Atlas"),
    "luna": ("Tycho", "Mare Tranquillitatis", "Oceanus Procellarum"),
    "moon": ("Tycho", "Mare Tranquillitatis", "Oceanus Procellarum"),
    "mars": ("Olympus Mons", "Valles Marineris", "Utopia Planitia"),
    "mercury": ("Caloris Basin",),
    "venus": ("Maxwell Montes", "Ishtar Terra"),
    "io": ("Loki Patera",),
    "europa": ("Conamara Chaos",),
    "ganymede": ("Galileo Regio",),
    "callisto": ("Valhalla",),
    "titan": ("Kraken Mare",),
}
SKILLS = {
    "military": ("crew training", "fleet initiative", "political reliability"),
    "science": ("research bonus",),
    "civic": ("political reliability", "population growth", "production"),
}
OUTCOMES = {
    "military": (
        "The Admiralty convened a posting board at {place}. It issued orders appointing {person} as commandant of {academy}.",
        "At {place}, the naval appointments board signed the orders appointing {person} to command {academy}.",
    ),
    "science": (
        "The faculty senate at {place} met in closed session and elected {person} to lead {academy}.",
        "A faculty search at {place} concluded with the research council appointing {person} to the commandant's chair at {academy}.",
    ),
    "civic": (
        "Delegates at {place} met under the academy charter and elected {person} to lead {academy}.",
        "The charter council at {place} ratified the appointment of {person} as commandant of {academy}.",
    ),
}
OUTLOOK = {
    "military": (
        "In the address to the next intake, the new commandant put the emphasis on judgement under pressure and the discipline to bring a crew home.",
        "The board asked for a curriculum that would make the bridge feel familiar to cadets before their first watch.",
    ),
    "science": (
        "The faculty issued a brief for the first term. Teach the next intake how to defend a result and how to recognise when the evidence has changed.",
        "In the inaugural address, the commandant pledged to make room for work worth pursuing even when it crossed departmental boundaries.",
    ),
    "civic": (
        "In the acceptance address, the new commandant asked that each graduating class be able to build a budget, settle a dispute and earn the confidence of a distant settlement.",
        "The council's brief set the tone for the next term. Give future administrators practice making decisions that will still make sense when they have to explain them in public.",
    ),
}


def directory(record):
    return record["campaign"].get("academyDirectory") or {"version": 1, "available": False, "records": {}}


def profile_for(record, academy):
    stored = record.get("settings", {}).get("academyProfiles", {}).get(str(academy["colonyId"]), {})
    incumbent = (academy.get("auroraCommandant") or {}).get("commanderId")
    commanders = record["campaign"].get("commanderDirectory", {}).get("records", {})
    branch = commanders.get(str(incumbent), {}).get("branch")
    default_type = next((kind for kind, (profession, _, _) in TYPES.items() if profession == branch), "military")
    return {
        "academyType": stored.get("academyType", default_type),
        "name": stored.get("name") or academy.get("auroraName") or f"{academy['colonyName']} Academy",
        "factors": DEFAULT_FACTORS | stored.get("factors", {}),
        "appointment": stored.get("appointment"),
    }


def profiles(record):
    snapshot = directory(record)
    records = snapshot["records"]
    return {
        "directory": {"version": snapshot["version"], "available": snapshot["available"], "records": records},
        "profiles": {key: profile_for(record, academy) for key, academy in records.items()},
    }


def proposed_profile(prior, request):
    academy_type = request.get("academyType", prior["academyType"])
    if not isinstance(academy_type, str) or academy_type not in TYPES:
        raise ArchiveError("input_invalid", "Choose Military, Science or Civic for this academy.")
    name = request.get("name", prior["name"])
    if not isinstance(name, str):
        raise ArchiveError("input_invalid", "Enter an academy name.")
    name = " ".join(name.split())
    if not 1 <= len(name) <= 140 or not name.isprintable():
        raise ArchiveError("input_invalid", "Enter an academy name of 1 to 140 printable characters.")
    requested = request.get("factors", {})
    if not isinstance(requested, dict) or any(key not in FACTORS or val not in FACTORS[key] for key, val in requested.items()):
        raise ArchiveError("input_invalid", "Choose valid options for the academy name.")
    return prior | {"academyType": academy_type, "name": name, "factors": prior["factors"] | requested}


def generate_name(record, academy, profile):
    factors = profile["factors"]
    places = [academy.get("bodyName"), academy.get("colonyName"), academy.get("systemName")]
    places += academy.get("localNames") or []
    canonical = academy.get("canonicalSolName")
    if canonical or (academy.get("systemName") or "").casefold() == "sol":
        known_place = (canonical or academy.get("bodyName") or "").casefold()
        places += list(SOL_LANDMARKS.get(known_place, ()))
    anchors = list(dict.fromkeys(place.strip() for place in places if isinstance(place, str) and place.strip()))
    words = NAME_WORDS[factors["character"]]
    ending = f"{TYPES[profile['academyType']][1]} {FORMATS[factors['format']]}"
    if factors["source"] == "imagined":
        choices = [f"{word} {ending}" for word in words]
    elif factors["source"] == "local":
        choices = [f"{place} {ending}" for place in anchors]
    else:
        choices = [f"{place} {word} {ending}" for place in anchors for word in words]
    used = {profile_for(record, item)["name"].casefold() for item in directory(record)["records"].values()}
    used.add(profile["name"].casefold())
    allowed = [name for name in choices if len(name) <= 140 and name.isprintable()]
    fresh = [name for name in allowed if name.casefold() not in used]
    return random.choice(fresh or allowed) if allowed else profile["name"]


def number(value):
    return value if type(value) in (int, float) and isfinite(value) else None


def career_years(start, end):
    try:
        return max(0, (date.fromisoformat(end) - date.fromisoformat(start)).days // 365)
    except (TypeError, ValueError):
        return 0


def merit(person, evidence, academy_type, requirements, day):
    grade = evidence["qualification"]
    rating = TYPES[academy_type][2]
    score = 20 + min(20, round(10 * (grade / requirements - 1)))
    reasons = [f"{rating.capitalize()} {grade:g} (minimum {requirements:g})"]
    experience = career_years(person.get("careerStartDate"), day)
    if experience:
        score += min(experience, 25)
        reasons.append(f"{experience} years since entry into service")
    relevant = sorted(
        (skill for skill in person.get("skills", []) if skill.get("name", "").casefold() in SKILLS[academy_type]
         and number(skill.get("value")) is not None and skill["value"] > 0),
        key=lambda skill: skill["value"], reverse=True,
    )
    if relevant:
        skill = relevant[0]
        score += min(15, round(skill["value"] / 2))
        reasons.append(f"{skill['name']} {skill['value']:g}{skill.get('unit', '')}")
    honours = len(person.get("medals", []))
    if honours:
        score += min(10, honours * 2)
        reasons.append(f"{honours} recorded medal {'type' if honours == 1 else 'types'}")
    return score, reasons


def simulate(record, academy, profile):
    snapshot = directory(record)
    academy_type = profile["academyType"]
    branch = TYPES[academy_type][0]
    minimum = number(academy.get("scienceRequirement") if branch == "scientist" else academy["installationCount"])
    if minimum is None or minimum <= 0:
        return None, 0
    incumbents = reserved_governor_ids(record) | reserved_sector_ids(record)
    for key, other in snapshot["records"].items():
        if key != str(academy["colonyId"]):
            appointment = profile_for(record, other).get("appointment") or {}
            incumbents.add(appointment.get("commanderId"))

    campaign = record["campaign"]
    people = campaign.get("commanderDirectory", {}).get("records", {})
    day = campaign.get("gameDate")
    candidates = []
    for identifier, evidence in snapshot.get("candidates", {}).items():
        person = people.get(identifier)
        qualification = number(evidence.get("qualification"))
        if (not person or person.get("status") != "active" or not person.get("assignment")
                or person["commanderId"] in incumbents or evidence.get("branch") != branch
                or evidence.get("assigned") is not True or evidence.get("protected")
                or qualification is None or qualification < minimum):
            continue
        score, reasons = merit(person, evidence, academy_type, minimum, day)
        candidates.append((score, person, reasons))
    count = len(candidates)
    if not count:
        return None, 0

    previous_id = (profile.get("appointment") or {}).get("commanderId")
    alternatives = [item for item in candidates if item[1]["commanderId"] != previous_id]
    shortlist = sorted(alternatives or candidates, key=lambda item: (-item[0], item[1]["commanderId"]))[:5]
    score, person, reasons = random.choices(shortlist, weights=[item[0] for item in shortlist], k=1)[0]
    decorated_name = " ".join(filter(None, (person.get("rank"), person["name"])))
    opening = random.choice(OUTCOMES[academy_type]).format(
        place=academy["colonyName"], academy=profile["name"], person=decorated_name,
    )
    service = f"The appointment record draws on experience from the current posting ({person['assignment']})."
    if academy_type == "science" and person.get("specialty"):
        service += f" The council highlighted the candidate's work in {person['specialty']}."
    narrative = f"{opening} {service} {random.choice(OUTLOOK[academy_type])}"
    return {
        "commanderId": person["commanderId"], "name": person["name"], "rank": person.get("rank"),
        "previousAssignment": person["assignment"], "date": day, "academyType": academy_type,
        "narrative": narrative, "score": score, "reasons": reasons,
    }, count


def update(record, request):
    colony_id = request.get("colonyId")
    if type(colony_id) is not int or not 0 < colony_id < 2**53:
        raise ArchiveError("input_invalid", "Choose an academy from the current campaign.")
    snapshot = directory(record)
    key = str(colony_id)
    academy = snapshot["records"].get(key)
    if not academy or not snapshot["available"]:
        raise ArchiveError("academy_unavailable", "Sync the campaign and select a colony with an academy.")
    action = request.get("action")
    if action in ("deleteName", "deleteAppointment"):
        field = "name" if action == "deleteName" else "appointment"
        stored = record["settings"].get("academyProfiles", {}).get(key, {})
        confirm_deletion(request, stored.get(field))
        del stored[field]
        return {"profile": profile_for(record, academy)}, True
    if action not in ("save", "name", "appoint"):
        raise ArchiveError("input_invalid", "Choose how to update this academy.")
    prior = profile_for(record, academy)
    profile = proposed_profile(prior, request)
    result = {"profile": profile}
    if action == "name":
        profile["name"] = generate_name(record, academy, profile)
    elif action == "appoint":
        appointment, count = simulate(record, academy, profile)
        result["candidateCount"] = count
        if appointment is None:
            return {"profile": prior, "candidateCount": 0}, False
        profile["appointment"] = appointment
    if profile != prior:
        stored = profile.copy()
        if stored["name"] == (academy.get("auroraName") or f"{academy['colonyName']} Academy"):
            # A new appointment must not pin the current default as a name override.
            del stored["name"]
        record["settings"].setdefault("academyProfiles", {})[key] = stored
    return result, profile != prior
