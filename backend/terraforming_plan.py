"""Offline, save-backed estimates for Aurora terraforming orders."""

from copy import copy
from dataclasses import dataclass
from datetime import date, timedelta
from math import ceil, floor, isfinite, pi, prod

from source import ArchiveError
from terrain_forecast import empty_selection, terrain_options


EARTH_SURFACE_KM2 = 511_187_128
AURORA_PI = 3.1416
EARTH_CAPACITY_MILLIONS = 12_000
ATMOSPHERE_RETENTION_GRAVITY_G = 0.1
KELVIN_OFFSET = 273.15
WATER_ATM_PER_PERCENT = 0.025
WATER_TRANSFER_PER_YEAR = 0.1
SECONDS_PER_YEAR = 365 * 86400
SECONDS_PER_DAY = 86400
PRESSURE_PRECISION = 100_000_000
WATER_CUTOFF_CYCLES = 2400
HYDRO_TOLERANCE = 0.1
TEMPERATURE_TOLERANCE = 0.1
EPSILON = 1e-7
PREFERENCES = {"fastest", "preserve-native", "distinctive"}
ORBIT_LABELS = {
    "whole-orbit": "Whole orbit", "periapsis": "Nearest point", "apoapsis": "Farthest point",
    "midpoint": "Orbital midpoint", "best-habitability": "Best orbital compromise",
}
ROUTES = ("Water first", "Climate first", "Water in stages")
BUFFERS = ("argon", "neon", "helium", "krypton", "kyrpton", "xenon")


def number(value):
    if type(value) in (int, float) and abs(value) < 1e30 and isfinite(value):
        return float(value)
    return None


def value_or(value, fallback):
    parsed = number(value)
    return parsed if parsed is not None else fallback


def request_number(request, key, default, maximum, *, minimum=0):
    supplied = request.get(key, default)
    if supplied is None and default is None:
        return None
    value = number(supplied)
    if value is None or not minimum <= value <= maximum:
        label = "a final temperature in °C" if key == "targetTemperatureC" else key
        raise ArchiveError("input_invalid", f"Enter {label} between {minimum} and {maximum}.")
    return value


def approval(request):
    preference = request.get("atmospherePreference", "fastest")
    if not isinstance(preference, str) or preference not in PREFERENCES:
        raise ArchiveError("input_invalid", "Select a supported atmosphere preference.")
    orbit = request.get("orbitMode", "whole-orbit")
    if not isinstance(orbit, str) or orbit not in ORBIT_LABELS:
        raise ArchiveError("input_invalid", "Select a supported orbital planning point.")
    return {
        "colonyCost": request_number(request, "targetCost", 0, 100),
        "hydroPercent": request_number(request, "targetHydro", None, 100),
        "temperatureC": request_number(request, "targetTemperatureC", None, 2000, minimum=-KELVIN_OFFSET),
        "orbitMode": orbit,
        "preference": preference,
    }


def pressure_between(lower, upper):
    """Return an enterable positive cutoff in the game's half-open interval."""
    if upper <= lower:
        return None
    midpoint = round((lower + upper) / 2, 8)
    edge = max(1, ceil(lower * PRESSURE_PRECISION)) / PRESSURE_PRECISION
    for value in (midpoint, edge):
        if 0 < value and lower <= value < upper:
            return value
    return None


def surface_block(body):
    if body.get("bodyType") in ("Gas giant", "Superjovian") or body.get("bodyTypeId") in (4, 5):
        return "Gas giants and superjovians have no colonisable surface."
    if body.get("fixedBody") is True:
        return "Aurora marks this body as fixed and uninhabitable."
    return None


def colonisation_block(body, species):
    if reason := surface_block(body):
        return reason
    gravity, ideal, tolerance = (number(source.get(key)) for source, key in (
        (body, "gravityEarth"), (species, "gravityG"), (species, "gravityToleranceG"),
    ))
    if gravity is not None and ideal is not None and tolerance is not None and gravity > ideal + tolerance:
        return f"Gravity of {gravity:g} g exceeds the species maximum of {ideal + tolerance:g} g."
    return None


def terraforming_block(body, *, has_colony=False):
    if not has_colony and (reason := surface_block(body)):
        return reason
    gravity = number(body.get("gravityEarth"))
    if gravity is not None and gravity < ATMOSPHERE_RETENTION_GRAVITY_G:
        return "Aurora blocks atmospheric terraforming below 0.1 g."
    return None


def colony_cost_suffix(body, species):
    gravity, ideal, tolerance = (number(source.get(key)) for source, key in (
        (body, "gravityEarth"), (species, "gravityG"), (species, "gravityToleranceG"),
    ))
    if None in (gravity, ideal, tolerance):
        return None
    if gravity < ideal - tolerance:
        return "LG" if gravity < ATMOSPHERE_RETENTION_GRAVITY_G else "LGR"
    return "N" if gravity < ATMOSPHERE_RETENTION_GRAVITY_G else None


def complete_tolerances(species):
    return all(number(species.get(key)) is not None for key in (
        "breathingGasId", "breathingTargetAtm", "breathingToleranceAtm", "maxPressureAtm", "temperatureC",
        "temperatureToleranceC", "gravityG", "gravityToleranceG",
    )) and species["maxPressureAtm"] > 0 and species["temperatureToleranceC"] > 0


def saved_state(body, gases):
    rows = (body.get("atmosphere") or {}).get("gases")
    catalog = {gas["gasId"] for gas in gases}
    hydro, pressure = number(body.get("hydrospherePercent")), number(body.get("atmospherePressureAtm"))
    if (not isinstance(rows, list) or hydro is None or not 0 <= hydro <= 100 or pressure is None
            or any(row.get("gasId") not in catalog or number(row.get("partialPressureAtm")) is None for row in rows)
            or (not rows and pressure > EPSILON)):
        return None
    return State({row["gasId"]: max(0, row["partialPressureAtm"]) for row in rows}, hydro)


def body_colony_cost(body, snapshot, *, has_colony=False):
    """Assess the saved orbit position without requiring a rate or running the planner."""
    species = (snapshot or {}).get("species") or {}
    reason = colonisation_block(body, species)
    atmosphere_block = terraforming_block(body, has_colony=has_colony)
    gravity_known = number(body.get("gravityEarth")) is not None
    surface_known = body.get("bodyTypeId") is not None or body.get("bodyType") not in (None, "Unknown")
    habitability_known = (gravity_known and surface_known and number(species.get("gravityG")) is not None
                          and number(species.get("gravityToleranceG")) is not None)
    colonisable = False if reason else (True if habitability_known else None)
    result = {"colonyCost": None, "colonyCostSuffix": None if reason else colony_cost_suffix(body, species),
              "colonisable": colonisable, "limitingFactor": reason,
              "terraformable": False if atmosphere_block else (True if gravity_known else None),
              "terraformingReason": atmosphere_block}
    gases = (snapshot or {}).get("gases") or []
    if (reason or not complete_tolerances(species) or not gravity_known
            or number(body.get("surfaceTemperatureC")) is None
            or species["breathingGasId"] not in {gas["gasId"] for gas in gases}):
        return result
    start = saved_state(body, gases)
    if start is None:
        return result
    climate = Climate(body, snapshot, None)
    cost, limiting = climate.penalty(start, *climate.measured_weather(start))
    return result | {"colonyCost": cost, "colonisable": True, "limitingFactor": limiting}


@dataclass
class State:
    gases: dict
    hydro: float

    def clone(self):
        return State(self.gases.copy(), self.hydro)


@dataclass(frozen=True)
class OrbitPoint:
    fraction: float
    base_c: float
    distance_au: float | None


class Climate:
    minimum_modelled_gas = EPSILON

    def __init__(self, body, snapshot, settings):
        self.body = body
        self.species = snapshot["species"]
        self.gases = {item["gasId"]: item for item in snapshot["gases"]}
        self.named = {item["name"].casefold(): key for key, item in self.gases.items()}
        self.water = self.named.get("water vapour", self.named.get("water vapor"))
        self.breathing = self.species["breathingGasId"]
        self.oxygen = self.breathing == self.named.get("oxygen")
        self.aestusium = self.named.get("aestusium")
        self.frigusium = self.named.get("frigusium")
        self.thermal_gases = {gas for gas in (self.aestusium, self.frigusium) if gas is not None}
        self.surface_ratio = 4 * pi * value_or(body.get("radiusKm"), 0) ** 2 / EARTH_SURFACE_KM2
        self.gravity = body["gravityEarth"]
        self.tidally_locked = bool(body.get("tidallyLocked")) and body.get("bodyClass") != 2 and (
            "moon" not in (body.get("bodyType") or "").casefold()
        )
        self.low_gravity = self.gravity < self.species["gravityG"] - self.species["gravityToleranceG"]
        self.colonisation_block = colonisation_block(body, self.species)
        self.cannot_colonise = self.colonisation_block is not None
        self.albedo = value_or(body.get("albedo"), 1)
        self.anti_dust = 1 + max(0, value_or(body.get("dustLevel"), 0)) / 20_000
        self.ice_threshold = 245 - KELVIN_OFFSET
        self.vapour_threshold = 369 - KELVIN_OFFSET
        self.started_icy = (body.get("hydrosphereType") or "").casefold() == "ice sheet"
        self.base_c = value_or(body.get("baseTemperatureC"), body["surfaceTemperatureC"])
        self.orbit = body.get("orbitalTemperatureContext") or {}
        self.orbit_mode = "whole-orbit"
        self.point = None
        self.orbital_dampening = any(number(item.get("freezingPointC")) is not None
                                    and number(item.get("boilingPointC")) is not None
                                    and item["freezingPointC"] != item["boilingPointC"] for item in self.gases.values())
        self.colonisation_skill = value_or(snapshot.get("colonizationSkill"), 1)
        self.capacity = capacity(body, snapshot, settings) if settings is not None else None

    def phase(self, temperature):
        if temperature > self.vapour_threshold:
            return "Vapour"
        if temperature <= self.ice_threshold:
            return "Ice sheet"
        return "Liquid"

    def freeze_cutoff(self, gas):
        definition = self.gases[gas]
        return value_or(definition.get("freezingPointC"), value_or(definition.get("boilingPointC"), -KELVIN_OFFSET))

    def weather(self, state, base_c=None):
        if base_c is None:
            if self.point is not None:
                return self.point_weather(state, self.point)
            base_c = self.base_c
        temperature = self.body["surfaceTemperatureC"]
        pressure, unfrozen = 0, {}
        # A few bounded passes approximate feedback from freezing and the ice albedo change.
        for _ in range(6):
            unfrozen = {
                gas: amount for gas, amount in state.gases.items() if amount > self.minimum_modelled_gas
                and temperature >= self.freeze_cutoff(gas)
            }
            pressure = sum(unfrozen.values())
            heating = sum(amount for gas, amount in unfrozen.items() if self.gases[gas].get("greenhouse"))
            cooling = sum(amount for gas, amount in unfrozen.items() if self.gases[gas].get("antiGreenhouse"))
            ice_delta = int(self.started_icy) - int(self.phase(temperature) == "Ice sheet")
            albedo = max(0.01, self.albedo + ice_delta * 0.0015 * state.hydro)
            updated = max(1, (base_c + KELVIN_OFFSET) * min(3, 1 + pressure / 10 + heating) * albedo
                          / min(3, self.anti_dust + cooling)) - KELVIN_OFFSET
            if abs(updated - temperature) < 0.0001:
                temperature = updated
                break
            temperature = updated
        return temperature, pressure, unfrozen

    def measured_weather(self, state):
        frozen = {gas["gasId"] for gas in self.body["atmosphere"]["gases"] if gas.get("frozenOut")}
        return (self.body["surfaceTemperatureC"], self.body["atmospherePressureAtm"],
                {gas: amount for gas, amount in state.gases.items() if gas not in frozen})

    def toxicity(self, gas):
        catalogue = self.gases[gas].get("toxicity") or {}
        return catalogue.get(str(self.breathing), catalogue.get(self.breathing)) or {}

    def penalty(self, state, temperature, pressure, unfrozen):
        if self.cannot_colonise:
            return None, self.colonisation_block
        species = self.species
        deviation = species["temperatureToleranceC"]
        limit = species["maxPressureAtm"]
        thermal = max(0, abs(temperature - species["temperatureC"]) - deviation) / deviation
        if self.tidally_locked:
            thermal /= 5
        breath_atm = unfrozen.get(self.breathing, 0)
        gap = abs(breath_atm - species["breathingTargetAtm"]) - species["breathingToleranceAtm"]
        breathing_cost = 2 if pressure <= EPSILON or gap > EPSILON or breath_atm / pressure > 0.3 + EPSILON else 0
        water_cost = max(0, (20 - state.hydro) / 10) if self.oxygen else 0
        if self.breathing in (self.named.get("ammonia"), self.named.get("sulphur dioxide")):
            sulphur = self.breathing == self.named.get("sulphur dioxide")
            phase = self.phase(temperature)
            if phase == "Liquid":
                water_cost = state.hydro * (1 if sulphur else 0.1)
            elif phase == "Ice sheet" and sulphur:
                water_cost = state.hydro * 0.05
            if self.water is not None and unfrozen.get(self.water, 0) > EPSILON:
                water_cost = max(water_cost, 3 if sulphur else 2)
        factors = {
            "Temperature": thermal,
            "Atmospheric pressure": max(2, pressure / limit) if pressure > limit + EPSILON else 0,
            "Breathing gas": breathing_cost,
            "Water coverage": water_cost,
            "Low gravity": 1 if self.low_gravity else 0,
        }
        if pressure > EPSILON:
            for gas, amount in unfrozen.items():
                if gas == self.breathing:
                    continue
                rule = self.toxicity(gas)
                cutoff = number(rule.get("cutoffPercent"))
                if cutoff is not None and amount / pressure * 100 > cutoff + EPSILON:
                    factors[f"{self.gases[gas]['name']} concentration"] = value_or(rule.get("rating"), 0)
        reason, raw = max(factors.items(), key=lambda item: item[1])
        cost = round(round(raw, 4) * self.colonisation_skill, 6)
        return cost, reason if cost else None

    def metrics(self, state, *, measured=False, project_point=False):
        current = self.measured_weather(state) if measured else self.weather(state, self.base_c)
        point = self.point_weather(state, self.point, current) if self.point is not None else current
        temperature, pressure, unfrozen = current if measured and not project_point else point
        current_cost, current_reason = self.penalty(state, *current)
        point_cost, point_reason = self.penalty(state, *point)
        whole_cost, whole_reason = current_cost, current_reason
        whole_known = True
        if whole_cost is not None:
            if point_cost > whole_cost:
                whole_cost, whole_reason = point_cost, point_reason
            for fraction in (0, 1):
                limit = self.orbit_point(fraction)
                if limit is None:
                    whole_known = False
                    continue
                orbital_cost, orbital_reason = self.penalty(state, *self.point_weather(state, limit, current))
                if orbital_cost > whole_cost:
                    whole_cost, whole_reason = orbital_cost, orbital_reason
        cost, limiting = ((whole_cost, whole_reason) if self.orbit_mode == "whole-orbit"
                          else (point_cost, point_reason))
        density = self.species.get("populationDensityModifier")
        planet = None
        support = None
        if self.cannot_colonise:
            planet = support = 0
        elif density is not None and density > 0:
            water_factor = max(0.01, (100 - state.hydro) / 25) if state.hydro > 75 else 1
            planet = max(0.05, EARTH_CAPACITY_MILLIONS * self.surface_ratio * density * water_factor
                         / (5 if self.tidally_locked else 1))
            infrastructure = self.capacity["infrastructure"]
            support_cost = whole_cost if self.orbit_mode == "best-habitability" else cost
            if support_cost <= 0:
                support = planet
            elif infrastructure is not None:
                per_million = ceil(100 * support_cost * (2 if self.low_gravity else 1) / density)
                support = min(planet, infrastructure / per_million)
        return {
            "colonyCost": cost, "currentColonyCost": current_cost,
            "wholeOrbitColonyCost": whole_cost if whole_known else None,
            "wholeOrbitLimitingFactor": whole_reason if whole_known else None,
            "hydroPercent": round(state.hydro, 4), "temperatureC": round(temperature, 3),
            "atmosphereAtm": round(pressure, 8), "hydrosphereType": self.phase(temperature) if state.hydro > 0 else "None",
            "populationCapacityMillions": round(planet, 5) if planet is not None else None,
            "supportedPopulationMillions": round(support, 5) if support is not None else None,
            "limitingFactor": limiting, "lowGravity": self.low_gravity,
            "gases": [
                {"gasId": gas, "name": self.gases[gas]["name"], "partialPressureAtm": round(amount, 8),
                 "frozenOut": gas not in unfrozen}
                for gas, amount in sorted(state.gases.items(), key=lambda pair: (-pair[1], pair[0])) if amount > EPSILON
            ],
        } | ({
            "pointTemperatureC": round(point[0], 3), "pointColonyCost": point_cost,
            "pointAtmosphereAtm": round(point[1], 8), "pointHydroPercent": round(state.hydro, 4),
            "pointHydrosphereType": self.phase(point[0]) if state.hydro > 0 else "None",
        } if self.point is not None else {})

    def orbit_point(self, fraction):
        near, far = (number(self.orbit.get(key)) for key in ("periapsisAu", "apoapsisAu"))
        near_c, far_c = (number(self.body.get(key)) for key in ("periapsisBaseTemperatureC", "apoapsisBaseTemperatureC"))
        luminosity = number(self.orbit.get("starLuminositySolar"))
        distance = None
        if near is not None and far is not None and 0 < near <= far:
            distance = near + (far - near) * fraction
            if luminosity is not None and luminosity > 0:
                return OrbitPoint(fraction, max(4, 255 * luminosity ** 0.25 / distance ** 0.5) - KELVIN_OFFSET, distance)
        if fraction in (0, 1):
            base = near_c if fraction == 0 else far_c
            return OrbitPoint(fraction, base, distance) if base is not None else None
        if near_c is not None and far_c is not None and min(near_c, far_c) > -KELVIN_OFFSET:
            # Temperature in Kelvin scales with inverse square root of distance.
            inverse_temperature_squared = ((1 - fraction) / (near_c + KELVIN_OFFSET) ** 2
                                           + fraction / (far_c + KELVIN_OFFSET) ** 2)
            return OrbitPoint(fraction, inverse_temperature_squared ** -0.5 - KELVIN_OFFSET, distance)
        return None

    def point_weather(self, state, point, reference=None):
        base = point.base_c
        midpoint = self.orbit_point(0.5) if self.orbital_dampening else None
        if midpoint is not None:
            temperature, pressure, _unfrozen = reference if reference is not None else self.weather(state, self.base_c)
            dampening = min(0.5, pressure * 0.1)
            if self.phase(temperature) == "Liquid":
                dampening += min(0.3, state.hydro * 0.003)
            period = number(self.orbit.get("periodYears"))
            if period is None and self.body.get("bodyClass") != 2:
                period = value_or(self.body.get("orbitalPeriodHours"), 0) / 8760
            if period is not None and period > 1:
                dampening /= period ** 0.5
            base += (midpoint.base_c - base) * dampening
        return self.weather(state, base)

    def with_point(self, point):
        climate = copy(self)
        climate.point = point
        return climate

    def best_point(self, state, ideal):
        """Prefer low local CC and the closest possible comfortable temperature."""
        reference = self.weather(state, self.base_c)
        evaluations = {}

        def evaluate(fraction):
            point = self.orbit_point(fraction)
            conditions = self.point_weather(state, point, reference)
            cost, _reason = self.penalty(state, *conditions)
            evaluations[fraction] = ((cost if cost is not None else float("inf"),
                                      abs(conditions[0] - ideal), abs(fraction - 0.5)), point)
            return conditions[0]

        temperatures = {fraction: evaluate(fraction) for fraction in (0, 0.25, 0.5, 0.75, 1)}
        for first, second in zip(temperatures, tuple(temperatures)[1:]):
            t_first, t_second = temperatures[first], temperatures[second]
            if min(t_first, t_second) < ideal < max(t_first, t_second):
                increasing = t_second > t_first
                for _ in range(12):
                    middle = (first + second) / 2
                    if (evaluate(middle) < ideal) == increasing:
                        first = middle
                    else:
                        second = middle
        return min(evaluations.values(), key=lambda entry: entry[0])[1]

    def water_mass(self, state):
        return state.hydro * WATER_ATM_PER_PERCENT + state.gases.get(self.water, 0)

    def stays_vapour(self, state):
        reference = self.weather(state, self.base_c)
        if reference[0] <= self.vapour_threshold:
            return False
        points = [self.orbit_point(position) for position in (0, 0.25, 0.5, 0.75, 1)]
        if any(point is None for point in points):
            # A saved hot reading cannot rule out a cooler season on an unknown orbit.
            return not self.orbit and self.body.get("bodyClass") != 2 and number(self.body.get("eccentricity")) == 0
        return all(self.point_weather(state, point, reference)[0] > self.vapour_threshold for point in points)

    def hot_water_order(self, state, target_mass, *, measured_start=False):
        """Keep the existing native pressure stop for reliably gaseous water stages."""
        if (measured_start and self.body["surfaceTemperatureC"] <= self.vapour_threshold) or not self.stays_vapour(state):
            return None
        projected = state.clone()
        result = self.native_water_order(projected, target_mass, measured_start=measured_start)
        if result is None:
            return None
        minimum = State(
            state.gases | {self.water: min(state.gases.get(self.water, 0), projected.gases[self.water])},
            min(state.hydro, projected.hydro),
        )
        if not self.stays_vapour(minimum):
            return None
        state.gases, state.hydro = projected.gases, projected.hydro
        return result

    def native_water_order(self, state, target_mass, *, measured_start=False):
        """Find the closest dose Aurora can stop with a positive vapour cutoff."""
        first_mass = self.water_mass(state)
        adding = target_mass > first_mass
        rate = self.capacity["rate"]
        cycle = self.capacity["cycleYears"]
        clock = 0
        candidate = state.clone()
        chosen = None
        best_gap = abs(target_mass - first_mass)
        previous_high, previous_low = 0, float("inf")
        # One extra check may be needed when Aurora creates the vapour entry.
        ideal_cycles = ceil(best_gap / (rate * cycle))
        max_cycles = min(WATER_CUTOFF_CYCLES, ideal_cycles + max(3, ideal_cycles // 4))
        for index in range(max_cycles):
            if index == 0 and measured_start:
                world_interval = self.capacity["firstCycleYears"]
                clock = self.capacity["firstTurnYears"]
            else:
                world_interval = cycle
                clock += cycle
            self.advance_water(candidate, world_interval, measured=measured_start and index == 0)
            air_before = candidate.gases.get(self.water, 0)
            change = rate * world_interval
            air_after = air_before + change if adding else max(0, air_before - change)
            candidate.gases[self.water] = air_after
            cutoff = None
            if adding and air_before > 0:
                cutoff = pressure_between(previous_high, air_after)
                previous_high = max(previous_high, air_after)
            elif not adding and air_after > 0 and air_after < air_before:
                cutoff = pressure_between(air_after, min(previous_low, air_before))
                previous_low = min(previous_low, air_after)

            new_mass = self.water_mass(candidate)
            gap = abs(target_mass - new_mass)
            if cutoff is not None and gap + EPSILON < best_gap:
                chosen = (cutoff, clock, candidate.clone())
                best_gap = gap
            crossed_target = new_mass >= target_mass if adding else new_mass <= target_mass
            if (chosen and crossed_target) or (not adding and index > 0 and air_before == 0 and
                                               self.phase(self.weather(candidate)[0]) == "Ice sheet"):
                break
        if chosen is None:
            return None
        cutoff, elapsed, projected = chosen
        state.gases, state.hydro = projected.gases, projected.hydro
        return cutoff, elapsed

    def advance_water(self, state, years, *, measured=False):
        if self.water is None:
            return
        temperature, pressure, _active = self.measured_weather(state) if measured else self.weather(state)
        phase = self.phase(temperature)
        vapour = state.gases.get(self.water, 0)
        if phase == "Vapour":
            state.gases[self.water] = vapour + min(state.hydro * WATER_ATM_PER_PERCENT, WATER_TRANSFER_PER_YEAR * years)
            state.hydro -= (state.gases[self.water] - vapour) / WATER_ATM_PER_PERCENT
            return
        if phase == "Liquid":
            humidity = pressure * state.hydro / 10_000
        else:
            humidity = 0
        condensed = min(max(0, vapour - humidity), WATER_TRANSFER_PER_YEAR * years)
        state.hydro += condensed / WATER_ATM_PER_PERCENT
        vapour -= condensed
        if phase == "Liquid" and state.hydro > 0:
            humidity = max(0, pressure - condensed) * state.hydro / 10_000
            evaporated = min(state.hydro * WATER_ATM_PER_PERCENT, max(0, humidity - vapour))
            state.hydro -= evaporated / WATER_ATM_PER_PERCENT
            vapour += evaporated
        state.gases[self.water] = vapour

    def settle_water(self, state):
        """Forecast the eventual coverage, including an overshooting cutoff."""
        if self.water is None:
            return 0
        initial = state.hydro
        exposure = max(state.gases.get(self.water, 0), state.hydro * WATER_ATM_PER_PERCENT)
        interval = max(self.capacity["cycleYears"], exposure / (48 * WATER_TRANSFER_PER_YEAR))
        for _ in range(52):
            hydro, vapour = state.hydro, state.gases.get(self.water, 0)
            self.advance_water(state, interval)
            if abs(hydro - state.hydro) < EPSILON and abs(vapour - state.gases.get(self.water, 0)) < EPSILON:
                break
        return abs(initial - state.hydro) * WATER_ATM_PER_PERCENT / WATER_TRANSFER_PER_YEAR

    def gas_work(self, state, gas, target):
        old = state.gases.get(gas, 0)
        years = abs(target - old) / self.capacity["rate"]
        divisions = max(1, min(54, ceil(years * 12)))
        for index in range(divisions):
            state.gases[gas] = old + (target - old) * (index + 1) / divisions
            self.advance_water(state, years / divisions)
        return years

    def work_water(self, state, target_mass):
        change = target_mass - self.water_mass(state)
        rate = self.capacity["rate"]
        if change > 0:
            years = change / rate
            cycle = self.capacity["cycleYears"]
            full_cycles, remaining = divmod(years, cycle)
            batch_size = max(1, ceil(full_cycles / 720))
            vapour_per_cycle = rate * cycle
            while full_cycles:
                count = min(batch_size, full_cycles)
                self.advance_water(state, cycle)
                if count > 1:
                    # Approximate long runs in groups, leaving the final injection airborne.
                    state.gases[self.water] = state.gases.get(self.water, 0) + vapour_per_cycle * (count - 1)
                    self.advance_water(state, cycle * (count - 1))
                state.gases[self.water] = state.gases.get(self.water, 0) + vapour_per_cycle
                full_cycles -= count
            if remaining > 0:
                self.advance_water(state, remaining)
                state.gases[self.water] = state.gases.get(self.water, 0) + rate * remaining
            return years
        years = 0
        # In the game, removing atmospheric water can draw from the surface only after evaporation.
        # Use the saved production interval where available to estimate repeated liquid replenishment.
        interval = self.capacity["cycleYears"]
        for _ in range(120):
            remaining = self.water_mass(state) - target_mass
            if remaining <= EPSILON:
                break
            temperature, pressure, _active = self.weather(state)
            vapour = state.gases.get(self.water, 0)
            phase = self.phase(temperature)
            refill_rate = {
                "Ice sheet": 0, "Liquid": pressure * state.hydro / 10_000 / interval,
                "Vapour": WATER_TRANSFER_PER_YEAR,
            }[phase]
            if vapour <= EPSILON and refill_rate <= EPSILON:
                break
            volume = min(remaining, max(remaining / 16, 0.001))
            elapsed = max(volume / rate, (volume - vapour) / refill_rate if refill_rate else 0)
            if volume > vapour and refill_rate <= EPSILON:
                volume, elapsed = vapour, vapour / rate
            surface_draw = min(max(0, volume - vapour), state.hydro * WATER_ATM_PER_PERCENT)
            state.gases[self.water] = max(0, vapour - volume)
            state.hydro -= surface_draw / WATER_ATM_PER_PERCENT
            self.advance_water(state, elapsed)
            years += elapsed
        return years


def construction_timing(snapshot, settings):
    minimum = value_or(snapshot.get("constructionCycleSeconds"), 5 * SECONDS_PER_DAY - 1)
    recent_turn = number(snapshot.get("recentIncrementSeconds"))
    recent_cycle = number(snapshot.get("actualConstructionTurnSeconds"))
    chosen_days = settings.get("constructionTurnDays")
    if chosen_days is not None:
        turn = round(chosen_days * SECONDS_PER_DAY)
        source = "planned-turn"
    elif recent_cycle and recent_cycle > 0:
        turn = recent_cycle
        source = "recent-construction"
    elif recent_turn and recent_turn > 0:
        turn = recent_turn
        source = "recent-increment"
    else:
        turn = max(1, minimum + 1)
        source = "minimum-estimate"
    elapsed = max(0, value_or(snapshot.get("constructionElapsedSeconds"), 0))
    cycle = turn * max(1, floor(minimum / turn) + 1)
    until_first = turn * max(1, floor((minimum - elapsed) / turn) + 1)
    return {
        "cycleYears": cycle / SECONDS_PER_YEAR,
        "firstTurnYears": until_first / SECONDS_PER_YEAR,
        "firstCycleYears": (elapsed + until_first) / SECONDS_PER_YEAR,
        "constructionTurnDays": turn / SECONDS_PER_DAY,
        "firstConstructionDays": until_first / SECONDS_PER_DAY,
        "effectiveConstructionDays": cycle / SECONDS_PER_DAY,
        "firstConstructionOutputDays": (elapsed + until_first) / SECONDS_PER_DAY,
        "constructionElapsedSeconds": number(snapshot.get("constructionElapsedSeconds")),
        "minimumConstructionSeconds": number(snapshot.get("constructionCycleSeconds")),
        "recentConstructionSeconds": recent_cycle,
        "constructionTimingSource": source,
    }


def planned_facility_count(request):
    supplied = request.get("plannedGroundFacilities")
    if supplied is None or supplied == "":
        return None
    value = number(supplied)
    if value is None or not value.is_integer() or not 0 <= value <= 2**53 - 1:
        raise ArchiveError("input_invalid", "Enter a non-negative whole number of planned ground facilities.")
    return int(value)


def fully_staffed_ground_output(count, body, snapshot, colony):
    """Replace the site's ground facilities and workforce, preserving other output factors."""
    notes = [f"The forecast uses {count:,} fully staffed standard ground terraforming "
             f"{'facility' if count == 1 else 'facilities'}."]
    if count == 0:
        return 0, False, notes
    weight = number(snapshot.get("standardGroundFacilityWeight"))
    estimated = weight is None
    if weight is None:
        weight = 1
        notes.append("The standard facility's output is unavailable in the save. The forecast assumes one terraforming unit per facility.")
    # The save reader truncates the combined installation value to whole units.
    units = int(count * weight)
    radiation = number(body.get("radiationLevel"))
    radiation_factor = max(0, 1 - radiation / 10000) if radiation is not None else None
    if colony:
        factors = {
            "planetary governor": number(colony.get("governorBonus")),
            "sector governor": number(colony.get("sectorGovernorModifier")),
            "radiation": value_or(colony.get("radiationModifier"), radiation_factor),
            "stability": number(colony.get("stability")),
            "political production": number(colony.get("politicalProductionModifier")),
        }
    else:
        factors = {
            "sector governor": number((snapshot.get("sectorGovernorModifiers") or {}).get(str(body.get("systemId")))),
            "radiation": radiation_factor,
        }
        estimated = True
        notes.append("The forecast assumes a future colony with neutral planetary governor, stability and political production modifiers.")
    missing = [label for label, factor in factors.items() if factor is None]
    if missing:
        estimated = True
        notes.append(f"Unavailable modifiers ({', '.join(missing)}) use a neutral multiplier of 1.")
    return units * prod(factor for factor in factors.values() if factor is not None), estimated, notes


def capacity(body, snapshot, settings):
    colonies = [colony.copy() for colony in (snapshot.get("colonies") or {}).values()
                if colony.get("bodyId") == body["bodyId"]]
    radius = number(body.get("radiusKm"))
    size = EARTH_SURFACE_KM2 / (4 * AURORA_PI * radius ** 2) if radius and radius > 0 else None
    tech, speed = number(snapshot.get("rateAtmPerUnitYear")), number(snapshot.get("gameSpeed"))
    scale = tech * speed * size if None not in (tech, speed, size) else None
    gases = {gas["gasId"]: gas["name"] for gas in snapshot.get("gases") or ()}
    water = next((identity for identity, name in gases.items() if name.casefold() in ("water vapour", "water vapor")), None)

    def output(colony):
        ground = value_or(colony.get("groundEffectiveUnits"), value_or(colony.get("groundEstimatedUnits"),
                          value_or(colony.get("groundUnits"), 0)))
        orbit = value_or(colony.get("orbitalEffectiveUnits"), value_or(colony.get("orbitalEstimatedUnits"),
                         value_or(colony.get("orbitalWorkingUnits"), value_or(colony.get("orbitalUnits"), 0))))
        return ground, orbit

    operating = None
    selected = settings.get("operatingColonyId")
    if selected is not None:
        operating = next((colony for colony in colonies if colony["colonyId"] == selected), None)
        if operating is None:
            raise ArchiveError("selection_invalid", "Select an operating colony on this body.")
    elif colonies:
        def priority(colony):
            units = sum(output(colony))
            using_water = water is not None and colony.get("gasId") == water and colony.get("action") == "add"
            return (units <= 0, not using_water, -units, colony["colonyId"])
        operating = min(colonies, key=priority)
    source = operating or {}
    actual_ground = number(source.get("groundUnits")) if operating else 0
    actual_orbit = number(source.get("orbitalUnits")) if operating else 0
    effective_ground, effective_orbit = output(source)
    synced_rate = (effective_ground + effective_orbit) * scale if scale is not None else None
    planned = settings.get("plannedGroundFacilities")
    planning_notes = []
    ground_estimate = operating is not None and source.get("groundEffectiveUnits") is None
    ground, orbit = settings.get("installations"), settings.get("orbitalModules")
    if planned is not None:
        effective_ground, ground_estimate, planning_notes = fully_staffed_ground_output(planned, body, snapshot, operating)
    elif ground is not None:
        effective_ground = ground * (effective_ground / actual_ground if actual_ground else 1)
    if orbit is not None:
        effective_orbit = orbit * (effective_orbit / actual_orbit if actual_orbit else 1)
    rate = (effective_ground + effective_orbit) * scale if scale is not None else None
    orders = []
    for colony in colonies:
        ground_output, orbital_output = output(colony)
        colony.update(
            operating=colony is operating,
            effectiveRateAtmPerYear=(ground_output + orbital_output) * scale if scale is not None else None,
            groundRateAtmPerYear=ground_output * scale if scale is not None else None,
            orbitalRateAtmPerYear=orbital_output * scale if scale is not None else None,
        )
        gas_id = colony.get("gasId")
        if gas_id in gases and colony.get("action") in ("add", "remove"):
            orders.append({"colonyId": colony["colonyId"], "colonyName": colony.get("name"), "gasId": gas_id,
                           "gas": gases[gas_id], "action": colony["action"], "targetAtm": number(colony.get("targetAtm")),
                           "operating": colony["operating"]})

    def infrastructure(field):
        values = [number(colony.get(field)) for colony in colonies]
        return sum(values) if all(value is not None for value in values) else None

    return construction_timing(snapshot, settings) | {
        "rate": rate, "grossRateAtmPerYear": rate, "rateAtmPerUnitYear": tech, "gameSpeed": speed,
        "plannedGroundFacilities": planned, "planningAssumptions": planning_notes, "syncedRateAtmPerYear": synced_rate,
        "groundRateAtmPerYear": effective_ground * scale if scale is not None else None,
        "orbitalRateAtmPerYear": effective_orbit * scale if scale is not None else None,
        "surfaceMultiplier": size, "installations": ground if ground is not None else actual_ground,
        "orbitalModules": orbit if orbit is not None else actual_orbit,
        "groundEffectiveUnits": effective_ground, "orbitalEffectiveUnits": effective_orbit,
        "groundUnavailable": planned is None and ground is None and actual_ground is None,
        "orbitalUnavailable": orbit is None and actual_orbit is None,
        "groundEstimate": ground_estimate,
        "orbitalEstimate": operating is not None and source.get("orbitalEffectiveUnits") is None,
        "operatingColonyId": source.get("colonyId"), "operatingColonyName": source.get("name"),
        "infrastructure": infrastructure("infrastructure"), "colonies": colonies, "orders": orders,
    }


def set_buffer(gases, amount, carrier, climate, native):
    if amount <= 0 or carrier is None:
        return
    if carrier == "distinctive":
        gas = next((climate.named[name] for name in BUFFERS if name in climate.named
                    and climate.named[name] != native and climate.freeze_cutoff(climate.named[name])
                    <= climate.species["temperatureC"] and not climate.toxicity(climate.named[name]).get("rating")), None)
        if gas is not None:
            portion = amount * 0.3
            gases[gas] = gases.get(gas, 0) + portion
            amount -= portion
        carrier = native
    if carrier is not None:
        gases[carrier] = gases.get(carrier, 0) + amount


def climate_adjustment(climate, state, target_temperature, *, balance_orbit=False):
    def estimate():
        if balance_orbit:
            reference = climate.weather(state, climate.base_c)
            return sum(climate.point_weather(state, climate.orbit_point(fraction), reference)[0]
                       for fraction in (0, 1)) / 2
        return climate.weather(state)[0]

    present = estimate()
    if abs(present - target_temperature) <= 0.001:
        return
    cooler = present > target_temperature
    gas = climate.frigusium if cooler else climate.aestusium
    if gas is None:
        return
    original = state.gases.get(gas, 0)
    end = original + 3
    state.gases[gas] = end
    extreme_temperature = estimate()
    if (cooler and extreme_temperature >= present) or (not cooler and extreme_temperature <= present):
        state.gases[gas] = original
        return
    if (cooler and extreme_temperature > target_temperature) or (not cooler and extreme_temperature < target_temperature):
        return
    start = original
    for _ in range(20):
        midpoint = (start + end) / 2
        state.gases[gas] = midpoint
        current = estimate()
        reached = current <= target_temperature if cooler else current >= target_temperature
        if reached:
            end = midpoint
        else:
            start = midpoint
    state.gases[gas] = end


def finish_water_profile(climate, state):
    if climate.water is None:
        return state
    state.gases.pop(climate.water, None)
    temperature, pressure, _active = climate.weather(state)
    if climate.phase(temperature) == "Liquid":
        fraction = state.hydro / 10_000
        state.gases[climate.water] = pressure * fraction / (1 - fraction)
    return state


def dry_candidates(climate, start, targets):
    tolerance = climate.species["breathingToleranceAtm"]
    breath_target = climate.species["breathingTargetAtm"]
    minimum, maximum = max(0, breath_target - tolerance), breath_target + tolerance
    breath = start.gases.get(climate.breathing, 0)
    oxygen_choices = {min(maximum, max(minimum, breath)), breath_target, minimum + min(tolerance, 0.0001)}
    if targets["colonyCost"] >= 2 * climate.colonisation_skill:
        oxygen_choices.add(breath)
    pressure_limit = climate.species["maxPressureAtm"]
    temperature = climate.species["temperatureC"]
    temperature_window = climate.species["temperatureToleranceC"] * (
        1 + (targets["colonyCost"] / max(climate.colonisation_skill, EPSILON)) * (5 if climate.tidally_locked else 1)
    )
    target_temperatures = [temperature, temperature - temperature_window + 0.05, temperature + temperature_window - 0.05]
    if targets["temperatureC"] is not None and targets["temperatureC"] not in target_temperatures:
        ideal = targets["temperatureC"]
        target_temperatures.insert(0, ideal)
        # Leave room for the forecast's final water vapour equilibration to move
        # the temperature slightly without crossing the colony-cost boundary.
        margin = min(0.3, temperature_window / 2)
        target_temperatures.append(max(temperature - temperature_window + margin,
                                       min(temperature + temperature_window - margin, ideal)))
    balance_orbit = (climate.orbit_mode in ("whole-orbit", "best-habitability")
                     and climate.orbit_point(0) is not None and climate.orbit_point(1) is not None
                     and climate.orbit_point(0).base_c != climate.orbit_point(1).base_c)
    neutral = [
        gas for gas, info in climate.gases.items()
        if gas not in (climate.breathing, climate.water) and not info.get("greenhouse") and not info.get("antiGreenhouse")
        and not climate.toxicity(gas).get("rating")
        and info["name"].casefold() != "none"
        and climate.freeze_cutoff(gas) < temperature
    ]
    nitrogen = climate.named.get("nitrogen")
    if nitrogen not in neutral:
        nitrogen = neutral[0] if neutral else None
    native = max(neutral, key=lambda gas: start.gases.get(gas, 0), default=nitrogen)
    if native is not None and not start.gases.get(native):
        native = nitrogen
    carrier = {"fastest": native, "preserve-native": native, "distinctive": "distinctive"}[targets["preference"]]
    ccs = targets["colonyCost"] / max(climate.colonisation_skill, EPSILON)
    harvest = {
        gas for gas in sorted(start.gases) if gas not in (climate.breathing, climate.water)
        and gas not in neutral and climate.toxicity(gas).get("rating", 0) > ccs
    }
    for breathed in sorted(oxygen_choices):
        for keep_thermal in (True, False):
            baseline = {gas: amount for gas, amount in start.gases.items() if gas not in (climate.water, climate.breathing)
                        and gas not in harvest and (keep_thermal or gas in neutral)}
            baseline[climate.breathing] = breathed
            breathable_pressure = breathed / 0.3 + 0.0001
            if ccs >= 2:
                breathable_pressure = min(breathable_pressure, pressure_limit)
            minimum_pressure = max(breathed, breathable_pressure)
            natural = max(minimum_pressure, sum(baseline.values()))
            pressures = {minimum_pressure, natural, min(pressure_limit, max(minimum_pressure, 0.75)),
                         min(pressure_limit, max(minimum_pressure, 1.25))}
            for pressure in sorted(pressures):
                dry = baseline.copy()
                if keep_thermal:
                    for gas in sorted(harvest):
                        cutoff = value_or(climate.toxicity(gas).get("cutoffPercent"), 0)
                        dry[gas] = min(start.gases[gas], cutoff / 100 * pressure * 0.998)
                extra = sum(dry.values()) - pressure
                removable = sorted((gas for gas in dry if gas != climate.breathing),
                                   key=lambda gas: (gas in neutral, -dry[gas], gas))
                for gas in removable if extra > EPSILON else ():
                    reduction = min(dry[gas], extra)
                    dry[gas] -= reduction
                    extra -= reduction
                    if extra <= EPSILON:
                        break
                need = pressure - sum(dry.values())
                if targets["preference"] == "distinctive" and need <= EPSILON:
                    displace_gas = max(neutral, key=lambda gas: dry.get(gas, 0), default=None)
                    displaced = min(dry.get(displace_gas, 0), max(0, pressure - breathed) * 0.1)
                    if displaced > 1e-5:
                        dry[displace_gas] -= displaced
                        need += displaced
                set_buffer(dry, need, carrier, climate, native)
                predicted = State(dry, targets["hydroPercent"])
                yield finish_water_profile(climate, predicted)
                for degrees in target_temperatures:
                    adjusted = predicted.clone()
                    climate_adjustment(climate, adjusted, degrees)
                    yield finish_water_profile(climate, adjusted)
                if balance_orbit:
                    balanced = predicted.clone()
                    climate_adjustment(climate, balanced, temperature, balance_orbit=True)
                    yield finish_water_profile(climate, balanced)
    # Keeping an already viable profile may beat replacing a harmless existing atmosphere.
    if targets["preference"] != "distinctive":
        yield finish_water_profile(climate, State(start.gases.copy(), targets["hydroPercent"]))


def date_after(value, years):
    if not isinstance(value, str):
        return None
    try:
        return (date.fromisoformat(value[:10]) + timedelta(days=ceil(years * 365))).isoformat()
    except (OverflowError, ValueError):
        return None


def simulate(climate, start, proposed, route, day, *, lore):
    state = start.clone()
    elapsed, steps = 0, []
    desired_water = climate.water_mass(proposed)
    dose_completed = False
    dry = set(start.gases) | set(proposed.gases)
    dry.discard(climate.water)
    gas_changes = [gas for gas in sorted(dry)
                   if abs(start.gases.get(gas, 0) - proposed.gases.get(gas, 0)) > 0.00001]
    gas_changes.sort(key=lambda gas: (
        gas not in climate.thermal_gases if route == "Climate first" else gas in climate.thermal_gases,
        proposed.gases.get(gas, 0) - start.gases.get(gas, 0), gas,
    ))

    def record(gas, action, target, years, **extra):
        nonlocal elapsed
        elapsed += years
        steps.append({
            "gasId": gas, "gas": climate.gases[gas]["name"] if gas is not None else "Water settling",
            "action": action, "targetAtm": round(target, 8) if target is not None else None,
            "years": round(years, 5), "cumulativeYears": round(elapsed, 5), "finishDate": date_after(day, elapsed),
            "projected": climate.metrics(state), **extra,
        })

    def work_water(target):
        nonlocal dose_completed
        water_before = climate.water_mass(state)
        change = target - water_before
        if climate.water is None or abs(change) <= 0.00001:
            return
        selected_start = not steps
        automatic = (climate.hot_water_order(state, target, measured_start=selected_start) if lore else
                     climate.native_water_order(state, target, measured_start=selected_start))
        if automatic:
            target_atm, years = automatic
            dose_completed = target == desired_water
            mode = {"waterOrderMode": "automatic-pressure"}
        else:
            years = climate.work_water(state, target)
            if lore and years > EPSILON:
                target_atm = 0
                mode = {"waterOrderMode": "fleet-message", "fleetMessage": {
                    "delaySeconds": max(1, ceil(years * SECONDS_PER_YEAR)),
                    "etaDate": date_after(day, elapsed + years),
                }}
            elif not lore:
                target_atm = None
                mode = {"waterOrderMode": "pressure-unavailable", "waterOrderReason":
                        "No usable pressure cutoff was found for this water stage and construction schedule."}
                dose_completed = target == desired_water
            else:
                return
        record(climate.water, "add" if change > 0 else "remove", target_atm, years,
               waterTransferAtm=round(abs(climate.water_mass(state) - water_before), 8),
               switchHydroPercent=round(state.hydro, 4),
               switchWaterVapourAtm=round(state.gases.get(climate.water, 0), 8),
               **mode)

    if route == "Water first":
        work_water(desired_water)
    elif route == "Water in stages":
        work_water((desired_water + climate.water_mass(start)) / 2)
    for gas in gas_changes:
        target = proposed.gases.get(gas, 0)
        action = "add" if target > state.gases.get(gas, 0) else "remove"
        years = climate.gas_work(state, gas, target)
        record(gas, action, target, years)
    if not dose_completed:
        work_water(desired_water)
    settle = climate.settle_water(state)
    if settle > EPSILON:
        record(None, "wait", None, settle)
    body = " ".join((climate.body.get("name") or f"Body #{climate.body['bodyId']}").split())
    for index, step in enumerate(steps):
        alarm = step.get("fleetMessage")
        if alarm is None:
            continue
        coverage = f"{step['switchHydroPercent']:g}"
        vapour = f"{step['switchWaterVapourAtm']:g}"
        following = steps[index + 1] if index + 1 < len(steps) else None
        if following is None:
            follow_up = "Stop the water order."
        elif following["action"] == "wait":
            follow_up = "Stop the water order and allow the water to settle."
        elif following["gasId"] == climate.water:
            follow_up = "Switch to the next water stage."
        else:
            follow_up = f"Next order: {following['action'].capitalize()} {following['gas']}."
        alarm["message"] = (f"{body} water dose due. Check Hydro Extent (forecast {coverage}%) and Water Vapour "
                            f"(forecast {vapour} atm). {follow_up}")
    return {"route": route, "years": elapsed, "steps": steps, "projected": climate.metrics(state)}, climate, state


def assessed_cost(metrics, mode):
    if mode == "best-habitability":
        return metrics["wholeOrbitColonyCost"], metrics["wholeOrbitLimitingFactor"]
    return metrics["colonyCost"], metrics["limitingFactor"]


def score(metrics, targets):
    cost, _limiting = assessed_cost(metrics, targets["orbitMode"])
    cost_gap = max(0, cost - targets["colonyCost"] - EPSILON) if cost is not None else float("inf")
    hydro_gap = max(0, abs(metrics["hydroPercent"] - targets["hydroPercent"]) - HYDRO_TOLERANCE - EPSILON)
    temperature = metrics.get("pointTemperatureC", metrics["temperatureC"])
    thermal_gap = (max(0, abs(temperature - targets["temperatureC"]) - TEMPERATURE_TOLERANCE - EPSILON)
                   if targets["temperatureC"] is not None else 0)
    return bool(cost_gap or hydro_gap or thermal_gap), cost_gap, hydro_gap, thermal_gap


def artistic_penalty(metrics, start, climate, preference):
    atmos = {item["gasId"]: item["partialPressureAtm"] for item in metrics["gases"] if not item["frozenOut"]}
    if preference == "preserve-native":
        return sum(max(0, amount - atmos.get(gas, 0)) for gas, amount in start.gases.items()
                   if gas != climate.water and not climate.toxicity(gas).get("rating"))
    if preference == "distinctive":
        unusual = sum(atmos.get(climate.named.get(name), 0) for name in BUFFERS)
        return max(0, 0.05 - unusual / max(EPSILON, sum(atmos.values())))
    return 0


def requested_water_cost_floor(climate, targets):
    return max(0, (20 - targets["hydroPercent"]) / 10) * climate.colonisation_skill if climate.oxygen else 0


def route_rank(metrics, targets, years, start, climate):
    missed, cost_gap, hydro_gap, thermal_gap = score(metrics, targets)
    penalty = artistic_penalty(metrics, start, climate, targets["preference"])
    # If the requested water level itself rules out the target CC, preserve that
    # level first and find the least costly way to achieve it.
    water_priority = hydro_gap if requested_water_cost_floor(climate, targets) > targets["colonyCost"] + EPSILON else 0
    if targets["orbitMode"] == "best-habitability":
        cost = value_or(metrics["wholeOrbitColonyCost"], float("inf"))
        local_cost = value_or(metrics["pointColonyCost"], float("inf"))
        ideal = value_or(targets["temperatureC"], climate.species["temperatureC"])
        return (missed, water_priority, cost, hydro_gap, thermal_gap, local_cost, round(penalty, 5),
                round(abs(metrics["pointTemperatureC"] - ideal), 3), years)
    return missed, water_priority, cost_gap, hydro_gap, thermal_gap, round(penalty, 5), years


def reference_climate(climate, state, targets):
    mode = targets["orbitMode"]
    climate.orbit_mode = mode
    if mode == "best-habitability":
        if climate.orbit_point(0) and climate.orbit_point(1):
            preferred = value_or(targets["temperatureC"], climate.species["temperatureC"])
            return climate.with_point(climate.best_point(state, preferred))
        return climate
    fraction = {"periapsis": 0, "midpoint": 0.5, "apoapsis": 1}.get(mode)
    if mode == "whole-orbit" and targets["temperatureC"] is not None:
        fraction = 0.5
    return climate.with_point(climate.orbit_point(fraction)) if fraction is not None else climate


def orbit_manifest(climate):
    mode, point = climate.orbit_mode, climate.point
    position = "Saved orbit position"
    if point is not None:
        near, far = climate.orbit_point(0), climate.orbit_point(1)
        if near and far and abs(near.base_c - far.base_c) <= EPSILON:
            position = "Circular orbit"
        else:
            position = {0: "Nearest point", 0.5: "Orbital midpoint", 1: "Farthest point"}.get(
                point.fraction, "Between nearest and farthest points",
            )
    return {
        "mode": mode, "label": ORBIT_LABELS[mode],
        "available": (bool(climate.orbit_point(0) and climate.orbit_point(1)) if mode == "whole-orbit" else point is not None),
        "selectedPosition": position,
        "fractionFromPeriapsis": round(point.fraction, 6) if point else None,
        "distanceAu": round(point.distance_au, 8) if point and point.distance_au is not None else None,
    }


def target_assessment(metrics, targets, climate, extra=None):
    mode = targets["orbitMode"]
    cost, limiting = assessed_cost(metrics, mode)
    _missed, cost_gap, hydro_gap, thermal_gap = score(metrics, targets)
    hydro, target_temperature = metrics["hydroPercent"], targets["temperatureC"]
    water_floor = requested_water_cost_floor(climate, targets)
    blockers = [extra] if extra else []
    if not extra:
        if water_floor > targets["colonyCost"] + EPSILON:
            blockers.append(f"Water coverage at this target imposes a minimum colony cost of {water_floor:g} for this species.")
        if climate.low_gravity and climate.colonisation_skill > targets["colonyCost"] + EPSILON:
            blockers.append(f"Low gravity sets a minimum colony cost of {climate.colonisation_skill:g} for this species.")
        if cost_gap > 0 and limiting not in (None, "Low gravity", "Water coverage"):
            where = " across the orbit" if mode in ("whole-orbit", "best-habitability") and metrics["wholeOrbitColonyCost"] is not None else ""
            blockers.append(f"{limiting} limits the closest modelled colony cost{where} to {cost:g}." if cost is not None else limiting)
        elif cost_gap > 0 and limiting == "Water coverage" and (not blockers or cost > water_floor + EPSILON):
            blockers.append(f"The attained water coverage limits the closest modelled colony cost to {cost:g}.")
    if not extra and hydro_gap > 0:
        blockers.append(f"The model reaches {hydro:g}% water coverage against the requested {targets['hydroPercent']:g}%.")
    selected_temperature = metrics.get("pointTemperatureC", metrics["temperatureC"])
    if not extra and thermal_gap > 0 and target_temperature is not None:
        species_ideal = climate.species["temperatureC"]
        deviation = climate.species["temperatureToleranceC"]
        thermal_floor = max(0, abs(target_temperature - species_ideal) - deviation) / deviation
        thermal_floor *= climate.colonisation_skill / (5 if climate.tidally_locked else 1)
        if thermal_floor > targets["colonyCost"] + EPSILON:
            blockers.append(f"At {target_temperature:g} °C, temperature alone would impose colony cost {thermal_floor:.4g} for this species.")
        blockers.append(f"The model reaches {selected_temperature:g} °C against the ideal {target_temperature:g} °C.")
    return {
        "colonyCost": {"target": targets["colonyCost"], "achieved": cost, "reached": cost_gap == 0,
                       "scope": "whole-orbit" if mode == "best-habitability" else mode, "limitingFactor": limiting},
        "zeroColonyCost": {"reached": cost == 0, "bestModelled": cost, "limitingFactor": limiting},
        "waterCoverage": {"target": targets["hydroPercent"], "achieved": hydro, "reached": hydro_gap == 0},
        "temperature": ({"target": target_temperature, "achieved": selected_temperature, "reached": thermal_gap == 0,
                         "toleranceC": TEMPERATURE_TOLERANCE} if target_temperature is not None else None),
        "blockingReasons": blockers,
    }


def zero_output_action(body, snapshot, capacity):
    if capacity["rateAtmPerUnitYear"] <= 0:
        return "Research terraforming technology in Aurora, then save, select Sync and Calculate plan."
    if capacity["gameSpeed"] <= 0:
        return "Use a campaign with a positive terraforming speed modifier, then select Sync and Calculate plan."
    if capacity["plannedGroundFacilities"] is not None and capacity["syncedRateAtmPerYear"] > 0:
        return "Clear Planned ground facilities and select Calculate plan to use this site's working terraformers."
    working = [colony for colony in capacity["colonies"]
               if colony["colonyId"] != capacity["operatingColonyId"] and colony["effectiveRateAtmPerYear"] > 0]
    if working:
        colony = working[0]["name"]
        return f"Select {colony} under Colony running the order and select Calculate plan."
    weight = value_or(snapshot.get("standardGroundFacilityWeight"), 1)
    if weight <= 0:
        return "Ground facilities have zero output in this save. Assign working orbital terraformers in Aurora, save and select Sync."
    # Aurora truncates the installation value to whole units before applying the site's modifiers.
    minimum = max(1, ceil(1 / weight))
    site = next((colony for colony in capacity["colonies"] if colony["colonyId"] == capacity["operatingColonyId"]), None)
    possible, _, _ = fully_staffed_ground_output(minimum, body, snapshot, site)
    if possible <= 0:
        return ("The site's modifiers also reduce fully staffed ground facilities to zero. Review its capacity, "
                "or assign working orbital terraformers in Aurora, save and select Sync.")
    quantity = "a positive count" if minimum == 1 else f"at least {minimum} facilities"
    return (f"Enter {quantity} in Planned ground facilities and select Calculate plan, or assign working terraformers "
            "in Aurora, save and select Sync.")


def plan(body, inputs, request):
    targets = approval(request)
    settings = {key: request_number(request, key, None, 1_000_000) for key in ("installations", "orbitalModules")}
    settings["plannedGroundFacilities"] = planned_facility_count(request)
    settings["constructionTurnDays"] = request_number(request, "constructionTurnDays", None, 3650,
                                                       minimum=1 / SECONDS_PER_DAY)
    settings["operatingColonyId"] = request_number(request, "operatingColonyId", None, 2 ** 53 - 1, minimum=1)
    lore = request.get("loreEnabled") is True
    result = {
        "status": "unavailable", "reached": False, "target": targets, "current": None, "projected": None,
        "steps": [], "years": None, "route": None, "alternatives": [], "effectiveRateAtmPerYear": None,
        "assumptions": [], "orbit": {"mode": targets["orbitMode"], "label": ORBIT_LABELS[targets["orbitMode"]],
                                       "available": False, "selectedPosition": None, "distanceAu": None,
                                       "fractionFromPeriapsis": None},
    }
    species = (inputs or {}).get("species") or {}
    gases = (inputs or {}).get("gases") or []
    has_colony = "bodyId" in body and any(colony.get("bodyId") == body["bodyId"]
                                          for colony in ((inputs or {}).get("colonies") or {}).values())
    blocked = terraforming_block(body, has_colony=has_colony)
    if blocked:
        result["terrain"] = empty_selection(body, blocked, "Choose another body with a solid, terraformable surface and at least 0.1 g.")

    def unavailable(message, action, *, terrain_reason=None):
        if blocked:
            return result | {"status": "unreachable", "details": blocked,
                             "targetAssessment": {"blockingReasons": [blocked]}}
        return result | {"details": message, "terrain": empty_selection(body, terrain_reason or message, action)}

    if not (inputs and inputs.get("available") and gases):
        return unavailable("Sync Aurora to load the terraforming technology, species and gas definitions.",
                           "Save in Aurora and select Sync. If these records are missing in that save, open a campaign that includes them.",
                           terrain_reason=("The save is missing " + ", ".join(inputs["missing"]) + "."
                                           if inputs and inputs.get("missing") else
                                           "Terraforming technology, species or gas definitions are missing."))
    if not complete_tolerances(species):
        return unavailable("This save does not provide the selected species' complete environmental tolerances.",
                           "Open a campaign or select a civilisation with complete environmental tolerances for its species.")
    if any(number(body.get(key)) is None for key in (
        "radiusKm", "gravityEarth", "baseTemperatureC", "surfaceTemperatureC", "atmospherePressureAtm", "hydrospherePercent",
    )) or body["radiusKm"] <= 0 or not 0 <= body["hydrospherePercent"] <= 100:
        return unavailable("The selected body has incomplete physical survey data.",
                           "Choose a body with complete survey readings, or save in Aurora and select Sync once those readings are available.")
    if any(number(inputs.get(key)) is None for key in ("rateAtmPerUnitYear", "gameSpeed")):
        return unavailable("The save does not provide a terraforming rate and game speed.",
                           "Open a save that records the civilisation's terraforming rate and the campaign's game speed.")
    start = saved_state(body, gases)
    if start is None or species["breathingGasId"] not in {gas["gasId"] for gas in gases}:
        return unavailable("The selected body has incomplete atmospheric composition data.",
                           "Choose a body or save with complete gas readings and a catalogue entry for the species' breathing gas.")
    climate = reference_climate(Climate(body, inputs, settings), start, targets)
    result["orbit"] = orbit_manifest(climate)
    if targets["orbitMode"] != "whole-orbit" and not result["orbit"]["available"]:
        return unavailable("The save is missing the orbital data needed for this planning point. Use Whole orbit to calculate with the available conditions.",
                           "Choose Whole orbit under Orbital planning basis and select Calculate plan.",
                           terrain_reason="The save lacks the orbital data needed for this planning point.")
    current = climate.metrics(start, measured=True)
    current_projection = climate.metrics(start, measured=True, project_point=True) if climate.point else current
    automatic_hydro = targets["hydroPercent"] is None
    targets["hydroAutomatic"] = automatic_hydro
    if automatic_hydro:
        permitted = targets["colonyCost"] / max(EPSILON, climate.colonisation_skill)
        if climate.cannot_colonise:
            targets["hydroPercent"] = start.hydro
        elif climate.oxygen:
            targets["hydroPercent"] = max(start.hydro, 20 - 10 * permitted)
        elif climate.breathing in (climate.named.get("ammonia"), climate.named.get("sulphur dioxide")):
            # Their liquid-water limit is the strictest phase constraint.
            coefficient = 1 if climate.breathing == climate.named.get("sulphur dioxide") else 0.1
            targets["hydroPercent"] = min(start.hydro, permitted / coefficient)
        else:
            targets["hydroPercent"] = start.hydro
        targets["hydroPercent"] = round(targets["hydroPercent"], 6)
    for colony in climate.capacity["colonies"]:
        saved_cost = number(colony.get("colonyCost"))
        if colony.get("speciesId") == species.get("speciesId") and saved_cost is not None and saved_cost >= 0:
            current["recordedColonyCost"] = saved_cost
            break
    rate = climate.capacity["rate"]
    result.update(
        current=current, projected=current_projection, effectiveRateAtmPerYear=round(rate, 10),
        assumptions=[
            "Estimates compare routes at constant tech and output. Interruptions or different turn lengths can shift the water dose.",
            ("Fleet messages mark the forecast switch point for cold and warm water stages. Stable hot stages use a pressure cutoff."
             if lore else "Water cutoffs use Aurora's construction updates and may settle above or below the requested coverage."),
            "Future thermal and phase changes are estimates. Check the next sync before switching orders.",
        ],
        capacity=climate.capacity,
    )
    if automatic_hydro:
        result["assumptions"].append(f"Water coverage was left on automatic. The model targets {targets['hydroPercent']:g}% for this colony-cost goal.")
    saved_cost, modelled_cost = current.get("recordedColonyCost"), current["currentColonyCost"]
    if saved_cost is not None and modelled_cost is not None and abs(saved_cost - modelled_cost) > 0.01:
        result["assumptions"].append("Aurora's saved colony cost differs from the modelled current cost. The saved figure is from the game's preceding update. Check forecast milestones against Aurora when applying the plan.")
    if targets["orbitMode"] == "whole-orbit" and not result["orbit"]["available"]:
        result["assumptions"].append("Orbital extremes are unavailable; the forecast uses the saved orbital position.")
    if targets["orbitMode"] == "best-habitability":
        result["assumptions"].append("The compromise prioritises the lowest modelled peak colony cost. Its reference point favours low local colony cost and a temperature near the ideal. Infrastructure support uses the peak colony cost.")
    elif targets["orbitMode"] != "whole-orbit":
        result["assumptions"].append("The forecast and infrastructure support use this orbit point. Check the separate whole-orbit colony cost before committing to year-round settlement.")
    elif climate.point:
        result["assumptions"].append("The ideal temperature applies at the orbital midpoint. Colony cost is assessed across the orbit.")
    if targets["temperatureC"] is not None:
        result["assumptions"].append(f"The model treats temperatures within {TEMPERATURE_TOLERANCE:g} °C of the ideal as meeting that target.")
    if len(climate.capacity["colonies"]) > 1:
        colony_name = climate.capacity["operatingColonyName"] or f"colony #{climate.capacity['operatingColonyId']}"
        result["assumptions"].append(f"{colony_name} supplies the planned gas changes. Stop any other active projects that share this atmosphere.")
    if climate.capacity["constructionTimingSource"] == "minimum-estimate" and not lore:
        result["assumptions"].append("No actual turn length is available from the save. Enter your planned turn length for a closer cutoff forecast.")
    if any(settings[key] is not None for key in ("installations", "orbitalModules")):
        result["assumptions"].append("Proposed capacity uses current known output modifiers. Where no baseline exists it assumes full staffing and no bonus.")
    result["assumptions"].extend(climate.capacity["planningAssumptions"])
    if settings["plannedGroundFacilities"] is None and climate.capacity["groundEstimate"] and (climate.capacity["installations"] or 0) > 0:
        result["assumptions"].append("Some ground output modifiers are unavailable. Ground output uses the available factors.")
    if climate.capacity["orbitalEstimate"] and (climate.capacity["orbitalModules"] or 0) > 0:
        result["assumptions"].append("Orbital output uses the available crew, damage and command records.")
    if climate.capacity["groundUnavailable"] or climate.capacity["orbitalUnavailable"]:
        result["assumptions"].append("Some terraforming capacity is unavailable in this save. The schedule uses known units and proposed overrides.")
    result["orders"] = climate.capacity["orders"]
    currently_meets = not score(current, targets)[0]
    already_distinctive = artistic_penalty(current, start, climate, "distinctive") < EPSILON
    if blocked:
        return result | {"status": "unreachable", "details": blocked,
                         "targetAssessment": target_assessment(current, targets, climate, blocked)}
    if currently_meets and (targets["preference"] != "distinctive" or already_distinctive) and (
            targets["orbitMode"] != "best-habitability" or current["wholeOrbitColonyCost"] == 0 or rate <= 0):
        return result | {"status": "ready", "reached": True, "details": "The current environment already meets the targets.",
                         "route": "Current atmosphere", "years": 0,
                         "terrain": terrain_options(climate, start, inputs.get("terrainCatalogue"), measured=True, targets=targets),
                         "targetAssessment": target_assessment(current, targets, climate)}
    if rate <= 0:
        message = ("This plan has no terraforming output. Review Planned ground facilities and the site's modifiers."
                   if settings["plannedGroundFacilities"] is not None else
                   "The selected site has no active terraforming capacity. Enter a planned facility count or sync after assigning terraformers in Aurora.")
        reason = "The forecast needs atmospheric changes, but the operating site's terraforming output is zero."
        action = zero_output_action(body, inputs, climate.capacity)
        return result | {"details": message, "terrain": empty_selection(body, reason, action),
                         "targetAssessment": target_assessment(current, targets, climate, message)}
    if climate.water is None and abs(start.hydro - targets["hydroPercent"]) > HYDRO_TOLERANCE:
        message = "The gas catalogue does not include water vapour, so a change in water coverage cannot be estimated."
        action = (f"Set Target water coverage to the current {start.hydro:g}% and select Calculate plan, "
                  "or open a save with Water Vapour in its gas catalogue.")
        return result | {"details": message, "terrain": empty_selection(body, message, action),
                         "targetAssessment": target_assessment(current, targets, climate, message)}
    best = {}
    for candidate in dry_candidates(climate, start, targets):
        dry_table = {gas: round(amount, 6) for gas, amount in candidate.gases.items() if gas != climate.water and amount > EPSILON}
        identity = tuple(sorted(dry_table.items()))
        if identity in best:
            continue
        estimated_years = (sum(abs(start.gases.get(gas, 0) - dry_table.get(gas, 0))
                               for gas in set(start.gases) | set(dry_table) if gas != climate.water)
                           + abs(climate.water_mass(candidate) - climate.water_mass(start))) / rate
        candidate_climate = reference_climate(climate, candidate, targets) if targets["orbitMode"] == "best-habitability" else climate
        best[identity] = (route_rank(candidate_climate.metrics(candidate), targets, estimated_years, start, climate),
                          candidate, candidate_climate)
    candidates = sorted(best.values(), key=lambda item: item[0])[:12]
    estimates = [
        simulate(candidate_climate, start, candidate, route, inputs.get("gameDate"), lore=lore)
        for _ranking, candidate, candidate_climate in candidates for route in ROUTES
    ]
    if not estimates:
        message = "No compatible atmosphere could be modelled for this species and body."
        action = "Try less restrictive planning targets and select Calculate plan, or choose another body."
        return result | {"status": "unreachable", "details": message, "terrain": empty_selection(body, message, action),
                         "targetAssessment": target_assessment(current, targets, climate, message)}

    prefer_automatic = lore and body["surfaceTemperatureC"] > climate.vapour_threshold and climate.stays_vapour(start)

    def ranking(estimate):
        item, _reference, _state = estimate
        rank = route_rank(item["projected"], targets, item["years"], start, climate)
        unavailable = sum(step.get("waterOrderMode") == "pressure-unavailable" for step in item["steps"])
        # Among equally suitable routes on hot worlds, keep the native stop preferred ahead of speed.
        alarms = sum(step.get("waterOrderMode") == "fleet-message" for step in item["steps"]) if prefer_automatic else 0
        return bool(rank[0] or unavailable), unavailable, *rank[1:5], alarms, *rank[5:]

    choice = min(estimates, key=ranking)
    chosen, reference, final_state = choice
    reached = not ranking(choice)[0]
    if currently_meets and not reached:
        return result | {"status": "ready", "reached": True, "details": "The current environment already meets the targets.",
                         "route": "Current atmosphere", "years": 0,
                         "terrain": terrain_options(climate, start, inputs.get("terrainCatalogue"), measured=True, targets=targets),
                         "targetAssessment": target_assessment(current, targets, climate)}
    initial = {"route": "Current atmosphere", "years": 0, "steps": [], "projected": current_projection}, climate, start
    initial_gaps = score(initial[0]["projected"], targets)[1:]
    chosen_gaps = score(chosen["projected"], targets)[1:]
    if not reached and not ranking(choice)[1] and initial_gaps != chosen_gaps and all(a <= b for a, b in zip(initial_gaps, chosen_gaps)):
        chosen, reference, final_state = initial
    alternates = [min((estimate for estimate in estimates if estimate[0]["route"] == route), key=ranking)
                  for route in ROUTES]
    assessment = target_assessment(chosen["projected"], targets, reference)
    detail = "Fastest modelled route to the targets."
    unavailable_index = next((index for index, step in enumerate(chosen["steps"])
                              if step.get("waterOrderMode") == "pressure-unavailable"), None)
    if unavailable_index is not None:
        reason = chosen["steps"][unavailable_index]["waterOrderReason"]
        result["terrain"] = empty_selection(
            body, reason, "Turn on ‘Enable lore, fleet alarms, reports and artwork’, then select Calculate plan for a timed water stop."
        )
        detail = f"{reason} Enable lore to calculate a fleet-message alarm."
        assessment["blockingReasons"].insert(0, detail)
        for step in chosen["steps"][unavailable_index:]:
            step.update(years=None, cumulativeYears=None, finishDate=None)
    elif not reached:
        detail = " ".join(assessment["blockingReasons"]) or "The closest modelled plan leaves at least one target unmet."
    elif targets["orbitMode"] == "best-habitability":
        detail = "Modelled compromise with the lowest peak colony cost among routes meeting the targets."
    elif targets["preference"] == "preserve-native":
        detail = "Modelled route that meets the targets while retaining the most compatible native gas."
    elif targets["preference"] == "distinctive":
        detail = "Modelled route to the targets with an alternative buffer mix."
    elif any(step.get("waterOrderMode") == "automatic-pressure" for step in chosen["steps"]):
        detail = "Modelled route to the targets with an automatic water pressure cutoff."
    if reference.point != climate.point:
        result["current"] = reference.metrics(start, measured=True)
        if saved_cost is not None:
            result["current"]["recordedColonyCost"] = saved_cost
    result.update(chosen)
    if unavailable_index is None:
        result["terrain"] = terrain_options(reference, final_state, inputs.get("terrainCatalogue"),
                                            measured=final_state is start, targets=targets, initial_state=start)
    result.update(
        status="ready" if reached else "unreachable", reached=reached,
        years=round(chosen["years"], 5) if unavailable_index is None else None,
        details=detail, orbit=orbit_manifest(reference), targetAssessment=assessment,
        alternatives=[
            {"route": estimate[0]["route"], "years": round(estimate[0]["years"], 5) if not ranking(estimate)[1] else None,
             "reached": not ranking(estimate)[0]}
            for estimate in alternates
        ],
    )
    return result
