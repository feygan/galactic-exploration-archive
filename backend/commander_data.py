"""Sync the selected civilisation's commanders and their retained career records."""

from collections import defaultdict
from datetime import date, timedelta
import re

from colony_data import colony_sectors, visible_colonies
from commander_trait_lore import lore_entries
from naval import organisation, owned_rows, text
from source import ArchiveError, clean_text, finite_number


DIRECTORY_VERSION = 1
BRANCHES = {0: "naval", 1: "ground", 2: "administrator", 3: "scientist"}
SHIP_POSTS = {1: "Commanding officer", 8: "Executive officer", 9: "Chief engineer", 10: "Science officer",
              11: "Tactical officer", 15: "Strike group commander"}
ASSIGNMENT_LABELS = {
    **SHIP_POSTS, 3: "Planetary governor", 4: "Sector commander", 5: "Ground formation commander",
    7: "Research project lead", 12: "Naval command", 17: "Academy commandant",
}
SUMMARY_FIELDS = ("commanderId", "name", "branch", "status", "rank", "rankAbbreviation", "rankPriority",
                  "specialty", "administrationRating", "assignment", "assigned")
TERMINAL_EVENTS = {
    "deceased": re.compile(r"^(?:(?:has )?died\b|(?:was )?killed\b|death recorded\b)", re.IGNORECASE),
    "retired": re.compile(r"^(?:(?:has )?retired\b|forced to retire\b)", re.IGNORECASE),
}
SECONDS_PER_YEAR = 365 * 86400


def dated(start_year, value):
    seconds = finite_number(value)
    if type(start_year) is not int or seconds is None:
        return None
    try:
        # Aurora backdates careers of starting officers to before the campaign epoch.
        return (date(start_year, 1, 1) + timedelta(seconds=seconds)).isoformat()
    except (ValueError, OverflowError):
        return None


def age_years(career, observed, graduation_age):
    if career is None or observed is None or career > observed:
        return None
    return graduation_age + int((observed - career) // SECONDS_PER_YEAR)


def health_label(risk, age):
    if type(risk) is not int or risk < 1 or age is None:
        return None
    score = risk + max(0, age - 60) // 2
    return next(label for limit, label in ((2, "Excellent"), (3, "Good"), (5, "Fair"),
                                           (8, "Poor"), (float("inf"), "Very Poor")) if score < limit)


def child_rows(source, table, identity, fields, game_id, race_id):
    """The side tables have no RaceID. Join the owning personnel row instead."""
    if not source.supports(table, f"GameID {identity} {fields}"):
        return ()
    columns = ", ".join(f"x.{name}" for name in fields.split())
    return source.db.execute(
        f"""SELECT x.{identity} AS CommanderID, {columns} FROM {table} x
            JOIN FCT_Commander c ON c.GameID = x.GameID AND c.CommanderID = x.{identity}
            WHERE c.GameID = ? AND c.RaceID = ?""", (game_id, race_id),
    )


def catalogue(source, table, identity, fields):
    if not source.supports(table, f"{identity} {fields}"):
        return {}
    columns = ", ".join(fields.split())
    return {row[identity]: row for row in source.db.execute(f"SELECT {identity}, {columns} FROM {table}")}


def career_history(source, game_id, race_id, start_year):
    results = defaultdict(set)
    for row in child_rows(source, "FCT_CommanderHistory", "CommanderID", "HistoryText GameTime", game_id, race_id):
        if (description := clean_text(row["HistoryText"])[:1000]) and (day := dated(start_year, row["GameTime"])):
            results[row["CommanderID"]].add((row["GameTime"], day, description))
    return {key: sorted(rows, reverse=True) for key, rows in results.items()}


def bonuses(source, game_id, race_id):
    definitions = catalogue(source, "DIM_CommanderBonusType", "BonusID", "Description Percentage DisplayOrder")
    output = defaultdict(list)
    for row in child_rows(source, "FCT_CommanderBonuses", "CommanderID", "BonusID BonusValue", game_id, race_id):
        definition = definitions.get(row["BonusID"])
        value = finite_number(row["BonusValue"])
        name = text(definition, "Description")
        if not name or value is None:
            continue
        percentage = definition["Percentage"] == 1
        display = round((value - 1) * 100, 4) if percentage else value
        output[row["CommanderID"]].append((definition["DisplayOrder"] or 0, row["BonusID"],
                                           {"name": name, "value": display, "unit": "%" if percentage else ""}))
    return {key: sorted(rows, key=lambda item: item[:2]) for key, rows in output.items()}


def personality(source, game_id, race_id):
    definitions = catalogue(source, "DIM_TraitsList", "TraitID", "Name")
    result = defaultdict(set)
    for row in child_rows(source, "FCT_CommanderTraits", "CmdrID", "TraitID", game_id, race_id):
        if name := text(definitions.get(row["TraitID"]), "Name"):
            result[row["CommanderID"]].add(name)
    return {key: sorted(names, key=str.casefold) for key, names in result.items()}


def awards(source, game_id, race_id, history):
    definitions = {row["MedalID"]: row for row in owned_rows(
        source, "FCT_RaceMedals", "MedalID MedalName", "MedalDescription Abbreviation", game_id, race_id,
    )}
    result = defaultdict(list)
    for row in child_rows(source, "FCT_CommanderMedal", "CommanderID", "MedalID NumAwarded AwardReason", game_id, race_id):
        identity = row["CommanderID"]
        definition = definitions.get(row["MedalID"])
        name = text(definition, "MedalName")
        count = finite_number(row["NumAwarded"])
        if not name or count is None or count <= 0:
            continue
        reason = clean_text(row["AwardReason"])
        wording = (f"Awarded the {name}" + (f": {reason}" if reason else "")).rstrip(".").casefold()
        day = next((date for _, date, description in history.get(identity, [])
                    if description.rstrip(".").casefold() == wording), None)
        result[identity].append({"name": name, "date": day, "description": text(definition, "MedalDescription"),
                                 "reason": reason or None, "abbreviation": text(definition, "Abbreviation"), "count": count})
    return {key: sorted(items, key=lambda item: (item["date"] or "", item["name"], item["reason"] or ""), reverse=True)
            for key, items in result.items()}


def posting_catalogue(source, game_id, race_id, campaign, schools):
    naval = campaign["naval"]
    record = campaign["colonyDirectory"]["records"]
    ships = campaign["shipDetails"]["ships"]
    fleets = naval["fleets"]
    values = {
        (1, ship["shipId"]): (ship["name"], [
            {"kind": "ship", "shipId": ship["shipId"], "fleetId": ship["fleetId"], "label": ship["name"]},
            {"kind": "fleet", "fleetId": ship["fleetId"], "label": ship["fleetName"]},
        ]) for ship in ships.values() if ship["fleetId"] in fleets
    }
    for item in record.values():
        identity, name = item["colonyId"], item["name"]
        links = [{"kind": "colony", "colonyId": identity, "label": name}]
        values[3, identity] = name, links
        values[17, identity] = schools.get(identity, name), links
    values.update({(12, row["commandId"]): (row["name"], [
        {"kind": "naval-command", "commandId": row["commandId"], "label": row["name"]},
    ]) for row in naval["commands"]})
    for row in owned_rows(source, "FCT_SectorCommand", "SectorCommandID SectorName", "PopulationID", game_id, race_id):
        colony = record.get(str(row["PopulationID"]))
        links = [{"kind": "colony", "colonyId": colony["colonyId"], "label": f"Sector headquarters: {colony['name']}"}] if colony else []
        values[(4, row["SectorCommandID"])] = (clean_text(row["SectorName"]), links)
    for row in owned_rows(source, "FCT_GroundUnitFormation", "FormationID Name", "PopulationID ShipID", game_id, race_id):
        location = values.get((3, row["PopulationID"])) or values.get((1, row["ShipID"]))
        values[(5, row["FormationID"])] = (clean_text(row["Name"]), location[1] if location else [])
    if (source.supports("FCT_ResearchProject", "GameID RaceID ProjectID PopulationID TechID")
            and source.supports("FCT_TechSystem", "GameID RaceID TechSystemID Name")):
        rows = source.db.execute(
            """SELECT p.ProjectID, p.PopulationID, t.Name FROM FCT_ResearchProject p JOIN FCT_TechSystem t
                 ON p.TechID = t.TechSystemID AND t.GameID IN (0, p.GameID) AND t.RaceID IN (0, p.RaceID)
                 WHERE p.GameID = ? AND p.RaceID = ?""", (game_id, race_id),
        )
        projects = defaultdict(list)
        for row in rows:
            projects[row["ProjectID"]].append(row)
        for identity, matches in projects.items():
            if len(matches) != 1:
                continue
            row = matches[0]
            location = values.get((3, row["PopulationID"]))
            values[(7, identity)] = (clean_text(row["Name"]), location[1] if location else [])
    return values


def terminal_event(history, name, status):
    pattern = TERMINAL_EVENTS.get(status)
    if not pattern:
        return None
    prefix = name.casefold() + " "
    return next((event for event in history if pattern.match(event[2][len(prefix):]
                 if event[2].casefold().startswith(prefix) else event[2])), None)


def posting(row, status, values):
    code = row["CommandType"]
    if status != "active":
        return None, False, []
    if code is None:
        return None, None, []
    if code == 0:
        return "Unassigned", False, []
    label = ASSIGNMENT_LABELS.get(code, "Assignment recorded")
    target, links = values.get((1 if code in SHIP_POSTS else code, row["CommandID"]), (None, []))
    return f"{label}: {target}" if target else label, True, links


def school_name(source, game_id, race_id):
    rows = owned_rows(source, "FCT_Population", "PopulationID", "AcademyName", game_id, race_id)
    return {row["PopulationID"]: name for row in rows if (name := text(row, "AcademyName"))}


def graduation_ages(source, game_id):
    if not source.supports("FCT_Species", "GameID SpeciesID GraduationAge"):
        return {}
    rows = source.db.execute("SELECT SpeciesID, GraduationAge FROM FCT_Species WHERE GameID = ?", (game_id,))
    return {row["SpeciesID"]: row["GraduationAge"] for row in rows if type(row["GraduationAge"]) is int and row["GraduationAge"] > 0}


def annotate_governors(source, game_id, race_id, campaign, rows, records):
    governors = defaultdict(list)
    for row in rows:
        if (row["CommandType"] in (3, 4) and not (row["Deceased"] or row["RetireStatus"])
                and str(row["CommanderID"]) in records):
            governors[row["CommandType"], row["CommandID"]].append(row["CommanderID"])
    sectors = colony_sectors(source, game_id, race_id)
    for colony in campaign["colonyDirectory"]["records"].values():
        sector_id = sectors.get(colony.get("systemId"), (None, None))[0]
        for key, assignment, identity in (("governorId", 3, colony["colonyId"]), ("sectorGovernorId", 4, sector_id)):
            candidates = governors.get((assignment, identity), [])
            if len(candidates) == 1:
                colony[key] = candidates[0]


def read_commander_directory(source, game, race_id, campaign):
    game_id, epoch = game["GameID"], game["StartYear"]
    required = "CommanderID Name CommanderType"
    available = source.supports("FCT_Commander", f"GameID RaceID {required}")
    directory = {"version": DIRECTORY_VERSION, "available": available, "records": {}}
    if not available:
        return directory
    rows = list(owned_rows(source, "FCT_Commander", required,
                          "Title RankID ResSpecID CommandType CommandID EducationColony HomeworldID CareerStart "
                          "HealthRisk Deceased RetireStatus StoryCharacter DoNotPromote SpeciesID", game_id, race_id))
    ranks = {row["RankID"]: row for row in owned_rows(source, "FCT_Ranks", "RankID", "RankName RankAbbrev Priority", game_id, race_id)}
    fields = catalogue(source, "DIM_ResearchField", "ResearchFieldID", "FieldName")
    schools = school_name(source, game_id, race_id)
    age_at_graduation = graduation_ages(source, game_id)
    assignments = posting_catalogue(source, game_id, race_id, campaign, schools)
    colonies = campaign["colonyDirectory"]["records"]
    histories = career_history(source, game_id, race_id, epoch)
    skills = bonuses(source, game_id, race_id)
    traits = personality(source, game_id, race_id)
    medals = awards(source, game_id, race_id, histories)
    for row in rows:
        identity = row["CommanderID"]
        name = clean_text(row["Name"])
        if type(identity) is not int or not 0 < identity <= 2**53 - 1 or not name:
            continue
        branch = BRANCHES.get(row["CommanderType"], "other")
        status = "deceased" if row["Deceased"] else "retired" if row["RetireStatus"] else "active"
        rank = ranks.get(row["RankID"])
        timeline = histories.get(identity, [])
        last_event = terminal_event(timeline, name, status)
        last_day = last_event[1] if last_event else None
        career = finite_number(row["CareerStart"])
        observed = campaign["gameTime"] if status == "active" else last_event[0] if last_event else None
        graduation_age = age_at_graduation.get(row["SpeciesID"])
        age = age_years(career, observed, graduation_age or 21)
        assignment, assigned, links = posting(row, status, assignments)
        home = campaign["bodies"].get(str(row["HomeworldID"]))
        education_id = row["EducationColony"]
        education_id = education_id if type(education_id) is int and 0 < education_id <= 2**53 - 1 else None
        graduation = colonies.get(str(education_id), {})
        directory["records"][str(identity)] = {
            "commanderId": identity, "name": name, "branch": branch, "status": status,
            "rank": text(rank, "RankName") or clean_text(row["Title"]) or None,
            "rankAbbreviation": text(rank, "RankAbbrev"), "rankPriority": finite_number(rank["Priority"]) if rank else None,
            "specialty": text(fields.get(row["ResSpecID"]), "FieldName") if branch == "scientist" else None,
            "administrationRating": next((item["value"] for _, bonus_id, item in skills.get(identity, []) if bonus_id == 25), None),
            "assignment": assignment, "assigned": assigned,
            "homeworld": home["name"] if home else None, "education": schools.get(education_id),
            "educationColonyId": education_id, "graduationWorld": graduation.get("bodyName"),
            "graduationBodyId": graduation.get("bodyId"), "graduationSystemId": graduation.get("systemId"),
            "speciesId": row["SpeciesID"], "graduationAge": graduation_age,
            "careerStartDate": dated(epoch, career), "ageYears": age,
            "health": health_label(row["HealthRisk"], age) if status == "active" else None,
            "retirementDate": last_day if status == "retired" else None, "deathDate": last_day if status == "deceased" else None,
            "storyCharacter": row["StoryCharacter"] == 1 if row["StoryCharacter"] is not None else None,
            "doNotPromote": row["DoNotPromote"] == 1 if row["DoNotPromote"] is not None else None,
            "skills": [item for _, _, item in skills.get(identity, [])], "traits": traits.get(identity, []),
            "medals": medals.get(identity, []),
            "timeline": [{"date": day, "description": description} for _, day, description in timeline], "links": links,
        }
    annotate_governors(source, game_id, race_id, campaign, rows, directory["records"])
    return directory


def metadata(record):
    campaign = record["campaign"]
    directory = campaign.get("commanderDirectory", {})
    status = "syncRequired" if directory.get("version") != DIRECTORY_VERSION else (
        "ready" if directory.get("available") else "unavailable")
    return {"status": status, "gameDate": campaign["gameDate"], "syncedAt": record["latestSummary"]["syncedAt"]}, directory


def commanders(record, request):
    stamp, directory = metadata(record)
    include_former = request.get("includeFormer") is True
    people = sorted(
        (person for person in directory.get("records", {}).values() if include_former or person["status"] == "active"),
        key=lambda person: (person["name"].casefold(), person["commanderId"]),
    )
    return stamp | {"commanders": [{key: item[key] for key in SUMMARY_FIELDS} for item in people]}


def visible_links(record, links):
    colony_ids = {item["colonyId"] for item in visible_colonies(record)} if any(item["kind"] == "colony" for item in links) else set()
    fleet_details = {}
    for item in links:
        kind = item["kind"]
        if kind == "colony" and item["colonyId"] not in colony_ids:
            continue
        if kind in ("ship", "fleet"):
            fleet_id = item["fleetId"]
            if fleet_id not in fleet_details:
                try:
                    fleet_details[fleet_id] = organisation(record, {"fleetId": fleet_id})
                except ArchiveError as exc:
                    if exc.code != "selection_invalid":
                        raise
                    fleet_details[fleet_id] = {}
            detail = fleet_details[fleet_id]
            if detail.get("status") != "ready" or (kind == "ship" and not any(
                row["shipId"] == item["shipId"] for row in detail["roster"]
            )):
                continue
        yield item


def commander(record, request):
    identity = request.get("commanderId")
    if type(identity) is not int or not 0 < identity <= 2**53 - 1:
        raise ArchiveError("selection_invalid", "Choose a commander from the personnel directory.")
    stamp, directory = metadata(record)
    if stamp["status"] != "ready":
        return stamp
    person = directory["records"].get(str(identity))
    if person is None:
        raise ArchiveError("selection_invalid", "The commander is unavailable in the current snapshot.")
    links = list(visible_links(record, person["links"]))
    return stamp | {"commander": person | {"links": links, "traitLore": lore_entries(record["campaign"], person, links)}}
