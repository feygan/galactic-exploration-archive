"""Offline, save-backed estimates for Aurora terraforming orders."""

from copy import copy
from dataclasses import dataclass
from datetime import date, timedelta
from math import ceil, floor, isfinite, pi

from source import ArchiveError


EARTH_SURFACE_KM2 = 511_187_128
EARTH_CAPACITY_MILLIONS = 12_000
KELVIN_OFFSET = 273.15
WATER_ATM_PER_PERCENT = 0.025
WATER_TRANSFER_PER_YEAR = 0.1
SECONDS_PER_YEAR = 365 * 86400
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


def colonisation_block(body, species):
    if body.get("bodyType") in ("Gas giant", "Superjovian") or body.get("bodyTypeId") in (4, 5):
        return "Gas giants and superjovians have no colonisable surface."
    if body.get("fixedBody") is True:
        return "Aurora marks this body as fixed and uninhabitable."
    gravity, ideal, tolerance = (number(source.get(key)) for source, key in (
        (body, "gravityEarth"), (species, "gravityG"), (species, "gravityToleranceG"),
    ))
    if gravity is not None and ideal is not None and tolerance is not None and gravity > ideal + tolerance:
        return f"Gravity of {gravity:g} g exceeds the species maximum of {ideal + tolerance:g} g."
    return None


def terraforming_block(body, species):
    reason = colonisation_block(body, species)
    gravity = number(body.get("gravityEarth"))
    if reason is None and gravity is not None and gravity < 0.1:
        return "Aurora blocks atmospheric terraforming below 0.1 g."
    return reason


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


def body_colony_cost(body, snapshot):
    """Assess the saved orbit position without requiring a rate or running the planner."""
    species = (snapshot or {}).get("species") or {}
    if reason := terraforming_block(body, species):
        return {"colonyCost": None, "terraformable": False, "limitingFactor": reason}
    result = {"colonyCost": None, "terraformable": None, "limitingFactor": None}
    gases = (snapshot or {}).get("gases") or []
    if (not complete_tolerances(species) or number(body.get("gravityEarth")) is None
            or number(body.get("surfaceTemperatureC")) is None
            or species["breathingGasId"] not in {gas["gasId"] for gas in gases}):
        return result
    start = saved_state(body, gases)
    if start is None:
        return result
    climate = Climate(body, snapshot, None)
    cost, limiting = climate.penalty(start, *climate.measured_weather(start))
    return {"colonyCost": cost, "terraformable": True, "limitingFactor": limiting}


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
                gas: amount for gas, amount in state.gases.items() if amount > EPSILON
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
        """Model the first construction cycle that trips the absolute pressure cutoff."""
        if (measured_start and self.body["surfaceTemperatureC"] <= self.vapour_threshold) or not self.stays_vapour(state):
            return None
        vapour = state.gases.get(self.water, 0)
        surface = state.hydro * WATER_ATM_PER_PERCENT
        change = target_mass - (surface + vapour)
        direction = 1 if change > 0 else -1

        cycle = self.capacity["cycleYears"]
        amount = self.capacity["rate"] * cycle
        evaporation = WATER_TRANSFER_PER_YEAR * cycle
        ticks = max(1, floor(abs(change) / amount + 0.5))
        # Adding a gas absent from the table creates its entry before the first target check.
        if direction > 0 and vapour <= EPSILON and surface <= EPSILON:
            ticks = max(2, ticks)

        def conditions(tick):
            evaporated = min(surface, tick * evaporation)
            air = max(0, vapour + direction * tick * amount + evaporated)
            return State(state.gases | {self.water: air}, (surface - evaporated) / WATER_ATM_PER_PERCENT)

        before, after = conditions(ticks - 1), conditions(ticks)
        air_before, air_after = before.gases[self.water], after.gases[self.water]
        wanted_air = target_mass - after.hydro * WATER_ATM_PER_PERCENT
        cutoff = round(wanted_air, 8)
        if direction > 0:
            if not air_before <= cutoff < air_after:
                cutoff = round((air_before + air_after) / 2, 8)
            valid = 0 < cutoff and air_before <= cutoff < air_after
        else:
            # Evaporation can briefly raise vapour pressure even during removal.
            earlier_low = min(air_before, conditions(1).gases[self.water]) if ticks > 1 else air_before
            if not air_after <= cutoff < earlier_low:
                cutoff = round((earlier_low + air_after) / 2, 8)
            valid = (0 < cutoff and air_after <= cutoff < earlier_low
                     and (air_after > EPSILON or after.hydro <= EPSILON))
        if not valid:
            return None

        # Test the stage across the orbit, around the depletion of the surface reservoir,
        # and at a conservative low-pressure/low-hydro state between the endpoints.
        depleted = ceil(surface / evaporation)
        samples = {1, ticks // 2, ticks - 1, ticks}
        samples.update(tick for tick in (depleted - 1, depleted) if 0 < tick < ticks)
        minimum = State(state.gases | {self.water: min(vapour, air_after)}, after.hydro)
        if not self.stays_vapour(minimum) or any(not self.stays_vapour(conditions(tick)) for tick in samples):
            return None
        state.gases, state.hydro = after.gases, after.hydro
        return cutoff, ticks * cycle

    def advance_water(self, state, years):
        if self.water is None:
            return
        temperature, pressure, _active = self.weather(state)
        phase = self.phase(temperature)
        vapour = state.gases.get(self.water, 0)
        if phase == "Vapour":
            transfer = -min(state.hydro * WATER_ATM_PER_PERCENT, WATER_TRANSFER_PER_YEAR * years)
        else:
            vapour_target = pressure * state.hydro / 10_000 if phase == "Liquid" else 0
            if vapour > vapour_target:
                transfer = min(vapour - vapour_target, WATER_TRANSFER_PER_YEAR * years,
                               max(0, 100 - state.hydro) * WATER_ATM_PER_PERCENT)
            else:
                transfer = -min(vapour_target - vapour, state.hydro * WATER_ATM_PER_PERCENT)
        state.gases[self.water] = max(0, vapour - transfer)
        state.hydro = max(0, min(100, state.hydro + transfer / WATER_ATM_PER_PERCENT))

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


def capacity(body, snapshot, settings):
    colonies = [colony for colony in snapshot.get("colonies", {}).values() if colony.get("bodyId") == body["bodyId"]]
    actual_ground = sum(value_or(colony.get("groundUnits"), 0) for colony in colonies)
    actual_orbit = sum(value_or(colony.get("orbitalUnits"), 0) for colony in colonies)
    effective_ground = sum(value_or(colony.get("groundEffectiveUnits"), value_or(colony.get("groundUnits"), 0))
                           for colony in colonies)
    effective_orbit = sum(value_or(colony.get("orbitalEffectiveUnits"), value_or(colony.get("orbitalEstimatedUnits"),
                          value_or(colony.get("orbitalWorkingUnits"), value_or(colony.get("orbitalUnits"), 0)))) for colony in colonies)
    ground, orbit = settings["installations"], settings["orbitalModules"]
    if ground is not None:
        effective_ground = ground * (effective_ground / actual_ground if actual_ground else 1)
    if orbit is not None:
        effective_orbit = orbit * (effective_orbit / actual_orbit if actual_orbit else 1)
    surface_ratio = 4 * pi * body["radiusKm"] ** 2 / EARTH_SURFACE_KM2
    rate = (effective_ground + effective_orbit) * snapshot["rateAtmPerUnitYear"] * snapshot["gameSpeed"] / surface_ratio
    cycle_seconds = number(snapshot.get("constructionCycleSeconds"))
    if cycle_seconds is None or cycle_seconds <= 0:
        cycle_seconds = 5 * 86400

    def infrastructure(field):
        values = [number(colony.get(field)) for colony in colonies]
        return sum(values) if all(value is not None for value in values) else None

    return {
        "rate": rate, "installations": ground if ground is not None else actual_ground,
        "orbitalModules": orbit if orbit is not None else actual_orbit,
        "groundEffectiveUnits": effective_ground, "orbitalEffectiveUnits": effective_orbit,
        "groundUnavailable": ground is None and any(colony.get("groundUnits") is None for colony in colonies),
        "orbitalUnavailable": orbit is None and any(colony.get("orbitalUnits") is None for colony in colonies),
        "groundEstimate": any(colony.get("groundEffectiveUnits") is None for colony in colonies),
        "orbitalEstimate": any(colony.get("orbitalEffectiveUnits") is None for colony in colonies),
        "cycleYears": cycle_seconds / SECONDS_PER_YEAR,
        "infrastructure": infrastructure("infrastructure"), "colonies": colonies,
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


def simulate(climate, start, proposed, route, day):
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
        automatic = climate.hot_water_order(state, target, measured_start=not steps)
        target_atm, years = automatic if automatic else (0, climate.work_water(state, target))
        if years > EPSILON:
            if automatic:
                dose_completed = target == desired_water
                mode = {"waterOrderMode": "automatic-pressure"}
            else:
                mode = {"waterOrderMode": "fleet-message", "fleetMessage": {
                    "delaySeconds": max(1, ceil(years * SECONDS_PER_YEAR)),
                    "etaDate": date_after(day, elapsed + years),
                }}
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
    if climate.water is not None:
        settle = abs(proposed.hydro - state.hydro) * WATER_ATM_PER_PERCENT / WATER_TRANSFER_PER_YEAR
        old_hydro = state.hydro
        if settle > EPSILON:
            before = state.clone()
            for _ in range(8):
                climate.advance_water(state, settle / 8)
            if abs(state.hydro - proposed.hydro) < abs(old_hydro - proposed.hydro) - EPSILON:
                record(None, "wait", None, settle)
            else:
                state = before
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
    return {"route": route, "years": elapsed, "steps": steps, "projected": climate.metrics(state)}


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


def plan(body, inputs, request):
    targets = approval(request)
    settings = {key: request_number(request, key, None, 1_000_000) for key in ("installations", "orbitalModules")}
    result = {
        "status": "unavailable", "reached": False, "target": targets, "current": None, "projected": None,
        "steps": [], "years": None, "route": None, "alternatives": [], "effectiveRateAtmPerYear": None,
        "assumptions": [], "orbit": {"mode": targets["orbitMode"], "label": ORBIT_LABELS[targets["orbitMode"]],
                                       "available": False, "selectedPosition": None, "distanceAu": None,
                                       "fractionFromPeriapsis": None},
    }
    species = (inputs or {}).get("species") or {}
    gases = (inputs or {}).get("gases") or []
    blocked = terraforming_block(body, species)

    def unavailable(message):
        if blocked:
            return result | {"status": "unreachable", "details": blocked,
                             "targetAssessment": {"blockingReasons": [blocked]}}
        return result | {"details": message}

    if not (inputs and inputs.get("available") and gases):
        return unavailable("Sync Aurora to load the terraforming technology, species and gas definitions.")
    if not complete_tolerances(species):
        return unavailable("This save does not provide the selected species' complete environmental tolerances.")
    if any(number(body.get(key)) is None for key in (
        "radiusKm", "gravityEarth", "baseTemperatureC", "surfaceTemperatureC", "atmospherePressureAtm", "hydrospherePercent",
    )) or body["radiusKm"] <= 0 or not 0 <= body["hydrospherePercent"] <= 100:
        return unavailable("The selected body has incomplete physical survey data.")
    if any(number(inputs.get(key)) is None for key in ("rateAtmPerUnitYear", "gameSpeed")):
        return unavailable("The save does not provide a terraforming rate and game speed.")
    start = saved_state(body, gases)
    if start is None or species["breathingGasId"] not in {gas["gasId"] for gas in gases}:
        return unavailable("The selected body has incomplete atmospheric composition data.")
    climate = reference_climate(Climate(body, inputs, settings), start, targets)
    result["orbit"] = orbit_manifest(climate)
    if targets["orbitMode"] != "whole-orbit" and not result["orbit"]["available"]:
        return unavailable("The save is missing the orbital data needed for this planning point. Use Whole orbit to calculate with the available conditions.")
    current = climate.metrics(start, measured=True)
    current_projection = climate.metrics(start, measured=True, project_point=True) if climate.point else current
    automatic_hydro = targets["hydroPercent"] is None
    targets["hydroAutomatic"] = automatic_hydro
    if automatic_hydro:
        permitted = targets["colonyCost"] / max(EPSILON, climate.colonisation_skill)
        if climate.oxygen:
            targets["hydroPercent"] = max(start.hydro, 20 - 10 * permitted)
        elif climate.breathing in (climate.named.get("ammonia"), climate.named.get("sulphur dioxide")):
            # Their liquid-water limit is the strictest phase constraint.
            coefficient = 1 if climate.breathing == climate.named.get("sulphur dioxide") else 0.1
            targets["hydroPercent"] = min(start.hydro, permitted / coefficient)
        else:
            targets["hydroPercent"] = start.hydro
        targets["hydroPercent"] = round(targets["hydroPercent"], 6)
    for colony in climate.capacity["colonies"]:
        if colony.get("speciesId") == species.get("speciesId") and number(colony.get("colonyCost")) is not None:
            current["recordedColonyCost"] = colony["colonyCost"]
            break
    rate = climate.capacity["rate"]
    result.update(
        current=current, projected=current_projection, effectiveRateAtmPerYear=round(rate, 10),
        assumptions=[
            "Estimates compare routes at constant tech and output. Long water forecasts group construction cycles. "
            "In-game cycle timing can shift the actual dose at an alarm or pressure cutoff.",
            "Water transfer estimates include surface water and atmospheric vapour. Automatic pressure targets use a modelled hot stage "
            "that keeps water airborne. A fleet message marks the forecast switch point for other water stages.",
            "Future thermal and phase changes are estimates. Check the next sync before switching orders.",
        ],
        capacity={key: climate.capacity[key] for key in
                  ("installations", "orbitalModules", "groundEffectiveUnits", "orbitalEffectiveUnits")},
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
        result["assumptions"].append("The route assumes the body's combined capacity works on the listed gas in each stage.")
    if any(settings[key] is not None for key in settings):
        result["assumptions"].append("Proposed capacity uses current known output modifiers. Where no baseline exists it assumes full staffing and no bonus.")
    if climate.capacity["groundEstimate"] and climate.capacity["installations"] > 0:
        result["assumptions"].append("Some ground output modifiers are unavailable. Those installations use nominal capacity until a fuller sync is available.")
    if climate.capacity["orbitalEstimate"] and climate.capacity["orbitalModules"] > 0:
        result["assumptions"].append("Orbital output uses the available crew and damage records. Naval admin range bonuses may change it.")
    if climate.capacity["groundUnavailable"] or climate.capacity["orbitalUnavailable"]:
        result["assumptions"].append("Some terraforming capacity is unavailable in this save. The schedule uses known units and proposed overrides.")
    for colony in climate.capacity["colonies"]:
        gas = climate.gases.get(colony.get("gasId"))
        target = number(colony.get("targetAtm"))
        if gas is not None and colony.get("action") in ("add", "remove"):
            result.setdefault("orders", []).append({
                "colonyId": colony["colonyId"], "gas": gas["name"], "gasId": gas["gasId"],
                "action": colony["action"], "targetAtm": target,
            })
    currently_meets = not score(current, targets)[0]
    already_distinctive = artistic_penalty(current, start, climate, "distinctive") < EPSILON
    if blocked:
        return result | {"status": "unreachable", "details": blocked,
                         "targetAssessment": target_assessment(current, targets, climate, blocked)}
    if currently_meets and (targets["preference"] != "distinctive" or already_distinctive) and (
            targets["orbitMode"] != "best-habitability" or current["wholeOrbitColonyCost"] == 0 or rate <= 0):
        return result | {"status": "ready", "reached": True, "details": "The current environment already meets the targets.",
                         "route": "Current atmosphere", "years": 0,
                         "targetAssessment": target_assessment(current, targets, climate)}
    if rate <= 0:
        message = "There is no active terraforming capacity. Enter proposed installations or orbital modules to compare a future project."
        return result | {"details": message, "targetAssessment": target_assessment(current, targets, climate, message)}
    if climate.water is None and abs(start.hydro - targets["hydroPercent"]) > HYDRO_TOLERANCE:
        message = "The gas catalogue does not include water vapour, so a change in water coverage cannot be estimated."
        return result | {"details": message, "targetAssessment": target_assessment(current, targets, climate, message)}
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
        (simulate(candidate_climate, start, candidate, route, inputs.get("gameDate")), candidate_climate)
        for _ranking, candidate, candidate_climate in candidates for route in ROUTES
    ]
    if not estimates:
        message = "No compatible atmosphere could be modelled for this species and body."
        return result | {"status": "unreachable", "details": message,
                         "targetAssessment": target_assessment(current, targets, climate, message)}

    prefer_automatic = body["surfaceTemperatureC"] > climate.vapour_threshold and climate.stays_vapour(start)

    def ranking(estimate):
        item, _reference = estimate
        rank = route_rank(item["projected"], targets, item["years"], start, climate)
        if not prefer_automatic:
            return rank
        # Rank after the physical outcome, ahead of speed or any aesthetic tiebreaker.
        alarms = sum(step.get("waterOrderMode") == "fleet-message" for step in item["steps"])
        return (*rank[:5], alarms, *rank[5:])

    choice = min(estimates, key=ranking)
    chosen, reference = choice
    reached = not ranking(choice)[0]
    if currently_meets and not reached:
        return result | {"status": "ready", "reached": True, "details": "The current environment already meets the targets.",
                         "route": "Current atmosphere", "years": 0,
                         "targetAssessment": target_assessment(current, targets, climate)}
    initial = {"route": "Current atmosphere", "years": 0, "steps": [], "projected": current_projection}, climate
    initial_gaps = score(initial[0]["projected"], targets)[1:]
    chosen_gaps = score(chosen["projected"], targets)[1:]
    if not reached and initial_gaps != chosen_gaps and all(a <= b for a, b in zip(initial_gaps, chosen_gaps)):
        chosen, reference = initial
    alternates = [min((estimate for estimate in estimates if estimate[0]["route"] == route), key=ranking)
                  for route in ROUTES]
    assessment = target_assessment(chosen["projected"], targets, reference)
    detail = "Fastest modelled route to the targets."
    if not reached:
        detail = " ".join(assessment["blockingReasons"]) or "The closest modelled plan leaves at least one target unmet."
    elif targets["orbitMode"] == "best-habitability":
        detail = "Modelled compromise with the lowest peak colony cost among routes meeting the targets."
    elif targets["preference"] == "preserve-native":
        detail = "Modelled route that meets the targets while retaining the most compatible native gas."
    elif targets["preference"] == "distinctive":
        detail = "Modelled route to the targets with an alternative buffer mix."
    elif prefer_automatic and any(step.get("waterOrderMode") == "automatic-pressure" for step in chosen["steps"]):
        detail = "Modelled route to the targets with an automatic water pressure cutoff."
    if reference.point != climate.point:
        result["current"] = reference.metrics(start, measured=True)
        if saved_cost is not None:
            result["current"]["recordedColonyCost"] = saved_cost
    result.update(chosen)
    result.update(
        status="ready" if reached else "unreachable", reached=reached, years=round(chosen["years"], 5),
        details=detail, orbit=orbit_manifest(reference), targetAssessment=assessment,
        alternatives=[
            {"route": estimate[0]["route"], "years": round(estimate[0]["years"], 5), "reached": not ranking(estimate)[0]}
            for estimate in alternates
        ],
    )
    return result
