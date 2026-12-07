"""Match the forecast environment against the campaign's dominant terrain catalogue."""

from terrain_guidance import make_guidance
from terrain_lore import terrain_description


def empty_selection(body, reason, action):
    return {"options": [], "currentTerrain": body.get("dominantTerrain"), "reason": reason, "action": action}


MISSING_BODY_DATA = "Select another Body with these readings, or save in Aurora and select Sync after Aurora records them."
MISSING_CATALOGUE = "Select Sync with an Aurora save that includes complete terrain definitions."


def temperature_limits(climate, temperature, apsides, modern):
    # Aurora compares catalogue Celsius with Kelvin minus 273; the planner uses 273.15.
    body = climate.body
    year = body.get("orbitalPeriodHours")
    moon = body.get("bodyClass") == 2
    parent_year = body.get("parentOrbitalPeriodHours") if moon else None
    if moon and parent_year is None and climate.orbit.get("periodYears") is not None:
        parent_year = climate.orbit["periodYears"] * 8760
    periods = (year, parent_year) if moon and modern else (parent_year if moon else year,)
    if any(value is not None and 0 < value < 4380 for value in periods):
        return apsides
    elif all(value is not None and value >= 4380 for value in periods):
        return temperature + 0.15, temperature + 0.15
    return None


def in_range(value, lower, upper):
    return lower - 1e-9 <= value <= upper + 1e-9


def apsidal_temperatures(climate, state, reference):
    points = [climate.orbit_point(fraction) for fraction in (0, 1)]
    if any(point is None for point in points):
        return None
    temperatures = [climate.point_weather(state, point, reference)[0] + 0.15 for point in points]
    return min(temperatures), max(temperatures)


def whole_orbit_bounds(extrema, reference, temperature):
    if extrema is None:
        return None
    current, selected = reference[0] + 0.15, temperature + 0.15
    return min(extrema[0], current, selected), max(extrema[1], current, selected)


def terrain_options(climate, state, catalogue, *, measured=False, targets=None, initial_state=None):
    body = climate.body
    if body.get("bodyTypeId") in (4, 5) or body.get("bodyType") in ("Gas giant", "Superjovian"):
        return empty_selection(body, "This body has no solid surface for terrain.", "Choose a body with a solid surface.")
    if body.get("gravityEarth") is not None and body["gravityEarth"] < 0.1:
        return empty_selection(body, "Aurora cannot terraform this body below 0.1 g.",
                               "Choose a solid body with at least 0.1 g of surface gravity.")
    if catalogue is None:
        return empty_selection(body, "The Archive has no terrain catalogue from Sync for this campaign.",
                               "Select Sync to load the catalogue. If it is still missing, use a save with terrain definitions.")
    if catalogue["gasRules"] is None or not catalogue["terrains"]:
        return empty_selection(body, "This save does not supply a complete terrain catalogue.", MISSING_CATALOGUE)
    rows = catalogue["terrains"]
    current = next((row for row in rows if row["id"] == body.get("dominantTerrainId")), None)
    family = current["eligibility"].get("BaseTerrainType") if current else None
    if not family:
        return empty_selection(body, "The save does not identify this body's terrain family.",
                               "Choose a body with a recorded dominant terrain and matching catalogue entry, or open a save that records both.")
    tectonics = body.get("tectonicActivityCode")
    if tectonics is None:
        return empty_selection(body, "Aurora has no tectonic activity reading for this body.", MISSING_BODY_DATA)
    measured_phase = measured and climate.point is None
    if measured_phase:
        if any(row.get("frozenOut") is None for row in body["atmosphere"]["gases"] if row["partialPressureAtm"] > 0):
            return empty_selection(body, "The save does not identify which gases are frozen on this body.", MISSING_BODY_DATA)
    elif any(climate.gases[gas].get("freezingPointC") is None and climate.gases[gas].get("boilingPointC") is None
             for gas, amount in state.gases.items() if amount > 0):
        return empty_selection(body, "The save lacks gas phase data needed for the projected terrain.",
                               "Open a save that records freezing or boiling points for the gases in this forecast.")
    reference = climate.measured_weather(state) if measured else climate.weather(state, climate.base_c)
    temperature, pressure, atmospheric = (climate.point_weather(state, climate.point, reference)
                                         if climate.point is not None else reference)
    if not measured_phase:
        # The climate model ignores minute amounts for heat, but Aurora tests gas presence for terrain.
        traces = {gas: amount for gas, amount in state.gases.items()
                  if 0 < amount <= climate.minimum_modelled_gas and temperature >= climate.freeze_cutoff(gas)}
        atmospheric = atmospheric | traces
        pressure += sum(traces.values())
    modern = catalogue["gasRules"]
    base_row = next((row for row in rows if row["id"] == family and row["name"]), None)
    endpoint = (temperature, pressure, atmospheric)
    extrema = apsidal_temperatures(climate, state, reference)
    orbit_bounds = whole_orbit_bounds(extrema, reference, temperature)
    saved_bounds = None
    if initial_state is not None and initial_state is not state and modern and orbit_bounds is not None:
        saved = climate.measured_weather(initial_state)
        saved_extrema = apsidal_temperatures(climate, initial_state, saved)
        saved_temperature = climate.point_weather(initial_state, climate.point, saved)[0] if climate.point else saved[0]
        saved_bounds = whole_orbit_bounds(saved_extrema, saved, saved_temperature)
    context = {"endpoint": endpoint, "family_name": base_row["name"] if base_row else f"Family #{family:g}",
               "modern": modern, "orbit_bounds": orbit_bounds, "saved_bounds": saved_bounds}
    if not modern and (pressure == 0 or pressure > 10):
        if not base_row:
            return empty_selection(body, "The saved terrain family has no base entry.", MISSING_CATALOGUE)
        gate = ("Zero atmospheric pressure" if pressure == 0 else "Total pressure above 10 atm", f"{pressure:g} atm")
        return selection(climate, state, [base_row], targets, limits=None,
                         legacy_gate=gate, water_candidates=[], complete=True, **context)
    limits = temperature_limits(climate, temperature, extrema, modern)
    if limits is None:
        return empty_selection(body, "The saved orbital data is insufficient to check terrain temperature limits.", MISSING_BODY_DATA)
    low, high = limits
    oxygen = atmospheric.get(10, 0)  # Aurora's terrain rules always use oxygen, whatever the primary species breathes.
    frozen = {gas for gas, amount in state.gases.items() if amount > 0 and gas not in atmospheric}
    legacy_base = not modern and (low < -150 or high > 200)
    eligible, bases, water_candidates = [], [], []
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
        if not (in_range(tectonics, rule["MinimumTectonics"], rule["MaximumTectonics"])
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
        if not base:
            water_candidates.append(row)
        if in_range(state.hydro, rule["MinimumHydro"], rule["MaximumHydro"]):
            (bases if base else eligible).append(row)
    if modern and pressure < 0.005:
        eligible.extend(bases)
    elif not eligible and verified_family:
        eligible = bases
    if eligible:
        gate = ("Below −150 °C or above 200 °C", f"{low:.5g} to {high:.5g} °C") if legacy_base else None
        return selection(climate, state, eligible, targets, limits=limits,
                         legacy_gate=gate, water_candidates=water_candidates, complete=verified_family, **context)
    if not verified_family:
        return empty_selection(body, "The saved terrain family has incomplete eligibility data.", MISSING_CATALOGUE)
    if water_candidates:
        def water_distance(row):
            rule = row["eligibility"]
            return max(0, rule["MinimumHydro"] - state.hydro, state.hydro - rule["MaximumHydro"])

        nearest = min(water_candidates, key=water_distance)
        rule = nearest["eligibility"]
        return empty_selection(body, f"No matching terrain accepts the forecast water coverage of {state.hydro:.4g}%.",
                               f"For {nearest['name']}, try Target water coverage between {rule['MinimumHydro']:g}% and "
                               f"{rule['MaximumHydro']:g}% and select Calculate plan to check the resulting climate.")
    family_rules = [row["eligibility"] for row in rows if row["eligibility"].get("BaseTerrainType") == family]
    if family_rules and all(rule.get("MinimumTectonics") is not None and rule.get("MaximumTectonics") is not None
                            and not in_range(tectonics, rule["MinimumTectonics"], rule["MaximumTectonics"])
                            for rule in family_rules):
        return empty_selection(body, "No terrain in this family supports this body's tectonic activity.",
                               "Choose another body. Terraforming cannot change tectonic activity.")
    return empty_selection(body, "No terrain in this body's family matches the forecast conditions.",
                           "Change Ideal final temperature (°C) or Target water coverage (%) and select Calculate plan, or select another Body.")


def selection(climate, state, rows, targets, **context):
    options = []
    for row in sorted(rows, key=lambda item: (item["name"].casefold(), item["id"])):
        guidance = make_guidance(row, climate, state, targets or {}, rules=row["eligibility"], choices=rows, **context)
        options.append({"id": row["id"], "label": row["name"], "description": terrain_description(row["name"]),
                        "guidance": guidance})
    return {"options": options, "currentTerrain": climate.body.get("dominantTerrain"), "reason": None, "action": None}
