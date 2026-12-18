"""Import the selected observer's intelligence, never an omniscient race list.

Rows in the Alien* tables are the observer's evidence. Physical IDs may be
reused in other campaigns and across contact types. Never follow them to the
live ships, designs, fleets, facilities or hidden systems of another player.
"""

from collections import Counter, defaultdict
from hashlib import sha256
import re

from source import clean_text, finite_number, game_day
from xeno_assessment import activity


SPECIAL = {1: "precursor", 2: "swarm", 3: "invader", 4: "rakhas", 5: "raider", 6: "ancient"}
STARTS = {0: "major", 2: "industrial", 3: "preindustrial", 4: "minor"}
CONTACT = {0: "Hostile", 1: "Neutral", 2: "Friendly", 3: "Allied", 4: "Civilian", 5: "None", 6: "Combat"}
COMM = {0: "None", 1: "Attempting translation", 2: "Established", 3: "Impossible"}
PROTECTION = {0: "No protection", 1: "Suggest departure", 2: "Request departure",
              3: "Request urgent departure", 4: "Demand departure", 5: "Demand departure with threat"}
GRANTS = {"TradeTreaty": "Trade", "TechTreaty": "Research", "GeoTreaty": "Geological data",
          "GravTreaty": "Gravitational data"}
GASES = {10: "Oxygen", 3: "Methane", 4: "Ammonia", 15: "Sulphur dioxide"}
COLONY_TIERS = {
    100: {"PopulationAmount": "Population (millions)", "Installations": "Installations"},
    200: {"Factories": "Factories", "Mines": "Mines", "Spaceport": "Spaceport", "CargoStation": "Cargo station"},
    300: {"Refineries": "Refineries", "MaintenanceFacilities": "Maintenance facilities",
          "RefuellingStation": "Refuelling station", "OrdnanceTransfer": "Ordnance transfer"},
    500: {"ResearchFacilities": "Research facilities", "GFTF": "Ground force construction complexes",
          "NavalHeadquarters": "Naval headquarters", "SectorCommand": "Sector command"},
}
PRESENCE = {"Spaceport", "CargoStation", "RefuellingStation", "OrdnanceTransfer", "NavalHeadquarters", "SectorCommand"}
COLONY_SERIES = {"PopulationAmount": "population", "Installations": "installations", "Factories": "factories",
                 "Mines": "mines", "ResearchFacilities": "research", "Spaceport": "spaceport"}


def _id(value):
    return type(value) is int and value > 0


def _number(value):
    if finite_number(value) is not None:
        return f"{value:,.4f}".rstrip("0").rstrip(".")


def _measurement(value):
    if finite_number(value) is not None and value >= 0:
        return value


def _located(x, y):
    return finite_number(x) is not None and finite_number(y) is not None and (x != 0 or y != 0)


def _file(value):
    name = clean_text(value)
    if re.fullmatch(r"[^\\/:*?\"<>|\x00-\x1f]{1,180}\.(?:png|bmp|jpeg|jpg|webp)", name, re.I):
        return name


def _entry(key, name, classification):
    item = {"id": key, "kind": key.partition(":")[0], "name": name, "classification": classification,
            "sections": [], "links": [], "timeline": []}
    if item["kind"] == "race":
        item["classCards"] = []
        # Internal observation keys allow cross-Sync comparisons. Only the
        # derived encounter summary belongs in the dossier or report.
        item["observations"] = {k: [] for k in ("ships", "classes", "colonies", "events", "tracks", "technologies")}
        item["observations"]["tracksAvailable"] = False
    return item


def _fact(entry, title, label, value, status="Observed", **place):
    if not value:
        return
    section = next((s for s in entry["sections"] if s["title"] == title), None)
    if section is None:
        section = {"title": title, "rows": []}
        entry["sections"].append(section)
    section["rows"].append({"label": label, "value": value, "status": status, **place})


def _event(entry, date, text):
    if date and text:
        entry["timeline"].append({"date": date, "text": text})


def _readings(row, fields):
    """A zero in a class capability field usually means it has not been observed."""
    for field, label in fields:
        if (_measurement(row[field]) or 0) > 0:
            yield label, _number(row[field])


def _classified(name, contact, race):
    # A first detection can already point to an internally named spoiler.
    # Only use that type after identification or an explicit revealed name.
    special = race.get("SpecialNPRID")
    if special in SPECIAL:
        alias = re.sub(r"\s*#\s*\d+$", "", name).casefold()
        titles = {1: ("precursors", "precusors"), 2: ("star swarm", "swarm"), 3: ("invaders",),
                  4: ("rakhas",), 5: ("eldar", "aether raiders"), 6: ("ancients",)}
        if alias in titles[special]:
            return SPECIAL[special]
    if not name or re.search(r"\bAliens\s*#\s*\d+\b", name, re.I):
        return "unknown"
    if contact["CommStatus"] != 2 or contact["PortraitShown"] != 1:
        return "unknown"
    if special in SPECIAL:
        return SPECIAL[special]
    if special not in (0, None):
        return "other"
    if race.get("NPR") == 0:
        return "player"
    if race.get("NPR") == 1:
        return STARTS.get(race.get("RaceStartingLevel"), "npr")
    return "unknown"


class _Observer:
    def __init__(self, reader, campaign):
        self.reader = reader
        self.campaign = campaign
        self.game = campaign["gameId"]
        self.view = campaign["identity"]["raceId"]
        self.now = finite_number(campaign.get("gameTime"))
        self.systems = {int(k): v["name"] for k, v in campaign.get("systems", {}).items()}
        self.entries = {}
        self.contacts = {}
        self.known = {}
        self.special = {}
        self.last = {}
        self.positions = None
        self.current_sites = {}
        self.native = set()

    def _at_body(self, sid, x, y):
        """Match a current observation to exactly one surveyed body at the same location."""
        if not _located(x, y):
            return None
        if self.positions is None:
            self.positions = {}
            for body in self.campaign.get("bodies", {}).values():
                key = (body["systemId"], body.get("xKm"), body.get("yKm"))
                # An overlapping body makes the position ambiguous even if
                # only one of them has been surveyed. Never use a nearest match.
                if key in self.positions or body.get("surveyed") is not True:
                    self.positions[key] = None
                else:
                    self.positions[key] = body["bodyId"]
        return self.positions.get((sid, x, y))

    def _rows(self, table, observer, keys, fields="", *, condition="1", args=()):
        """All identifiers here come from literals in this module."""
        required = f"GameID {observer} {keys}"
        if not self.reader.supports(table, required):
            return
        select = ", ".join("x." + k for k in keys.split())
        if fields:
            select += ", " + self.reader.optional_columns(table, "x", fields)
        where = "x.GameID = ?"
        values = (self.game,)
        if observer:
            where += f" AND x.{observer} = ?"
            values += (self.view,)
        for row in self.reader.db.execute(f"SELECT {select} FROM {table} x WHERE {where} AND ({condition})",
                                          values + args):
            yield dict(row)

    def _day(self, seconds):
        if finite_number(seconds) is not None and (self.now is None or seconds <= self.now):
            return game_day(self.campaign.get("startYear"), seconds)

    def _sighting(self, rid, seconds):
        if self._day(seconds) and seconds > self.last.get(rid, -1):
            self.last[rid] = seconds

    def _races(self):
        fields = ("AlienRaceName Abbrev AlienRaceColour FirstDetected ContactStatus CommStatus CommEstablished "
                  "CommModifier DiplomaticPoints AlienRaceIntelligencePoints PortraitShown " + " ".join(GRANTS))
        by_race = {r["AlienRaceID"]: r for r in self._rows("FCT_AlienRace", "ViewRaceID", "AlienRaceID", fields)
                   if _id(r["AlienRaceID"]) and r["AlienRaceID"] != self.view}
        if not by_race:
            return
        # The reciprocal record exposes grants to us, not their private intelligence or rating.
        incoming = {r["ViewRaceID"]: r for r in self._rows("FCT_AlienRace", "AlienRaceID", "ViewRaceID",
                                                          "ContactStatus " + " ".join(GRANTS))}
        metadata = {r["RaceID"]: r for r in self._rows(
            "FCT_Race", "", "RaceID", "NPR SpecialNPRID RaceStartingLevel FlagPic",
            condition="x.RaceID IN (SELECT a.AlienRaceID FROM FCT_AlienRace a WHERE a.GameID=? "
                      "AND a.ViewRaceID=?)", args=(self.game, self.view))}
        self.contacts = by_race
        for rid, contact in sorted(by_race.items()):
            name = clean_text(contact["AlienRaceName"])
            meta = metadata.get(rid, {})
            self.special[rid] = meta.get("SpecialNPRID")
            entry = _entry(f"race:{rid}", name or "Unidentified contact", _classified(name, contact, meta))
            self.entries[entry["id"]] = self.known[rid] = entry
            if flag := _file(meta.get("FlagPic")):
                entry["flagFile"] = flag
            title = "Identity and contact"
            first = self._day(contact["FirstDetected"])
            _fact(entry, title, "Abbreviation", clean_text(contact["Abbrev"]))
            colour = contact["AlienRaceColour"]
            if type(colour) is int and colour != 0:
                _fact(entry, title, "Contact colour", f"#{colour & 0xffffff:06X}")
            _fact(entry, title, "First detection", first)
            _event(entry, first, "First detection recorded by Aurora.")
            _fact(entry, title, "Communication", COMM.get(contact["CommStatus"]))
            if contact["CommStatus"] == 2 and (finite_number(contact["CommEstablished"]) or 0) > 0:
                date = self._day(contact["CommEstablished"])
                _fact(entry, title, "Communication established", date)
                _event(entry, date, "Communication established.")
            elif contact["CommStatus"] == 1:
                _fact(entry, title, "Translation modifier", _number(contact["CommModifier"]))
            _fact(entry, title, "Race intelligence points", _number(contact["AlienRaceIntelligencePoints"]))
            _fact(entry, "Diplomacy", "Our stance", CONTACT.get(contact["ContactStatus"]))
            _fact(entry, "Diplomacy", "Our diplomatic rating", _number(contact["DiplomaticPoints"]))
            reverse = incoming.get(rid, {})
            if reverse.get("ContactStatus") in (2, 3):
                _fact(entry, "Diplomacy", "Cooperation they offer", CONTACT[reverse["ContactStatus"]])
            for key, label in GRANTS.items():
                grants = {0: "None", 1: "Granted"}
                if contact[key] in grants or reverse.get(key) in grants:
                    rights = f"We grant: {grants.get(contact[key], 'Unknown')} · They grant: {grants.get(reverse.get(key), 'Unknown')}"
                    _fact(entry, "Treaty rights", label, rights)

    def _territory(self):
        systems = defaultdict(lambda: defaultdict(list))
        for r in self._rows("FCT_AlienSystem", "DetectRaceID", "AlienRaceID SystemID"):
            systems[r["AlienRaceID"]][r["SystemID"]].append("Recorded presence")
        for r in self._rows("FCT_RaceSysSurvey", "RaceID", "ControlRaceID SystemID"):
            systems[r["ControlRaceID"]][r["SystemID"]].append("Recorded control")
        for r in self._rows("FCT_AlienRaceSystemStatus", "ViewingRaceID", "AlienRaceID SystemID ProtectionStatusID"):
            if r["ProtectionStatusID"] in PROTECTION:
                systems[r["AlienRaceID"]][r["SystemID"]].append("Our policy: " + PROTECTION[r["ProtectionStatusID"]])
        for rid, places in systems.items():
            if rid in self.known:
                for sid in sorted(self.systems.keys() & places.keys()):
                    _fact(self.known[rid], "Recorded systems", self.systems[sid],
                          " · ".join(dict.fromkeys(places[sid])), systemId=sid)

    def _colonies(self):
        # Only use the physical population as a location key for a known colony.
        # All quantities come from intelligence, never from actual installations.
        positions = {}
        if self.reader.supports("FCT_AlienPopulation", "GameID ViewingRaceID AlienRaceID PopulationID"):
            for r in self._rows("FCT_Population", "", "PopulationID SystemID SystemBodyID",
                                condition="x.PopulationID IN (SELECT a.PopulationID FROM FCT_AlienPopulation a "
                                          "WHERE a.GameID=? AND a.ViewingRaceID=?)", args=(self.game, self.view)):
                body = self.campaign.get("bodies", {}).get(str(r["SystemBodyID"]))
                if body and body["systemId"] == r["SystemID"] and r["SystemID"] in self.systems:
                    positions[r["PopulationID"]] = body
        fields = "PopulationName AlienPopulationIntelligencePoints MaxIntelligence " + " ".join(
            k for names in COLONY_TIERS.values() for k in names)
        for r in self._rows("FCT_AlienPopulation", "ViewingRaceID", "AlienRaceID PopulationID", fields):
            entry = self.known.get(r["AlienRaceID"])
            if not entry:
                continue
            body = positions.get(r["PopulationID"])
            place = {}
            name = clean_text(r["PopulationName"]) or "Observed colony"
            if body:
                place = {"systemId": body["systemId"], "bodyId": body["bodyId"]}
                name += f" · {body['name']}, {self.systems[body['systemId']]}"
            current = finite_number(r["AlienPopulationIntelligencePoints"])
            peak = finite_number(r["MaxIntelligence"])
            if _id(r["PopulationID"]):
                observed = {"id": r["PopulationID"], "name": clean_text(r["PopulationName"]) or "Observed colony"}
                if body:
                    observed["systemId"] = body["systemId"]
                    if body.get("surveyed") is True:
                        observed["bodyId"] = body["bodyId"]
                # Historical peak intelligence is still displayed below but
                # must never supply a current population or production sample.
                for threshold, labels in COLONY_TIERS.items():
                    if (current or 0) <= threshold:
                        continue
                    for field in labels:
                        if field not in COLONY_SERIES:
                            continue
                        value = _measurement(r[field])
                        if field == "Spaceport":
                            value = {0: False, 1: True}.get(value)
                        if value is not None:
                            observed[COLONY_SERIES[field]] = value
                entry["observations"]["colonies"].append(observed)
            _fact(entry, "Observed colonies", name,
                  f"Intelligence: {_number(current) or 'unknown'} · Peak: {_number(peak) or 'unknown'}", **place)
            if max(current or 0, peak or 0) <= 100:
                _fact(entry, "Observed colonies", name, "Population and facilities unknown", "Unknown", **place)
            for threshold, labels in COLONY_TIERS.items():
                if max(current or 0, peak or 0) <= threshold:
                    continue
                values = []
                for key, label in labels.items():
                    value = {0: "No", 1: "Yes"}.get(r[key]) if key in PRESENCE else _number(r[key])
                    if value is not None:
                        values.append(f"{label}: {value}")
                _fact(entry, "Observed colonies", name, " · ".join(values),
                      "Observed" if (current or 0) > threshold else "Outdated", **place)

    def _settlements(self):
        # No new foreign polity is inferred merely because our own colony is remote.
        # Match a lost colony only to a visible, unambiguous rediscovery log.
        residents = defaultdict(list)
        local = self.campaign.get("colonyRecords", {})
        for row in self._rows("FCT_Population", "RaceID", "PopulationID SpeciesID Population",
                              "Capital GenModSpeciesID"):
            if (finite_number(row["Population"]) or 0) > 0:
                if row["Capital"] == 1 and _id(row["SpeciesID"]):
                    self.native.add(row["SpeciesID"])
                if _id(row["GenModSpeciesID"]):
                    self.native.add(row["GenModSpeciesID"])
            colony = local.get(str(row["PopulationID"]))
            sid = row["SpeciesID"]
            if colony and _id(sid) and (finite_number(row["Population"]) or 0) > 0:
                residents[sid].append((colony, row["Capital"] == 1))
        for event in self.campaign.get("events", {}).values():
            text = clean_text(event.get("summary"))
            if not (re.search(r"\blost colon(?:y|ies)\b", text, re.I)
                    and re.search(r"\b(?:(?:re)?discover\w*|found|reunited)\b", text, re.I)):
                continue
            matches = [(sid, colony) for sid, pops in residents.items() for colony, _ in pops
                       if colony["systemId"] == event.get("systemId") and any(
                           value and re.search(rf"(?<!\w){re.escape(value)}(?!\w)", text, re.I)
                           for value in (colony["name"], colony["bodyName"]))]
            if len(matches) != 1:
                continue
            sid, colony = matches[0]
            key = f"race:lost-{colony['colonyId']}"
            entry = self.entries.setdefault(key, _entry(key, colony["name"], "lost-colony"))
            entry["links"] = [f"species:{sid}"]
            _fact(entry, "Settlement history", colony["bodyName"], "Rejoined our civilisation",
                  systemId=colony["systemId"], bodyId=colony["bodyId"])
            _event(entry, event.get("gameDate"), text)
        return residents

    def _species(self):
        own = self._settlements()
        for race in self._rows("FCT_Race", "RaceID", "RaceID", "PrimarySpeciesID SpeciesID"):
            primary = race["PrimarySpeciesID"] or race["SpeciesID"]
            if _id(primary):
                self.native.add(primary)
        self.campaign["xenoOwnSpecies"] = sorted(f"species:{sid}" for sid in self.native)
        states = {r["SpeciesID"]: r["Status"] for r in self._rows(
            "FCT_KnownSpecies", "ViewRaceID", "SpeciesID Status") if r["Status"] in (0, 1, 2)}
        links = defaultdict(set)
        for r in self._rows("FCT_AlienRaceSpecies", "DetectRaceID", "AlienRaceID SpeciesID"):
            if r["AlienRaceID"] in self.known and _id(r["SpeciesID"]):
                links[r["SpeciesID"]].add(r["AlienRaceID"])
        visible = set(states) | set(own)
        if not visible and not links:
            return
        fields = ("SpeciesName RacePic DerivedSpeciesID BreatheID Gravity GravDev Temperature TempDev "
                  "PressMax Oxygen OxyDev SpecialNPRID")
        data, portraits = {}, defaultdict(set)
        for row in self._rows("FCT_Species", "", "SpeciesID", fields):
            sid = row["SpeciesID"]
            if not _id(sid):
                continue
            # Portrait and species knowledge are independent grants. An explicit
            # association alone reveals neither a species name nor its physiology.
            if sid in links and (filename := _file(row["RacePic"])):
                for rid in links[sid]:
                    if self.contacts[rid]["PortraitShown"] == 1:
                        portraits[rid].add(filename)
            if sid in visible:
                data[sid] = row
        for rid, options in portraits.items():
            # Do not promote an arbitrary associated species to primary.
            if len(options) == 1:
                self.known[rid]["portraitFile"] = next(iter(options))
        # Resident is not a synonym for native. Walk only visible, inhabited
        # lineages. An independent foreign association needs stronger evidence
        # (a capital or our genetic modification programme) to be hidden.
        families = defaultdict(set)
        for sid in own.keys() & data.keys():
            parent = data[sid]["DerivedSpeciesID"]
            if _id(parent) and parent in own and sid not in links:
                families[parent].add(sid)
        pending = list(self.native)
        while pending:
            children = families[pending.pop()] - self.native
            self.native.update(children)
            pending.extend(children)
        self.campaign["xenoOwnSpecies"] = sorted(f"species:{sid}" for sid in self.native)
        # Keep source evidence for shared species, lost colonies and lineage.
        # The register filters our own species, including previously retired rows.
        required = {r["DerivedSpeciesID"] for r in data.values() if r["SpeciesID"] in own or states.get(r["SpeciesID"])}
        for sid, row in sorted(data.items()):
            key = f"species:{sid}"
            if (any(capital for _, capital in own.get(sid, ())) and sid not in required and sid not in links
                    and not any(key in e["links"] for e in self.entries.values())):
                continue
            status = states.get(sid)
            biology = sid in own or status in (1, 2)
            parent = row["DerivedSpeciesID"] if biology else None
            derived = parent in data and parent != sid
            name = clean_text(row["SpeciesName"]) or "Unidentified species"
            entry = _entry(key, name, "derived" if derived else "species")
            self.entries[key] = entry
            if derived:
                entry["links"].append(f"species:{parent}")
                _fact(entry, "Species", "Derived from", clean_text(data[parent]["SpeciesName"]))
            knowledge = "Resident" if sid in own else {0: "Discovered", 1: "Autopsied", 2: "Biology known"}[status]
            _fact(entry, "Species", "Knowledge", knowledge, "Confirmed")
            image = _file(row["RacePic"])
            if image and (sid in own or any(self.contacts[rid]["PortraitShown"] == 1 for rid in links[sid])):
                entry["portraitFile"] = image
            for rid in sorted(links[sid]):
                polity = self.known[rid]
                polity["links"].append(key)
                # An empire can include conquered species. Corroborate its own
                # classification before treating a revealed species as diagnostic.
                if (self.contacts[rid]["PortraitShown"] == 1 and row["SpecialNPRID"] in SPECIAL
                        and self.special[rid] == row["SpecialNPRID"] and polity["classification"] == "unknown"):
                    polity["classification"] = SPECIAL[row["SpecialNPRID"]]
            for colony, _ in own.get(sid, ()):
                _fact(entry, "Settlement history", colony["name"],
                      f"{_number(colony['population'])} million residents in our civilisation",
                      systemId=colony["systemId"], bodyId=colony["bodyId"])
            if not biology:
                _fact(entry, "Biology", "Environmental tolerances", "Unknown", "Unknown")
                continue
            _fact(entry, "Biology", "Breathing gas", GASES.get(row["BreatheID"]), "Confirmed")
            for label, ideal, deviation, unit, offset in (
                ("Gravity", "Gravity", "GravDev", "G", 0), ("Temperature", "Temperature", "TempDev", "°C", 273.15),
                ("Breathing gas partial pressure", "Oxygen", "OxyDev", "atm", 0),
            ):
                centre, width = finite_number(row[ideal]), finite_number(row[deviation])
                if centre is not None and width is not None and width >= 0:
                    low, high = _number(centre - offset - width), _number(centre - offset + width)
                    if low and high:
                        _fact(entry, "Biology", label, f"{low} to {high} {unit}", "Confirmed")
            if pressure := _number(row["PressMax"]):
                _fact(entry, "Biology", "Maximum atmospheric pressure", f"{pressure} atm", "Confirmed")
        for entry in self.entries.values():
            entry["links"] = [key for key in entry["links"] if key in self.entries]

    def _class_cards(self, kind, table, id_field, name_field, fields):
        """Only the observer's class ID can link a hull or equipment to its card."""
        records = [row for row in self._rows(table, "ViewRaceID", "AlienRaceID",
                                             f"{id_field} {name_field} {fields}")
                   if row["AlienRaceID"] in self.known]
        ids = Counter((r["AlienRaceID"], r[id_field]) for r in records)
        occurrences = Counter()
        for row in records:
            rid, cid = row["AlienRaceID"], row[id_field]
            parent = self.known[rid]
            name = clean_text(row[name_field]) or ("Ground class" if kind == "ground-class" else "Unidentified class")
            if _id(cid) and ids[rid, cid] == 1:
                token = str(cid)
            else:
                # Old schemas may lack an observed class ID. Keep the designation stable
                # across changes to combat counters and separate repeated names.
                cid = None
                token = "name-" + sha256(name.casefold().encode("utf8")).hexdigest()[:16]
                occurrences[rid, token] += 1
                if occurrences[rid, token] > 1:
                    token += f"-{occurrences[rid, token]}"
            card = {"id": f"{kind}:{rid}:{token}", "kind": kind, "name": name,
                    "parentId": parent["id"], "sections": [], "timeline": []}
            parent["classCards"].append(card)
            yield row, rid, cid, card

    def _ship_classes(self):
        classes = {}
        readings = (("ArmourStrength", "Maximum armour penetration"), ("ShieldStrength", "Shield strength"),
                    ("ShieldRecharge", "Shield recharge"), ("AverageDamage", "Average recorded damage"),
                    ("ActiveJammerStrength", "Active sensor jammer"), ("FireControlJammerStrength", "Fire control jammer"),
                    ("MissileJammerStrength", "Missile jammer"), ("MaxEnergyPDShots", "Peak energy point defence shots"),
                    ("TotalEnergyPDShots", "Total energy point defence shots"),
                    ("TotalEnergyPDHits", "Total energy point defence hits"))
        fields = ("FirstDetected MaxSpeed ShipCount TCS EngineType DiplomaticShip Notes Summary "
                  "ThermalSignature JumpDistance ObservedMissileDefence " + " ".join(k for k, _ in readings))
        for row, rid, cid, card in self._class_cards("ship-class", "FCT_AlienClass", "AlienClassID", "ClassName", fields):
            entry = self.known[rid]
            name = card["name"]
            signature = finite_number(row["TCS"]) or 0
            group = ("Light naval" if 0 < signature <= 20 else
                     {1: "Military", 2: "Commercial"}.get(row["EngineType"], "Unclassified"))
            if cid:
                classes[rid, cid] = (card, group, signature)
            details = [group]
            _fact(card, "Class profile", "Group", group)
            if row["DiplomaticShip"] == 1:
                details.append("Diplomatic")
                _fact(card, "Class profile", "Diplomatic", "Yes")
            if (finite_number(row["ShipCount"]) or 0) > 0:
                details.append(f"{_number(row['ShipCount'])} discovered")
                _fact(card, "Class profile", "Discovered hulls", _number(row["ShipCount"]))
            if signature > 0 and (tons := _number(signature * 50)):
                details.append(f"Observed signature {tons} t")
                _fact(card, "Class profile", "Observed signature", f"{tons} t")
            if (finite_number(row["MaxSpeed"]) or 0) > 0:
                details.append(f"Fastest observed {_number(row['MaxSpeed'])} km/s")
                _fact(card, "Class profile", "Fastest observed", f"{_number(row['MaxSpeed'])} km/s")
            for label, value in _readings(row, (("ThermalSignature", "Thermal signature"),
                                                ("JumpDistance", "Jump distance"))):
                _fact(card, "Class profile", label, value)
            if first := self._day(row["FirstDetected"]):
                details.append(f"First recorded {first}")
                _fact(card, "Class profile", "First recorded", first)
                _event(card, first, "Class first recorded")
            if cid and (first or row["FirstDetected"] is None):
                entry["observations"]["classes"].append({
                    "id": cid, "name": name, "group": group,
                    "tons": _measurement(signature * 50) or None,
                    "speed": _measurement(row["MaxSpeed"]) or None,
                    "diplomatic": row["DiplomaticShip"] == 1,
                })
            _fact(entry, "Observed classes", name, " · ".join(details), cardId=card["id"])
            for key in ("Notes", "Summary"):
                text = clean_text(row[key])
                if text and text.casefold() != "no class summary available":
                    _fact(entry, "Observed classes", f"{name} · {key}", text, cardId=card["id"])
                    _fact(card, "Class profile", key, text)
            for label, value in _readings(row, readings):
                _fact(card, "Combat observations", label, value)
            if row["ObservedMissileDefence"] == 1:
                _fact(card, "Combat observations", "Missile defence", "Observed in formation")
        return classes

    def _fleet(self):
        classes = self._ship_classes()
        # Tech, weapons and sensors store no observer or race on the link.
        # Reject shared keys even when the second observer is outside this archive.
        links = {}
        if classes:
            unique = {row[0] for row in self.reader.db.execute(
                """SELECT AlienClassID FROM FCT_AlienClass WHERE GameID=?
                   GROUP BY AlienClassID HAVING COUNT(*)=1 AND MAX(ViewRaceID)=?""", (self.game, self.view))}
            links = {cid: (rid, card) for (rid, cid), (card, _, _) in classes.items() if cid in unique}
        self._technologies(links)
        self._equipment(links)
        groups = defaultdict(lambda: defaultdict(int))
        signatures = defaultdict(lambda: defaultdict(int))
        damage = (("DamageTaken", "Total"), ("ShieldDamage", "Shield"), ("ArmourDamage", "Armour"),
                  ("PenetratingDamage", "Penetrating"))
        fields = ("AlienClassID Name LastSysID Speed FirstDetected LastContactTime Destroyed Salvaged LastX LastY "
                  + " ".join(k for k, _ in damage))
        seen = set()
        for row in self._rows("FCT_AlienShip", "ViewRaceID", "AlienRaceID ShipID", fields):
            rid, ship = row["AlienRaceID"], row["ShipID"]
            if rid not in self.known or not _id(ship) or (rid, ship) in seen:
                continue
            seen.add((rid, ship))
            entry = self.known[rid]
            card, group, signature = classes.get((rid, row["AlienClassID"]), (None, "Unclassified", 0))
            details = []
            if first := self._day(row["FirstDetected"]):
                details.append(f"First seen {first}")
            last = row["LastContactTime"]
            date = self._day(last)
            self._sighting(rid, last)
            current = date and last == self.now
            if row["Destroyed"] == 1:
                details.append("Destroyed and salvaged" if row["Salvaged"] == 1 else "Destroyed")
                status = "Confirmed"
                groups[rid]["Recorded destroyed"] += 1
            else:
                status = "Observed" if current else "Outdated"
                groups[rid][group] += 1
                if signature > 0:
                    signatures[rid][group] += signature * 50
                if current:
                    details.append("Current contact")
            if date and not current:
                details.append(f"Last seen {date}")
            place = {}
            if row["LastSysID"] in self.systems:
                place["systemId"] = row["LastSysID"]
                details.append(self.systems[row["LastSysID"]])
            if (finite_number(row["Speed"]) or 0) > 0:
                details.append(f"{_number(row['Speed'])} km/s")
            name = clean_text(row["Name"]) or "Unidentified vessel"
            valid_date = date and (row["FirstDetected"] is None or (first and row["FirstDetected"] <= last))
            if valid_date and place:
                observed = {
                    "id": ship, "name": name,
                    "classId": row["AlienClassID"] if card else None,
                    "systemId": place["systemId"], "first": row["FirstDetected"], "last": last,
                    "speed": _measurement(row["Speed"]) or None, "destroyed": row["Destroyed"] == 1,
                    "current": current and row["Destroyed"] != 1,
                }
                # A historical hull location cannot be compared with a body's
                # present position, since bodies may have moved.
                if observed["current"] and _located(row["LastX"], row["LastY"]):
                    bid = self._at_body(place["systemId"], row["LastX"], row["LastY"])
                    self.current_sites[rid, ship] = bid
                    if bid is not None:
                        observed["bodyId"] = bid
                entry["observations"]["ships"].append(observed)
            if card:
                _fact(card, "Known ships", name, " · ".join(details) or "Last sighting unknown", status, **place)
                _fact(card, "Recorded damage", name, " · ".join(f"{k}: {v}" for k, v in _readings(row, damage)))
                location = f" in {self.systems[place['systemId']]}" if place else ""
                if first and valid_date and row["FirstDetected"] == last:
                    _event(card, date, f"{name} seen{location}")
                else:
                    _event(card, first, f"{name} first seen")
                    if valid_date:
                        _event(card, date, f"{name} last seen{location}")
                details.insert(0, card["name"])
            _fact(entry, "Known ships", name, " · ".join(details) or "Last sighting unknown", status, **place)
        for card, _, _ in classes.values():
            card["timeline"].sort(key=lambda event: event["date"])
        for rid, counts in groups.items():
            _fact(self.known[rid], "Identity and contact", "Recorded hulls",
                  " · ".join(f"{k}: {v}" for k, v in sorted(counts.items())))
            if rid in signatures:
                _fact(self.known[rid], "Identity and contact", "Known signatures excluding confirmed losses",
                      " · ".join(f"{k}: {tons} t" for k, v in sorted(signatures[rid].items()) if (tons := _number(v))))

    def _technologies(self, classes):
        # The narrow observer->class->tech chain is the sole authority here.
        # TechSystem is a dictionary only, not a source of foreign tech levels.
        if not classes or not self.reader.supports("FCT_TechSystem", "GameID TechSystemID Name"):
            return
        if not self.reader.supports("FCT_AlienClassTech", "GameID AlienClassID TechID"):
            return
        acquired = defaultdict(lambda: defaultdict(set))
        for row in self.reader.db.execute(
            """SELECT DISTINCT t.AlienClassID, d.Name FROM FCT_AlienClassTech t
                 JOIN FCT_AlienClass a ON a.GameID=t.GameID AND a.AlienClassID=t.AlienClassID
                 JOIN FCT_TechSystem d ON d.TechSystemID=t.TechID AND d.GameID IN (0,t.GameID)
                WHERE t.GameID=? AND a.ViewRaceID=? AND t.TechID>0""", (self.game, self.view)
        ):
            cls = classes.get(row["AlienClassID"])
            if cls and (name := clean_text(row["Name"])):
                rid, card = cls
                acquired[rid][name].add(card["name"])
                _fact(card, "Known technology", name, "Observed in this class")
        for rid, names in acquired.items():
            for tech, sources in sorted(names.items()):
                self.known[rid]["observations"]["technologies"].append(tech)
                _fact(self.known[rid], "Known technology", tech, "Observed in " + ", ".join(sorted(sources)))

    def _equipment(self, classes):
        sensor_classes = defaultdict(dict)
        if classes:
            scope = ("x.AlienClassID IN (SELECT AlienClassID FROM FCT_AlienClass "
                     "WHERE GameID=? AND ViewRaceID=?)")
            # Use observations only. A weapon's component key can reveal a
            # foreign design and LastFired may be set without a firing event.
            weapons = (("Amount", "Count"), ("Range", "Range (km)"), ("ROF", "Observed interval (s)"))
            for row in self._rows("FCT_AlienClassWeapon", "", "AlienClassID", "Amount Range ROF",
                                  condition=scope, args=(self.game, self.view)):
                if cls := classes.get(row["AlienClassID"]):
                    details = " · ".join(f"{k}: {v}" for k, v in _readings(row, weapons))
                    _fact(cls[1], "Weapon observations", "Weapon", details)
            for row in self._rows("FCT_AlienClassSensor", "", "AlienClassID AlienSensorID",
                                  condition=scope, args=(self.game, self.view)):
                cls = classes.get(row["AlienClassID"])
                if cls and _id(row["AlienSensorID"]):
                    rid, card = cls
                    sensor_classes[rid, row["AlienSensorID"]][card["id"]] = card
        for row in self._rows("FCT_AlienRaceSensor", "ViewingRaceID", "AlienRaceID IntelligencePoints",
                              "Name AlienSensorID Range Resolution"):
            rid = row["AlienRaceID"]
            if rid not in self.known or (finite_number(row["IntelligencePoints"]) or 0) <= 100:
                continue
            name = clean_text(row["Name"]) or "Classified sensor"
            points = f"{_number(row['IntelligencePoints'])} intelligence points"
            _fact(self.known[rid], "Sensor observations", name, points)
            readings = _readings(row, (("Range", "Range (km)"), ("Resolution", "Resolution")))
            details = " · ".join([points] + [f"{k}: {v}" for k, v in readings])
            for card in sensor_classes.get((rid, row["AlienSensorID"]), {}).values():
                _fact(card, "Sensor observations", name, details)

    def _observations(self):
        ground = self._class_cards("ground-class", "FCT_AlienGroundUnitClass", "AlienGroundUnitClassID",
                                   "Name", "Hits Penetrated Destroyed WeaponsKnown")
        for row, rid, _, card in ground:
            fields = []
            for key, label in (("Hits", "Hits"), ("Penetrated", "Penetrations"), ("Destroyed", "Units lost")):
                if _measurement(row[key]) is not None:
                    value = _number(row[key])
                    _fact(card, "Ground observations", label, value)
                    fields.append(f"{label}: {value}")
            if row["WeaponsKnown"] == 1:
                _fact(card, "Ground observations", "Weapons known", "Yes")
            if not card["sections"]:
                _fact(card, "Ground observations", "Contact", "Class observed")
            _fact(self.known[rid], "Ground observations", card["name"], " · ".join(fields) or "Class observed",
                  cardId=card["id"])
        for row in self._rows("FCT_Prisoners", "", "PopulationID PrisonerRaceID NumPrisoners", "NumProcessed"):
            colony = self.campaign.get("colonyRecords", {}).get(str(row["PopulationID"]))
            if colony and row["PrisonerRaceID"] in self.known and (finite_number(row["NumPrisoners"]) or 0) > 0:
                processed = _number(row["NumProcessed"])
                _fact(self.known[row["PrisonerRaceID"]], "Prisoners", colony["name"],
                      f"{_number(row['NumPrisoners'])} held" + (f" · {processed} processed" if processed else ""),
                      systemId=colony["systemId"], bodyId=colony["bodyId"])

    def _tracks(self):
        # In v3.3.1 other sensors could move stale contacts. Use current tracks
        # only. Historical sightings are supplied by known hull records instead.
        if self.now is None:
            return
        grouped = {}
        ship_tracks = defaultdict(list)
        kinds = {1: "Ship", 3: "Salvo", 4: "Population", 9: "Packet", 12: "Ground unit",
                 14: "Ground unit", 16: "Shipyard", 17: "Explosion"}
        fields = "ContactRaceID SystemID ContactID ContactType LastUpdate"
        if not self.reader.supports("FCT_Contacts", "GameID DetectRaceID " + fields):
            return
        for entry in self.known.values():
            entry["observations"]["tracksAvailable"] = True
        for row in self._rows("FCT_Contacts", "DetectRaceID", fields,
                              "ContactName CreationTime Reestablished Xcor Ycor Speed",
                              condition="x.LastUpdate=?", args=(self.now,)):
            rid, sid = row["ContactRaceID"], row["SystemID"]
            if rid not in self.known or sid not in self.systems or not _id(row["ContactID"]):
                continue
            key = (rid, sid, row["ContactType"], row["ContactID"])
            grouped.setdefault(key, row)
            if row["ContactType"] == 1:
                ship_tracks[rid, row["ContactID"]].append(row)
            self._sighting(rid, row["LastUpdate"])
        hulls = {(rid, ship["id"]): ship for rid, item in self.known.items()
                 for ship in item["observations"]["ships"]}
        for (rid, ship_id), methods in ship_tracks.items():
            # Only a ship track's ContactID identifies the underlying ShipID.
            # Several sensor methods (and their UniqueIDs) can track that hull.
            hull = hulls.get((rid, ship_id))
            systems = {m["SystemID"] for m in methods}
            if hull and hull["destroyed"]:
                continue
            if len(systems) != 1 or (hull and hull["current"] and hull["systemId"] not in systems):
                if hull:
                    hull["current"] = False
                    hull.pop("bodyId", None)
                continue
            sid = next(iter(systems))
            dates = [m["Reestablished"] or m["CreationTime"] for m in methods]
            speeds = {_measurement(m["Speed"]) for m in methods}
            speeds.discard(None)
            names = sorted({clean_text(m["ContactName"]) for m in methods} - {""})
            track = {
                "id": ship_id, "systemId": sid, "name": names[0] if names else "Unidentified vessel",
                # A method added later does not restart an unbroken sighting.
                "since": min((t for t in dates if self._day(t)), default=None),
                "speed": (next(iter(speeds)) or None) if len(speeds) == 1 else None,
            }
            sites = {self._at_body(sid, m["Xcor"], m["Ycor"]) for m in methods
                     if _located(m["Xcor"], m["Ycor"])}
            if (rid, ship_id) in self.current_sites:
                sites.add(self.current_sites[rid, ship_id])
            if len(sites) == 1 and None not in sites:
                track["bodyId"] = next(iter(sites))
            elif hull:
                hull.pop("bodyId", None)
            self.known[rid]["observations"]["tracks"].append(track)
        for (rid, sid, kind, _), row in grouped.items():
            value = kinds.get(kind, "Contact") + " · " + self.systems[sid]
            if since := self._day(row["Reestablished"] or row["CreationTime"]):
                value += f" · Observed since {since}"
            _fact(self.known[rid], "Current contacts", clean_text(row["ContactName"]) or "Unidentified",
                  value, systemId=sid)

    def _history(self):
        # The selected campaign already excludes hidden systems and SM-only events.
        # Require a unique full designation, not a partial name or an abbreviation.
        names = defaultdict(list)
        first_seen = defaultdict(list)
        for rid, entry in self.known.items():
            name = clean_text(self.contacts[rid]["AlienRaceName"])
            if len(name) > 2:
                names[name.casefold()].append(entry)
            first_seen[self.contacts[rid]["FirstDetected"]].append(entry)
        alternatives = "|".join(re.escape(s) for s in sorted(names, key=len, reverse=True))
        pattern = re.compile(r"(?<!\w)(?:" + alternatives + r")(?!\w)") if alternatives else None
        locations = defaultdict(set)
        for event in self.campaign.get("events", {}).values():
            code = event.get("evidence", {}).get("eventTypeId")
            if code == 147:
                when, sid = event.get("sourceTime"), event.get("systemId")
                if self._day(when) and sid in self.systems:
                    locations[when].add(sid)
                continue
            if not pattern or code not in (55, 106, 157, 180, 181, 182, 183, 184, 191, 285, 314, 315, 367):
                continue
            text = clean_text(event.get("summary"))
            for alias in set(pattern.findall(text.casefold())):
                if len(names[alias]) == 1:
                    _event(names[alias][0], event.get("gameDate"), text)
        if pattern:
            for entries in names.values():
                if len(entries) > 1:
                    for item in entries:
                        item["observations"]["ambiguous"] = True
            self._activities(names, pattern)
        # A new-race event has no reliable foreign key. Never guess between
        # several simultaneous contacts or use the latest sighting as the first.
        for when, systems in locations.items():
            if len(systems) == 1 and len(first_seen[when]) == 1:
                sid = next(iter(systems))
                _fact(first_seen[when][0], "Identity and contact", "First contact system", self.systems[sid],
                      "Suspected", systemId=sid)

    def _activities(self, names, pattern):
        # Some ordinary event summaries omit the participants. Read only
        # eligible player log lines, retain just a dated, attributed action.
        activities = {}
        seen = set()
        possible = re.compile(r"\b(?:aether|tomb|bio[- ]?energy|raided|attacked|opened fire|fired on|boarded)\b", re.I)
        fields = "SMOnly Time SystemID EventType MessageText"
        for row in self._rows("FCT_GameLog", "RaceID", fields, "Xcor Ycor",
                              condition="x.SMOnly=0 AND x.EventType>=0 AND length(x.MessageText) BETWEEN 1 AND 800"):
            text = clean_text(row["MessageText"])
            if (row["SystemID"] and row["SystemID"] not in self.systems) or not possible.search(text):
                continue
            day = self._day(row["Time"])
            if not day:
                continue
            aliases = set(pattern.findall(text.casefold()))
            if len(aliases) != 1:
                continue
            alias = next(iter(aliases))
            if len(names[alias]) == 1 and (action := activity(text, alias)):
                key = (names[alias][0]["id"], action)
                activities[key] = max(day, activities.get(key, ""))
                sid, seconds = row["SystemID"], row["Time"]
                observation = {"type": action, "time": seconds}
                if sid in self.systems:
                    observation["systemId"] = sid
                    if seconds == self.now and (bid := self._at_body(sid, row["Xcor"], row["Ycor"])):
                        observation["bodyId"] = bid
                if action in ("Gate transit", "Rift transit"):
                    direction = re.search(r"\b(arrived|emerged|departed)\b", text.casefold().partition(alias)[2])
                    if direction:
                        observation["direction"] = "departure" if direction[1] == "departed" else "arrival"
                token = (key, seconds, sid, observation.get("direction"))
                if token not in seen:
                    names[alias][0]["observations"]["events"].append(observation)
                    seen.add(token)
        for (key, action), day in sorted(activities.items()):
            _fact(self.entries[key], "Encounter evidence", action, day)

    def read(self):
        self._races()
        self._species()
        if self.known:
            self._territory()
            self._colonies()
            self._fleet()
            self._observations()
            self._tracks()
            self._history()
            for rid, seconds in self.last.items():
                _fact(self.known[rid], "Identity and contact", "Latest recorded sighting", self._day(seconds))
        for entry in self.entries.values():
            entry["timeline"].sort(key=lambda e: e["date"])
        return self.entries


def snapshot(reader, campaign):
    """Build a serialisable, observer-limited snapshot inside setup or Sync."""
    return _Observer(reader, campaign).read()
