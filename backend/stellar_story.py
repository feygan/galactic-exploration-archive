"""Creative system and stellar reports built from a scoped archive snapshot."""

from datetime import datetime, timezone
from math import isfinite

from ai_provider import AIProviderError, generate_stellar_narrative
from event_reports import render_event_pdf, text
from source import ArchiveError
from survey_report import calendar, display_date, section


STYLES = {
    "expedition": ("Expedition chronicle", "From the bridge"),
    "gazetteer": ("Traveller’s gazetteer", "The traveller’s page"),
    "feature": ("Deep-space feature", "The long view"),
}
STAR_MEASUREMENTS = {
    "effectiveTemperatureK": ("Effective temperature", "K"), "luminositySolar": ("Luminosity", "solar luminosities"),
    "massSolar": ("Mass", "solar masses"), "radiusSolar": ("Radius", "solar radii"),
}
COUNT_NAMES = {"planets": "planet", "moons": "moon", "otherBodies": "other body"}


def templates(target):
    return {
        "templates": [{"id": key, "label": label} for key, (label, _) in STYLES.items()],
        "defaultTemplate": "feature" if target.get("targetKind") == "star" else "expedition",
    }


def named(source, field="name"):
    return text(source.get(field), 160)


def number(value):
    return value if type(value) in (int, float) and 0 <= value and isfinite(value) else None


def star_facts(row, star_names):
    return {"name": named(row), "spectralType": text(row.get("spectralType"), 40)} | {
        key: value for key in STAR_MEASUREMENTS if (value := number(row.get(key))) is not None
    } | ({"parentStarName": star_names[parent]}
         if (parent := row.get("parentStarId")) in star_names and parent != row.get("starId") else {})


def approved_facts(target, template):
    kind = target.get("targetKind")
    system = target.get("system") or {}
    system_name = named(system) or named(target, "systemName")
    system_id = target.get("systemId")
    stars = [item for item in (target.get("stars") or []) if item.get("systemId") in (system_id, None)]
    star_names = {item["starId"]: named(item) for item in stars if type(item.get("starId")) is int and named(item)}
    star = star_facts(target.get("star") or {}, star_names)
    if kind not in ("system", "star") or not system_name or kind == "star" and not star["name"]:
        raise ArchiveError("selection_invalid", "Select a catalogued system or star for this report.")
    census = target.get("survey") or {}
    colonies = sorted(target.get("colonies") or [], key=lambda item: -(number(item.get("population")) or 0))
    colony_bodies = {item.get("bodyId") for item in colonies if number(item.get("population"))}
    bodies = sorted(target.get("bodies") or [], key=lambda item: (item.get("bodyId") not in colony_bodies, item.get("bodyClass") != 1))
    body_names = {item["bodyId"]: named(item) for item in bodies if type(item.get("bodyId")) is int and named(item)}
    known_bodies = []
    for body in bodies:
        name = named(body)
        if not name or len(known_bodies) >= 12:
            continue
        facts = {"name": name, "bodyType": text(body.get("bodyType"), 70)}
        if body.get("surveyed") is True:
            facts["terrain"] = text(body.get("dominantTerrain"), 100)
        if type(body.get("bodyClass")) is int:
            facts["bodyClass"] = body["bodyClass"]
        parent_id = body.get("parentBodyId")
        parent = body_names.get(parent_id)
        if not parent and not parent_id and body.get("bodyClass") != 2:
            parent = star_names.get(body.get("starId"))
        if parent:
            facts["orbits"] = parent
        distance, unit = number(body.get("orbitalDistance")), body.get("orbitalDistanceUnit")
        if distance and parent and unit in ("AU", "km"):
            facts.update({"orbitalDistance": distance, "orbitalDistanceUnit": unit})
        known_bodies.append(facts)
    return {
        "targetKind": kind, "name": star["name"] if kind == "star" else system_name,
        "systemName": system_name, "template": template,
        "snapshotDate": target["gameDate"] if calendar(target.get("gameDate")) else None,
        "discoveryDate": system["gameDate"] if calendar(system.get("gameDate")) else None,
        "discoveryAtCampaignStart": number(system.get("discoveredTime")) == 0,
        "ageGyr": number(system.get("ageGyr")),
        "star": star if kind == "star" else None,
        "stars": [star_facts(item, star_names) for item in stars[:12] if named(item)],
        "survey": {key: value for key in (*COUNT_NAMES, "surveyedBodies", "totalBodies")
                   if type(value := census.get(key)) is int and value >= 0},
        "gravitySurveyComplete": system.get("gravitationalSurveyComplete")
        if type(system.get("gravitationalSurveyComplete")) is bool else None,
        "chartedOnlyJumpPointCount": number(target.get("chartedOnlyJumpPointCount")),
        "bodies": known_bodies,
        "colonies": [{"name": named(item), "bodyName": named(item, "bodyName"),
                      "populationMillions": number(item.get("population"))}
                     for item in colonies[:10] if named(item)],
        "connections": [{"name": named(item, "otherSystemName"), "direction": item["direction"]}
                        for item in (target.get("connections") or [])[:10]
                        if named(item, "otherSystemName") and item.get("direction") in ("outbound", "inbound", "both")],
    }


def joined(items):
    if len(items) < 2:
        return "".join(items)
    return ", ".join(items[:-1]) + " and " + items[-1]


def census_text(survey):
    labels = []
    for key, singular in COUNT_NAMES.items():
        amount = survey.get(key, 0)
        if amount:
            plural = "other bodies" if key == "otherBodies" else singular + "s"
            labels.append(f"{amount:,} {singular if amount == 1 else plural}")
    return joined(labels)


def measurement(value, unit):
    return f"{value:,.5g} {unit}"


def ledger(evidence):
    star = evidence["star"]
    survey = evidence["survey"]
    panels = [("System", evidence["systemName"]),
              ("Archive snapshot", display_date(evidence["snapshotDate"])),
              ("Recorded system discovery", display_date(evidence["discoveryDate"]))]
    if stars := evidence["stars"]:
        panels.append(("Stellar catalogue", joined([
            f"{item['name']} ({item['spectralType']})" if item["spectralType"] else item["name"] for item in stars[:4]
        ])))
    if star:
        panels.extend([("Stellar component", star["name"]), ("Spectral type", star["spectralType"])])
        if star.get("parentStarName"):
            panels.append(("Stellar orbit", f"Around {star['parentStarName']}"))
        panels.extend([(label, measurement(star[key], unit)) for key, (label, unit) in STAR_MEASUREMENTS.items() if key in star])
    elif evidence["ageGyr"] is not None:
        panels.append(("Estimated age", measurement(evidence["ageGyr"], "billion years")))
    if census := census_text(survey):
        panels.append(("Known orbiting bodies" if star else "Known system bodies", census))
    if "surveyedBodies" in survey and "totalBodies" in survey:
        panels.append(("Geological surveys", f"{survey['surveyedBodies']:,} of {survey['totalBodies']:,}"))
    if evidence["gravitySurveyComplete"] is not None:
        panels.append(("System gravitational survey", "Complete" if evidence["gravitySurveyComplete"] else "Incomplete"))
    if evidence["chartedOnlyJumpPointCount"]:
        panels.append(("Charted jump points with no known link", f"{evidence['chartedOnlyJumpPointCount']:,}"))
    supporting = []
    if star and any(key in star for key in ("effectiveTemperatureK", "massSolar", "radiusSolar")):
        supporting.append(section("Stellar type reference", "source",
            "Effective temperature, mass and radius use the archive’s spectral-type reference where values are supplied."))
    if evidence["bodies"]:
        supporting.append(section("From the body catalogue", "record", *[
            " · ".join(value for value in (row["name"], row["bodyType"], row.get("terrain"),
                f"{measurement(row['orbitalDistance'], row['orbitalDistanceUnit'])} from {row['orbits']}"
                if row.get("orbits") and row.get("orbitalDistance") else "") if value)
            for row in evidence["bodies"][:5]
        ]))
    if evidence["connections"]:
        links = {"outbound": "Outbound to", "inbound": "Inbound from", "both": "Linked in both directions with"}
        supporting.append(section("Charted system links", "record", *[
            f"{links[link['direction']]} {link['name']}" for link in evidence["connections"][:6]
        ]))
    if evidence["colonies"]:
        supporting.append(section("Recorded colonies", "record", *[
            " · ".join(value for value in (row["name"], row["bodyName"] if row["bodyName"] != row["name"] else "",
                measurement(row["populationMillions"], "million") if row["populationMillions"] is not None else "") if value)
            for row in evidence["colonies"][:5]
        ]))
    return [{"label": label, "value": value} for label, value in panels if value], supporting


def two_planet_story(facts, close, far):
    star = facts["star"]
    system = facts["systemName"]
    name, near, outside = star["name"], close["name"], far["name"]
    inner_distance = measurement(close["orbitalDistance"], close["orbitalDistanceUnit"])
    outer_distance = measurement(far["orbitalDistance"], far["orbitalDistanceUnit"])
    companion = next((item for item in facts["stars"] if item["name"] == star.get("parentStarName")), None)
    origin = f"In {system}, {name}" + (f" is classified {star['spectralType']}" if star["spectralType"] else " is a recorded stellar component")
    if companion:
        origin += f" and follows a recorded orbit around {companion['name']}."
        if star.get("luminositySolar") is not None and companion.get("luminositySolar", -1) > star["luminositySolar"]:
            origin += f" The fainter component carries a planetary chapter of its own."
    else:
        origin += "."
    contrast = (f"In its planetary record, {near} belongs to the {close['bodyType'].lower()} class at {inner_distance}. "
                f"Farther out lies {outside}, classified as {far['bodyType'].lower()}, at {outer_distance}.")
    style = facts["template"]
    if style == "expedition":
        headline = f"The wider watch around {name} of {system}"
        account = [origin + " " + contrast,
            f"Those distances put two different tasks on an observer’s schedule. A close look belongs to {near}; a wider view brings {outside} into the account. "
            f"On a watch centred on {name}, it is easy to let the first successful exposure determine the next one. "
            "The change of scale is part of the expedition. It is what keeps one good picture from setting the limits of the whole passage."]
        scene = (f"A cooling unit rattled under the camera bench while navigator Ione Venn kept the view centred on {near} at {inner_distance}. "
            f"Their last full exposure had room for a second world, {outside} at {outer_distance}, if she let go of the magnification she had spent the watch refining. "
            "The technician watched her thumb over the switch. “Keep the close frame,” she said. “Open the next one.” She heard the motor lift into a different pitch. "
            "As the wider view arrived, the first world shrank to a mark she could cover with her finger. Beyond it, another mark held its place.")
    elif style == "gazetteer":
        headline = f"Two stops in the reader’s guide to {name} of {system}"
        account = [origin + " " + contrast,
            f"A traveller learning this part of {system} would do well to give each world its own line in the itinerary. "
            f"Begin with {near}, the closer marker. Leave room on the page for {outside}, whose recorded orbit sets the wider scale. "
            "The value of the itinerary lies in the space between the entries. Each world changes the size of the journey the reader has in mind."]
        scene = (f"A passenger had one place at the viewing rail and two names on her ticket envelope. {near}, she read, {inner_distance}. "
            f"Below it, {outside}, {outer_distance}. The man beside her had a pocket scope pressed so tightly to his eye that its rubber cup left a red circle. "
            "She asked him to set it on the rail. Together they tipped it upward a little at a time, arguing over whose finger had shifted the base. "
            "At last he laughed and drew his hand back. She could feel the faint buzz of the rail through the scope while the mark settled.")
    else:
        headline = (f"A dwarf and a giant around {system}’s {name}"
                    if "dwarf" in close["bodyType"].lower() and "jovian" in far["bodyType"].lower()
                    else f"The two scales of {name} of {system}")
        account = [origin + " " + contrast,
            f"A single stellar entry can tempt the reader to give its worlds one character. The pairing of {near} and {outside} gives {name} a more varied portrait. "
            "In one column the change is a different class of world. In another it is the distance the observer has to put between the centre and edge of the frame. "
            "Taken together they give the smaller view a reason to open out."]
        scene = (f"In a cramped camera bay, apprentice photographer Mara Saye had room for one print under the light. It showed {near} at {inner_distance}, "
            f"and for twenty minutes she had been trying to find space for {outside} at {outer_distance} within the same crop. Her supervisor laid a second sheet on the bench. "
            "“Try them together.” Mara pushed a wrench aside to make room. In the close print she could follow the small mark with a fingertip. In the wider one she could "
            "feel the distance between the marks in the stretch of her hand. She moved the sheets until their edges touched.")
    return {"headline": headline, "account": account, "vignette": scene}


def inhabited_story(facts, places):
    system = facts["systemName"]
    first, second = places[:2]
    status = f"The {system} chart opens with the campaign." if facts["discoveryAtCampaignStart"] else f"The archive gives {system} a place on its discovery chart."
    anchors = joined(places[:4])
    census = census_text(facts["survey"])
    count_line = f" Its current catalogue lists {census}." if census else ""
    style = facts["template"]
    if style == "expedition":
        headline = f"The inhabited bearings of {system}"
        account = [status + count_line + f" In the latest colony register, residents are recorded at {anchors}. "
            "An expedition map has to carry both scales at once. Each populated place is one mark in the local field and the centre of a different working day.",
            f"A watch concerned with {first} and {second} consequently has several clocks in mind. Which place needs an answer first is a practical question about the people on the other end. "
            "The moment after the call arrives can give a better sense of an inhabited system than any count of its worlds."]
        scene = (f"Two call timers flashed over the bridge officer’s knee, {first} on one channel and {second} on the other. A newcomer reached for the nearer switch. "
            "The officer held up a finger and listened through the engine hum. One voice was asking for a time check; the other had lost the end of a sentence in the noise. "
            "She put the second through to the quiet speaker by the forward glass. The newcomer heard a laugh at the other end, then a voice starting over. "
            "By the time he marked the response, the first caller had already offered to wait.")
    elif style == "gazetteer":
        headline = f"Several homes under the {system} chart"
        account = [status + f" The colony register places residents at {anchors}." + count_line +
            " To set these names beside one another is to make a small map of ordinary life in the system before knowing anything about the route between them.",
            f"For a traveller, {first} comes alive through particular errands and replies; so does {second}. The colony register records people at both, a factual starting point. "
            "A guide to the system has to leave enough space for the visitor to build a more personal geography around those names."]
        scene = (f"The parcel clerk had two labels in her hand, one for {first}, the other for {second}. A man across the counter was trying to fit both addresses on a single package. "
            "She slid a second carton from the shelf and showed him where to brace the corner. He protested that the contents belonged together, then went quiet and opened the original box. "
            "There were two mugs inside, wrapped in the sleeves of an old shirt. She helped him divide the cloth between them. He packed the mugs again, more slowly this time, turning the handles toward the centre.")
    else:
        headline = f"The many centres of {system}"
        account = [status + count_line + f" The own-colony register records residents at {anchors}. "
            "A broad image can make these places seem like small variations on a single theme. The fact of residence puts a different centre into each local view.",
            f"Look toward {first} and then toward {second}. The frame changes with the selected place, and so does the set of people for whom the other world is far away. "
            "The richness of the system lies in the coexistence of those views. One publication can set them side by side and give each a scale of its own."]
        scene = (f"The canteen window ran with condensation, and someone had drawn a line with a fingertip between {first} and {second} on the glass. "
            "A cook brought out two bowls and set them by the names while an off-duty steward opened a folded note from home. She read it once, then beckoned the cook over. "
            "It contained a recipe they had both been claiming for different places. He leaned close enough to fog the glass again. When he finished reading, he carried one bowl to the stove "
            "and returned with the extra seasoning tucked into the palm of his hand.")
    return {"headline": headline, "account": account, "vignette": scene}


def offline_story(facts):
    star = facts["star"]
    system = facts["systemName"]
    title_name = f"{star['name']} of {system}" if star else system
    style = facts["template"]
    if star:
        planets = sorted((body for body in facts["bodies"] if body.get("bodyClass") == 1 and body["bodyType"]
            and body.get("orbits") == star["name"] and body.get("orbitalDistanceUnit") == "AU"),
            key=lambda body: body["orbitalDistance"])
        if len(planets) > 1 and planets[0]["bodyType"] != planets[-1]["bodyType"]:
            return two_planet_story(facts, planets[0], planets[-1])
    else:
        places = list(dict.fromkeys(colony["bodyName"] or colony["name"] for colony in facts["colonies"] if colony["populationMillions"]))
        if len(places) > 1:
            return inhabited_story(facts, places)
    world_names = [row["name"] for row in facts["bodies"][:3]]
    world = world_names[0] if world_names else title_name
    if star:
        opening = f"The {system} catalogue records {star['name']}" + (
            f" with the spectral classification {star['spectralType']}." if star["spectralType"] else "."
        )
        if "luminositySolar" in star:
            opening += f" Its light output is {measurement(star['luminositySolar'], 'times solar')} in the stellar entry."
    elif facts["discoveryAtCampaignStart"]:
        opening = f"The campaign opens with {system} already on the chart."
    elif facts["discoveryDate"]:
        opening = f"The {system} discovery enters the chart on {display_date(facts['discoveryDate'])}."
    else:
        opening = f"The chart gives {system} a name and a place among the systems already catalogued."
    worlds = census_text(facts["survey"])
    anchor = f"Here the catalogue lists {worlds}" if worlds else "The catalogue fixes the scale of the report"
    anchor += f", with {joined(world_names)} among its named entries." if world_names else "."
    if not star and len(facts["stars"]) > 1:
        anchor += f" The published stellar entries include {joined([item['name'] for item in facts['stars'][:3]])}."
    elif star and "effectiveTemperatureK" in star:
        anchor += f" A recorded effective temperature of {measurement(star['effectiveTemperatureK'], 'K')} gives the light a second scale."
    outbound = next((item for item in facts["connections"] if item["direction"] in ("outbound", "both")), None)
    inbound = next((item for item in facts["connections"] if item["direction"] == "inbound"), None)
    if outbound:
        route = f"On the system chart, an outbound connection leads toward {outbound['name']}."
    elif inbound:
        route = f"The system chart shows an inbound connection from {inbound['name']}."
    else:
        route = "The chart and the body catalogue answer different questions about the same place."
    location = f"an observation of {world}" if world_names else f"the field around {title_name}"
    traveller_place = facts["colonies"][0]["name"] if facts["colonies"] else world

    if style == "expedition":
        title = f"Across the charts of {title_name}" if not star else f"A bearing on {title_name}"
        if not star and outbound:
            title = f"The {outbound['name']} bearing out of {title_name}"
        account = [
            opening + " " + anchor + " An expedition reads that catalogue as a series of distances to cover. "
            "A name identifies the next fix, and the stretch of chart surrounding it gives that fix its scale.",
            route + " A bridge crew moving from the regional chart to a local view has to make the same change of scale. "
            "The system name stays in the corner of the display while the places that fill the watch begin to separate. "
            "For a long watch, a handful of legible local names can carry more weight than the crowded regional view.",
        ]
        leg = f"the departure toward {outbound['name']}" if outbound and not star else (
            f"the approach from {inbound['name']}" if inbound and not star else location
        )
        scene = (
            f"The junior navigator asked for a wider view of {leg}. The watch officer slid her own chair aside and let him take the centre display. "
            "He brought the chart out one step at a time until the runs between marks stopped looking equal. “Pick the one you’re going to watch,” she said. "
            "He set a tiny amber cross, then waited as the rest of the overlay went dark. The point held its place. On the edge of the glass he could see "
            "the reflection of the officer’s cup, trembling faintly in the heat from the console. He checked the bearing again."
        )
    elif style == "gazetteer":
        title = f"A traveller’s compass for {title_name}"
        account = [
            f"For an arriving traveller, {title_name} is a name on a larger chart and the beginning of a much smaller map. "
            + opening + " " + anchor,
            route + (f" In the system’s colonial register, {traveller_place} carries a place of its own." if facts["colonies"] else "") +
            " The most useful page in a travelling book is often the one with generous space around the names. "
            "That is where the reader can mark which part of the chart the journey is actually about. "
            "A fold in that paper can become a private border between the journey one planned and the place one comes to know.",
        ]
        scene = (
            f"A passenger waiting near the viewing rail had folded the section of her chart that dealt with {title_name} until it fit in one hand. "
            "The child beside her wanted to know what came after the crease. She opened the paper across the warm metal rail, holding down the corner with a knuckle. "
            f"Together they found {traveller_place} on the broader sheet. He moved his finger toward the next mark and frowned at the gap. "
            "She gave him the pencil. When the cabin lights dimmed he was still drawing the route in little strokes, lifting the point at each turn."
        )
    else:
        title = f"The distance inside {title_name}" if not star else f"The reach of {title_name}"
        account = [
            opening + " " + anchor + " A catalogue works at a remove. It can hold a star and the places around it in the same narrow view, "
            "and the reader has to supply the distances between them.",
            route + " A wider view gives each name a regional address. The local view gives it neighbours. "
            "Switching between the two is part of learning to see this part of space, with its short labels and its much longer intervals. "
            "Read at that scale, even a spare catalogue can suggest where an observer would turn the instrument next.",
        ]
        scene = (
            f"A camera technician on a late watch was trying to fit the bright part of {location} and the darker field beyond it into a single exposure. "
            "Every setting flattened one of the two. She saved a short exposure and followed it with a long one, then dimmed the console and called her relief over. "
            "He looked at the short frame first and reached for the focus ring. She laid a finger on his hand and brought up the long exposure beside it. "
            "He sat back. In the second frame the edges had opened out, and what he had taken for empty glass now had depth."
        )
    return {"headline": title, "account": account, "vignette": scene}


def compose_report(*, target, campaign, report_metadata=None, template=None,
                   provider="local", model=None, artwork=None, emblem=None, now=None):
    template = templates(target)["defaultTemplate"] if template is None else template
    if not isinstance(template, str) or template not in STYLES or provider not in ("local", "openai"):
        raise ArchiveError("input_invalid", "Choose a supported stellar report style and writing method.")
    evidence = approved_facts(target, template)
    report_metadata = report_metadata or {}
    branding = report_metadata.get("branding") or {}
    identity = report_metadata.get("civilisationIdentity") or campaign.get("identity") or {}
    details = {"observations": "player-visible archive snapshot", "composition": "offline literary account",
               "fiction": "offline imagined scene"}
    if provider == "openai":
        try:
            story = generate_stellar_narrative(evidence, model=model)
        except AIProviderError as exc:
            raise ArchiveError(exc.code, str(exc)) from exc
        model = story["model"]
        details["composition"] = "AI-assisted literary account"
        details["fiction"] = "AI-assisted imagined scene"
        details["ai"] = {"provider": provider, "model": model,
                         "requestId": story.get("request_id"), "responseId": story.get("response_id")}
    else:
        story, model = offline_story(evidence), None
    label, account_title = STYLES[template]
    briefing, support = ledger(evidence)
    subtitle = f"{evidence['name']}, {evidence['systemName']}" if evidence["star"] else evidence["systemName"]
    document = report_metadata | {
        "schemaVersion": 1, "kind": target["targetKind"], "targetKind": target["targetKind"],
        "targetId": target["targetId"], "systemId": target["systemId"], "systemName": evidence["systemName"],
        "gameId": campaign.get("gameId"), "raceId": campaign.get("raceId"), "gameDate": evidence["snapshotDate"],
        "template": template, "reportType": label, "title": f"{story['headline']} · {label}", "headline": story["headline"],
        "subtitle": subtitle, "issuer": branding.get("name") or identity.get("raceTitle") or "Galactic Exploration Archive",
        "directorate": branding.get("department") or branding.get("organisation") or "Exploration Correspondence",
        "generatedAtUtc": now if isinstance(now, str) else (now or datetime.now(timezone.utc)).isoformat(),
        "evidence": evidence, "briefing": briefing, "provenance": details, "provider": provider, "model": model,
        "artworkTitle": "Star artwork" if evidence["star"] else "System artwork",
        "artworkCaption": "An artistic impression of the selected star." if evidence["star"] else
                           "Illustration from the system's artwork collection.",
        "sections": [section(account_title, "account", *story["account"]),
                     section("An imagined passage", "fiction", story["vignette"]), *support],
    }
    return {"document": document, "pdf": render_event_pdf(document, artwork=artwork, emblem=emblem, narrative_first=True), "model": model}
