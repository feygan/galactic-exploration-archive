"""Match the forecast environment against the campaign's dominant terrain catalogue."""

from terrain_lore import terrain_description


def empty_selection(body, reason):
    return {"options": [], "currentTerrain": body.get("dominantTerrain"), "reason": reason}


def temperature_limits(climate, state, temperature, reference, modern):
    # Aurora compares catalogue Celsius with Kelvin minus 273; the planner uses 273.15.
    body = climate.body
    year = body.get("orbitalPeriodHours")
    moon = body.get("bodyClass") == 2
    parent_year = body.get("parentOrbitalPeriodHours") if moon else None
    if moon and parent_year is None and climate.orbit.get("periodYears") is not None:
        parent_year = climate.orbit["periodYears"] * 8760
    periods = (year, parent_year) if moon and modern else (parent_year if moon else year,)
    if any(value is not None and 0 < value < 4380 for value in periods):
        apses = [climate.orbit_point(fraction) for fraction in (0, 1)]
        if all(point is not None for point in apses):
            endpoints = [climate.point_weather(state, point, reference)[0] + 0.15 for point in apses]
            return min(endpoints), max(endpoints)
    elif all(value is not None and value >= 4380 for value in periods):
        return temperature + 0.15, temperature + 0.15
    return None


def in_range(value, lower, upper):
    return lower - 1e-9 <= value <= upper + 1e-9


def terrain_options(climate, state, catalogue, *, measured=False):
    body = climate.body
    if body.get("bodyTypeId") in (4, 5) or body.get("bodyType") in ("Gas giant", "Superjovian"):
        return empty_selection(body, "This body has no solid surface for terrain.")
    if catalogue is None:
        return empty_selection(body, "Sync the Archive to load Aurora’s terrain catalogue.")
    if catalogue["gasRules"] is None or not catalogue["terrains"]:
        return empty_selection(body, "This save does not supply a complete terrain catalogue.")
    rows = catalogue["terrains"]
    current = next((row for row in rows if row["id"] == body.get("dominantTerrainId")), None)
    family = current["eligibility"].get("BaseTerrainType") if current else None
    if not family:
        return empty_selection(body, "The saved body has no identifiable terrain family.")
    tectonics = body.get("tectonicActivityCode")
    if tectonics is None:
        return empty_selection(body, "Aurora has no tectonic activity reading for this body.")
    measured_phase = measured and climate.point is None
    if measured_phase:
        if any(row.get("frozenOut") is None for row in body["atmosphere"]["gases"] if row["partialPressureAtm"] > 0):
            return empty_selection(body, "The save does not identify which gases are frozen on this body.")
    elif any(climate.gases[gas].get("freezingPointC") is None and climate.gases[gas].get("boilingPointC") is None
             for gas, amount in state.gases.items() if amount > 0):
        return empty_selection(body, "The save lacks gas phase data needed for the projected terrain.")
    reference = climate.measured_weather(state) if measured else climate.weather(state, climate.base_c)
    temperature, pressure, atmospheric = (climate.point_weather(state, climate.point, reference)
                                         if climate.point is not None else reference)
    modern = catalogue["gasRules"]
    if not modern and (pressure == 0 or pressure > 10):
        base = next((row for row in rows if row["id"] == family and row["name"]), None)
        return selection(body, [base]) if base else empty_selection(body, "The saved terrain family has no base entry.")
    limits = temperature_limits(climate, state, temperature, reference, modern)
    if limits is None:
        return empty_selection(body, "The saved orbital data is insufficient to check terrain temperature limits.")
    low, high = limits
    oxygen = atmospheric.get(10, 0)  # Aurora's terrain rules always use oxygen, whatever the primary species breathes.
    frozen = {gas for gas, amount in state.gases.items() if amount > 0 and gas not in atmospheric}
    legacy_base = not modern and (low < -150 or high > 200)
    eligible, bases = [], []
    verified_family = True
    required = ("MinimumHydro", "MaximumHydro", "MinimumOxygen", "MinimumTemperature", "MaximumTemperature",
                "MinimumTectonics", "MaximumTectonics", "MinTempRange")
    if modern:
        required += ("AtmosphereRequired", "FrozenGas", "AtmosphericGas")
    for row in rows:
        rule = row["eligibility"]
        if rule.get("BaseTerrainType") != family:
            continue
        base = row["id"] == family
        if not row["name"]:
            verified_family = False
            continue
        if legacy_base:
            if base:
                bases.append(row)
            continue
        if any(rule.get(field) is None for field in required):
            verified_family = False
            continue
        if not (in_range(state.hydro, rule["MinimumHydro"], rule["MaximumHydro"])
                and in_range(tectonics, rule["MinimumTectonics"], rule["MaximumTectonics"])
                and in_range(low, rule["MinimumTemperature"], rule["MaximumTemperature"])
                and in_range(high, rule["MinimumTemperature"], rule["MaximumTemperature"])
                and high - low + 1e-9 >= rule["MinTempRange"]
                and oxygen >= rule["MinimumOxygen"]):
            continue
        if modern:
            mode = rule["AtmosphereRequired"]
            if mode not in (0, 1, 2, 3):
                verified_family = False
                continue
            if ((mode == 0 and pressure >= 0.005) or (mode == 1 and pressure < 0.005)
                    or (rule["FrozenGas"] and rule["FrozenGas"] not in frozen)
                    or (rule["AtmosphericGas"] and atmospheric.get(rule["AtmosphericGas"], 0) <= 0)):
                continue
        (bases if base else eligible).append(row)
    if modern and pressure < 0.005:
        eligible.extend(bases)
    elif not eligible and verified_family:
        eligible = bases
    if eligible:
        return selection(body, eligible)
    reason = ("The saved terrain family has incomplete eligibility data." if not verified_family else
              "No terrain in this body’s family matches the forecast conditions.")
    return empty_selection(body, reason)


def selection(body, rows):
    options = [{"id": row["id"], "label": row["name"], "description": terrain_description(row["name"])}
               for row in sorted(rows, key=lambda row: (row["name"].casefold(), row["id"]))]
    return {"options": options, "currentTerrain": body.get("dominantTerrain"), "reason": None}
