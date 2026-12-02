"""Build read-only dispatches from the selected civilisation's cached records."""

from collections import Counter
from datetime import date

import branding
import colony_data
import commander_data
import governor_data
import sector_data
from source import ArchiveError, finite_number


HIGHLIGHT_LIMIT = 5
BRANCH_LABELS = {
    "administrator": "Administrators",
    "naval": "Naval officers",
    "ground": "Ground officers",
    "scientist": "Scientists",
    "other": "Other personnel",
}


def metric(label, value, detail):
    return {"label": label, "value": value, "detail": detail}


def section(title, description, items):
    return {"title": title, "description": description, "items": items}


def entry(label, detail, kind=None, identity=None):
    item = {"label": label, "detail": detail}
    valid_id = type(identity) is int and abs(identity) < 2**53 and (kind == "system" or identity > 0)
    if kind and valid_id:
        item["target"] = {"kind": kind, f"{kind}Id": identity}
    return item


def quantity(amount, noun, plural=None):
    return f"{amount:,} {noun if amount == 1 else plural or noun + 's'}"


def dispatch(title, text):
    return {"title": title, "text": text}


def discovery_date(value):
    if not value:
        return None
    try:
        day = date.fromisoformat(value)
    except ValueError:
        return None
    return f"{day.day} {day:%B %Y}"


def missing_directory(status, directory):
    if status == "syncRequired":
        return f"Save in Aurora and sync the Archive to load the {directory}."
    return f"The synced save does not provide compatible {directory} records."


def system_items(entries, systems):
    return [entry(systems[key]["name"], detail, "system", key) for key, detail in entries]


def cartography(record):
    campaign = record["campaign"]
    systems = {item["systemId"]: item for item in campaign["systems"].values()}
    bodies = list(campaign["bodies"].values())
    coverage = campaign["coverage"]
    discoveries = sorted(systems.values(), key=lambda item: (item.get("gameDate") or "", item["systemId"]), reverse=True)
    body_counts = Counter(body["systemId"] for body in bodies)
    discovery_rows = []
    for system in discoveries[:HIGHLIGHT_LIMIT]:
        key = system["systemId"]
        parts = [discovery_date(system.get("gameDate")) or "Discovery date unavailable",
                 quantity(body_counts[key], "recorded body", "recorded bodies")]
        discovery_rows.append(entry(system["name"], " · ".join(parts), "system", key))

    surveyed = None
    waiting = Counter()
    uncertain = 0
    if coverage.get("bodySurveys"):
        surveyed = sum(body.get("surveyed") is True for body in bodies)
        uncertain = sum(body.get("surveyed") is None for body in bodies)
        waiting = Counter(body["systemId"] for body in bodies
                          if body["systemId"] in systems and body.get("surveyed") is False)
    surveys = system_items([(key, quantity(count, "recorded body", "recorded bodies") + " awaiting survey")
                            for key, count in waiting.most_common(HIGHLIGHT_LIMIT)], systems)

    frontier = Counter()
    network = Counter()
    route_count = None
    if coverage.get("jumps"):
        frontier.update(point["systemId"] for point in campaign["jumpPoints"].values()
                        if point["systemId"] in systems and point["charted"] is True and point["explored"] is False)
        links = {}
        for route in campaign["jumps"].values():
            start, end = route["fromSystemId"], route["toSystemId"]
            if start not in systems or end not in systems:
                continue
            pair = frozenset((route["fromJumpPointId"], route["toJumpPointId"]))
            links.setdefault(pair, {start, end})
        route_count = len(links)
        for endpoints in links.values():
            network.update(endpoints)
    frontier_rows = system_items([(key, quantity(count, "charted jump point") + " awaiting exploration")
                                  for key, count in frontier.most_common(HIGHLIGHT_LIMIT)], systems)
    hub_rows = system_items([(key, quantity(count, "recorded connection"))
                             for key, count in network.most_common(HIGHLIGHT_LIMIT)], systems)

    if discoveries:
        newest = discoveries[0]
        recorded_bodies = quantity(body_counts[newest["systemId"]], "recorded body", "recorded bodies")
        logged = discovery_date(newest.get("gameDate"))
        if logged:
            chartroom = (f"{newest['name']} is the latest dated addition to the charts, logged on {logged}. "
                         f"Its system file now holds {recorded_bodies}.")
        else:
            chartroom = (f"The chartroom can open files such as {newest['name']}, with {recorded_bodies}. "
                         "Discovery dates are unavailable for ranking the entries.")
    else:
        chartroom = "The chartroom is waiting for its first confirmed system discovery."

    if surveyed is None:
        survey_note = "The geological ledger is incomplete in this save. There is no verified survey count for the dispatch."
    else:
        survey_note = f"The geological ledger records completed work on {quantity(surveyed, 'body', 'bodies')}."
        if surveys:
            survey_note += f" The next survey team's busiest stop on the current list is {surveys[0]['label']}."
        if uncertain:
            survey_note += f" Survey status is unavailable for {quantity(uncertain, 'recorded body', 'recorded bodies')}."
        elif not surveys:
            survey_note += " The ledger lists no recorded bodies awaiting a geological survey."

    if route_count is None:
        frontier_note = "Jump-point records are unavailable in this save."
    elif frontier_rows:
        count = sum(frontier.values())
        verb = "is" if count == 1 else "are"
        frontier_note = (f"The pilots' charts show that {quantity(count, 'jump point')} {verb} still awaiting exploration. "
                         f"{frontier_rows[0]['label']} is first on the list by charted departures.")
    elif hub_rows:
        frontier_note = (f"{hub_rows[0]['label']} is among the busiest junctions in the verified route ledger. "
                         "No charted departure in the ledger is still marked unexplored.")
    else:
        frontier_note = "The route ledger has no verified links between known systems or unexplored charted departures."

    return {
        "metrics": [
            metric("Discovered systems", len(systems), "Confirmed discoveries in the civilisation's charts"),
            metric("Recorded bodies", len(bodies),
                   f"{quantity(sum(item['bodyClass'] == 1 for item in bodies), 'planet')} · "
                   f"{quantity(sum(item['bodyClass'] == 2 for item in bodies), 'moon')}"),
            metric("Geological surveys", surveyed if not uncertain else None,
                   f"{quantity(surveyed, 'confirmed survey')} · some survey statuses unavailable" if uncertain
                   else "Bodies marked geologically surveyed"),
            metric("Explored connections", route_count, "Each verified pair of jump points counted once"),
        ],
        "briefing": [dispatch("Chartroom dispatch", chartroom), dispatch("Survey desk", survey_note),
                     dispatch("Beyond the chart", frontier_note)],
        "sections": [
            section("Latest discoveries", "The most recent confirmed discoveries." if discovery_rows
                    else "No confirmed discoveries are recorded.", discovery_rows),
            section("Survey queue", "Systems with the most recorded bodies awaiting survey." if surveys
                    else "Geological survey records are unavailable." if surveyed is None
                    else "Survey status is incomplete. No known entry is marked unsurveyed." if uncertain
                    else "No recorded bodies are marked unsurveyed.", surveys),
            section("Jump frontier", "Charted departure points awaiting exploration." if frontier_rows
                    else "Jump-point records are unavailable." if route_count is None
                    else "No charted departure is marked unexplored.", frontier_rows),
            section("Route ledger", "Systems with the most verified jump connections." if hub_rows
                    else "Jump-point records are unavailable." if route_count is None
                    else "No jump connections between known systems are recorded.", hub_rows),
        ],
    }


def population_label(value):
    if value is None:
        return "Surface population unavailable"
    if 0 < value < 0.001:
        return "Fewer than 0.001 million residents"
    amount = f"{value:,.3f}".rstrip("0").rstrip(".")
    return f"{amount} million residents"


def sector_entry(sector):
    headquarters = sector.get("headquarters")
    governor = sector.get("currentGovernor")
    facts = []
    if (count := sector.get("systemCount")) is not None:
        facts.append(quantity(count, "member system"))
    if headquarters:
        facts.append(f"Seat at {headquarters['name']}")
    if governor:
        facts.append(f"{governor['name']} in office")
    elif sector["coverage"]["governor"]:
        facts.append("Governor's office vacant")
    else:
        facts.append("Governor's office unverified")
    return entry(sector["name"], " · ".join(facts), "sector", sector["sectorId"])


def civil_posts(campaign, sectors, colonies, active):
    vacancies, appointments = [], []
    for sector in sectors:
        if governor := sector.get("currentGovernor"):
            appointments.append(entry(governor["name"], f"Sector governor · {sector['name']}", "commander",
                                      governor["commanderId"] if governor["commanderId"] in active else None))
        elif sector["coverage"]["governor"]:
            vacancies.append(entry(sector["name"], "Sector governor's office vacant", "sector", sector["sectorId"]))
    directory = campaign.get("governorDirectory", {})
    if directory.get("version") == governor_data.DIRECTORY_VERSION and directory.get("available"):
        for colony in colonies:
            identity = colony["colonyId"]
            post = directory["colonies"].get(str(identity), {})
            if post.get("blocked"):
                continue
            if governor := active.get(post.get("incumbentId")):
                appointments.append(entry(governor["name"], f"Planetary governor · {colony['name']}",
                                          "commander", governor["commanderId"]))
            elif (post.get("incumbentId") is None and post.get("assignmentMode") in ("manual", "automatic")
                  and (post.get("requirement") or 0) > 0):
                vacancies.append(entry(colony["name"], "Planetary governor's office vacant", "colony", identity))
    open_slots = min(len(vacancies), HIGHLIGHT_LIMIT // 2)
    return (appointments[:HIGHLIGHT_LIMIT - open_slots] + vacancies)[:HIGHLIGHT_LIMIT]


def government(record):
    campaign = record["campaign"]
    sector_stamp, sector_index = sector_data.metadata(record)
    commander_stamp, commander_index = commander_data.metadata(record)
    colony_status = colony_data.directory_status(record)
    sector_status, personnel_status = sector_stamp["status"], commander_stamp["status"]
    sectors = sorted(sector_index.get("records", {}).values(), key=lambda item: (
        -(item.get("systemCount") or 0), item["name"].casefold(), item["sectorId"],
    )) if sector_status == "ready" else []
    active = {person["commanderId"]: person for person in commander_index.get("records", {}).values()
              if person["status"] == "active"} if personnel_status == "ready" else {}
    branches = Counter(BRANCH_LABELS.get(person["branch"], BRANCH_LABELS["other"]) for person in active.values())

    charted_colonies = [item for item in colony_data.directory(record).get("records", {}).values()
                       if str(item.get("systemId")) in campaign["systems"]] if colony_status == "ready" else []
    known_population = [value for item in charted_colonies
                        if (value := finite_number(item["populationMillions"])) is not None]
    inhabited = sum(value > 0 for value in known_population)
    total = finite_number(sum(known_population))
    complete_population = colony_status == "ready" and len(known_population) == len(charted_colonies)
    catalogue = sorted((item for item in colony_data.visible_colonies(record)
                        if str(item.get("systemId")) in campaign["systems"]), key=lambda item: (
                            not item["capital"], -(item.get("populationMillions") or 0), item["name"].casefold(),
                            item["colonyId"],
                        ))
    settlements = [item for item in catalogue if (item.get("populationMillions") or 0) > 0 or item["capital"]]
    settlement_rows = [entry(item["name"], " · ".join(filter(None, [
        item["systemName"], "Capital" if item["capital"] else item["type"], population_label(item["populationMillions"]),
    ])), "colony", item["colonyId"]) for item in settlements[:HIGHLIGHT_LIMIT]]
    posts = civil_posts(campaign, sectors, catalogue, active)

    if sector_status != "ready":
        sector_note = missing_directory(sector_status, "sector directory")
    elif sectors:
        leading = sectors[0]
        sector_note = f"The register opens with {leading['name']}."
        if headquarters := leading.get("headquarters"):
            sector_note += f" Its headquarters sits at {headquarters['name']}."
        if governor := leading.get("currentGovernor"):
            sector_note += f" {governor['name']} holds the governor's office."
        elif leading["coverage"]["governor"]:
            sector_note += " The governor's office is recorded as vacant."
        if leading.get("systemCount"):
            sector_note += f" The charter lists {quantity(leading['systemCount'], 'member system')}."
    else:
        sector_note = "The sector register has no regional administrations in this snapshot."
    if colony_status != "ready":
        colony_note = missing_directory(colony_status, "colony directory")
    elif settlements:
        largest = max(settlements, key=lambda item: item.get("populationMillions") or 0)
        colony_note = f"The settlement desk turns first to {largest['name']}."
        population = largest["populationMillions"]
        if population is None:
            colony_note += " Its census entry leaves the surface population open."
        else:
            colony_note += f" The census lists {population_label(population).lower()}."
            if complete_population and total and population > 0:
                percent = population / total * 100
                if percent >= 1:
                    colony_note += (f" That accounts for about {percent:.0f}% of the recorded population "
                                    "across charted colony sites.")
    else:
        colony_note = "The settlement desk has no visible inhabited settlement or capital to highlight."
    if personnel_status != "ready":
        personnel_note = missing_directory(personnel_status, "personnel directory")
    elif branches:
        label, count = branches.most_common(1)[0]
        personnel_note = (f"{label} make up {'the' if len(branches) == 1 else 'a leading'} contingent on the roll. "
                          f"Their branch lists {quantity(count, 'active commander')}.")
        assigned = sum(person["assigned"] is True for person in active.values())
        if assigned:
            personnel_note += (f" Across the service, {quantity(assigned, 'active officer')} "
                               f"{'has' if assigned == 1 else 'have'} a recorded assignment.")
    else:
        personnel_note = "The current roll has no personnel marked active."
    if colony_status != "ready":
        population_detail = missing_directory(colony_status, "colony directory")
    else:
        population_detail = ("Recorded population at charted colony sites" if complete_population
                             else "The save is missing one or more required population figures")

    return {
        "metrics": [
            metric("Sectors", len(sectors) if sector_status == "ready" else None, "Recorded regional administrations"),
            metric("Inhabited colonies", inhabited if complete_population else None, population_detail),
            metric("Surface population (millions)", total if complete_population else None, population_detail),
            metric("Active commanders", len(active) if personnel_status == "ready" else None,
                   "Personnel marked active in the current directory"),
        ],
        "briefing": [dispatch("From the sector register", sector_note), dispatch("At the settlement desk", colony_note),
                     dispatch("The personnel roll", personnel_note)],
        "sections": [
            section("Sector administrations", "The regional register, led by sectors with the most recorded systems."
                    if sectors else "No sector entries available to open.",
                    [sector_entry(item) for item in sectors[:HIGHLIGHT_LIMIT]]),
            section("Major settlements", "Capitals and the most populous visible colonies." if settlements
                    else "No inhabited colonies or capitals in the visible directory.",
                    settlement_rows),
            section("Civil posts", "Recorded sector and planetary governors and verified vacant offices."
                    if posts else "No governor or vacancy highlights could be verified in this snapshot.", posts),
            section("Personnel branches", "Active personnel by recorded branch." if branches
                    else "No active branch figures available.",
                    [entry(name, quantity(count, "active commander")) for name, count in branches.most_common()]),
        ],
    }


def overview(record, request):
    group = request.get("group")
    if group not in ("cartography", "government"):
        raise ArchiveError("selection_invalid", "Choose Cartography or Government.")
    identity = branding.effective_identity(record)
    name = (record["settings"].get("branding", {}).get("name")
            or identity.get("raceTitle") or identity.get("raceName"))
    return {
        "group": group, "gameDate": record["campaign"]["gameDate"],
        "syncedAt": record["latestSummary"]["syncedAt"], "civilisation": name,
    } | (cartography(record) if group == "cartography" else government(record))
