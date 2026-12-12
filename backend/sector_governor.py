"""Rank and record fictional sector governor appointments from a synced campaign."""

from collections import Counter

import colony_data
import governor_service as governors
from sector_data import sector_id
from source import ArchiveError


MANDATES = {
    "mining": "keep extraction sites staffed and get their ore to the depots",
    "production": "coordinate production schedules among member colonies",
    "shipbuilding": "coordinate ship construction, refit and supply across the sector",
    "population growth": "expand housing and public services where settlements are growing",
    "terraforming": "coordinate the sector's terraforming programmes and publish their milestones",
    "logistics": "make freight and supply schedules predictable across the sector",
    "wealth creation": "set out how the sector will raise and share revenue",
    "ground construction": "coordinate ground infrastructure across the member systems",
}


def appointment_for(record, identifier):
    return record.get("sectorAppointments", {}).get(str(identifier))


def sector_focus(record, members, priority):
    # Equal weight per colony reflects the jobs a governor must cover across the sector.
    capacity = Counter()
    roles = Counter()
    pressures = []
    for colony in members:
        mix, _, issues, present, _ = governors.colony_focus(record, colony, "automatic")
        capacity.update(mix)
        roles.update(present)
        pressures.extend(f"{colony['name']} · {issue}" for issue in issues)
    if not capacity:
        capacity.update({"population growth": 2, "wealth creation": 1, "logistics": 1})
    mix, label = governors.prioritise(governors.normalise(capacity), priority)
    return mix, label, pressures, sorted(roles, key=lambda role: (-roles[role], role))


def member_colonies(record, sector, colonies):
    # Sector membership and narrative colony classifications both come from the Archive snapshot.
    member_keys = dict.fromkeys(str(colony["colonyId"]) for colony in sector.get("colonies", []))
    return [colony_data.current_type(record, colonies[key]) for key in member_keys if key in colonies]


def selection(record, request):
    identifier = sector_id(request)
    campaign = record["campaign"]
    directory = campaign.get("sectorDirectory", {})
    sector = directory.get("records", {}).get(str(identifier))
    if sector is None and directory.get("version") == 1 and directory.get("available", True):
        raise ArchiveError("selection_invalid", "Choose a sector in the current campaign.")
    sector = sector or {}
    colonies = campaign.get("colonyDirectory", {}).get("records", {})
    people = campaign.get("commanderDirectory", {}).get("records", {})
    members = member_colonies(record, sector, colonies)
    populations = [governors.number(colony.get("populationMillions")) for colony in members]
    methods = {key: item for key, item in governors.METHODS.items()
               if key != "election" or any(value is not None and value > 0 for value in populations)}
    prior = appointment_for(record, identifier)
    settings = governors.governor_settings(request, prior, methods, "sector")
    weights, label, pressures, roles = sector_focus(record, members, settings["priority"])
    minimum = governors.number(sector.get("requirement"))
    result = {
        "status": "ready", "sectorId": identifier, "sectorName": sector.get("name"), "requirement": minimum,
        "currentGovernor": sector.get("currentGovernor"), "appointment": prior, "candidates": [],
        "effectivePriority": label, "pressures": pressures,
        "options": governors.governor_options(methods, automatic_label="Sector fit"), "settings": settings,
    }
    governor_directory = campaign.get("governorDirectory", {})
    if directory.get("version") != 1 or governor_directory.get("version") != 1:
        return result | {"status": "needs-sync", "message": "Save in Aurora and sync the Archive to load sector eligibility."}
    if directory.get("available") is False:
        return result | {"status": "unavailable", "message": "The save did not provide enough evidence to read sectors."}
    if sector.get("blocked") or minimum is None or minimum < 2:
        return result | {"status": "unavailable", "message": sector.get("blocked")
                         or "The save did not provide enough evidence to verify the sector administration requirement."}
    if not governor_directory.get("available"):
        return result | {"status": "unavailable", "message": "The save did not provide enough evidence to verify administrator postings."}

    reserved = (governors.reserved_sector_ids(record, identifier) | governors.reserved_governor_ids(record)
                | governors.reserved_academy_ids(record, people))
    comparable = {colony["colonyId"]: colony for colony in colonies.values()
                  if any(governors.comparable_posting(member, colony, roles) for member in members)}
    context = governors.CandidateContext(
        governors.unique_colony_names(colonies), comparable, weights, roles, pressures,
        settings["method"], campaign.get("gameDate"), {colony["colonyId"] for colony in members},
        {colony["bodyId"] for colony in members if colony.get("bodyId") is not None}, "sector",
    )
    result["candidates"] = governors.candidate_rows(campaign, minimum, sector.get("incumbentId"), reserved, settings, context)
    return result


def narrative(sector_name, candidate, method, mandate, constituency, pressures):
    person = candidate["name"]
    if method == "election":
        opening = f"When the member colonies submitted their final returns, {person} was declared governor of {sector_name}."
        backing = f"Across the sector, {constituency} backed the plan to {mandate}."
    elif method == "council":
        opening = f"The council of {sector_name} named {person} sector governor after a hearing on regional priorities."
        backing = f"The delegates agreed on a mandate to {mandate}, with backing from {constituency}."
    else:
        opening = f"The central administration issued an emergency commission naming {person} governor of {sector_name}."
        backing = f"The first directive was to {mandate}, with {constituency} asked to help carry it out."
    detail = " The brief also considered the pressures recorded at individual colonies." if pressures else ""
    return opening + " " + backing + detail + governors.appointment_notes(candidate)


def appoint(record, request):
    view = selection(record, request)
    if request.get("action") == "deleteAppointment":
        key = str(view["sectorId"])
        if key not in record["campaign"].get("sectorDirectory", {}).get("records", {}):
            raise ArchiveError("selection_invalid", "Choose a sector in the current campaign.")
        governors.confirm_deletion(request, view["appointment"])
        del record["sectorAppointments"][key]
        return selection(record, {"sectorId": view["sectorId"]})
    if request.get("action") is not None:
        raise ArchiveError("input_invalid", "Choose a sector appointment action.")
    if view["status"] != "ready":
        raise ArchiveError("appointment_unavailable", view["message"])
    candidate = governors.choose_candidate(view["candidates"], request.get("commanderId"))
    campaign = record["campaign"]
    identifier = view["sectorId"]
    sector = campaign["sectorDirectory"]["records"][str(identifier)]
    members = member_colonies(record, sector, campaign.get("colonyDirectory", {}).get("records", {}))
    weights, focus, pressures, roles = sector_focus(record, members, view["settings"]["priority"])
    mandate = MANDATES[max(weights, key=weights.get)]
    if view["settings"]["priority"] == "economic-transition":
        mandate = "develop new jobs and revenue beyond established industry across the member colonies"
    constituency = governors.PATRONS.get(roles[0], "the member-system delegates") if roles else "the sector civil service"
    appointment = {
        **view["settings"], "commanderId": candidate["commanderId"], "name": candidate["name"],
        "date": campaign.get("gameDate"),
        "choice": "manual" if request.get("commanderId") is not None else "simulated",
        "score": candidate["score"], "reasons": candidate["reasons"], "sourceColony": candidate["sourceColony"],
        "narrative": narrative(view["sectorName"], candidate, view["settings"]["method"], mandate, constituency, pressures),
        "evidence": {"administrationRating": candidate["administrationRating"], "requiredRating": view["requirement"],
                     "sectorRoles": roles, "effectivePriority": focus, "pressures": pressures,
                     "factors": candidate["factors"], "bonuses": candidate["bonuses"],
                     "traits": candidate["traits"], "traitsInSelection": candidate["traitsInSelection"]},
    }
    record.setdefault("sectorAppointments", {})[str(identifier)] = appointment
    return view | {"appointment": appointment}
