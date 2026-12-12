"""Read Aurora data from one consistent, read-only SQLite snapshot."""

from contextlib import closing, contextmanager
from datetime import date, datetime, timedelta
from hashlib import sha256
import json
from math import hypot, isclose, isfinite
from pathlib import Path
import re
import sqlite3
from time import monotonic

from colony_profiles import CAPABILITIES, capabilities_for, profile_for
from event_context import (
    TERRAFORMING_EVENTS, fact, link_mining_history, link_terraforming_history, location_label,
    research_site_context, scope_detail, terraforming_detail, terrain_site_context,
)
from event_people import EventPeople


EXPLORATION_VERSION = 1
DOSSIER_EVIDENCE_VERSION = 1

# These identifiers are the AuroraSystemBodyType and AuroraElement enums
# exported by the verified Aurora Windows build. Unknown IDs stay unlabeled.
BODY_TYPES = {
    1: "Asteroid", 2: "Terrestrial", 3: "Dwarf planet", 4: "Gas giant", 5: "Superjovian",
    7: "Small moon", 8: "Moon", 9: "Large moon", 10: "Small terrestrial",
    11: "Terrestrial moon", 14: "Comet",
}
MINERAL_NAMES = {
    1: "Duranium", 2: "Neutronium", 3: "Corbomite", 4: "Tritanium", 5: "Boronide",
    6: "Mercassium", 7: "Vendarite", 8: "Sorium", 9: "Uridium", 10: "Corundium", 11: "Gallicite",
}
HYDRO_TYPES = {1: "None", 2: "Vapour", 3: "Liquid", 4: "Ice sheet"}
BODY_ORBIT_UNITS = {1: "AU", 2: "km", 3: "AU", 5: "AU"}
KILOMETRES_PER_AU = 149_597_870.7


class ArchiveError(Exception):
    def __init__(self, code, message):
        super().__init__(message)
        self.code = code


CORE = {
    "FCT_Game": "GameID GameName StartYear GameTime",
    "FCT_Race": "GameID RaceID RaceName NPR",
    "FCT_System": "GameID SystemID",
    "FCT_RaceSysSurvey": "GameID RaceID SystemID Name Discovered DiscoveredTime",
    "FCT_SystemBody": "GameID SystemID SystemBodyID BodyClass",
}

COLONIES = "GameID RaceID PopulationID PopName SystemID SystemBodyID Population"
EVENT_TYPES = {
    (1, "production"): ("production", "Production recorded"),
    (2, "ship construction"): ("ship-construction", "Ship construction recorded"),
    (60, "research completed"): ("research", "Research completed"),
    (66, "mineral exhausted"): ("mineral-exhaustion", "Mineral deposit exhausted"),
    (376, "all minerals exhausted"): ("mineral-exhaustion", "All mineral deposits exhausted"),
    (99, "commander health"): ("commander-health", "Commander health event"),
    (292, "retirement"): ("retirement", "Retirement recorded"),
    (211, "civilian mining colony"): ("civilian-colony", "Civilian mining colony event"),
    (284, "change to dominant terrain"): ("terrain", "Dominant terrain changed"),
    **{(event_id, name.casefold()): ("terraforming", label)
       for event_id, (name, label, _outcome) in TERRAFORMING_EVENTS.items()},
    (380, "mining colony update"): ("civilian-colony", "Mining colony updated"),
    (147, "new alien race"): ("contact", "New alien race reported"),
    (27, "ship destroyed"): ("ship-destruction", "Ship destruction reported"),
    (75, "ground combat update"): ("combat", "Ground combat reported"),
    (220, "boarding combat"): ("combat", "Boarding combat reported"),
    (334, "ship combat - energy"): ("combat", "Ship energy combat reported"),
    (335, "ship combat - missile"): ("combat", "Ship missile combat reported"),
    (336, "sto combat"): ("combat", "Surface-to-orbit combat reported"),
    (347, "fighter combat - energy"): ("combat", "Fighter energy combat reported"),
    (348, "fighter combat - missile"): ("combat", "Fighter missile combat reported"),
    (44, "ruins located"): ("archaeology", "Ruins located"),
    (57, "ruins exploited"): ("archaeology", "Ruin recovery reported"),
    (260, "ancient construct"): ("archaeology", "Ancient Construct reported"),
    (373, "xenoarchaeology research"): ("archaeology", "Xenoarchaeology research reported"),
}
MINERAL_EXHAUSTED = re.compile(
    r"Deposits of ([\w ]{1,80}?) have been exhausted on ([^\r\n]{1,160}?)(?:\. This body is now exhausted of all deposits)?\.?",
    re.IGNORECASE,
)
COMMANDER_HEALTH = re.compile(
    r"^(.{1,160}?) has (died of natural causes|been killed in an accident|"
    r"developed a (?:(?:severe|serious|significant) )?medical problem)"
    r"(?: that (has forced (?:him|her|them) to retire|will affect (?:his|her|their) long[ -]term health))?\b",
    re.I,
)


def clean_text(value):
    return value.strip() if isinstance(value, str) else ""


def event_type_key(value):
    return f"aurora:{value}" if type(value) is int and value >= 0 else None


def research_project_name(value):
    text = clean_text(value)
    for pattern in (
        r"(?i)\bhas completed research into (.+?)[.]?$",
        r"(?i)^research into (.+?) completed[.]?$",
    ):
        match = re.search(pattern, text)
        if match:
            project = " ".join(match.group(1).split())
            return project if 0 < len(project) <= 160 else None
    return None


def log_name(value):
    return " ".join(value.split()) if isinstance(value, str) and 0 < len(value.strip()) <= 160 else None


def log_summary(kind, event_type, text, colony, known_body_names):
    """Extract the small set of details whose log formats were verified."""
    text = clean_text(text)
    if kind == "research":
        project = research_project_name(text)
        if project:
            return f"Aurora recorded completion of {project}.", {"researchProject": project}
    if kind == "production":
        match = re.fullmatch(r"Production of (.{1,160}?) completed at (.{1,160}?)\.?", text, re.I)
        if match:
            product = log_name(match[1])
            if product:
                return f"Aurora recorded completion of production for {product}.", {"productionItem": product}
    if kind == "ship-construction":
        match = re.fullmatch(r"(.{1,160}?) \((.{1,160}?)\) built at (.{1,160}?)(?: and assigned to .+)?\.?", text, re.I)
        if match:
            ship, design = log_name(match[1]), log_name(match[2])
            if ship and design:
                return f"Aurora recorded construction of {ship}, a vessel of the {design} class.", {"shipName": ship, "shipClass": design}
    if kind == "retirement":
        match = re.match(r"^(.{1,160}?) has retired (?:from (?:the |government )?service )?at the age of (\d{1,3})\b", text, re.I)
        if match and log_name(match[1]):
            person, age = log_name(match[1]), int(match[2])
            return f"Aurora recorded the retirement of {person}, aged {age}.", {"commanderName": person, "ageYears": age}
    if kind == "commander-health":
        match = COMMANDER_HEALTH.match(text)
        if match and log_name(match[1]):
            person, status = log_name(match[1]), match[2].casefold()
            consequence = (match[3] or "").casefold()
            outcome = "death" if status.startswith(("died", "been killed")) else "medical-problem"
            if consequence.startswith("has forced"):
                status += " that forced retirement"
                outcome = "forced-retirement"
            elif consequence.startswith("will affect"):
                status += " with expected long-term health effects"
                outcome = "ongoing-health-impact"
            return f"The player log records that {person} has {status}.", {
                "commanderName": person, "healthObservation": status, "healthOutcome": outcome,
            }
    if kind == "mineral-exhaustion":
        match = MINERAL_EXHAUSTED.fullmatch(text)
        if match:
            mineral = next((label for label in MINERAL_NAMES.values() if label.casefold() == match[1].casefold()), None)
            matched_name = match[2].strip().casefold()
            body = known_body_names.get(matched_name)
            if not body and colony and matched_name in (colony["name"].casefold(), colony["bodyName"].casefold()):
                body = {"bodyId": colony["bodyId"], "name": colony["bodyName"]}
            if mineral:
                location = f" on {body['name']}" if body else ""
                summary = f"Aurora recorded exhaustion of {mineral} deposits{location}."
                all_deposits = event_type == 376
                if all_deposits:
                    summary += " The entry records that the site has exhausted all deposits."
                details = {"mineral": mineral, "allDepositsExhausted": all_deposits, "recordDetails": [
                    fact("Exhausted mineral", mineral),
                    fact("Scope of deposit exhaustion", "All deposits on the body" if all_deposits else "The named mineral deposit"),
                ]}
                if body:
                    details.update(bodyId=body["bodyId"], bodyName=body["name"], logText=text)
                return summary, details
    return "Aurora recorded this event in the player's game log.", {}


def finite_number(value):
    return value if isinstance(value, (int, float)) and isfinite(value) else None


def celsius_from_kelvin(value):
    number = finite_number(value)
    return number - 273.15 if number is not None and number >= 0 else None


def component_label(value):
    if not isinstance(value, int) or value <= 0:
        return None
    letters = []
    while value:
        value, offset = divmod(value - 1, 26)
        letters.append(chr(ord("A") + offset))
    return "".join(reversed(letters))


def roman_number(value):
    if not isinstance(value, int) or not 1 <= value <= 3999:
        return str(value) if value is not None else None
    units = (
        (1000, "M"), (900, "CM"), (500, "D"), (400, "CD"), (100, "C"), (90, "XC"),
        (50, "L"), (40, "XL"), (10, "X"), (9, "IX"), (5, "V"), (4, "IV"), (1, "I"),
    )
    result = []
    for number, label in units:
        count, value = divmod(value, number)
        result.append(label * count)
    return "".join(result)


def game_day(start_year, seconds):
    if not isinstance(start_year, int) or finite_number(seconds) is None:
        return None
    if seconds < 0:
        return None
    try:
        return (date(start_year, 1, 1) + timedelta(seconds=seconds)).isoformat()
    except (ValueError, OverflowError):
        return None


def discovery_day(row, start_year):
    value = clean_text(row["Discovered"])
    for format_string in ("%d %B %Y", "%d %b %Y", "%Y-%m-%d"):
        try:
            return datetime.strptime(value, format_string).date().isoformat()
        except ValueError:
            pass
    if isinstance(row["DiscoveredTime"], (int, float)) and row["DiscoveredTime"] > 0:
        return game_day(start_year, row["DiscoveredTime"])
    return None


def database_path(value):
    if not isinstance(value, str) or not value.strip() or "\0" in value:
        raise ArchiveError("database_unavailable", "Select Aurora's saved-game database to continue.")
    try:
        path = Path(value).expanduser().resolve(strict=True)
        with path.open("rb") as source:
            header = source.read(100)
    except (OSError, RuntimeError) as exc:
        raise ArchiveError("database_unavailable", "The selected database could not be opened. Check its location and permissions.") from exc
    if not header.startswith(b"SQLite format 3\x00") or len(header) < 100:
        raise ArchiveError("database_incompatible", "The selected file is not a readable SQLite database.")
    if 2 in header[18:20]:
        raise ArchiveError(
            "database_incompatible",
            "This database uses SQLite write-ahead logging (WAL). This build reads Aurora's rollback-journal saves. Select a compatible saved-game database.",
        )
    return path


@contextmanager
def open_snapshot(value):
    path = database_path(value)
    with closing(sqlite3.connect(":memory:")) as snapshot:
        try:
            with closing(sqlite3.connect(path.as_uri() + "?mode=ro", uri=True, timeout=0.25)) as source:
                source.execute("PRAGMA query_only = ON")
                source.execute("PRAGMA trusted_schema = OFF")
                deadline = monotonic() + 5

                def limit_backup(_status, _remaining, _total):
                    if monotonic() >= deadline:
                        raise ArchiveError("database_busy", "Aurora's save remained busy. Try Sync again after the game finishes saving.")

                source.backup(snapshot, pages=256, progress=limit_backup, sleep=0.05)
        except sqlite3.Error as exc:
            code = getattr(exc, "sqlite_errorcode", 0) & 0xFF
            reason = str(exc).casefold()
            if code in (5, 6, 8) or any(word in reason for word in ("locked", "busy", "readonly")):
                raise ArchiveError("database_busy", "Aurora's save is locked or needs recovery. Try again after Aurora finishes saving.") from exc
            if code in (11, 26) or "malformed" in reason or "not a database" in reason:
                raise ArchiveError("database_incompatible", "The saved-game database is damaged or unreadable.") from exc
            raise ArchiveError("database_unavailable", "SQLite could not read the selected Aurora database.") from exc
        snapshot.execute("PRAGMA trusted_schema = OFF")
        snapshot.execute("PRAGMA query_only = ON")
        snapshot.row_factory = sqlite3.Row
        yield AuroraSnapshot(path, snapshot)


class AuroraSnapshot:
    def __init__(self, path, connection):
        self.path = path
        self.db = connection
        self.schema = {}
        tables = self.db.execute("SELECT name FROM sqlite_schema WHERE type = 'table'").fetchall()
        for row in tables:
            table = row["name"]
            cols = self.db.execute("SELECT name FROM pragma_table_info(?)", (table,))
            self.schema[table.casefold()] = {col["name"].casefold() for col in cols}
        missing = [table for table, cols in CORE.items() if not self.supports(table, cols)]
        if missing:
            raise ArchiveError(
                "database_incompatible",
                "The selected file does not have the required Aurora save schema: " + ", ".join(missing) + ".",
            )

    def supports(self, table, columns):
        available = self.schema.get(table.casefold(), set())
        return set(columns.casefold().split()) <= available

    def optional_columns(self, table, alias, names):
        available = self.schema.get(table.casefold(), set())
        return ", ".join(
            f"{alias}.{name} AS {name}" if name.casefold() in available else f"NULL AS {name}"
            for name in names.split()
        )

    def game_cards(self):
        game_rows = self.db.execute("SELECT GameID, GameName, StartYear, GameTime FROM FCT_Game ORDER BY GameName, GameID")
        cards = []
        for row in game_rows:
            card = self.game_card(row)
            players = self.human_players(row["GameID"])
            if players and card["gameDate"]:
                cards.append(card | {"players": players})
        if not cards:
            raise ArchiveError("selection_invalid", "The save contains no supported player-controlled campaign.")
        return cards

    @staticmethod
    def game_card(row):
        return {
            "gameId": row["GameID"],
            "gameName": clean_text(row["GameName"]) or f"Campaign {row['GameID']}",
            "gameDate": game_day(row["StartYear"], row["GameTime"]),
        }

    def human_players(self, game_id):
        optional = self.optional_columns("FCT_Race", "r", "RaceTitle FlagPic Red Green Blue")
        races = self.db.execute(
            f"""SELECT r.RaceID, r.RaceName, {optional}
                  FROM FCT_Race r WHERE r.GameID = ? AND r.NPR = 0
                 ORDER BY r.RaceName, r.RaceID""",
            (game_id,),
        )
        players = []
        for race in races:
            rgb = [race[key] for key in ("Red", "Green", "Blue")]
            accent = ""
            if all(isinstance(n, int) and 0 <= n <= 255 for n in rgb) and any(rgb):
                accent = "#" + "".join(f"{n:02x}" for n in rgb)
            flag = clean_text(race["FlagPic"])
            if any(char in flag for char in "\\/:\0") or flag in {".", ".."}:
                flag = ""
            players.append({
                "raceId": race["RaceID"],
                "raceName": clean_text(race["RaceName"]),
                "raceTitle": clean_text(race["RaceTitle"]),
                "species": self.capital_species(game_id, race["RaceID"]),
                "flagFile": flag,
                "accentColor": accent,
            })
        return players

    def capital_species(self, game_id, race_id):
        if not (
            self.supports("FCT_Population", "GameID RaceID SpeciesID Capital")
            and self.supports("FCT_Species", "GameID SpeciesID SpeciesName")
        ):
            return ""
        rows = self.db.execute(
            """SELECT DISTINCT s.SpeciesName
                 FROM FCT_Population p
                 JOIN FCT_Species s ON s.GameID = p.GameID AND s.SpeciesID = p.SpeciesID
                WHERE p.GameID = ? AND p.RaceID = ? AND p.Capital <> 0""",
            (game_id, race_id),
        )
        names = {clean_text(row["SpeciesName"]) for row in rows} - {""}
        return names.pop() if len(names) == 1 else ""

    def selection(self, game_id, race_id):
        game = self.db.execute(
            "SELECT GameID, GameName, StartYear, GameTime FROM FCT_Game WHERE GameID = ?", (game_id,)
        ).fetchone()
        players = self.human_players(game_id) if game else []
        found = [player for player in players if player["raceId"] == race_id]
        if len(found) != 1:
            raise ArchiveError("selection_invalid", "Select a player-controlled civilisation that exists in the selected campaign.")
        if not self.game_card(game)["gameDate"]:
            raise ArchiveError("database_incompatible", "The selected campaign's game clock could not be read.")
        return game, found[0]

    def discover_systems(self, game, race_id, warnings):
        fields = self.optional_columns("FCT_RaceSysSurvey", "r", "Xcor Ycor SurveyDone")
        physical = self.optional_columns("FCT_System", "s", "Age SolSystem")
        rows = self.db.execute(
            f"""SELECT r.SystemID, r.Name, r.Discovered, r.DiscoveredTime, {fields}, {physical}
                  FROM FCT_RaceSysSurvey r
                  JOIN FCT_System s ON s.GameID = r.GameID AND s.SystemID = r.SystemID
                 WHERE r.GameID = ? AND r.RaceID = ?
                 ORDER BY r.SystemID""",
            (game["GameID"], race_id),
        )
        systems = {}
        omitted = 0
        for row in rows:
            name = clean_text(row["Name"])
            day = discovery_day(row, game["StartYear"])
            if not name or not day:
                omitted += 1
                continue
            if row["SystemID"] in systems:
                raise ArchiveError("database_incompatible", "Duplicate discovery entries prevented a safe import.")
            systems[row["SystemID"]] = {
                "systemId": row["SystemID"], "name": name, "gameDate": day,
                "discoveredTime": finite_number(row["DiscoveredTime"]),
                "ageGyr": finite_number(row["Age"]),
                "isSol": None if row["SolSystem"] is None else row["SolSystem"] == 1,
                "x": finite_number(row["Xcor"]), "y": finite_number(row["Ycor"]),
                "gravitationalSurveyComplete": None if row["SurveyDone"] is None else row["SurveyDone"] == 1,
            }
        if omitted:
            warnings.append(f"{omitted} system entries had no confirmed discovery date or player-visible name.")
        return systems

    def visible_stars(self, game_id, systems, warnings):
        if not self.supports("FCT_Star", "GameID SystemID StarID"):
            warnings.append("The save does not expose compatible stellar records.")
            return {}
        fields = self.optional_columns(
            "FCT_Star", "s",
            "ComponentNumber OrbitingComponent StarTypeID Xcor Ycor Luminosity Eccentricity OrbitalDistance OrbitalPeriod",
        )
        types = {}
        if self.supports("DIM_StellarType", "StellarTypeID"):
            type_fields = self.optional_columns("DIM_StellarType", "t", "SpectralClass SpectralNumber SizeText Mass Radius Temperature")
            for row in self.db.execute(f"SELECT t.StellarTypeID, {type_fields} FROM DIM_StellarType t"):
                spectral_type = None
                if clean_text(row["SpectralClass"]):
                    spectral_type = "".join(str(row[col]) for col in (
                        "SpectralClass", "SpectralNumber", "SizeText",
                    ) if row[col] is not None)
                types[row["StellarTypeID"]] = {
                    "spectralType": spectral_type, "massSolar": finite_number(row["Mass"]),
                    "radiusSolar": finite_number(row["Radius"]), "effectiveTemperatureK": finite_number(row["Temperature"]),
                }
        stars = {}
        for system_id in systems:
            rows = self.db.execute(
                f"SELECT s.StarID, {fields} FROM FCT_Star s WHERE s.GameID = ? AND s.SystemID = ? ORDER BY s.StarID",
                (game_id, system_id),
            )
            for row in rows:
                star_id = row["StarID"]
                if star_id in stars:
                    raise ArchiveError("database_incompatible", "Duplicate stellar identities prevented a safe import.")
                component = component_label(row["ComponentNumber"])
                stars[star_id] = {
                    "starId": star_id, "systemId": system_id, "componentNumber": row["ComponentNumber"],
                    "component": component, "orbitingComponent": row["OrbitingComponent"] or None,
                    "name": f"Star {component}" if component else f"Star ID {star_id}",
                    "xKm": finite_number(row["Xcor"]), "yKm": finite_number(row["Ycor"]),
                    "luminositySolar": finite_number(row["Luminosity"]),
                    "eccentricity": finite_number(row["Eccentricity"]),
                    "orbitalDistance": finite_number(row["OrbitalDistance"]), "orbitalDistanceUnit": None,
                    "orbitalPeriod": finite_number(row["OrbitalPeriod"]), "orbitalPeriodUnit": None,
                    **types.get(row["StarTypeID"], {"spectralType": None, "massSolar": None, "radiusSolar": None, "effectiveTemperatureK": None}),
                }
        groups = {}
        for star in stars.values():
            key = (star["systemId"], star["componentNumber"])
            groups.setdefault(key, []).append(star["starId"])
        for star in stars.values():
            parents = groups.get((star["systemId"], star["orbitingComponent"]), [])
            star["parentStarId"] = parents[0] if (
                star["orbitingComponent"] is not None and len(parents) == 1 and parents[0] != star["starId"]
            ) else None
        return stars

    @staticmethod
    def label_bodies(bodies, systems, stars):
        star_counts = {}
        for star in stars.values():
            system_id = star["systemId"]
            star_counts[system_id] = star_counts.get(system_id, 0) + 1
        for body in bodies.values():
            parent = bodies.get(body["parentBodyId"])
            if parent is None or parent["systemId"] != body["systemId"] or parent["bodyId"] == body["bodyId"]:
                body["parentBodyId"] = None
            star = stars.get(body["starId"])
            if star is None or star["systemId"] != body["systemId"]:
                body["starId"] = None

        def orbital_name(body, ancestors):
            if body["name"]:
                return body["name"]
            body_id = body["bodyId"]
            system_id = body["systemId"]
            star = stars.get(body["starId"])
            system_name = systems[system_id]["name"]
            orbit = body["orbitNumber"]
            body_class = body["bodyClass"]
            planet = roman_number(body["planetNumber"])
            prefix = system_name
            if star and star_counts[system_id] > 1:
                prefix += "-" + (star["component"] or f"StarID{star['starId']}")

            if body_id in ancestors:
                return f"Body #{body_id}"
            if body_class == 1 and planet is not None:
                return f"{prefix} {planet}"
            if body_class == 2 and orbit is not None:
                parent = bodies.get(body["parentBodyId"])
                parent_name = orbital_name(parent, ancestors | {body_id}) if parent else None
                if parent_name is None and planet is not None:
                    parent_name = f"{prefix} {planet}"
                return f"{parent_name} - Moon {orbit}" if parent_name else f"Moon {orbit}"
            if body_class == 3 and orbit is not None:
                return f"Asteroid #{orbit}"
            if body_class == 5 and orbit is not None:
                return f"Comet #{orbit}"
            return f"Body #{body_id}"

        for body in bodies.values():
            body["name"] = orbital_name(body, set())

    def terrain_definitions(self):
        terrain = {}
        if self.supports("DIM_PlanetaryTerrain", "TerrainID Name"):
            terrain_fields = self.optional_columns(
                "DIM_PlanetaryTerrain", "t",
                "Abbreviation BaseTerrainType MinimumHydro MaximumHydro MinimumOxygen MinimumTemperature MaximumTemperature "
                "MinimumTectonics MaximumTectonics FrozenGas AtmosphericGas AtmosphereRequired MinTempRange",
            )
            for row in self.db.execute(f"SELECT t.TerrainID, t.Name, {terrain_fields} FROM DIM_PlanetaryTerrain t"):
                terrain[row["TerrainID"]] = {
                    "id": row["TerrainID"], "name": clean_text(row["Name"]), "abbreviation": clean_text(row["Abbreviation"]) or None,
                    "eligibility": {key: finite_number(row[key]) for key in row.keys() if key not in ("TerrainID", "Name", "Abbreviation")},
                }
        return terrain

    def visible_bodies(self, game_id, race_id, systems, stars, coverage, warnings, terrain):
        known_names = self.supports("FCT_SystemBodyName", "GameID RaceID SystemID SystemBodyID Name")
        surveyed = self.supports("FCT_SystemBodySurveys", "GameID RaceID SystemBodyID")
        coverage["bodySurveys"] = surveyed
        if not surveyed:
            warnings.append("This save does not provide compatible geological survey records. Mineral deposits were withheld.")
        fields = self.optional_columns(
            "FCT_SystemBody", "b",
            "StarID PlanetNumber OrbitNumber ParentBodyID BodyTypeID Xcor Ycor Radius Gravity SurfaceTemp AtmosPress "
            "HydroExt HydroID OrbitalDistance Eccentricity Year DayValue Mass Density TidalLock DominantTerrain "
            "RuinID RuinRaceID AbandonedFactories Tilt MagneticField RadiationLevel DustLevel BaseTemp GHFactor AGHFactor "
            "Albedo TectonicActivity Name ParentBodyType DistanceToParent Ring FixedBody",
        )
        names = {}
        if known_names:
            rows = self.db.execute(
                "SELECT SystemID, SystemBodyID, Name FROM FCT_SystemBodyName WHERE GameID = ? AND RaceID = ?",
                (game_id, race_id),
            )
            for row in rows:
                if row["SystemID"] not in systems:
                    continue
                key = (row["SystemID"], row["SystemBodyID"])
                name = clean_text(row["Name"])
                if key in names and names[key] != name:
                    raise ArchiveError("database_incompatible", "Conflicting body names prevented a safe import.")
                names[key] = name
        surveyed_ids = set()
        if surveyed:
            surveyed_ids = {row[0] for row in self.db.execute(
                "SELECT SystemBodyID FROM FCT_SystemBodySurveys WHERE GameID = ? AND RaceID = ?",
                (game_id, race_id),
            )}
        bodies, ruins, sol_names, direct_star_distances = {}, {}, {}, {}
        for system_id in systems:
            rows = self.db.execute(
                f"""SELECT b.SystemBodyID, b.BodyClass, {fields}
                      FROM FCT_SystemBody b WHERE b.GameID = ? AND b.SystemID = ?""",
                (game_id, system_id),
            )
            for row in rows:
                body_id = row["SystemBodyID"]
                if body_id in bodies:
                    raise ArchiveError("database_incompatible", "Duplicate celestial body identities prevented a safe import.")
                eligible = terrain.get(row["DominantTerrain"])
                bodies[body_id] = {
                    "bodyId": body_id, "systemId": system_id, "bodyClass": row["BodyClass"],
                    "name": names.get((system_id, body_id)) or None,
                    "starId": row["StarID"], "parentBodyId": row["ParentBodyID"],
                    "planetNumber": row["PlanetNumber"], "orbitNumber": row["OrbitNumber"],
                    "bodyTypeId": row["BodyTypeID"], "bodyType": BODY_TYPES.get(row["BodyTypeID"]),
                    "hasRings": bool(row["Ring"]) if row["Ring"] in (0, 1) else None,
                    "xKm": finite_number(row["Xcor"]), "yKm": finite_number(row["Ycor"]),
                    "radiusKm": finite_number(row["Radius"]), "gravityEarth": finite_number(row["Gravity"]),
                    "surfaceTemperatureC": celsius_from_kelvin(row["SurfaceTemp"]),
                    "surfaceTemperatureK": finite_number(row["SurfaceTemp"]),
                    "atmospherePressureAtm": finite_number(row["AtmosPress"]),
                    "hydrospherePercent": finite_number(row["HydroExt"]),
                    "hydrosphereTypeCode": row["HydroID"],
                    "hydrosphereType": HYDRO_TYPES.get(row["HydroID"]),
                    "orbitalDistance": finite_number(row["OrbitalDistance"]),
                    "orbitalDistanceUnit": BODY_ORBIT_UNITS.get(row["BodyClass"]),
                    "eccentricity": finite_number(row["Eccentricity"]),
                    "orbitalPeriodHours": finite_number(row["Year"]),
                    "rotationHours": finite_number(row["DayValue"]),
                    "massEarth": finite_number(row["Mass"]), "densityEarth": finite_number(row["Density"]),
                    "tidallyLocked": None if row["TidalLock"] is None else row["TidalLock"] == 1,
                    "dominantTerrain": eligible["name"] if eligible else None,
                    "dominantTerrainId": row["DominantTerrain"] if eligible else None,
                    "terrainDefinition": eligible,
                    "axialTiltDegrees": finite_number(row["Tilt"]), "magneticFieldEarth": finite_number(row["MagneticField"]),
                    "radiationLevel": finite_number(row["RadiationLevel"]), "dustLevel": finite_number(row["DustLevel"]),
                    "baseTemperatureC": celsius_from_kelvin(row["BaseTemp"]),
                    "baseTemperatureK": finite_number(row["BaseTemp"]),
                    "fixedBody": None if row["FixedBody"] is None else row["FixedBody"] == 1,
                    "greenhouseFactor": finite_number(row["GHFactor"]), "antiGreenhouseFactor": finite_number(row["AGHFactor"]),
                    "albedo": finite_number(row["Albedo"]), "tectonicActivityCode": row["TectonicActivity"],
                    "surveyed": body_id in surveyed_ids if surveyed else None,
                    "minerals": None, "ruins": None, "constructs": [],
                }
                if systems[system_id].get("isSol"):
                    sol_names[body_id] = clean_text(row["Name"]).casefold()
                if row["ParentBodyType"] == 0 and row["BodyClass"] in (1, 3, 5):
                    distance_au = finite_number(row["DistanceToParent"])
                    if distance_au is not None and distance_au > 0:
                        direct_star_distances[body_id] = finite_number(distance_au * KILOMETRES_PER_AU)
                sites = finite_number(row["AbandonedFactories"])
                if body_id in surveyed_ids and row["RuinID"] and sites and sites > 0:
                    ruins[body_id] = (row["RuinID"], row["RuinRaceID"], sites)
                elif body_id in surveyed_ids and sites == 0:
                    # Only meaningful for a previously recorded site. Missing data is
                    # not evidence that the last recovery has taken place.
                    bodies[body_id]["recoveryExhausted"] = True
        self.label_bodies(bodies, systems, stars)
        for body in bodies.values():
            star = stars.get(body["starId"])
            distance = None
            if star:
                coordinates = (body["xKm"], body["yKm"], star["xKm"], star["yKm"])
                if None not in coordinates:
                    x, y, star_x, star_y = coordinates
                    distance = finite_number(hypot(x - star_x, y - star_y)) or None
                if distance is None:
                    distance = direct_star_distances.get(body["bodyId"])
            body["distanceToStarKm"] = distance
        if sol_names:
            self.attach_sol_baselines(bodies, sol_names, terrain)
        self.visible_atmospheres(game_id, bodies, warnings)
        self.visible_archaeology(game_id, race_id, bodies, ruins)
        minerals = self.supports("FCT_MineralDeposit", "GameID SystemID SystemBodyID MaterialID Amount Accessibility")
        coverage["minerals"] = surveyed and minerals
        if surveyed and not minerals:
            warnings.append("Mineral deposit fields were unavailable in this save.")
        if surveyed and minerals:
            for body in bodies.values():
                if body["surveyed"]:
                    body["minerals"] = []
            rows = self.db.execute(
                """SELECT m.SystemID, m.SystemBodyID, m.MaterialID, m.Amount, m.Accessibility
                     FROM FCT_MineralDeposit m
                    WHERE m.GameID = ? AND EXISTS (
                          SELECT 1 FROM FCT_SystemBodySurveys s
                           WHERE s.GameID = m.GameID AND s.RaceID = ? AND s.SystemBodyID = m.SystemBodyID)
                    ORDER BY m.MaterialID""",
                (game_id, race_id),
            )
            for row in rows:
                body = bodies.get(row["SystemBodyID"])
                if body and body["systemId"] == row["SystemID"] and body["surveyed"]:
                    body["minerals"].append({
                        "materialId": row["MaterialID"], "amount": finite_number(row["Amount"]),
                        "accessibility": finite_number(row["Accessibility"]),
                        "name": MINERAL_NAMES.get(row["MaterialID"]),
                    })
        return bodies

    def attach_sol_baselines(self, bodies, sol_names, terrain):
        table = "DIM_SolSystemBodies"
        if not self.supports(table, "Name BodyClass PlanetNumber OrbitNumber Radius OrbitalDistance"):
            return
        measured = self.optional_columns(
            table, "s", "BodyTypeID DominantTerrain BaseTemp SurfaceTemp AtmosPress HydroID HydroExt Eccentricity",
        )
        by_name, by_slot = {}, {}
        for row in self.db.execute(
            f"SELECT s.Name, s.BodyClass, s.PlanetNumber, s.OrbitNumber, s.Radius, s.OrbitalDistance, {measured} FROM {table} s"
        ):
            name = clean_text(row["Name"])
            if not name:
                continue
            slot = (row["BodyClass"], row["PlanetNumber"], row["OrbitNumber"])
            by_name.setdefault((row["BodyClass"], name.casefold()), []).append(row)
            by_slot.setdefault(slot, []).append(row)

        def same_measurement(left, right, absolute_tolerance=0):
            return left is not None and right is not None and isclose(left, right, rel_tol=0.005, abs_tol=absolute_tolerance)

        def matches(body, reference, named):
            radius = finite_number(reference["Radius"])
            if not same_measurement(body["radiusKm"], radius, 0.1):
                return False
            same_orbit = same_measurement(body["orbitalDistance"], finite_number(reference["OrbitalDistance"]))
            return same_orbit or (
                named and (body["planetNumber"], body["orbitNumber"]) == (reference["PlanetNumber"], reference["OrbitNumber"])
            )

        # Resolve planets first so that a custom moon cannot take the name of a moon
        # belonging to a different parent planet in the stock catalogue.
        planet_matches = {}
        for body_class_is_planet in (True, False):
            claims = {}
            for body_id, native_name in sol_names.items():
                body = bodies[body_id]
                kind = body["bodyClass"]
                if (kind == 1) != body_class_is_planet:
                    continue
                named = [ref for ref in by_name.get((kind, native_name), ()) if matches(body, ref, named=True)]
                slot = (kind, body["planetNumber"], body["orbitNumber"])
                candidates = named or [ref for ref in by_slot.get(slot, ()) if matches(body, ref, named=False)]
                if kind == 2:
                    parent = planet_matches.get(body["parentBodyId"])
                    candidates = [ref for ref in candidates if parent and parent["PlanetNumber"] == ref["PlanetNumber"]]
                if len(candidates) == 1:
                    reference = candidates[0]
                    key = (body["systemId"], kind, reference["PlanetNumber"], reference["OrbitNumber"])
                    claims.setdefault(key, []).append((body, reference))
            for claimed in claims.values():
                if len(claimed) != 1:
                    continue
                (body, reference), = claimed
                if body_class_is_planet:
                    planet_matches[body["bodyId"]] = reference
                dominant = terrain.get(reference["DominantTerrain"])
                body["canonicalSolName"] = clean_text(reference["Name"])
                body["solBaseline"] = {
                    "bodyTypeId": reference["BodyTypeID"], "radiusKm": finite_number(reference["Radius"]),
                    "dominantTerrain": dominant["name"] if dominant else None,
                    "dominantTerrainId": reference["DominantTerrain"] if dominant else None,
                    "surfaceTemperatureC": celsius_from_kelvin(reference["SurfaceTemp"]),
                    "baseTemperatureC": celsius_from_kelvin(reference["BaseTemp"]),
                    "atmospherePressureAtm": finite_number(reference["AtmosPress"]),
                    "hydrospherePercent": finite_number(reference["HydroExt"]),
                    "hydrosphereTypeCode": reference["HydroID"],
                    "eccentricity": finite_number(reference["Eccentricity"]),
                    "orbitalDistance": finite_number(reference["OrbitalDistance"]),
                    "orbitalDistanceUnit": BODY_ORBIT_UNITS.get(reference["BodyClass"]),
                }

    def visible_atmospheres(self, game_id, bodies, warnings):
        compatible = (
            self.supports("FCT_AtmosphericGas", "GameID SystemBodyID AtmosGasID")
            and self.supports("DIM_Gases", "GasID Name")
        )
        fields = self.schema.get("fct_atmosphericgas", set())
        pressure = next((name for name in ("GasAtm", "GasPressureAtm", "PartialPressureAtm", "PartialPressure", "GasPressure", "AtmosGasAtm")
                         if name.casefold() in fields), None)
        percentage = next((name for name in ("AtmosGasPercentage", "AtmosphericGasPercentage", "GasPercentage", "AtmosPercentage",
                                             "Percentage", "GasPercent", "AtmosPercent", "Percent") if name.casefold() in fields), None)
        for body in bodies.values():
            body["atmosphere"] = {"pressureAtm": body["atmospherePressureAtm"], "gases": [] if compatible and (pressure or percentage) else None}
        if not compatible or not (pressure or percentage):
            if bodies:
                warnings.append("Gas composition is unavailable in the selected save.")
            return
        gas_symbol = self.optional_columns("DIM_Gases", "g", "Symbol")
        p = f"a.{pressure}" if pressure else "NULL"
        pc = f"a.{percentage}" if percentage else "NULL"
        frozen = next((name for name in ("FrozenOut", "IsFrozenOut") if name.casefold() in fields), None)
        f = f"a.{frozen}" if frozen else "NULL"
        rows = self.db.execute(
            f"""SELECT a.SystemBodyID, a.AtmosGasID, g.Name, {gas_symbol}, {p} AS Partial, {pc} AS Percentage, {f} AS Frozen
                  FROM FCT_AtmosphericGas a JOIN DIM_Gases g ON g.GasID = a.AtmosGasID
                 WHERE a.GameID = ? ORDER BY a.SystemBodyID, a.AtmosGasID""",
            (game_id,),
        )
        for row in rows:
            body = bodies.get(row["SystemBodyID"])
            name = clean_text(row["Name"])
            if body is None or not name:
                continue
            total = body["atmospherePressureAtm"]
            partial, percent = finite_number(row["Partial"]), finite_number(row["Percentage"])
            if percent is None and partial is not None and total and total > 0:
                percent = round(100 * partial / total, 8)
            if partial is None and percent is not None and total is not None:
                partial = round(percent * total / 100, 10)
            body["atmosphere"]["gases"].append({
                "gasId": row["AtmosGasID"],
                "name": name, "symbol": clean_text(row["Symbol"]) or None, "percentage": percent,
                "partialPressureAtm": partial, "frozenOut": None if row["Frozen"] is None else row["Frozen"] == 1,
            })

    def visible_archaeology(self, game_id, race_id, bodies, ruins):
        ruin_types = {}
        civilisations = {}
        if ruins and self.supports("DIM_Ruin", "RuinID Description"):
            ruin_types = dict(self.db.execute("SELECT RuinID, Description FROM DIM_Ruin"))
        if ruins and self.supports("FCT_RuinRace", "GameID RuinRaceID Name") and self.supports("FCT_KnownRuinRace", "GameID RaceID RuinRaceID"):
            level = self.optional_columns("FCT_RuinRace", "r", "Level")
            rows = self.db.execute(
                f"""SELECT r.RuinRaceID, r.Name, {level} FROM FCT_RuinRace r
                     JOIN FCT_KnownRuinRace k ON k.GameID = r.GameID AND k.RuinRaceID = r.RuinRaceID
                    WHERE r.GameID = ? AND k.RaceID = ?""", (game_id, race_id),
            )
            civilisations = {row["RuinRaceID"]: (clean_text(row["Name"]), row["Level"]) for row in rows}
        for body_id, (ruin_id, race, sites) in ruins.items():
            ruin = {"description": clean_text(ruin_types.get(ruin_id)) or "Ruins discovered"}
            if race in civilisations and civilisations[race][0]:
                name, level = civilisations[race]
                ruin.update(civilisation=name, civilisationId=race, remainingRecoverySites=sites)
                if type(level) is int and 1 <= level <= 13:
                    ruin["civilisationTechLevel"] = level
            bodies[body_id]["ruins"] = ruin

        if not self.supports("FCT_AncientConstruct", "GameID SystemBodyID AncientConstructID AncientConstructTypeID ResearchField ResearchBonus Active"):
            return
        fields = {}
        if self.supports("DIM_ResearchField", "ResearchFieldID FieldName"):
            fields = dict(self.db.execute("SELECT ResearchFieldID, FieldName FROM DIM_ResearchField"))
        rows = self.db.execute(
            """SELECT SystemBodyID, AncientConstructID, AncientConstructTypeID, ResearchField, ResearchBonus, Active
                 FROM FCT_AncientConstruct WHERE GameID = ? ORDER BY AncientConstructID""", (game_id,),
        )
        for row in rows:
            body = bodies.get(row["SystemBodyID"])
            if body is None or body["surveyed"] is not True:
                continue
            if row["Active"] != 1:
                body["constructs"].append({
                    "constructId": row["AncientConstructID"], "status": "dormant" if row["Active"] == 0 else "unknown",
                })
                continue
            construct = {"status": "active", "constructId": row["AncientConstructID"], "constructTypeCode": row["AncientConstructTypeID"]}
            name = clean_text(fields.get(row["ResearchField"]))
            if name:
                construct["researchField"] = name
            bonus = finite_number(row["ResearchBonus"])
            if bonus is not None and bonus >= 1:
                construct["researchBonusMultiplier"] = bonus
                construct["researchBonusPercent"] = round((bonus - 1) * 100, 8)
            body["constructs"].append(construct)

    def known_jumps(self, game_id, race_id, systems, coverage, warnings):
        compatible = (
            self.supports("FCT_JumpPoint", "GameID WarpPointID SystemID WPLink")
            and self.supports("FCT_RaceJumpPointSurvey", "GameID RaceID WarpPointID Charted Explored")
        )
        coverage["jumps"] = compatible
        if not compatible:
            warnings.append("This save does not provide compatible player-specific jump-point records.")
            return {}, {}
        positions = self.supports("FCT_JumpPoint", "Xcor Ycor")
        local_xy = "j.Xcor, j.Ycor" if positions else "NULL AS Xcor, NULL AS Ycor"
        target_xy = "t.Xcor AS targetX, t.Ycor AS targetY" if positions else "NULL AS targetX, NULL AS targetY"
        if not positions:
            warnings.append("Jump-point coordinates are unavailable. Jump links can be listed without travel distances.")
        rows = self.db.execute(
            f"""SELECT j.WarpPointID, j.SystemID, {local_xy}, r.Charted, r.Explored,
                       t.WarpPointID AS targetId, t.SystemID AS targetSystemId, {target_xy}
                  FROM FCT_RaceJumpPointSurvey r
                  JOIN FCT_JumpPoint j ON j.GameID = r.GameID AND j.WarpPointID = r.WarpPointID
                  LEFT JOIN FCT_JumpPoint t ON r.Explored = 1 AND t.GameID = j.GameID
                       AND t.WarpPointID = j.WPLink AND t.WPLink = j.WarpPointID
                 WHERE r.GameID = ? AND r.RaceID = ? AND (r.Charted = 1 OR r.Explored = 1)
                 ORDER BY j.WarpPointID""",
            (game_id, race_id),
        ).fetchall()
        points = {}
        links = {}
        incomplete = 0
        for row in rows:
            here, there = row["SystemID"], row["targetSystemId"]
            if here not in systems:
                continue
            source, target = row["WarpPointID"], row["targetId"]
            points[source] = {
                "jumpPointId": source, "systemId": here, "xKm": finite_number(row["Xcor"]),
                "yKm": finite_number(row["Ycor"]), "charted": row["Charted"] == 1,
                "explored": row["Explored"] == 1, "name": f"Jump point #{source}",
            }
            if row["Explored"] != 1:
                continue
            if target is None or there not in systems:
                incomplete += 1
                continue
            points.setdefault(target, {
                "jumpPointId": target, "systemId": there, "xKm": finite_number(row["targetX"]),
                "yKm": finite_number(row["targetY"]), "charted": None, "explored": None,
                "name": f"Jump point #{target}",
            })
            links[f"{source}:{target}"] = {
                "fromJumpPointId": source, "toJumpPointId": target,
                "fromSystemId": here, "toSystemId": there,
                "fromName": systems[here]["name"], "toName": systems[there]["name"],
            }
        if incomplete:
            warnings.append(f"{incomplete} explored jump-point records lacked a verified player-known destination.")
        return points, links

    def active_colonies(self, game_id, race_id, systems, coverage, warnings):
        coverage["colonies"] = self.supports("FCT_Population", COLONIES)
        if not coverage["colonies"]:
            warnings.append("This save does not provide compatible player colony records.")
            return {}
        fields = self.optional_columns("FCT_Population", "p", "TerraformStatus")
        rows = self.db.execute(
            f"""SELECT p.PopulationID, p.PopName, p.SystemID, p.SystemBodyID, p.Population, {fields}
                  FROM FCT_Population p WHERE p.GameID = ? AND p.RaceID = ? AND p.Population > 0""",
            (game_id, race_id),
        )
        return {
            row["PopulationID"]: {
                "colonyId": row["PopulationID"], "name": clean_text(row["PopName"]) or f"Colony {row['PopulationID']}",
                "systemId": row["SystemID"], "bodyId": row["SystemBodyID"],
                "population": finite_number(row["Population"]),
                "terraformingStatus": row["TerraformStatus"],
            }
            for row in rows if row["SystemID"] in systems
        }

    def colony_records(self, game_id, race_id, bodies, coverage):
        if not coverage["colonies"]:
            return {}
        columns = self.optional_columns("FCT_Population", "p", "Capital")
        rows = self.db.execute(
            f"""SELECT p.PopulationID, p.PopName, p.SystemID, p.SystemBodyID, p.Population, {columns}
                  FROM FCT_Population p WHERE p.GameID = ? AND p.RaceID = ?""",
            (game_id, race_id),
        )
        records = {}
        for row in rows:
            body = bodies.get(row["SystemBodyID"])
            if not body or body["systemId"] != row["SystemID"]:
                continue
            population = finite_number(row["Population"])
            colony_id = row["PopulationID"]
            records[colony_id] = {
                "colonyId": colony_id, "name": clean_text(row["PopName"]) or f"Colony {colony_id}",
                "bodyId": body["bodyId"], "bodyName": body["name"], "systemId": body["systemId"],
                "population": population if population is not None and population >= 0 else None,
                "capital": row["Capital"] == 1,
            }
        installations = self.colony_facilities(game_id, race_id, records)
        for key, colony in records.items():
            colony["profile"] = profile_for(colony, installations.get(key, []) if installations is not None else None)
        return records

    def colony_facilities(self, game_id, race_id, records):
        if not self.supports("FCT_PopulationInstallations", "GameID PopID PlanetaryInstallationID Amount"):
            return None
        capability_fields = " ".join(field for collection in CAPABILITIES.values() for field in collection)
        has_catalogue = self.supports("DIM_PlanetaryInstallation", "PlanetaryInstallationID Name")
        catalogue = ("LEFT JOIN DIM_PlanetaryInstallation d ON d.PlanetaryInstallationID = pi.PlanetaryInstallationID"
                     if has_catalogue else "")
        fields = ("d.Name, " + self.optional_columns("DIM_PlanetaryInstallation", "d", "Cost " + capability_fields)
                  if has_catalogue else "NULL AS Name, NULL AS Cost")
        rows = self.db.execute(
            f"""SELECT pi.PopID, pi.PlanetaryInstallationID, SUM(CAST(pi.Amount AS REAL)) Amount, {fields}
                  FROM FCT_PopulationInstallations pi
                  JOIN FCT_Population p ON p.GameID = pi.GameID AND p.PopulationID = pi.PopID
                  {catalogue}
                 WHERE pi.GameID = ? AND p.RaceID = ? AND pi.Amount > 0
                 GROUP BY pi.PopID, pi.PlanetaryInstallationID
                 ORDER BY Name COLLATE NOCASE, pi.PlanetaryInstallationID""",
            (game_id, race_id),
        )
        facilities = {}
        for row in rows:
            installation_id = row["PlanetaryInstallationID"]
            name = clean_text(row["Name"]) or f"Installation #{installation_id}"
            amount = finite_number(row["Amount"])
            if row["PopID"] not in records or amount is None:
                continue
            facilities.setdefault(row["PopID"], []).append({
                "id": installation_id, "name": name, "amount": amount,
                "roles": capabilities_for(name, dict(row)), "unitBuildCost": finite_number(row["Cost"]),
            })
        return facilities

    def event_types(self):
        types = {}
        if self.supports("DIM_EventType", "EventTypeID Description"):
            for row in self.db.execute("SELECT EventTypeID, Description FROM DIM_EventType"):
                key = event_type_key(row["EventTypeID"])
                if key is None:
                    continue
                label = clean_text(row["Description"])
                kind, _ = EVENT_TYPES.get((row["EventTypeID"], label.casefold()), ("aurora-event", label))
                types[key] = {"label": label or f"Aurora event #{row['EventTypeID']}", "kind": kind}
        return types

    def historical_events(self, game, race_id, systems, bodies, colonies, event_types, warnings):
        if not self.supports("FCT_GameLog", "GameID RaceID SMOnly Time IncrementID EventType MessageText SystemID PopulationID"):
            warnings.append("The selected save does not expose a compatible player event log.")
            return {}
        has_catalogue = self.supports("DIM_EventType", "EventTypeID Description")
        catalogue_join = "LEFT JOIN DIM_EventType d ON d.EventTypeID = l.EventType" if has_catalogue else ""
        description = "d.Description" if has_catalogue else "NULL AS Description"
        rows = self.db.execute(
            f"""SELECT l.IncrementID, l.Time, l.EventType, l.MessageText, l.SystemID, l.PopulationID, {description}
                 FROM FCT_GameLog l {catalogue_join}
                WHERE l.GameID = ? AND l.RaceID = ? AND l.SMOnly = 0
                ORDER BY l.Time""",
            (game["GameID"], race_id),
        )
        events = {}
        snapshot_date = game_day(game["StartYear"], game["GameTime"])
        people = EventPeople(self.db, self.supports, game["GameID"], race_id,
                             lambda value: game_day(game["StartYear"], value), snapshot_date)
        terrain_names = {}
        if self.supports("DIM_PlanetaryTerrain", "TerrainID Name"):
            terrain_fields = self.optional_columns("DIM_PlanetaryTerrain", "d", "Abbreviation")
            for terrain in self.db.execute(f"SELECT d.TerrainID, d.Name, {terrain_fields} FROM DIM_PlanetaryTerrain d"):
                label = clean_text(terrain["Name"])
                if label:
                    item = {"id": terrain["TerrainID"], "name": label, "abbreviation": clean_text(terrain["Abbreviation"]) or None}
                    terrain_names[label.casefold()] = item if label.casefold() not in terrain_names else None
        body_names = {}
        for body in bodies.values():
            index = body_names.setdefault(body["systemId"], {})
            name = body["name"].casefold()
            index[name] = body if name not in index else None
        for row in rows:
            system_id = row["SystemID"] or None
            if system_id is not None and system_id not in systems:
                continue
            type_id = event_type_key(row["EventType"])
            day = game_day(game["StartYear"], row["Time"])
            if type_id is None or not day:
                continue
            source_type = event_types.setdefault(type_id, {"label": f"Aurora event #{row['EventType']}", "kind": "aurora-event"})
            type_label = source_type["label"]
            kind, label = EVENT_TYPES.get((row["EventType"], clean_text(row["Description"]).casefold()),
                                          ("aurora-event", type_label))
            title = label
            if system_id is not None:
                title += " · " + systems[system_id]["name"]
            colony = colonies.get(row["PopulationID"])
            if colony is not None and colony["systemId"] != system_id:
                colony = None
            if kind == "aurora-event":
                summary = clean_text(row["MessageText"]) or "Aurora recorded this event in the player's game log."
                details, specific = {}, {}
            elif kind == "terraforming":
                summary, details = terraforming_detail(row["EventType"], row["MessageText"])
                specific = details
            else:
                summary, details = log_summary(kind, row["EventType"], row["MessageText"], colony, body_names.get(system_id, {}))
                recorded, specific = scope_detail(kind, row["EventType"], row["MessageText"], systems.get(system_id))
                if recorded:
                    summary = recorded
                    details.update(specific)
            if kind == "terraforming" or (kind == "terrain" and specific):
                site = clean_text(details.get("reportedLocation") or details.get("bodyName")).casefold()
                body = body_names.get(system_id, {}).get(site)
                if colony and (not site or site in {colony["name"].casefold(), colony["bodyName"].casefold()}):
                    body = bodies.get(colony["bodyId"])
                if body:
                    matching_colony = colony if colony and colony["bodyId"] == body["bodyId"] else None
                    details.update(bodyId=body["bodyId"], bodyName=body["name"],
                                   locationLabel=location_label(body["name"], systems[system_id]["name"]))
                    context = terrain_site_context(body, matching_colony, snapshot_date)
                    if context:
                        details["currentContext"] = context
            if kind == "research" and specific:
                site = details["reportedLocation"].casefold()
                local_body = body_names.get(system_id, {}).get(site)
                if colony and site in {colony["bodyName"].casefold(), colony["name"].casefold()}:
                    local_body = bodies.get(colony["bodyId"])
                    context = research_site_context(colony, snapshot_date)
                    if context:
                        details["currentContext"] = context
                if local_body:
                    details.update(bodyId=local_body["bodyId"], bodyName=local_body["name"])
            if kind == "terrain" and specific:
                confirmed = {
                    field: info for field, key in (("previous", "previousTerrain"), ("new", "newTerrain"))
                    if (info := terrain_names.get(details[key].casefold()))
                }
                if confirmed:
                    details["terrainCatalogue"] = confirmed
            if kind == "mineral-exhaustion" and details.get("bodyId") is not None:
                details["locationLabel"] = location_label(details["bodyName"], systems[system_id]["name"])
                matched_colony = colony if colony and colony["bodyId"] == details["bodyId"] else None
                context = terrain_site_context(bodies.get(details["bodyId"]), matched_colony, snapshot_date)
                if context:
                    details["currentContext"] = context
            details = people.enrich(kind, row, details, colony, systems.get(system_id))
            linked_body = {}
            if colony and kind not in {"research", "mineral-exhaustion", "terraforming"} and (
                clean_text(details.get("bodyName", colony["bodyName"])).casefold() == colony["bodyName"].casefold()
            ):
                linked_body = {"bodyId": colony["bodyId"], "bodyName": colony["bodyName"]}
            # Source rows have no primary key. Their fingerprint is independent of the event classification.
            identity = json.dumps(tuple(row), ensure_ascii=False, default=str).encode("utf-8")
            event_id = sha256(identity).hexdigest()
            events[event_id] = {
                "id": event_id, "kind": kind, "title": title, "gameDate": day,
                "typeId": type_id, "typeLabel": type_label,
                "systemId": system_id, "sourceTime": row["Time"],
                "provenance": "aurora-log", "summary": summary,
                "evidence": {
                    "source": "save-log", "eventTypeId": row["EventType"], "eventLabel": label,
                    "systemId": system_id, "gameDate": day, **details, **linked_body,
                },
            }
        link_mining_history(events)
        link_terraforming_history(events)
        return events

    def read_campaign(self, game_id, race_id):
        from academy_data import read_academy_directory
        from colony_data import read_colony_directory
        from commander_data import read_commander_directory
        from discovery_evidence import build_discovery_evidence
        from governor_data import read_governor_directory
        from naval import read_naval_snapshot
        from sector_data import read_sector_directory
        from ship_data import read_ship_snapshot
        from terraforming_data import read_terraforming

        game, identity = self.selection(game_id, race_id)
        warnings = []
        coverage = {}
        systems = self.discover_systems(game, race_id, warnings)
        stars = self.visible_stars(game_id, systems, warnings)
        terrain = self.terrain_definitions()
        bodies = self.visible_bodies(game_id, race_id, systems, stars, coverage, warnings, terrain)
        points, links = self.known_jumps(game_id, race_id, systems, coverage, warnings)
        colonies = self.active_colonies(game_id, race_id, systems, coverage, warnings)
        colony_records = self.colony_records(game_id, race_id, bodies, coverage)
        event_types = self.event_types()
        events = self.historical_events(game, race_id, systems, bodies, colony_records, event_types, warnings)
        campaign = {
            **self.game_card(game), "identity": identity, "startYear": game["StartYear"],
            "gameTime": finite_number(game["GameTime"]), "coverage": coverage,
            "explorationVersion": EXPLORATION_VERSION,
            "dossierEvidenceVersion": DOSSIER_EVIDENCE_VERSION,
            "systems": {str(k): v for k, v in systems.items()},
            "stars": {str(k): v for k, v in stars.items()},
            "bodies": {str(k): v for k, v in bodies.items()},
            "jumpPoints": {str(k): v for k, v in points.items()},
            "jumps": links, "colonies": {str(k): v for k, v in colonies.items()},
            "colonyRecords": {str(k): v for k, v in colony_records.items()},
            "warnings": warnings, "events": events, "eventTypes": event_types,
        }
        campaign["discoveryEvidence"] = build_discovery_evidence(self, campaign, race_id)
        campaign["colonyDirectory"] = read_colony_directory(self, game_id, race_id, systems, bodies, coverage["colonies"])
        campaign["naval"] = read_naval_snapshot(self, game_id, race_id, systems, bodies)
        campaign["shipDetails"] = read_ship_snapshot(self, game_id, race_id, game["StartYear"], campaign["naval"])
        campaign["commanderDirectory"] = read_commander_directory(self, game, race_id, campaign)
        campaign["academyDirectory"] = read_academy_directory(self, game, race_id, campaign)
        campaign["governorDirectory"] = read_governor_directory(self, game, race_id, campaign)
        campaign["sectorDirectory"] = read_sector_directory(self, game, race_id, campaign)
        campaign["terraforming"] = read_terraforming(self, game_id, race_id, campaign)
        gas_rules = ("FrozenGas", "AtmosphericGas", "AtmosphereRequired")
        available = [self.supports("DIM_PlanetaryTerrain", column) for column in gas_rules]
        campaign["terraforming"]["terrainCatalogue"] = {
            "gasRules": True if all(available) else (None if any(available) else False),
            "terrains": list(terrain.values()),
        }
        return campaign
