"""Read academy sites and commandant eligibility from an Aurora snapshot."""

from collections import Counter, defaultdict

from commander_data import SHIP_POSTS, child_rows, school_name
from naval import ADMIN, owned_rows
from source import finite_number


DIRECTORY_VERSION = 1
ACADEMY_POST = 17
PLANET_GOVERNOR = 3
SECTOR_GOVERNOR = 4
RESEARCH_POST = 7
NAVAL_ADMIN_POST = 12
RATING_IDS = {"administrator": 25, "scientist": 27}
BRANCH_POSTS = {
    "naval": {*SHIP_POSTS, NAVAL_ADMIN_POST, ACADEMY_POST},
    "administrator": {PLANET_GOVERNOR, SECTOR_GOVERNOR, ACADEMY_POST},
    "scientist": {RESEARCH_POST, ACADEMY_POST},
}


def valid_id(value):
    return type(value) is int and 0 < value <= 2**53 - 1


def academy_counts(source, game_id, race_id):
    """Use the installation catalogue, including older schemas with only names."""
    installations = "FCT_PopulationInstallations"
    catalogue = "DIM_PlanetaryInstallation"
    if not (source.supports(installations, "GameID PopID PlanetaryInstallationID Amount")
            and source.supports(catalogue, "PlanetaryInstallationID")):
        return None
    markers = []
    if source.supports(catalogue, "AcademyValue"):
        markers.append("CAST(d.AcademyValue AS REAL) > 0")
    if source.supports(catalogue, "Name"):
        markers.append("LOWER(TRIM(d.Name)) = 'military academy'")
    if not markers:
        return None
    has_academy = " OR ".join(markers)
    rows = source.db.execute(
        f"""SELECT p.PopulationID, SUM(CAST(i.Amount AS REAL)) AS Quantity
              FROM {installations} i
              JOIN FCT_Population p ON p.GameID = i.GameID AND p.PopulationID = i.PopID
              JOIN {catalogue} d ON d.PlanetaryInstallationID = i.PlanetaryInstallationID
             WHERE p.GameID = ? AND p.RaceID = ? AND CAST(i.Amount AS REAL) > 0
               AND ({has_academy})
             GROUP BY p.PopulationID""", (game_id, race_id),
    )
    return {row["PopulationID"]: int(count) if int(count) == count else count
            for row in rows if valid_id(row["PopulationID"])
            and (count := finite_number(row["Quantity"])) is not None and 0 < count <= 2**53 - 1}


def science_multiplier(source, game_id):
    if source.supports("FCT_Game", "GameID LimitedLabs"):
        row = source.db.execute("SELECT LimitedLabs FROM FCT_Game WHERE GameID = ?", (game_id,)).fetchone()
        if row and row["LimitedLabs"] == 1:
            return 1
    return 5


def naval_rank_grades(source, game_id, race_id):
    ranks = list(owned_rows(source, "FCT_Ranks", "RankID RankType Priority", "", game_id, race_id))
    ladder = [(row["Priority"], row["RankID"]) for row in ranks
              if row["RankType"] == 0 and valid_id(row["RankID"]) and valid_id(row["Priority"])]
    priorities = {priority for priority, _ in ladder}
    if len(ladder) != len(priorities) or len({identity for _, identity in ladder}) != len(ladder):
        return {}
    # Aurora counts rank grades upwards from the most junior rank.
    return {identity: grade for grade, (_, identity) in enumerate(sorted(ladder, reverse=True), start=1)}


def command_depth(identity, parents):
    depth, visited = 0, set()
    while valid_id(identity) and identity in parents and identity not in visited:
        visited.add(identity)
        identity = parents[identity]
        if identity is None or identity == 0:
            return depth
        depth += 1
    return None


def administration_ratings(source, game_id, race_id):
    ratings = defaultdict(set)
    for row in child_rows(source, "FCT_CommanderBonuses", "CommanderID", "BonusID BonusValue", game_id, race_id):
        if row["BonusID"] not in RATING_IDS.values():
            continue
        if (value := finite_number(row["BonusValue"])) is not None:
            ratings[row["CommanderID"], row["BonusID"]].add(round(value, 3))
    return {key: next(iter(values)) for key, values in ratings.items() if len(values) == 1}


def available_people(source, game_id, race_id, campaign):
    people = campaign.get("commanderDirectory", {}).get("records", {})
    rows = list(owned_rows(
        source, "FCT_Commander", "CommanderID",
        "CommandType CommandID RankID Prisoner LifepodID", game_id, race_id,
    ))
    seen = Counter(row["CommanderID"] for row in rows)
    return [(row, person) for row in rows
            if seen[row["CommanderID"]] == 1
            and (person := people.get(str(row["CommanderID"])))
            and person["status"] == "active" and not (row["Prisoner"] or row["LifepodID"])]


def governor_protection(colonies, people):
    governed = {str(row["CommandID"]) for row, person in people
                if row["CommandType"] == PLANET_GOVERNOR and person["branch"] == "administrator"}
    largest = sorted(
        (colony for key, colony in colonies.items() if key in governed and colony["population"] is not None),
        key=lambda colony: (-colony["population"], colony["colonyId"]),
    )
    return {colony["colonyId"] for colony in largest[:3]}


def protection(row, branch, colonies, parents, top_governors):
    assignment, identity = row["CommandType"], row["CommandID"]
    if assignment == ACADEMY_POST:
        return "Already an academy commandant in Aurora"
    if branch == "naval" and assignment == NAVAL_ADMIN_POST:
        depth = command_depth(identity, parents)
        if depth is None:
            return "Naval command hierarchy could not be verified"
        if depth < 2:
            return f"Naval administration tier {depth + 1}"
    if branch == "administrator" and assignment == SECTOR_GOVERNOR:
        return "Sector governor"
    if branch == "administrator" and assignment == PLANET_GOVERNOR:
        if identity in top_governors:
            return "Governor of one of the three largest governed colonies"
        if colonies.get(str(identity), {}).get("population") is None:
            return "Governor's colony population could not be verified"
    return None


def read_academy_directory(source, game, race_id, campaign):
    game_id = game["GameID"]
    colony_directory = campaign["colonyDirectory"]
    directory = {"version": DIRECTORY_VERSION, "available": False, "records": {}, "candidates": {}}
    if not colony_directory["available"]:
        return directory
    counts = academy_counts(source, game_id, race_id)
    if counts is None:
        return directory
    directory["available"] = True
    if not counts:
        return directory

    colonies = colony_directory["records"]
    people = available_people(source, game_id, race_id, campaign)
    names = school_name(source, game_id, race_id)
    incumbents = defaultdict(list)
    for row, person in people:
        if row["CommandType"] == ACADEMY_POST and row["CommandID"] in counts:
            incumbents[row["CommandID"]].append({"commanderId": person["commanderId"], "name": person["name"]})
    multiplier = science_multiplier(source, game_id)
    for identity, count in counts.items():
        colony = colonies.get(str(identity))
        if not colony:
            continue
        body = campaign["bodies"].get(str(colony["bodyId"]), {})
        current = incumbents[identity]
        directory["records"][str(identity)] = {
            "colonyId": identity, "colonyName": colony["name"],
            "bodyId": colony["bodyId"], "bodyName": colony["bodyName"],
            "canonicalSolName": body.get("canonicalSolName"), "terrainName": colony.get("terrainName"),
            "systemId": colony["systemId"], "systemName": colony["systemName"],
            "populationMillions": colony["populationMillions"], "installationCount": count,
            "auroraName": names.get(identity), "auroraCommandant": current[0] if len(current) == 1 else None,
            "scienceRequirement": count * multiplier,
        }

    naval_rows = list(owned_rows(
        source, ADMIN, "NavalAdminCommandID ParentAdminCommandID", "", game_id, race_id,
    ))
    command_ids = Counter(row["NavalAdminCommandID"] for row in naval_rows)
    parents = {row["NavalAdminCommandID"]: row["ParentAdminCommandID"] for row in naval_rows
               if command_ids[row["NavalAdminCommandID"]] == 1}
    ships = {ship["shipId"] for ship in campaign["shipDetails"]["ships"].values()}
    sectors = {row["SectorCommandID"] for row in owned_rows(
        source, "FCT_SectorCommand", "SectorCommandID", "", game_id, race_id,
    )}
    projects = {row["ProjectID"] for row in owned_rows(
        source, "FCT_ResearchProject", "ProjectID", "", game_id, race_id,
    )}
    targets = {
        **dict.fromkeys(SHIP_POSTS, ships), PLANET_GOVERNOR: {c["colonyId"] for c in colonies.values()},
        SECTOR_GOVERNOR: sectors, RESEARCH_POST: projects, NAVAL_ADMIN_POST: parents, ACADEMY_POST: counts,
    }
    ranks = naval_rank_grades(source, game_id, race_id)
    ratings = administration_ratings(source, game_id, race_id)
    top_governors = governor_protection(colonies, people)
    for row, person in people:
        branch = person["branch"]
        if branch not in BRANCH_POSTS:
            continue
        person_id, assignment, identity = person["commanderId"], row["CommandType"], row["CommandID"]
        qualification = ranks.get(row["RankID"]) if branch == "naval" else ratings.get((person_id, RATING_IDS[branch]))
        reason = protection(row, branch, colonies, parents, top_governors)
        directory["candidates"][str(person_id)] = {
            "commanderId": person_id, "branch": branch, "commandType": assignment, "commandId": identity,
            "assigned": (valid_id(identity) and assignment in BRANCH_POSTS[branch]
                         and identity in targets.get(assignment, ())),
            "qualification": qualification, "protected": reason,
        }
    return directory
