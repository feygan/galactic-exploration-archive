"""Rank and record fictional governor appointments from a synced campaign."""

from collections import defaultdict
from datetime import date
from math import isfinite
import random
import re
from typing import NamedTuple

import colony_data
import directory_visibility
from source import ArchiveError


BONUSES = {
    "mining": "Mining",
    "production": "Production",
    "shipbuilding": "Shipbuilding",
    "population growth": "Population Growth",
    "terraforming": "Terraforming",
    "logistics": "Logistics",
    "wealth creation": "Wealth Creation",
    "ground construction": "Ground Construction",
}
PRIORITIES = {
    "automatic": ("Colony fit", {}),
    "mining": ("Mining", {"mining": 1}),
    "industry": ("Industry", {"production": 1}),
    "shipbuilding": ("Shipbuilding", {"shipbuilding": 1}),
    "population-growth": ("Population Growth", {"population growth": 1}),
    "terraforming": ("Terraforming", {"terraforming": 1}),
    "logistics": ("Logistics", {"logistics": 1}),
    "economic-transition": ("Economic transition", {"production": 2, "wealth creation": 1, "logistics": 1}),
}
METHODS = {
    # Relevant experience, local ties and civic confidence share 30 points.
    "election": ("Popular election", (11, 12, 7)),
    "council": ("Council appointment", (16, 6, 8)),
    "emergency": ("Emergency posting", (18, 4, 8)),
}
ROLE_BONUSES = {
    "extraction": {"mining": 1},
    "manufacturing": {"production": 1},
    "shipbuilding": {"shipbuilding": 1},
    "terraforming": {"terraforming": 1},
    "fuel": {"production": 1},
    "research": {"logistics": 1, "wealth creation": 1},
    "logistics": {"logistics": 1},
    "surveillance": {"logistics": 1},
    "defence": {"ground construction": 1, "logistics": 1},
    "administration": {"wealth creation": 1},
    "residential-support": {"population growth": 1},
}
TYPE_ROLES = {
    "mining": "extraction", "extraction": "extraction",
    "industrial": "manufacturing", "industry": "manufacturing", "production": "manufacturing",
    "shipyard": "shipbuilding", "shipbuilding": "shipbuilding",
    "terraforming": "terraforming", "refinery": "fuel", "fuel": "fuel", "research": "research",
    "scientific": "research", "logistics": "logistics", "transport": "logistics",
    "surveillance": "surveillance", "defence": "defence", "military": "defence",
    "administrative": "administration", "capital": "administration", "residential": "residential-support",
}
PRIMARY_ROLES = {"extraction", "manufacturing", "shipbuilding", "terraforming", "fuel", "research"}
HISTORY_POST = re.compile(r"^(?:assigned to|assigned as governor of|appointed as governor of) (.+?)\.?$", re.I)
MEDAL_FOCUS = {
    "mining": ("mining", "mineral extraction"),
    "production": ("industrial", "factory", "production"),
    "shipbuilding": ("shipbuilding", "shipyard"),
    "population growth": ("settlement", "colonisation", "colonization"),
    "terraforming": ("terraforming", "habitability"),
    "logistics": ("logistics", "supply lines"),
    "wealth creation": ("treasury", "wealth creation"),
    "ground construction": ("ground construction",),
}
PATRONS = {
    "extraction": "the mining cooperatives",
    "manufacturing": "the factory committees",
    "shipbuilding": "the shipyard crews",
    "terraforming": "the atmosphere programme's engineers",
    "fuel": "the refinery crews",
    "research": "the research campus delegates",
    "logistics": "the freight and port workers",
    "administration": "the local service boards",
    "defence": "the garrison support committees",
    "surveillance": "the tracking station crews",
    "residential-support": "the settlement associations",
}
MANDATES = {
    "mining": "keep the extraction sites staffed and productive",
    "production": "give the colony's factories a steadier production schedule",
    "shipbuilding": "keep construction and refit work moving through the shipyards",
    "population growth": "make room for new residents and expand public services alongside them",
    "terraforming": "publish practical milestones for the atmosphere programme",
    "logistics": "make supply schedules predictable for the colony's outlying sites",
    "wealth creation": "set out how local revenue will be raised and spent",
    "ground construction": "keep ground infrastructure and training facilities usable",
}
LEADERSHIP = {
    "delegates easily": ("Delegates easily", "a distributed operation"),
    "organised": ("Organised", "a complex operation"),
    "organized": ("Organized", "a complex operation"),
    "cautious": ("Cautious", "a recovery posting"),
    "calm": ("Calm", "a recovery posting"),
}


def number(value):
    return value if type(value) in (int, float) and isfinite(value) else None


def years_between(start, end):
    try:
        return max(0, (date.fromisoformat(end) - date.fromisoformat(start)).days // 365)
    except (TypeError, ValueError):
        return 0


def appointment_for(record, colony_id):
    return record.get("governorAppointments", {}).get(str(colony_id))


def confirm_deletion(request, saved):
    """Only remove the exact local outcome confirmed in the open panel."""
    if request.get("confirmDeletion") is not True:
        raise ArchiveError("deletion_confirmation_required", "Confirm deletion of this Archive entry.")
    if not saved or saved != request.get("expected"):
        raise ArchiveError("outcome_changed", "This entry has changed. Reopen the record before deleting it.")


def current_person(appointment, people):
    """A reused ID alone is insufficient evidence for continuing a lore reservation."""
    if not appointment:
        return None
    identity = appointment.get("commanderId")
    person = people.get(str(identity))
    if person and person.get("status") == "active" and person.get("name") == appointment.get("name"):
        return identity
    return None


def reserved_governor_ids(record, excluding_colony=None):
    campaign = record["campaign"]
    people = campaign.get("commanderDirectory", {}).get("records", {})
    colonies = campaign.get("colonyDirectory", {}).get("records", {})
    return {person_id for key, item in record.get("governorAppointments", {}).items()
            if key in colonies and key != str(excluding_colony) and (person_id := current_person(item, people)) is not None}


def reserved_sector_ids(record, excluding_sector=None):
    campaign = record["campaign"]
    people = campaign.get("commanderDirectory", {}).get("records", {})
    sectors = campaign.get("sectorDirectory", {}).get("records", {})
    return {person_id for key, item in record.get("sectorAppointments", {}).items()
            if key in sectors and key != str(excluding_sector) and (person_id := current_person(item, people)) is not None}


def reserved_academy_ids(record, people):
    academies = record["campaign"].get("academyDirectory", {}).get("records", {})
    profiles = record.get("settings", {}).get("academyProfiles", {})
    return {person_id for key, profile in profiles.items() if key in academies
            and (person_id := current_person(profile.get("appointment"), people)) is not None}


def focus_roles(colony):
    roles, _ = colony_data.ranked_roles(colony.get("facilities"), colony.get("shipyards"))
    nominated = {TYPE_ROLES[word] for word in re.findall(r"[a-z]+", colony.get("type", "").casefold())
                 if word in TYPE_ROLES}
    return roles, nominated


def normalise(weights):
    total = sum(weights.values())
    return {key: value / total for key, value in weights.items()} if total else {}


def prioritise(weights, priority):
    override = normalise(PRIORITIES[priority][1])
    if override:
        weights = {key: 0.72 * override.get(key, 0) + 0.28 * weights.get(key, 0)
                   for key in BONUSES if key in override or key in weights}
    leading = sorted(weights, key=lambda key: (-weights[key], key))
    prominent = [key for key in leading[1:2] if weights[key] >= 0.15]
    label = PRIORITIES[priority][0] if override else " and ".join(BONUSES[key] for key in leading[:1] + prominent)
    return normalise(weights), label


def colony_focus(record, colony, priority):
    roles, nominated = focus_roles(colony)
    capacity = defaultdict(float)
    productive = any(role in PRIMARY_ROLES for role in roles)
    for role, factor in normalise(roles).items():
        # Utilities and residential support remain relevant to a working colony.
        importance = 0.2 if productive and role not in PRIMARY_ROLES else 1
        for bonus, weight in normalise(ROLE_BONUSES.get(role, {})).items():
            capacity[bonus] += importance * factor * weight

    emphasis = defaultdict(float)
    for role in sorted(nominated):
        for bonus, weight in normalise(ROLE_BONUSES.get(role, {})).items():
            emphasis[bonus] += weight
    if not capacity and not emphasis:
        capacity.update({"population growth": 2, "wealth creation": 1, "logistics": 1})
    current, intended = normalise(capacity), normalise(emphasis)
    role_mix = {key: 0.67 * current.get(key, 0) + 0.33 * intended.get(key, 0)
                for key in BONUSES if key in current or key in intended}
    role_mix = normalise(role_mix)

    pressures = []
    body = record["campaign"].get("bodies", {}).get(str(colony.get("bodyId")), {})
    deposits = body.get("minerals")
    depleted = ("extraction" in roles and body.get("surveyed") is True and isinstance(deposits, list)
                and all(number(item.get("amount")) is not None and item["amount"] <= 0 for item in deposits))
    if depleted:
        pressures.append("The surveyed body has no recorded remaining mineral deposits.")
    if (number(colony.get("unrest")) or 0) > 0:
        pressures.append("The save records local unrest.")
    if colony.get("orbitalTerraforming") or "terraforming" in roles:
        pressures.append("The save records terraforming facilities or an assigned orbital terraforming fleet.")
    if colony.get("shipyards"):
        pressures.append("The save lists shipyards at this colony.")

    effective = "economic-transition" if priority == "automatic" and depleted else priority
    role_mix, label = prioritise(role_mix, effective)
    roles_present = sorted(roles, key=lambda role: (-roles[role], role))
    return role_mix, label, pressures, roles_present, roles_present[0] if roles_present else None


def relevant_skills(person, weights):
    bonuses = {}
    for bonus in person.get("skills", []):
        name = bonus.get("name", "").casefold()
        value = number(bonus.get("value"))
        if name in weights and value is not None and bonus.get("unit") == "%" and value > 0:
            bonuses[name] = max(value, bonuses.get(name, 0))
    ranked = sorted(bonuses, key=lambda name: (-weights[name] * bonuses[name], name))
    return [{"name": BONUSES[name], "value": bonuses[name], "unit": "%"} for name in ranked]


def unique_colony_names(colonies):
    by_name = defaultdict(list)
    for colony in colonies.values():
        by_name[colony["name"].rstrip(".").casefold()].append(colony["colonyId"])
    return {name: identities[0] for name, identities in by_name.items() if len(identities) == 1}


def local_postings(person, by_name):
    names = [match.group(1).casefold() for item in person.get("timeline", [])
             if (match := HISTORY_POST.fullmatch(item.get("description", "").strip()))]
    return {by_name[name] for name in names if name in by_name}


def comparable_posting(colony, previous, roles):
    if not previous:
        return False
    population = number(colony.get("populationMillions"))
    prior_population = number(previous.get("populationMillions"))
    if population is None or prior_population is None:
        return False
    similar_scale = 0.2 <= (prior_population + 1) / (population + 1) <= 5
    prior_roles, _ = focus_roles(previous)
    prior_major = max(prior_roles, key=prior_roles.get, default=None)
    return similar_scale and (not roles or prior_major in roles[:2])


def trait_credit(person, roles, pressures):
    # These are small fictional interpretations of relevant in-game traits.
    recovering = any("unrest" in issue or "remaining mineral" in issue for issue in pressures)
    traits = {trait.casefold() for trait in person.get("traits", [])}
    matched = []
    for key, (label, setting) in LEADERSHIP.items():
        if key in traits and (recovering if setting == "a recovery posting" else len(roles) >= 3):
            matched.append({"name": label, "context": setting})
    return min(5, len(matched) * 2.5), matched


class CandidateContext(NamedTuple):
    by_name: dict
    comparable: dict
    weights: dict
    roles: list
    pressures: list
    method: str
    today: str | None
    local_colonies: set
    local_bodies: set
    scope: str


def score_candidate(context, person, post, source_colony):
    by_name, comparable, weights, roles, pressures, method, today, local_colonies, local_bodies, scope = context
    skills = relevant_skills(person, weights)
    fit = 65 * sum(weights[skill["name"].casefold()] * min(1, skill["value"] / 30) for skill in skills)
    experience_cap, roots_cap, civic_cap = METHODS[method][1]
    career = years_between(person.get("careerStartDate"), today)
    postings = local_postings(person, by_name)
    previous = postings | ({source_colony["colonyId"]} if source_colony else set())
    similar = comparable.get(min(comparable.keys() & previous, default=None))
    tenure = years_between(post.get("assignedDate"), today) if source_colony else 0
    experience = experience_cap * min(1, 0.6 * min(career / 20, 1) + (0.4 if similar else 0)
                                      + (0.07 * min(tenure, 3) if similar else 0))

    origin = person.get("origin") or {}
    home = origin.get("colonyId") in local_colonies or origin.get("bodyId") in local_bodies
    graduate_world = person.get("graduationBodyId") in local_bodies
    posted = bool(local_colonies & postings)
    roots = roots_cap * min(1, (0.55 if posted else 0) + (0.3 if graduate_world else 0) + (0.25 if home else 0))

    merit_words = [word for bonus, weight in weights.items() if weight >= 0.2 for word in MEDAL_FOCUS[bonus]]
    relevant_medal = next((medal["name"] for medal in person.get("medals", [])
                           if any(word in (medal.get("reason") or "").casefold() for word in merit_words)), None)
    reliability_values = [number(skill.get("value")) or 0 for skill in person.get("skills", [])
                          if skill.get("name", "").casefold() == "political reliability" and skill.get("unit") == "%"]
    reliability = max([0, *reliability_values])
    civic = civic_cap * min(1, (0.55 if relevant_medal else 0) + min(reliability / 30, 1) * 0.45)
    traits, matched = trait_credit(person, roles, pressures)

    mandate = "sector" if scope == "sector" else "colonial"
    reasons = [(65 * weights[skill["name"].casefold()] * min(1, skill["value"] / 30),
                f"+{skill['value']:g}% {skill['name']} fits the {mandate} mandate") for skill in skills]
    if similar:
        reasons.append((experience_cap * 0.4, f"Recorded service at comparable colony {similar['name']}"))
    if career:
        reasons.append((experience_cap * 0.6 * min(career / 20, 1), f"{career} recorded years in service"))
    if posted:
        reasons.append((roots_cap * 0.55, "Previously assigned to a member colony" if scope == "sector"
                        else "Previously assigned to this colony"))
    if graduate_world:
        reasons.append((roots_cap * 0.3, "Graduated in this sector" if scope == "sector" else "Graduated on this world"))
    if home:
        reasons.append((roots_cap * 0.25, "Local homeworld connection in Archive lore"))
    if relevant_medal:
        reasons.append((civic_cap * 0.55, f"Relevant recorded commendation · {relevant_medal}"))
    if reliability:
        reasons.append((civic_cap * 0.45 * min(reliability / 30, 1),
                        f"+{reliability:g}% Political Reliability supports the mandate"))
    reasons.extend((2.5, f"{item['name']} suits {item['context']} in the simulation") for item in matched)

    penalty = 0
    if source_colony:
        source_roles, _ = focus_roles(source_colony)
        same_work = bool(roles and max(source_roles, key=source_roles.get, default=None) == roles[0])
        penalty = 3 + (3 if same_work and skills else 0) + (1 if tenure == 0 else 0)
    result = max(0, round(fit + experience + roots + civic + traits - penalty))
    return result, [reason for _, reason in sorted(reasons, reverse=True)[:3]], skills, {
        "colonyFit": round(fit, 1), "experience": round(experience, 1), "localRoots": round(roots, 1),
        "civicConfidence": round(civic, 1), "traits": round(traits, 1), "transferCost": penalty,
    }, matched


def governor_settings(request, prior, methods, scope):
    saved = prior or {}
    priority = request.get("priority", saved.get("priority", "automatic"))
    default = "council" if scope == "sector" else next(iter(methods))
    method = request.get("method", saved.get("method") if saved.get("method") in methods else default)
    allow_transfers = request.get("allowTransfers", saved.get("allowTransfers", False))
    if (not isinstance(priority, str) or priority not in PRIORITIES or not isinstance(method, str)
            or method not in methods or type(allow_transfers) is not bool):
        raise ArchiveError("input_invalid", f"Choose a valid {scope} priority, appointment method and transfer setting.")
    return {"priority": priority, "method": method, "allowTransfers": allow_transfers}


def governor_options(methods, automatic_label=None):
    return {
        "priorities": [{"id": key, "label": (automatic_label or label) if key == "automatic" else label}
                       for key, (label, _) in PRIORITIES.items()],
        "methods": [{"id": key, "label": label} for key, (label, _) in methods.items()],
    }


def selection(record, request):
    colony_id = colony_data.colony_id(request)
    campaign = record["campaign"]
    colonies = campaign.get("colonyDirectory", {}).get("records", {})
    colony = colonies.get(str(colony_id))
    if colony is None:
        raise ArchiveError("selection_invalid", "Choose a colony in the current campaign.")
    colony = colony_data.current_type(record, colony)
    directory = campaign.get("governorDirectory", {})
    evidence = directory.get("colonies", {}).get(str(colony_id), {})
    people = campaign.get("commanderDirectory", {}).get("records", {})
    prior = appointment_for(record, colony_id)
    methods = {key: item for key, item in METHODS.items()
               if key != "election" or colony.get("populationMillions") != 0}
    settings = governor_settings(request, prior, methods, "colony")
    weights, priority_label, pressures, roles, _champion = colony_focus(record, colony, settings["priority"])
    incumbent_id = evidence.get("incumbentId")
    name = people.get(str(incumbent_id), {}).get("name") or colony.get("governor")
    minimum = number(evidence.get("requirement"))
    result = {
        "status": "ready", "colonyId": colony_id, "colonyName": colony["name"], "requirement": minimum,
        "currentGovernor": {"commanderId": incumbent_id, "name": name} if name else None,
        "appointment": prior, "candidates": [], "effectivePriority": priority_label, "pressures": pressures,
        "options": governor_options(methods), "settings": settings,
    }
    if directory.get("version") != 1:
        return result | {"status": "needs-sync", "message": "Save in Aurora and sync the Archive to load governor eligibility."}
    if not directory.get("available") or minimum is None or minimum < 0 or evidence.get("blocked"):
        return result | {"status": "unavailable", "message": evidence.get("blocked")
                         or "The save did not provide enough evidence to verify the administration requirement."}
    if colony_id in directory_visibility.removed_ids(record, "colony"):
        return result | {"status": "unavailable", "message": "Restore this colony before recording a governor appointment."}

    reserved = reserved_governor_ids(record, colony_id) | reserved_academy_ids(record, people) | reserved_sector_ids(record)
    comparable = {item["colonyId"]: item for item in colonies.values()
                  if item["colonyId"] != colony_id and comparable_posting(colony, item, roles)}
    body_id = colony.get("bodyId")
    context = CandidateContext(unique_colony_names(colonies), comparable, weights, roles, pressures,
                               settings["method"], campaign.get("gameDate"), {colony_id},
                               {body_id} if body_id is not None else set(), "colony")
    result["candidates"] = candidate_rows(campaign, minimum, incumbent_id, reserved, settings, context, colony_id)
    return result


def candidate_rows(campaign, minimum, incumbent_id, reserved, settings, context, target_colony=None):
    people = campaign.get("commanderDirectory", {}).get("records", {})
    colonies = campaign.get("colonyDirectory", {}).get("records", {})
    candidates = []
    for key, posting in campaign["governorDirectory"].get("candidates", {}).items():
        person = people.get(key)
        identifier = posting.get("commanderId")
        qualification = number(posting.get("qualification"))
        if (not person or person.get("status") != "active" or person.get("branch") != "administrator"
                or identifier == incumbent_id or identifier in reserved or posting.get("protected")
                or qualification is None or qualification < minimum):
            continue
        source_colony = colonies.get(str(posting.get("colonyId"))) if posting.get("assigned") else None
        if posting.get("assigned") is True:
            if not settings["allowTransfers"] or not source_colony or source_colony["colonyId"] == target_colony:
                continue
        elif posting.get("assigned") is not False:
            continue
        score, reasons, bonuses, breakdown, matched = score_candidate(context, person, posting, source_colony)
        if context.scope == "sector":
            bonuses = [bonus | {"sectorValue": round(bonus["value"] / 4, 3)} for bonus in bonuses]
        candidates.append({
            "commanderId": identifier, "name": person["name"], "administrationRating": qualification,
            "currentPosting": person.get("assignment") or "Unassigned", "bonuses": bonuses, "traits": person.get("traits", []),
            "score": score, "reasons": reasons or [f"Meets the {context.scope}’s administration requirement"],
            "sourceColony": ({"colonyId": source_colony["colonyId"], "name": source_colony["name"]}
                             if source_colony else None),
            "factors": breakdown, "traitsInSelection": matched,
        })
    return sorted(candidates, key=lambda item: (-item["score"], item["name"].casefold(), item["commanderId"]))


def choose_candidate(candidates, identity):
    if identity is not None:
        if type(identity) is not int:
            raise ArchiveError("input_invalid", "Choose a governor from the eligible shortlist.")
        candidate = next((item for item in candidates if item["commanderId"] == identity), None)
        if candidate is None:
            raise ArchiveError("selection_invalid", "That administrator is no longer eligible for this appointment.")
        return candidate
    if not candidates:
        raise ArchiveError("appointment_unavailable", "No administrators meet the current eligibility and transfer conditions.")
    score = candidates[0]["score"]
    peers = [item for item in candidates if score - item["score"] <= 12]
    chances = [(13 - (score - item["score"])) ** 2 for item in peers]
    return random.choices(peers, weights=chances, k=1)[0]


def narrative(colony_name, candidate, method, mandate, constituency, pressures):
    person = candidate["name"]
    if method == "election":
        opening = f"At the close of the count, {colony_name}'s returning officer named {person} as the incoming governor."
        backing = f"{constituency.capitalize()} backed the candidate's plan to {mandate}."
    elif method == "council":
        opening = f"The council of {colony_name} ratified the appointment of {person} after a hearing with local delegates."
        backing = f"Its resolution called for a governor who could {mandate}. {constituency.capitalize()} endorsed the brief."
    else:
        opening = f"The regional administration issued an emergency commission naming {person} governor of {colony_name}."
        backing = f"The first orders directed the governor to {mandate}. {constituency.capitalize()} agreed to help carry them out."
    detail = " The appointment brief also took account of the colony’s recorded pressures." if pressures else ""
    return opening + " " + backing + detail + appointment_notes(candidate)


def appointment_notes(candidate):
    detail = ""
    person = candidate["name"]
    if candidate["traitsInSelection"]:
        trait = candidate["traitsInSelection"][0]["name"]
        detail += f" In the hearing, a delegate pointed to the candidate’s recorded trait “{trait}” as a good fit for the posting."
    elif "Superstitious" in candidate["traits"]:
        detail += f" Before the announcement, {person} paused at the door to observe a familiar good-luck ritual."
    elif "Vegetarian" in candidate["traits"]:
        detail += " The reception that followed included a plant-based table at the governor’s request."
    if candidate["sourceColony"]:
        detail += f" The commission included a handover for the existing post at {candidate['sourceColony']['name']}."
    return detail


def appoint(record, request):
    view = selection(record, request)
    if request.get("action") == "deleteAppointment":
        confirm_deletion(request, view["appointment"])
        del record["governorAppointments"][str(view["colonyId"])]
        return selection(record, {"colonyId": view["colonyId"]})
    if request.get("action") is not None:
        raise ArchiveError("input_invalid", "Choose a governor appointment action.")
    if view["status"] != "ready":
        raise ArchiveError("appointment_unavailable", view["message"])
    candidate = choose_candidate(view["candidates"], request.get("commanderId"))
    colony = colony_data.current_type(record, record["campaign"]["colonyDirectory"]["records"][str(view["colonyId"])])
    weights, focus, pressures, roles, champion = colony_focus(record, colony, view["settings"]["priority"])
    mandate = MANDATES[max(weights, key=weights.get)]
    if focus == PRIORITIES["economic-transition"][0]:
        mandate = "build new jobs and revenue streams beyond the colony's established industry"
    constituency = PATRONS.get(champion, "local delegates")
    if colony.get("populationMillions") == 0:
        constituency = "the off-world site administrators"
    appointment = {
        **view["settings"], "commanderId": candidate["commanderId"], "name": candidate["name"],
        "date": record["campaign"].get("gameDate"),
        "choice": "manual" if request.get("commanderId") is not None else "simulated",
        "score": candidate["score"], "reasons": candidate["reasons"], "sourceColony": candidate["sourceColony"],
        "narrative": narrative(view["colonyName"], candidate, view["settings"]["method"], mandate,
                               constituency, pressures),
        "evidence": {"administrationRating": candidate["administrationRating"], "requiredRating": view["requirement"],
                     "colonyType": colony.get("type"), "colonyRoles": roles, "effectivePriority": focus,
                     "pressures": pressures, "factors": candidate["factors"], "bonuses": candidate["bonuses"],
                     "traits": candidate["traits"], "traitsInSelection": candidate["traitsInSelection"]},
    }
    record.setdefault("governorAppointments", {})[str(view["colonyId"])] = appointment
    return view | {"appointment": appointment}
