"""Offline, save-backed estimates for Aurora terraforming orders."""

from dataclasses import dataclass
from datetime import date, timedelta
from math import ceil, isfinite, pi

from source import ArchiveError


EARTH_SURFACE_KM2 = 511_187_128
EARTH_CAPACITY_MILLIONS = 12_000
KELVIN_OFFSET = 273.15
WATER_ATM_PER_PERCENT = 0.025
WATER_TRANSFER_PER_YEAR = 0.1
HYDRO_TOLERANCE = 0.1
EPSILON = 1e-7
PREFERENCES = {"fastest", "preserve-native", "distinctive"}
ROUTES = ("Water first", "Climate first", "Water in stages")
BUFFERS = ("argon", "neon", "helium", "krypton", "kyrpton", "xenon")


def number(value):
    if type(value) in (int, float) and abs(value) < 1e30 and isfinite(value):
        return float(value)
    return None


def value_or(value, fallback):
    parsed = number(value)
    return parsed if parsed is not None else fallback


def request_number(request, key, default, maximum):
    supplied = request.get(key, default)
    if supplied is None and default is None:
        return None
    value = number(supplied)
    if value is None or not 0 <= value <= maximum:
        raise ArchiveError("input_invalid", f"Enter {key} between 0 and {maximum}.")
    return value


def approval(request):
    preference = request.get("atmospherePreference", "fastest")
    if not isinstance(preference, str) or preference not in PREFERENCES:
        raise ArchiveError("input_invalid", "Select a supported atmosphere preference.")
    return {
        "colonyCost": request_number(request, "targetCost", 0, 100),
        "hydroPercent": request_number(request, "targetHydro", None, 100),
        "preference": preference,
    }


@dataclass
class State:
    gases: dict
    hydro: float

    def clone(self):
        return State(self.gases.copy(), self.hydro)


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
        self.surface_ratio = 4 * pi * body["radiusKm"] ** 2 / EARTH_SURFACE_KM2
        self.gravity = body["gravityEarth"]
        self.tidally_locked = bool(body.get("tidallyLocked")) and body.get("bodyClass") != 2 and (
            "moon" not in (body.get("bodyType") or "").casefold()
        )
        self.low_gravity = self.gravity < self.species["gravityG"] - self.species["gravityToleranceG"]
        self.cannot_colonise = (
            body.get("bodyType") in ("Gas giant", "Superjovian")
            or body.get("fixedBody") is True
            or self.gravity > self.species["gravityG"] + self.species["gravityToleranceG"]
        )
        self.albedo = value_or(body.get("albedo"), 1)
        self.anti_dust = 1 + max(0, value_or(body.get("dustLevel"), 0)) / 20_000
        self.ice_threshold = 245 - KELVIN_OFFSET
        self.vapour_threshold = 369 - KELVIN_OFFSET
        self.started_icy = (body.get("hydrosphereType") or "").casefold() == "ice sheet"
        self.base_c = body["baseTemperatureC"]
        self.orbit = body.get("orbitalTemperatureContext") or {}
        self.orbital_dampening = any(number(item.get("freezingPointC")) is not None
                                    and number(item.get("boilingPointC")) is not None
                                    and item["freezingPointC"] != item["boilingPointC"] for item in self.gases.values())
        self.colonisation_skill = value_or(snapshot.get("colonizationSkill"), 1)
        self.capacity = capacity(body, snapshot, settings)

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
        base_c = self.base_c if base_c is None else base_c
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

    def toxicity(self, gas):
        catalogue = self.gases[gas].get("toxicity") or {}
        return catalogue.get(str(self.breathing), catalogue.get(self.breathing)) or {}

    def penalty(self, state, temperature, pressure, unfrozen):
        if self.cannot_colonise:
            return None, "World cannot support this species"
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

    def metrics(self, state, *, measured=False):
        temperature, pressure, unfrozen = self.weather(state)
        if measured:
            temperature = self.body["surfaceTemperatureC"]
            pressure = self.body["atmospherePressureAtm"]
            frozen = {gas["gasId"] for gas in self.body["atmosphere"]["gases"] if gas.get("frozenOut")}
            unfrozen = {gas: amount for gas, amount in state.gases.items() if gas not in frozen}
        current_cost, reason = self.penalty(state, temperature, pressure, unfrozen)
        cost, limiting = current_cost, reason
        if cost is not None:
            for extreme in self.orbital_weather(state, temperature, pressure):
                orbital_cost, orbital_reason = self.penalty(state, *extreme)
                if orbital_cost > cost:
                    cost, limiting = orbital_cost, orbital_reason
        density = self.species.get("populationDensityModifier")
        planet = None
        support = None
        if self.cannot_colonise:
            planet = support = 0
        elif density is not None and density > 0:
            water_factor = max(0.01, (100 - state.hydro) / 25) if state.hydro > 75 else 1
            planet = max(0.05, EARTH_CAPACITY_MILLIONS * self.surface_ratio * density * water_factor
                         / (5 if self.tidally_locked else 1))
            infrastructure = self.capacity["lowGravityInfrastructure" if self.low_gravity else "infrastructure"]
            if cost <= 0:
                support = planet
            elif infrastructure is not None:
                per_million = ceil(100 * cost * (2 if self.low_gravity else 1) / density)
                support = min(planet, infrastructure / per_million)
        return {
            "colonyCost": cost, "currentColonyCost": current_cost,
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
        }

    def orbital_weather(self, state, temperature, pressure):
        extremes = (self.body.get("periapsisBaseTemperatureC"), self.body.get("apoapsisBaseTemperatureC"))
        periapsis, apoapsis = (number(self.orbit.get(key)) for key in ("periapsisAu", "apoapsisAu"))
        luminosity = number(self.orbit.get("starLuminositySolar"))
        circular_base = None
        dampening = 0
        if self.orbital_dampening and periapsis and apoapsis and luminosity and min(periapsis, apoapsis, luminosity) > 0:
            semimajor = (periapsis + apoapsis) / 2
            circular_base = max(4, 255 * luminosity ** 0.25 / semimajor ** 0.5) - KELVIN_OFFSET
            dampening = min(0.5, pressure * 0.1)
            if self.phase(temperature) == "Liquid":
                dampening += min(0.3, state.hydro * 0.003)
            period = number(self.orbit.get("periodYears"))
            if period is None and self.body.get("bodyClass") != 2:
                period = value_or(self.body.get("orbitalPeriodHours"), 0) / 8760
            if period and period > 1:
                dampening /= period ** 0.5
        for base in extremes:
            if number(base) is not None:
                if dampening:
                    base += (circular_base - base) * dampening
                yield self.weather(state, base)

    def water_mass(self, state):
        return state.hydro * WATER_ATM_PER_PERCENT + state.gases.get(self.water, 0)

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
            divisions = max(1, min(120, ceil(years * 12)))
            for _ in range(divisions):
                state.gases[self.water] = state.gases.get(self.water, 0) + change / divisions
                self.advance_water(state, years / divisions)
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
        "cycleYears": max(1 / 365, value_or(snapshot.get("constructionCycleSeconds"), 5 * 86400) / 31_536_000),
        "infrastructure": infrastructure("infrastructure"),
        "lowGravityInfrastructure": infrastructure("lowGravityInfrastructure"), "colonies": colonies,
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


def climate_adjustment(climate, state, target_temperature):
    present = climate.weather(state)[0]
    if abs(present - target_temperature) <= 0.001:
        return
    cooler = present > target_temperature
    gas = climate.frigusium if cooler else climate.aestusium
    if gas is None:
        return
    original = state.gases.get(gas, 0)
    end = original + 3
    state.gases[gas] = end
    extreme_temperature = climate.weather(state)[0]
    if (cooler and extreme_temperature >= present) or (not cooler and extreme_temperature <= present):
        state.gases[gas] = original
        return
    if (cooler and extreme_temperature > target_temperature) or (not cooler and extreme_temperature < target_temperature):
        return
    start = original
    for _ in range(20):
        midpoint = (start + end) / 2
        state.gases[gas] = midpoint
        reached = (climate.weather(state)[0] <= target_temperature) if cooler else (climate.weather(state)[0] >= target_temperature)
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
    target_temperatures = (temperature, temperature - temperature_window + 0.05, temperature + temperature_window - 0.05)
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
        change = target - climate.water_mass(state)
        if climate.water is None or abs(change) <= 0.00001:
            return
        years = climate.work_water(state, target)
        if years > EPSILON:
            record(climate.water, "add" if change > 0 else "remove", 0, years,
                   switchHydroPercent=round(state.hydro, 4),
                   switchWaterVapourAtm=round(state.gases.get(climate.water, 0), 8),
                   stopCondition="Switch at the projected combination of water coverage and atmospheric water vapour.")

    if route == "Water first":
        work_water(desired_water)
    elif route == "Water in stages":
        work_water((desired_water + climate.water_mass(start)) / 2)
    for gas in gas_changes:
        target = proposed.gases.get(gas, 0)
        action = "add" if target > state.gases.get(gas, 0) else "remove"
        years = climate.gas_work(state, gas, target)
        record(gas, action, target, years)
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
    return {"route": route, "years": elapsed, "steps": steps, "projected": climate.metrics(state)}


def score(metrics, targets, years):
    cost = metrics["colonyCost"]
    if cost is None:
        return True, float("inf"), float("inf"), years
    cost_gap = max(0, cost - targets["colonyCost"] - EPSILON)
    hydro_gap = max(0, abs(metrics["hydroPercent"] - targets["hydroPercent"]) - HYDRO_TOLERANCE - EPSILON)
    return (cost_gap > 0 or hydro_gap > 0), cost_gap, hydro_gap, years


def artistic_penalty(metrics, start, climate, preference):
    atmos = {item["gasId"]: item["partialPressureAtm"] for item in metrics["gases"] if not item["frozenOut"]}
    if preference == "preserve-native":
        return sum(max(0, amount - atmos.get(gas, 0)) for gas, amount in start.gases.items()
                   if gas != climate.water and not climate.toxicity(gas).get("rating"))
    if preference == "distinctive":
        unusual = sum(atmos.get(climate.named.get(name), 0) for name in BUFFERS)
        return max(0, 0.05 - unusual / max(EPSILON, sum(atmos.values())))
    return 0


def route_rank(metrics, targets, years, start, climate):
    missed, cost_gap, hydro_gap, time = score(metrics, targets, years)
    penalty = artistic_penalty(metrics, start, climate, targets["preference"])
    return missed, cost_gap, hydro_gap, round(penalty, 5), time


def plan(body, inputs, request):
    targets = approval(request)
    settings = {key: request_number(request, key, None, 1_000_000) for key in ("installations", "orbitalModules")}
    result = {
        "status": "unavailable", "reached": False, "target": targets, "current": None, "projected": None,
        "steps": [], "years": None, "route": None, "alternatives": [], "effectiveRateAtmPerYear": None,
        "assumptions": [],
    }
    species = (inputs or {}).get("species") or {}
    gases = (inputs or {}).get("gases") or []
    if not (inputs and inputs.get("available") and gases):
        return result | {"details": "Sync Aurora to load the terraforming technology, species and gas definitions."}
    if any(number(species.get(key)) is None for key in (
        "breathingGasId", "breathingTargetAtm", "breathingToleranceAtm", "maxPressureAtm", "temperatureC",
        "temperatureToleranceC", "gravityG", "gravityToleranceG",
    )) or species["maxPressureAtm"] <= 0 or species["temperatureToleranceC"] <= 0:
        return result | {"details": "This save does not provide the selected species’ complete environmental tolerances."}
    if any(number(body.get(key)) is None for key in (
        "radiusKm", "gravityEarth", "baseTemperatureC", "surfaceTemperatureC", "atmospherePressureAtm", "hydrospherePercent",
    )) or body["radiusKm"] <= 0 or not 0 <= body["hydrospherePercent"] <= 100:
        return result | {"details": "The selected body has incomplete physical survey data."}
    if any(number(inputs.get(key)) is None for key in ("rateAtmPerUnitYear", "gameSpeed")):
        return result | {"details": "The save does not provide a terraforming rate and game speed."}
    catalog = {gas["gasId"] for gas in gases}
    rows = (body.get("atmosphere") or {}).get("gases")
    if (not isinstance(rows, list) or species["breathingGasId"] not in catalog
            or any(row.get("gasId") not in catalog or number(row.get("partialPressureAtm")) is None for row in rows)
            or (not rows and body["atmospherePressureAtm"] > EPSILON)):
        return result | {"details": "The selected body has incomplete atmospheric composition data."}
    body = body | {"atmosphere": {"gases": rows}}
    climate = Climate(body, inputs, settings)
    start = State({gas["gasId"]: max(0, gas["partialPressureAtm"]) for gas in rows}, body["hydrospherePercent"])
    current = climate.metrics(start, measured=True)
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
        current=current, projected=current, effectiveRateAtmPerYear=round(rate, 10),
        assumptions=[
            "Estimates compare modelled routes at constant tech and output. Gas work is continuous in the estimate; Aurora applies whole production increments.",
            "Water can condense or evaporate during other work. Water orders have a monitored switch point because Maximum Atm controls vapour pressure.",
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
    if number(body.get("apoapsisBaseTemperatureC")) is None and (body.get("eccentricity") or body.get("bodyClass") == 2):
        result["assumptions"].append("Orbital extremes are unavailable; the forecast uses the saved orbital position.")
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
    currently_meets = not score(current, targets, 0)[0]
    already_distinctive = artistic_penalty(current, start, climate, "distinctive") < EPSILON
    if currently_meets and (targets["preference"] != "distinctive" or already_distinctive):
        return result | {"status": "ready", "reached": True, "details": "The current environment already meets both targets.",
                         "route": "Current atmosphere", "years": 0}
    if climate.cannot_colonise or body["gravityEarth"] < 0.1:
        message = "The world cannot support the selected species." if climate.cannot_colonise else "Aurora blocks atmospheric terraforming below 0.1 g."
        return result | {"status": "unreachable", "details": message}
    if rate <= 0:
        return result | {"details": "There is no active terraforming capacity. Enter proposed installations or orbital modules to compare a future project."}
    if climate.water is None and abs(start.hydro - targets["hydroPercent"]) > HYDRO_TOLERANCE:
        return result | {"details": "The gas catalogue does not include water vapour, so a change in water coverage cannot be estimated."}
    best = {}
    for candidate in dry_candidates(climate, start, targets):
        dry_table = {gas: round(amount, 6) for gas, amount in candidate.gases.items() if gas != climate.water and amount > EPSILON}
        identity = tuple(sorted(dry_table.items()))
        if identity in best:
            continue
        estimated_years = (sum(abs(start.gases.get(gas, 0) - dry_table.get(gas, 0))
                               for gas in set(start.gases) | set(dry_table) if gas != climate.water)
                           + abs(climate.water_mass(candidate) - climate.water_mass(start))) / rate
        best[identity] = (route_rank(climate.metrics(candidate), targets, estimated_years, start, climate), candidate)
    candidates = sorted(best.values(), key=lambda item: item[0])[:12]
    estimates = [
        estimate for _ranking, candidate in candidates for route in ROUTES
        if (estimate := simulate(climate, start, candidate, route, inputs.get("gameDate")))
    ]
    if not estimates:
        return result | {"status": "unreachable", "details": "No compatible atmosphere could be modelled for this species and body."}
    def ranking(item):
        return route_rank(item["projected"], targets, item["years"], start, climate)

    chosen = min(estimates, key=ranking)
    reached = not ranking(chosen)[0]
    if currently_meets and not reached:
        return result | {"status": "ready", "reached": True, "details": "The current environment already meets both targets.",
                         "route": "Current atmosphere", "years": 0}
    alternates = [min((item for item in estimates if item["route"] == route), key=ranking) for route in ROUTES]
    detail = "Fastest modelled route to both targets."
    if not reached:
        water_floor = max(0, (20 - targets["hydroPercent"]) / 10) * climate.colonisation_skill if climate.oxygen else 0
        if water_floor > targets["colonyCost"] + EPSILON:
            detail = f"Water coverage at this target imposes colony cost {water_floor:g} for this species."
        elif climate.low_gravity and climate.colonisation_skill > targets["colonyCost"] + EPSILON:
            detail = f"Low gravity sets a minimum colony cost of {climate.colonisation_skill:g} for this species."
        else:
            detail = "The closest modelled route leaves at least one target unmet. Review the remaining colony cost and water coverage."
    elif targets["preference"] == "preserve-native":
        detail = "Modelled route that meets both targets while retaining the most compatible native gas."
    elif targets["preference"] == "distinctive":
        detail = "Modelled route to both targets with an alternative buffer mix."
    result.update(chosen)
    result.update(
        status="ready" if reached else "unreachable", reached=reached, years=round(chosen["years"], 5),
        details=detail,
        alternatives=[
            {"route": item["route"], "years": round(item["years"], 5), "reached": not ranking(item)[0]}
            for item in alternates
        ],
    )
    return result
