"""Write the field account from the measured environment and plausible survey tests."""

from math import isfinite, sqrt

from report_fiction import variant


KNOWN_STELLAR_HOST_NEEDED = {None, "Host star unrecorded", "Stellar component unrecorded"}


def number(observations, field):
    value = observations.get(field)
    return value if type(value) in (int, float) and isfinite(value) else None


def amount(value, digits=6):
    return f"{value:,.{digits}g}"


def section(key, title, *paragraphs):
    return {"key": key, "title": title, "kind": "interpretation", "paragraphs": [p for p in paragraphs if p]}


def survey_location(evidence):
    body, system = evidence["bodyName"], evidence.get("systemName")
    return f"{body} in the {system} system" if system else body


def host_context(evidence):
    o = evidence["observations"]
    host = evidence.get("hostName")
    if host in KNOWN_STELLAR_HOST_NEEDED:
        host = None
    spectral_type = o.get("spectralType")
    luminosity = number(o, "hostLuminositySolar")
    if not host or not (spectral_type or luminosity is not None):
        return None
    if evidence.get("systemName") and host.startswith("Star "):
        host = f"{host} of {evidence['systemName']}"
    descriptor = f"spectral type {spectral_type}" if spectral_type else "the recorded stellar host"
    if luminosity is not None and luminosity >= 0:
        descriptor += f" with {amount(luminosity, 4)} times the Sun's luminosity"
    flux = number(o, "stellarFluxEarth")
    flux_text = ""
    if not o.get("isMoon") and flux is not None and flux > 0:
        flux_text = f" At the reference orbital distance, its incident light supplies about {amount(flux * 100, 3)}% of the stellar irradiance Earth receives from the Sun."
    return f"The survey models illumination from {host}, {descriptor}.{flux_text}"


def phase_context(o):
    eccentricity = number(o, "eccentricity")
    distance = number(o, "orbitalDistance")
    if o.get("isMoon") or o.get("orbitalDistanceUnit") != "AU" or not distance or distance <= 0:
        return None
    if eccentricity is None or not 0.005 <= eccentricity < 1:
        return None
    periapsis, apoapsis = distance * (1 - eccentricity), distance * (1 + eccentricity)
    ratio = (apoapsis / periapsis) ** 2
    difference = (f"about {amount((ratio - 1) * 100, 2)}% stronger" if ratio < 2 else
                  f"about {amount(ratio, 3)} times as strong")
    return (
        f"Treating the recorded orbital distance as the semimajor axis, eccentricity {amount(eccentricity, 4)} puts "
        f"periapsis near {amount(periapsis)} AU and apoapsis near {amount(apoapsis)} AU. Unattenuated light from "
        f"the host alone is {difference} at the nearer point. This sets the contrast for the two observing windows. "
        "The actual temperature response depends on what absorbs the light and how quickly it can release heat."
    )


def rotation_context(evidence):
    o = evidence["observations"]
    rotation, orbit = number(o, "rotationHours"), number(o, "orbitalPeriodHours")
    tilt = number(o, "axialTiltDegrees")
    interval = f"The recorded rotation period is {amount(rotation)} hours." if rotation and rotation > 0 else ""
    if o.get("tidallyLocked") is True:
        parent = evidence.get("parentBodyName") or "the parent world"
        if o.get("isMoon"):
            return (
                f"{interval} Tidal locking fixes the broad view of {parent}. Follow the stellar illumination "
                "through the moon's own orbit before interpreting temperature contrasts or deciding which regions stay in shadow."
            ).strip()
        if orbit and orbit > 0:
            interval += f" A complete orbit takes {amount(orbit)} hours."
        return (
            f"{interval} Synchronous rotation keeps the broad illumination pattern tied to the host, although relative "
            "motion and viewing angle can shift where the boundary falls. Match host-facing geometry between passes."
        ).strip()
    if interval and tilt is not None and 1 <= abs(tilt) <= 180:
        interval += f" The recorded axial tilt is {amount(tilt, 4)} degrees. Separate changes with latitude from those that follow the local day."
    return interval or None


def companion_context(o):
    companions = [item.get("name") for item in o.get("companionStars", []) if item.get("name")]
    if not companions:
        return None
    names = ", ".join(companions)
    return (
        f"The stellar register also lists {names}. Resolve companion illumination in the observing geometry before "
        "attributing an asymmetry to the body. A companion's catalogue luminosity alone cannot establish what reaches a given location."
    )


def outline_giant(evidence):
    o = evidence["observations"]
    location = survey_location(evidence)
    label = (o.get("bodyType") or "giant planet").lower()
    mass, radius, gravity = (number(o, field) for field in ("massEarth", "radiusKm", "gravityEarth"))
    temperature = number(o, "surfaceTemperatureC")
    dimensions = []
    if mass is not None and mass > 0:
        dimensions.append(f"a modelled mass of {amount(mass)} Earth masses")
    if radius is not None and radius > 0:
        dimensions.append(f"a reference radius of {amount(radius)} km")
    if gravity is not None and gravity > 0:
        dimensions.append(f"modelled gravity of {amount(gravity, 3)} g")
    if dimensions:
        preceding = ", ".join(dimensions[:-1])
        values = f"{preceding} and {dimensions[-1]}" if preceding else dimensions[-1]
        description = f"The {label} {location} has {values}."
    else:
        description = f"The {label} {location} calls for an atmospheric survey."
    context = f" The model gives a mean temperature of {amount(temperature, 4)} °C." if temperature is not None else ""
    phase = phase_context(o)
    opening = (
        f"At {location}, the orbit supplies a natural experiment. The changing distance from the host sets the pace. "
        "The question is whether the atmosphere follows that rhythm, stores the heat, or moves it to belts where the change is harder to see."
        if phase else
        f"At {location}, the first survey looks for atmospheric features that can be found again. "
        "A single pass can map a bright band or a warm limb. A return to the same geometry gives those features a history."
    )
    investigation = (
        "Take visible spectra for reflected light and infrared spectra for thermal emission over the same centre, limb and latitude bands. "
        "A contrast present mainly in reflected light may trace changing haze or cloud reflectivity. A contrast that persists in the "
        "thermal channels at matched geometry warrants a closer look at temperature and circulation. Compare several wavelengths and "
        "repeat the pass before assigning a change to a particular layer."
    )
    field = number(o, "magneticFieldEarth")
    tracking = (
        "Start with wide-angle calibration and radio tracking. Draw up the closer passes once the team can register visible and infrared observations "
        "to the same coordinates. Set out an observing schedule that records orbital phase and viewing geometry with every acquisition."
    )
    if field is not None and field >= 5:
        tracking += (f" With the magnetic field recorded at {amount(field, 4)} times Earth standard, pair the first imaging passes with a particle and magnetic survey. "
                     "Separate the local plasma background from any atmospheric emission before planning closer passes.")
    return [
        section("overview", "How the atmosphere responds to starlight" if phase else "The atmosphere as the survey target",
                opening,
                description + context + " Repeated views and a pressure-referenced temperature profile would anchor the survey."),
        section("environment", "Starlight and the thermal baseline", host_context(evidence), phase,
                rotation_context(evidence), companion_context(o),
                "The catalogue mean constrains instrument range. It leaves room for different temperatures in the upper atmosphere and at the depths sampled by infrared observations."),
        section("investigation", "Tracing repeatable structure through the atmosphere", investigation,
                "Revisit the same latitude bands and viewing geometry at both orbital extremes." if phase else
                "Repeat the same tracks at different times to distinguish persistent structure from a passing feature."),
        section("operations", "An orbital reconnaissance campaign",
                tracking,
                "The first campaign should deliver paired latitude and limb maps, then a shortlist of repeatable features. A specialised atmospheric probe would require an independently constrained pressure and temperature profile."),
    ]


def outline_comet(evidence):
    o = evidence["observations"]
    location = survey_location(evidence)
    radius = number(o, "radiusKm")
    subject = f"The survey follows the comet {location} through its stellar passage."
    if radius and radius > 0:
        subject += f" The archive gives its nucleus a reference radius of {amount(radius)} km."
    phase = phase_context(o)
    return [
        section("overview", "The nucleus and signs of activity", subject,
                "The first question is whether material is leaving the nucleus in a persistent pattern or in brief episodes. "
                "Begin with a record of the silhouette, rotation where observable, and brightness beyond the limb."),
        section("environment", "Heat input during the stellar pass", host_context(evidence), phase,
                companion_context(o),
                "The same area may respond differently before and after closest approach if the nucleus stores heat. Record the observation geometry and brightness separately so changes in activity can be compared across the passage."),
        section("investigation", "Separating dust from volatile release",
                "Pair narrow spectra with wide-field images and repeat the sequence on both sides of closest approach where practical. "
                "A diffuse signal that persists beyond the unresolved nucleus needs tests for background stars and reflected dust before any gas identification. Register persistent structures against rotation to distinguish a recurring source from changing viewing angle."),
        section("operations", "Survey from outside the active region",
                "Map the outer environment before targeting the nucleus. Maintain a remote track through the most active observing window and use early spectra to choose the best repeat passes. "
                "The first campaign should return a phase-tagged activity curve and a map of the observations that warrant closer study."),
    ]


def ground_profile(pressure, temperature):
    if pressure == 0:
        if temperature is not None and temperature < -75:
            return (
                "The boundary of direct illumination", "Testing candidate cold traps",
                "The survey problem is to learn where exposed terrain loses heat and which depressions stay cold between passes. "
                "At the recorded zero pressure, heat exchange with nearby slopes and conduction through the ground matter even where direct light is excluded.",
                "Repeat infrared swaths over exposed flats, shaded slopes and basin floors. Register temperatures against relief and the illumination history of each target. "
                "A candidate cold trap should stay cold under repeated passes and return a consistent spectrum after changes in viewing angle are accounted for.",
            )
        return (
            "Exposed ground and the shadow boundary", "A map of surface heat loss",
            "With pressure recorded at zero, the survey can compare directly illuminated material with sheltered ground. "
            "The paired readings can help separate exposure from differences in the material's ability to store and release heat.",
            "Acquire thermal and reflectance images of the same terrain at more than one illumination angle. Compare the shadow line with the relief model. "
            "Track the rate of warming and cooling at a matched site before assigning the contrast to a material boundary.",
        )
    if pressure is not None and pressure >= 8:
        return (
            "The atmospheric column above the ground", "Measuring through a dense atmosphere",
            "In the recorded high-pressure regime, a spectrum through a long atmospheric path can hide the contribution of the terrain. "
            "An altitude-referenced atmosphere model will help the expedition work out what its instruments can actually see.",
            "Compare overhead and limb spectra using a shared geometry model and seek measurement bands that sample different depths. "
            "Use radio tracking or soundings to tie the retrieved profile to elevation before treating a spectral feature as evidence from the ground.",
        )
    if temperature is not None and temperature < -75:
        return (
            "Frozen reservoirs and sheltered terrain", "Finding where the volatile inventory moves",
            "Low mean temperatures make the phase of the recorded materials a useful starting point for mapping. The largest contrasts may occur where an exposed surface meets protected relief. "
            "Look for differences that persist across illumination conditions.",
            "Pair reflectance with thermal measurements across an exposed control and sheltered prospects. Repeat at a later illumination angle. "
            "A repeated boundary with matching temperature and spectral evidence is a better target for follow-up than an isolated bright patch.",
        )
    if temperature is not None and temperature > 85:
        return (
            "The heat budget at the ground", "Testing the limits of surface exposure",
            "High mean temperature makes the distribution and duration of the hottest conditions important for instrument planning. "
            "Protected slopes and different substrate types offer a way to test how quickly material warms and cools.",
            "Repeat matched thermal swaths on the illuminated and sheltered sides of major terrain boundaries. Build an exposure map from the rates of warming and cooling "
            "and look for spectral contrasts that survive corrections for surface temperature.",
        )
    return (
        "Terrain, exposure and the movement of material", "Testing the links between terrain and climate",
        "The survey should resolve how conditions vary across different terrain. Exposed ground and protected depressions are useful controls. "
        "Where the archive records a hydrosphere, map where it follows relief and where its boundaries move.",
        "Repeat atmospheric and terrain passes at the same points through an illumination cycle. Compare any recurring moisture or temperature signals across local terrain boundaries. "
        "A survey that separates persistent conditions from a single observing window gives later expeditions a baseline they can return to.",
    )


def outline_ground(evidence):
    o = evidence["observations"]
    location = survey_location(evidence)
    body_type = (o.get("bodyType") or "").lower()
    if body_type.endswith("terrestrial"):
        body_type += " world"
    pressure, temperature = number(o, "atmospherePressureAtm"), number(o, "surfaceTemperatureC")
    overview_title, investigation_title, question, investigation = ground_profile(pressure, temperature)
    terrain = o.get("dominantTerrain")
    article = "an" if body_type.startswith(("a", "e", "i", "o", "u")) else "a"
    identity = (f"The archive classifies {location} as {article} {body_type}."
                if body_type else f"The field survey covers {location}.")
    if terrain:
        identity += f" Its dominant terrain is recorded as {terrain}."
    values = [f"a mean temperature of {amount(temperature, 5)} °C" if temperature is not None else None,
              f"an atmospheric pressure of {amount(pressure, 5)} atm" if pressure is not None and pressure >= 0 else None]
    if readings := [value for value in values if value]:
        identity += f" The physical record gives {' and '.join(readings)}."
    hydro, hydro_type = number(o, "hydrospherePercent"), o.get("hydrosphereType")
    volatile_context = None
    if hydro is not None and hydro > 0:
        material = f" in the {hydro_type.lower()} category" if hydro_type else ""
        volatile_context = (f"The recorded hydrosphere covers {amount(hydro, 4)}%{material}. Trace the covered and uncovered regions separately "
                            "before assigning a depth, composition or rate of exchange to the inventory.")
    elif pressure == 0:
        volatile_context = "Local signatures may follow the history of illumination. Compare their spectra with the material on neighbouring exposed slopes before interpreting what they contain."
    oxygen = next((gas for gas in o.get("gases", []) if (gas.get("name") or "").casefold() == "oxygen" and not gas.get("frozenOut")), None)
    oxygen_pressure = number(oxygen or {}, "partialPressureAtm")
    access = "Start with remote observations and use the first maps to rank sites by measurement value and accessibility."
    if pressure == 0:
        access += " Descent planning must allow for a vacuum approach."
        radius, gravity = number(o, "radiusKm"), number(o, "gravityEarth")
        if radius and radius > 0 and gravity and gravity > 0:
            speed = sqrt(2 * 9.80665 * gravity * radius * 1000) / 1000
            access += f" The idealised escape speed derived from the recorded radius and gravity is about {amount(speed, 3)} km/s. Reconcile the gravity model with tracking before applying it to a trajectory."
    elif oxygen_pressure is not None and oxygen_pressure > 0:
        access += f" Check the recorded oxygen partial pressure of {amount(oxygen_pressure, 4)} atm alongside total pressure and the rest of the gas inventory before planning exposure."
    elif pressure is not None and pressure >= 8:
        access += " Establish pressure and temperature profiles at the proposed approach elevations before selecting an entry corridor."
    colonies = [c.get("name") for c in o.get("colonies", []) if c.get("name")]
    if colonies:
        access += f" The colony register lists {', '.join(colonies)}. Compare any evidence of environmental change against a control outside documented settlement activity."
    phase = phase_context(o)
    return [
        section("overview", overview_title, identity, question),
        section("environment", "Illumination and environmental context", host_context(evidence), phase,
                companion_context(o), rotation_context(evidence), volatile_context,
                "Record the geometry and local time alongside each new measurement so later passes can be compared on the same basis."),
        section("investigation", investigation_title, investigation),
        section("operations", "Reconnaissance and access", access,
                "The first campaign should return co-registered terrain and environmental maps with a ranked set of follow-up targets. Select one representative background site for each target so any future anomaly has a useful control."),
    ]


def resurvey_synthesis(observations, previous):
    giant = observations.get("gaseousBody")
    temperatures = [number(record, "surfaceTemperatureC") for record in (previous, observations)]
    before, after = temperatures
    thermal_change = None
    if before is not None and after is not None and abs(after - before) >= 0.05:
        direction = "higher" if after > before else "lower"
        thermal_change = (f"The current modelled mean is {amount(abs(after - before), 3)} °C {direction} than the previous reading. "
                          "Match the orbital phase and viewing geometry of the earlier observation when testing whether the difference persists.")
    old_terrain, new_terrain = previous.get("dominantTerrain"), observations.get("dominantTerrain")
    terrain_change = None
    if not giant and old_terrain and new_terrain and old_terrain != new_terrain:
        terrain_change = (f"The archive's dominant terrain label changed from {old_terrain} to {new_terrain}. "
                          "Revisit the earlier transects to see whether the new classification applies throughout the mapped region or only where boundaries have moved.")
    followup = (
        "Repeat the earlier latitude and limb transects on the same geometry, then add one independent pressure-sensitive observation to test any apparent shift between atmospheric layers."
        if giant else "Keep one transect shared with the earlier campaign. Use paired exposed and protected sites so any newly resolved differences can be compared with the original environmental baseline."
    )
    return section("resurvey", "What the repeat survey needs to settle", terrain_change, thermal_change, followup)


def resurvey_focus(o, previous):
    giant = o.get("gaseousBody")
    terrain = previous.get("dominantTerrain")
    if not giant and terrain and o.get("dominantTerrain") and terrain != o["dominantTerrain"]:
        return "The change in dominant terrain sets the agenda. Follow the earlier survey tracks to find where physical boundaries have shifted and where the new label changes only the regional classification."
    if not giant:
        pressure_before, pressure_now = (number(item, "atmospherePressureAtm") for item in (previous, o))
        water_before, water_now = (number(item, "hydrospherePercent") for item in (previous, o))
        if pressure_before is not None and pressure_now is not None and abs(pressure_now - pressure_before) >= 0.05:
            return "Atmospheric pressure has shifted enough to make it the first repeat measurement. Tie the comparison to the earlier reference level, then use gas spectra and thermal profiles to see which other conditions changed with it."
        if water_before is not None and water_now is not None and abs(water_now - water_before) >= 2:
            return "The hydrosphere covers a different fraction of the body in the current record. The priority is to map where that change occurred and test if it persists at matched local times and conditions."
    before, after = (number(item, "surfaceTemperatureC") for item in (previous, o))
    if before is not None and after is not None and abs(after - before) >= 5:
        return "The temperature difference gives the new campaign its comparison target. Repeat the thermal readings at matched orbital phase and viewing angles before attributing the shift to longer-term change."
    return None


def field_story(evidence, *, mode="initial", previous_observations=None):
    o = evidence["observations"]
    category = (o.get("bodyType") or "").casefold()
    writer = outline_giant if o.get("gaseousBody") else outline_comet if "comet" in category else outline_ground
    sections = writer(evidence)
    if mode == "resurvey":
        previous = previous_observations or {}
        if focus := resurvey_focus(o, previous):
            sections[0]["title"] = "The environment since the previous survey"
            sections[0]["paragraphs"].insert(0, focus)
        sections.insert(-1, resurvey_synthesis(o, previous))
    return sections


def orbital_reconstruction(body, observations, lead, partner):
    if observations.get("gaseousBody"):
        field = number(observations, "magneticFieldEarth")
        symptom = (f"The particle counter was saturating on the limb pass. The archive estimated the field at "
                   f"{amount(field)} times Earth standard, but the drift only appeared when the instrument opened its longer exposure."
                   if field is not None and field >= 5 else
                   "A broad stripe turned up on the reflected-light frame and disappeared from the thermal frame. "
                   "The mark sat where the two observations should have shared a common latitude.")
        return [
            f"{lead} had asked for a second pass above the limb of {body} before the survey ship handed over the dish. "
            f"{partner} was already threading the downlink through the night's schedule when the alarm sounded. {symptom} "
            "The first pass was the only one that still fit the public briefing prepared for the return.",
            f"{partner} offered to save the stronger frame and free the antenna on time. {lead} asked what would happen "
            "when the relief crew tried to point at the stripe with a different sensor. They used the remaining slot to "
            "repeat the latitude track and kept a separate record of the geometry. The briefing took the late berth.",
            f"By the time the paired frames reached the relief crew, the disputed feature had lost its place in the "
            f"proposed probe track. {partner} had to explain the delay to the person who had promised a simple picture. "
            f"{lead} gave them both frames and stayed through the first readout. The next watch opened with a question "
            "it knew how to test.",
        ]
    return [
        f"The camera clock failed to advance on a long exposure of {body}’s nucleus. {lead} saw a thin fan in the saved "
        f"frame. {partner} had already moved the instrument schedule on to a closer sightline and needed the team’s "
        "approval before the new pointing began. A real plume would leave them a different observing window.",
        f"{lead} kept the view remote and asked {partner} to take a shorter, timed exposure on the broad field. They "
        "checked the shape against background stars and the point at which the earlier image had stuck. The fan "
        "followed a fixed edge of the camera, though a weaker mark still moved against the background. It was enough "
        "to cancel the close view and keep looking.",
        f"{partner} gave the next team the timed frame and marked the weaker trace for a follow-up later in the "
        f"stellar pass. {lead} walked the finished timing strip to the guidance bench in person. The approaching "
        "watch inherited more work and room to choose a different approach before anyone had committed to it.",
    ]


def repeat_reconstruction(body, current, previous, lead, partner):
    old_terrain, new_terrain = previous.get("dominantTerrain"), current.get("dominantTerrain")
    subject, task, effect = None, None, None
    if not current.get("gaseousBody") and old_terrain and new_terrain and old_terrain != new_terrain:
        subject = f"the change from {old_terrain} to {new_terrain} in the catalogue"
        task = "one transect over the old boundary, with the current map kept on a separate layer"
        effect = "send a narrower search area to the next mapping shift"
    else:
        for key, label, unit, threshold, check, outcome in (
            ("atmospherePressureAtm", "pressure", " atm", 0.05, "a comparison at the original reference elevation",
             "mark the difference for the crew preparing the pressure profile"),
            ("hydrospherePercent", "hydrosphere coverage", "%", 2, "a second view of the same coverage boundary at a matched local time",
             "flag the boundary for the crew booking the next observation"),
            ("surfaceTemperatureC", "mean temperature", " °C", 0.05, "a comparison from the earlier viewing geometry",
             "set a follow-up track for the relief crew"),
        ):
            if current.get("gaseousBody") and key != "surfaceTemperatureC":
                continue
            before, after = number(previous, key), number(current, key)
            if before is not None and after is not None and abs(after - before) >= threshold:
                subject = f"the {label} difference from {amount(before)}{unit} to {amount(after)}{unit}"
                task, effect = check, outcome
                break
    if not subject:
        return None
    return [
        f"{lead} was halfway through the handover for the repeat survey of {body} when {partner} asked for a single "
        f"answer on {subject}. Another team wanted that answer before committing its own instrument time. "
        "The early survey had used a different reference. The two readings looked precise enough side by side to hide "
        "the difficulty of making them comparable.",
        f"{lead} opened the previous survey and proposed {task}. {partner} pulled the planned new pass from the queue "
        "to make room. At first the checks only made the disagreement look worse. They worked back through the order of "
        "the original observations and found where to begin the comparison. By then they had missed their first slot.",
        f"They separated the clear results from the sections that still needed work. They could {effect} without "
        f"discarding the original survey. {partner} stayed to explain the revised handover to the other team. "
        f"{lead} left a copy of the old track beside the new one so the next shift could decide where to take up the work.",
    ]


def ground_reconstruction(body, observations, lead, partner):
    pressure = number(observations, "atmospherePressureAtm")
    temperature = number(observations, "surfaceTemperatureC")
    sites = [item["name"] for item in observations.get("colonies", []) if item.get("name") and (item.get("population") or 0) > 0]
    if observations.get("ruins") or observations.get("constructs"):
        site = "a recorded ruin site" if observations.get("ruins") else "a recorded construct"
        return [
            f"At the survey console for {body}, {lead} found the telltale signal again, this time just beside {site}. "
            f"{partner} wanted to mark it for the next recovery window. A previous exposure, taken with a smaller "
            "field of view, had cropped out the stretch of terrain where an ordinary reflection might have started.",
            f"{lead} asked for an undisturbed control outside the marked area. The two readings had to be taken while "
            f"the instrument was still set up the same way, so {partner} asked the waiting team to hold its slot open. "
            "The signal showed up over the control as well. That left them with a more delicate piece of work and "
            "a different question about what the original instrument had registered.",
            f"The handover for {body} retained the site in the catalogue and removed the extra recovery recommendation. "
            f"{partner} showed the next team where to repeat the sweep. When a junior specialist asked what had gone "
            f"wrong with the first view, {lead} brought up the control frame and let her run the comparison herself.",
        ]
    if pressure is not None and pressure >= 8:
        problem = (f"The {amount(pressure)} atm pressure in the record had sent the crew looking for a clean return above the ground. "
                   "The longer limb sweep swallowed a feature the short overhead view had shown.")
        choice = "trade the final image slot for a second sounding at a known elevation"
        result = "The closer approach moved back a watch. The new profile gave the next flight team a defensible corridor to check"
    elif pressure == 0 or temperature is not None and temperature < -75:
        environment = ("the zero pressure recorded for the body" if pressure == 0
                       else f"the recorded mean of {amount(temperature)} °C")
        problem = (f"Working against {environment}, the team expected a sharp thermal contrast. "
                   "An equipment fault had left the shaded control warmer on the display than its exposed neighbour.")
        choice = "leave the suspected patch off the priority map until a second pass could follow its shadow line"
        result = "One proposed descent target dropped off the list. The next team had time to add a second control along the same track"
    elif temperature is not None and temperature > 85:
        problem = (f"The mean of {amount(temperature)} °C had left the crew with a narrow window for its measurements. "
                   "One temperature channel stopped changing halfway through the sunlit track.")
        choice = "shorten the run and take a side-by-side reading across the shelter boundary with a fresh channel"
        result = "The map identified which part of the track could be used for a later pass. The next crew asked for two shorter runs"
    elif (water := number(observations, "hydrospherePercent")) is not None and water > 0:
        problem = (f"The catalogue gives {body} {amount(water)}% hydrosphere coverage. "
                   "At one boundary the wide-angle view and the higher-resolution map disagreed about which side of the relief a candidate feature lay on.")
        choice = "give up a wider strip of coverage to compare the same edge at a second viewing angle"
        result = "The next watch received a narrower boundary map and a section it could check for movement at the same local time"
    else:
        terrain = observations.get("dominantTerrain")
        place = f"the region listed under {terrain}" if terrain else "the first observation track"
        problem = f"On the approach to {place}, one frame put a clear boundary across a patch the comparison image showed as uniform."
        choice = "use the last scheduled pass to check the boundary against a neighbouring control"
        result = "The open question went to the next crew with a return track it could repeat before making commitments"
    audience = (f"The scheduler for {sites[0]} kept its crew on standby until the two accounts agreed."
                if sites else "The operations desk kept the relief crew on standby while they sorted it out.")
    return [
        f"{lead} was putting the finishing marks on the survey of {body} when {partner} brought the comparison view "
        f"back up. {problem} They had a slot left before the instrument was due for its next job. {audience}",
        f"{lead} decided to {choice}. {partner} had spent the previous shift laying out the programme and would have "
        "to tell the people waiting for the replacement data. They moved the new frame beside the old one and spent "
        "the following pass watching the reference treatment as closely as the subject of the survey.",
        f"{result}. {partner} wrote down why the last slot had gone missing and signed it with {lead}. "
        "When they turned the console over, both stayed within earshot until the relief operator had made the first comparison.",
    ]


def survey_reconstruction(evidence, *, mode="initial", previous_observations=None):
    o = evidence["observations"]
    body = evidence["bodyName"]
    lead, partner = variant({"body": body, "system": evidence.get("systemName"), "date": evidence.get("gameDate"), "mode": mode},
                            (("Elin Rook", "Bai"), ("Isak Merren", "Sorel"), ("Una Malik", "Chen"),
                             ("Asha Folke", "Danjuma")), salt="survey-crew")
    if mode == "resurvey":
        if repeat := repeat_reconstruction(body, o, previous_observations or {}, lead, partner):
            return repeat
    category = (o.get("bodyType") or "").casefold()
    if o.get("gaseousBody") or "comet" in category:
        return orbital_reconstruction(body, o, lead, partner)
    return ground_reconstruction(body, o, lead, partner)
