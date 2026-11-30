"""Enrich supported player events with scoped, attributable save evidence."""

from collections import defaultdict
from math import isfinite
import re

from event_context import fact, location_label, readable


RETIREMENT = re.compile(
    r"([^\r\n]{1,160}?) has retired (?:from (?:the |government )?service )?at the age of (\d{1,3})"
    r"(?:\. Current Assignment: *([^\r\n]{1,200}))?\.?", re.IGNORECASE,
)
HEALTH_ASSIGNMENT = re.compile(
    r"[.]\s+(Current Assignment|Assignment prior to death|Assignment prior to retirement): *([^\r\n]{1,200})$",
    re.IGNORECASE,
)
COMMAND_ASSIGNMENT = re.compile(
    r"([^\r\n]{1,160}?) assigned as Commanding Officer of ([^\r\n]{1,180}?)\.?", re.IGNORECASE,
)
PRODUCTION = re.compile(r"Production of ([^\r\n]{1,160}?) completed at ([^\r\n]{1,160}?)\.?", re.IGNORECASE)
SHIP_BUILD = re.compile(
    r"([^\r\n]{1,160}?) \(([^\r\n]{1,160}?)\) built at ([^\r\n]{1,160}?)(?: and assigned to ([^\r\n]{1,180}?))?\.?",
    re.IGNORECASE,
)


def short_text(value, limit=180):
    if not isinstance(value, str) or any(not c.isprintable() and not c.isspace() for c in value):
        return ""
    return readable(value)[:limit]


def nonnegative(value):
    return type(value) in (int, float) and isfinite(value) and value >= 0


def same_name(actual, expected):
    name = short_text(actual)
    return bool(name and name.casefold() == short_text(expected).casefold())


def matched_colony(source, colony, system, site):
    return (colony and system and colony.get("systemId") == source["SystemID"]
            and colony.get("colonyId") == source["PopulationID"]
            and any(same_name(colony.get(key), site) for key in ("name", "bodyName")))


class EventPeople:
    def __init__(self, db, supports, game_id, race_id, date_for, snapshot_date):
        self.db = db
        self.supports = supports
        self.game_id = game_id
        self.race_id = race_id
        self.date_for = date_for
        self.snapshot_date = snapshot_date
        self.assignment_rows = None
        self.tech_records = {}
        self.research_assignments = {}
        self.installations = {}

    def enrich(self, kind, source, details, colony, system):
        method = {
            "research": self.research, "retirement": self.commander,
            "commander-health": self.commander, "ship-construction": self.ship,
            "production": self.production,
        }.get(kind)
        message = source["MessageText"]
        if method is None or not isinstance(message, str) or len(message) > 800:
            return details
        result = details.copy()
        if "recordDetails" in result:
            result["recordDetails"] = list(result["recordDetails"])
        method(kind, source, result, colony, system, message.strip())
        return result

    def current_facts(self, details, time, *facts):
        event_date = self.date_for(time)
        if not facts or not self.snapshot_date or not event_date or event_date > self.snapshot_date:
            return
        current = details.get("currentContext") or {}
        rows = current.get("facts", []) if current.get("gameDate") == self.snapshot_date else []
        by_label = {row["label"]: row for row in [*facts, *rows]}
        details["currentContext"] = {"gameDate": self.snapshot_date, "facts": list(by_label.values())}

    def research(self, _kind, source, details, colony, system, _message):
        project = short_text(details.get("researchProject"))
        if not project:
            return
        if project not in self.tech_records:
            self.tech_records[project] = self.tech_definition(project)
        for row in self.tech_records[project]:
            field = {
                "Research field in the technology catalogue": "researchField",
                "Project description in the technology catalogue": "researchPurpose",
            }.get(row["label"])
            if field:
                details[field] = row["value"]
        leads = [short_text(item.get("name")) for item in details.get("participants", ()) if item.get("role") == "Science team lead"]
        current = []
        if len(leads) == 1 and leads[0]:
            details["researchLead"] = leads[0]
            if matched_colony(source, colony, system, details.get("reportedLocation")):
                key = (leads[0], source["PopulationID"], source["Time"])
                if key not in self.research_assignments:
                    self.research_assignments[key] = self.current_research(*key)
                current = self.research_assignments[key]
        self.current_facts(details, source["Time"], *self.tech_records[project], *current)

    def current_research(self, name, population, event_time):
        if not (nonnegative(event_time) and self.supports("FCT_Commander", "GameID RaceID Name CommanderType CommandType CommandID PopLocationID ResSpecID CareerStart")
                and self.supports("FCT_ResearchProject", "GameID RaceID ProjectID PopulationID TechID ResSpecID")
                and self.supports("FCT_TechSystem", "TechSystemID GameID RaceID Name")):
            return []
        # Current projects corroborate both the command identifier and scientist's recorded site and field.
        people = self.db.execute(
            """SELECT CareerStart, CommanderType, CommandType, CommandID, PopLocationID, ResSpecID
                 FROM FCT_Commander WHERE GameID = ? AND RaceID = ? AND Name = ? COLLATE NOCASE LIMIT 2""",
            (self.game_id, self.race_id, name),
        ).fetchall()
        if len(people) != 1:
            return []
        person = people[0]
        if (person["CommanderType"] != 3 or person["CommandType"] != 7 or person["PopLocationID"] != population
                or not nonnegative(person["CareerStart"]) or person["CareerStart"] > event_time):
            return []
        rows = self.db.execute(
            """SELECT t.Name FROM FCT_ResearchProject p JOIN FCT_TechSystem t ON t.TechSystemID = p.TechID
               WHERE p.GameID = ? AND p.RaceID = ? AND p.ProjectID = ? AND p.PopulationID = ? AND p.ResSpecID = ?
                 AND t.GameID IN (0, p.GameID) AND t.RaceID IN (0, p.RaceID) LIMIT 2""",
            (self.game_id, self.race_id, person["CommandID"], population, person["ResSpecID"]),
        ).fetchall()
        subject = short_text(rows[0]["Name"]) if len(rows) == 1 else ""
        return [fact(f"{name}'s research assignment at latest archive sync", subject)] if subject else []

    def tech_definition(self, project):
        if not (self.supports("FCT_TechSystem", "TechSystemID Name GameID RaceID TechTypeID TechDescription DevelopCost")
                and self.supports("FCT_RaceTech", "TechID GameID RaceID")):
            return []
        fields = (self.supports("DIM_TechType", "TechTypeID FieldID")
                  and self.supports("DIM_ResearchField", "ResearchFieldID FieldName"))
        field = "rf.FieldName" if fields else "NULL"
        join = ("LEFT JOIN DIM_TechType tt ON tt.TechTypeID = t.TechTypeID "
                "LEFT JOIN DIM_ResearchField rf ON rf.ResearchFieldID = tt.FieldID") if fields else ""
        rows = self.db.execute(
            f"""SELECT t.TechDescription, t.DevelopCost, {field} AS FieldName
                 FROM FCT_TechSystem t {join}
                 WHERE t.Name = ? COLLATE NOCASE AND t.GameID IN (0, ?) AND t.RaceID IN (0, ?)
                   AND EXISTS (SELECT 1 FROM FCT_RaceTech rt WHERE rt.TechID = t.TechSystemID
                               AND rt.GameID = ? AND rt.RaceID = ?) LIMIT 2""",
            (project, self.game_id, self.race_id, self.game_id, self.race_id),
        ).fetchall()
        if len(rows) != 1:
            return []
        row = rows[0]
        output = []
        if field_name := short_text(row["FieldName"]):
            output.append(fact("Research field in the technology catalogue", field_name))
        if description := short_text(row["TechDescription"], 420):
            output.append(fact("Project description in the technology catalogue", description))
        if nonnegative(row["DevelopCost"]) and row["DevelopCost"]:
            output.append(fact("Nominal development cost in the technology catalogue", f"{row['DevelopCost']:,.8g}"))
        return output

    def commander(self, kind, source, details, _colony, _system, message):
        if kind == "retirement":
            match = RETIREMENT.fullmatch(message)
            if not match:
                return
            name, age, assignment = match.groups()
            name, age = short_text(name), int(age)
            details["commanderName"] = name
            details["ageYears"] = age
            role, assignment_label = "Retiree", "Assignment at retirement"
        else:
            name = short_text(details.get("commanderName"))
            if not name or not details.get("healthObservation"):
                return
            match = HEALTH_ASSIGNMENT.search(message)
            label, assignment = match.groups() if match else ("", None)
            role = "Person named in the health record"
            assignment_label = label.capitalize() if label.casefold().startswith("assignment prior") else "Assignment recorded in the health entry"
        details["participants"] = [{"role": role, "name": name}]
        assignment = short_text(assignment, 200).rstrip(".")
        if not assignment or assignment.casefold() in {"none", "unknown", "not recorded", "n/a"}:
            return
        target = assignment[5:] if assignment.casefold().startswith("c.o. ") else ""
        display = f"Commanding officer of {target}" if target else assignment
        details["assignmentAtEvent"] = display
        details["personnelAssignmentStatus"] = "unassigned" if assignment.casefold() == "unassigned" else "assigned"
        details.setdefault("recordDetails", []).append(fact(assignment_label, display))
        details.setdefault("logText", message)
        if target:
            related = self.previous_command(name, target, source["Time"])
            if related:
                details["relatedRecords"] = [related, *details.get("relatedRecords", [])]

    def previous_command(self, name, target, event_time):
        if not nonnegative(event_time):
            return None
        if self.assignment_rows is None:
            self.assignment_rows = defaultdict(set)
            if self.supports("FCT_GameLog", "GameID RaceID SystemID SMOnly EventType Time MessageText") and self.supports("DIM_EventType", "EventTypeID Description"):
                rows = self.db.execute(
                    """SELECT l.Time, l.MessageText FROM FCT_GameLog l JOIN DIM_EventType d ON d.EventTypeID = l.EventType
                       WHERE l.GameID = ? AND l.RaceID = ? AND l.SMOnly = 0 AND COALESCE(l.SystemID, 0) = 0
                         AND l.EventType = 129 AND d.Description = 'Command Assignment' COLLATE NOCASE""",
                    (self.game_id, self.race_id),
                )
                for row in rows:
                    if not nonnegative(row["Time"]) or not isinstance(row["MessageText"], str) or len(row["MessageText"]) > 360:
                        continue
                    match = COMMAND_ASSIGNMENT.fullmatch(row["MessageText"].strip())
                    if match:
                        person, unit = map(readable, match.groups())
                        self.assignment_rows[person.casefold(), unit.casefold()].add(row["Time"])
        times = self.assignment_rows.get((name.casefold(), target.casefold()), ())
        earlier = max((time for time in times if time < event_time), default=None)
        if earlier is None or not (day := self.date_for(earlier)):
            return None
        return {
            "title": "Earlier command assignment", "gameDate": day,
            "summary": f"The player log recorded {name} taking command of {target}.",
            "provenance": "same-player-log-subject",
        }

    def add_site(self, source, details, colony, system, site):
        if not matched_colony(source, colony, system, site):
            return False
        details["locationLabel"] = location_label(colony.get("bodyName") or site, system["name"])
        return True

    def production(self, _kind, source, details, colony, system, message):
        match = PRODUCTION.fullmatch(message)
        if not match:
            return
        product, site = map(short_text, match.groups())
        if not same_name(product, details.get("productionItem")):
            return
        details.setdefault("recordDetails", []).append(fact("Production completed", product))
        if not self.add_site(source, details, colony, system, site):
            return
        details.setdefault("logText", message)
        population = source["PopulationID"]
        key = (population, product)
        if key not in self.installations:
            self.installations[key] = self.installed_amount(population, product)
        amount = self.installations[key]
        if amount is not None:
            self.current_facts(details, source["Time"], fact("Installed at the recorded colony", f"{amount:,.8g} {product}"))

    def installed_amount(self, population, product):
        if not (self.supports("FCT_PopulationInstallations", "GameID PopID PlanetaryInstallationID Amount")
                and self.supports("DIM_PlanetaryInstallation", "PlanetaryInstallationID Name")
                and self.supports("FCT_Population", "GameID RaceID PopulationID")):
            return None
        rows = self.db.execute(
            """SELECT i.Amount FROM FCT_PopulationInstallations i
                 JOIN DIM_PlanetaryInstallation d ON d.PlanetaryInstallationID = i.PlanetaryInstallationID
                 WHERE i.GameID = ? AND i.PopID = ? AND d.Name = ? COLLATE NOCASE
                   AND EXISTS (SELECT 1 FROM FCT_Population p WHERE p.GameID = i.GameID
                               AND p.PopulationID = i.PopID AND p.RaceID = ?) LIMIT 2""",
            (self.game_id, population, product, self.race_id),
        ).fetchall()
        return rows[0]["Amount"] if len(rows) == 1 and nonnegative(rows[0]["Amount"]) else None

    def ship(self, _kind, source, details, colony, system, message):
        match = SHIP_BUILD.fullmatch(message)
        if not match:
            return
        name, design, site, assignment = map(short_text, match.groups())
        if not same_name(name, details.get("shipName")) or not same_name(design, details.get("shipClass")):
            return
        details["participants"] = [{"role": "Vessel", "name": name}]
        details.setdefault("recordDetails", []).append(fact("Class at construction", design))
        if assignment:
            details["recordDetails"].append(fact("Assignment recorded at construction", assignment))
        if self.add_site(source, details, colony, system, site):
            details.setdefault("logText", message)
        latest = self.ship_register(name, design, source["Time"])
        self.current_facts(details, source["Time"], *latest)

    def ship_register(self, name, design, time):
        if not (nonnegative(time) and self.supports("FCT_Ship", "GameID RaceID ShipName ShipClassID Constructed HullNumber FleetID")
                and self.supports("FCT_ShipClass", "GameID RaceID ShipClassID ClassName")):
            return []
        fleet = self.supports("FCT_Fleet", "GameID RaceID FleetID FleetName")
        selected = "f.FleetName" if fleet else "NULL"
        join = "LEFT JOIN FCT_Fleet f ON f.GameID = v.GameID AND f.RaceID = v.RaceID AND f.FleetID = v.FleetID" if fleet else ""
        rows = self.db.execute(
            f"""SELECT v.HullNumber, {selected} AS FleetName FROM FCT_Ship v
                 JOIN FCT_ShipClass c ON c.GameID = v.GameID AND c.RaceID = v.RaceID AND c.ShipClassID = v.ShipClassID
                 {join} WHERE v.GameID = ? AND v.RaceID = ? AND v.ShipName = ? COLLATE NOCASE
                     AND c.ClassName = ? COLLATE NOCASE AND v.Constructed = ? LIMIT 2""",
            (self.game_id, self.race_id, name, design, time),
        ).fetchall()
        if len(rows) != 1:
            return []
        row = rows[0]
        result = []
        if nonnegative(row["HullNumber"]) and row["HullNumber"] and int(row["HullNumber"]) == row["HullNumber"]:
            result.append(fact("Hull number in the vessel register", f"{int(row['HullNumber']):,}"))
        if fleet_name := short_text(row["FleetName"]):
            result.append(fact("Fleet at latest archive sync", fleet_name))
        return result
