"""Offline factual accounts and event-specific fictional reconstructions."""

import re

from report_fiction import variant
from survey_report import display_date


def fact(evidence, label):
    return next((row["value"] for row in evidence.get("recordDetails", []) if row["label"].casefold() == label.casefold()), None)


def participant(evidence, role):
    return next((item["name"] for item in evidence.get("participants", []) if item["role"].casefold() == role.casefold()), None)


def when(evidence):
    day = display_date(evidence.get("gameDate"))
    return f" on {day}" if day else ""


def place(evidence):
    world, system = evidence.get("bodyName") or evidence.get("researchSite"), evidence.get("systemName")
    if world and system and world != system and not world.startswith(f"{system} "):
        return f" on {world} in {system}"
    if world:
        return f" on {world}"
    return f" in {system}" if system else ""


def research(evidence):
    project = evidence.get("researchProject") or fact(evidence, "Research project")
    lead = evidence.get("researchLead") or participant(evidence, "Science team lead")
    team = f"The science team led by {lead}" if lead else "The research team"
    if project:
        account = f"{team} completed {project}{place(evidence)}{when(evidence)}."
        if purpose := evidence.get("researchPurpose"):
            account += f" The technology catalogue describes the project as “{purpose.rstrip('.')}”."
        elif field := evidence.get("researchField"):
            account += f" The technology catalogue places the project in {field}."
        return f"{project} completed", [account]
    return evidence["title"], [evidence["summary"] or evidence["title"]]


def personnel(evidence):
    name = evidence.get("commanderName")
    retirement = evidence["kind"] == "retirement"
    outcome = "retired from service" if retirement else evidence.get("healthObservation")
    if not name or not outcome:
        return evidence["title"], [evidence.get("logEntry") or evidence["summary"] or evidence["title"]]
    age = f" at age {evidence['ageYears']}" if retirement and "ageYears" in evidence else ""
    if outcome.startswith("been killed"):
        outcome = outcome.removeprefix("been ")
        outcome = "was " + outcome
    story = f"{name} {outcome}{age}{place(evidence)}{when(evidence)}."
    assignment = evidence.get("assignmentAtEvent")
    if evidence.get("personnelAssignmentStatus") == "unassigned":
        story += " The personnel entry records no active assignment at the time."
    elif assignment:
        story += f" The personnel entry gives the assignment as {assignment.rstrip('.')}."
    if retirement:
        title = f"{name} retires"
    elif outcome.startswith("died"):
        title = f"{name} dies of natural causes"
    elif outcome.startswith("was killed"):
        title = f"{name} dies in an accident"
    elif "forced retirement" in outcome:
        title = f"{name} leaves service on medical grounds"
    else:
        title = f"Health update for {name}"
    return title, [story]


def mineral_exhaustion(evidence):
    mineral, body = evidence.get("mineral"), evidence.get("bodyName")
    if not mineral:
        return evidence["title"], [evidence.get("logEntry") or evidence["summary"] or evidence["title"]]
    where = f" on {body}" if body else ""
    account = [f"The known {mineral} deposits were exhausted{place(evidence)}{when(evidence)}."]
    if evidence.get("allDepositsExhausted") is True:
        account[0] += " The same entry records that all mineral deposits at the site had run out."
    return f"{mineral} deposits exhausted{where}", account


def mining(evidence):
    operator = evidence.get("companyName") or participant(evidence, "Civilian operator")
    site = evidence.get("bodyName") or fact(evidence, "Body")
    outcome = (evidence.get("miningOutcome") or fact(evidence, "Activity") or "").casefold()
    if operator and site and any(word in outcome for word in ("closure", "disband", "closed", "removed")):
        account = [f"Mining ended on {site} when its remaining mineral deposits ran out. {operator} disbanded its mining complexes, and the colony was removed."]
        prior = [row for row in evidence.get("relatedRecords", []) if "expanded" in row["summary"].casefold()]
        if prior:
            last = prior[-1]
            date = display_date(last["gameDate"])
            account.append(f"On {date}, {last['summary'].rstrip('.')}. The expansion entry captures the mine at work before the last deposits ran out.")
        return f"{operator} shuts down on {site}", account
    if operator and site and "expan" in outcome:
        count = evidence.get("miningComplexes")
        how_far = f" to {count:,} complexes" if count is not None else ""
        return f"{operator} expands on {site}", [f"{operator} expanded its mining operation on {site}{how_far}{when(evidence)}."]
    return evidence["title"], [evidence.get("logEntry") or evidence["summary"] or evidence["title"]]


def discovery(evidence):
    name = evidence["systemName"] or evidence["title"].removesuffix(" discovered")
    civilisation = evidence.get("civilisationName")
    chart = f"{civilisation}'s charts" if civilisation else "the charts"
    account = [f"{name} entered {chart}{when(evidence)}."]
    activity = evidence.get("discoveryActivity") or {}
    fleet = next((row["name"] for row in activity.get("contemporaneous", []) if row["kind"] == "fleet-transit"), None)
    credited = [row["name"] for row in evidence.get("participants", []) if row["role"] == "Ship named in discovery history"]
    if credited:
        account[0] += f" The ship history for {', '.join(credited)} records the discovery at the same time."
    elif fleet:
        account.append(f"{fleet} logged a transit at the discovery timestamp. Its entry leaves the destination unnamed.")
        if activity.get("laterSurvey"):
            account[-1] += " The dated survey entries below show where its work later took it."
    connection = next((row["value"] for row in (evidence.get("currentContext") or {}).get("facts", [])
                       if row["label"].startswith("Explored jump connection")), None)
    if connection:
        as_of = display_date(evidence["currentContext"]["gameDate"])
        account.append(f"By {as_of}, the chart showed an explored jump connection with {connection}.")
    return f"{name} enters the charts", account


def terrain(evidence):
    world = evidence.get("bodyName") or evidence.get("systemName")
    older, newer = evidence.get("previousTerrain"), evidence.get("newTerrain")
    if world and newer:
        change = f"from {older} to {newer}" if older else f"to {newer}"
        account = [f"{world}'s dominant terrain shifted {change}{when(evidence)}. The change is to the world's overall terrain classification."]
        if stated := evidence.get("statedCause"):
            reason = stated[0].lower() + stated[1:].rstrip(".")
            account.append(f"Aurora attributes the transition to {reason}.")
        return f"{world} shifts to {newer} terrain", account
    if world:
        return f"Dominant terrain changes on {world}", [evidence.get("logEntry") or evidence["summary"] or evidence["title"]]
    return evidence["title"], [evidence.get("logEntry") or evidence["summary"] or evidence["title"]]


def production(evidence):
    product = evidence.get("productionItem")
    if not product:
        return evidence["title"], [evidence.get("logEntry") or evidence["summary"] or evidence["title"]]
    site = evidence.get("location")
    location = f" at {site}" if site else ""
    return f"Production completed for {product}", [f"Production of {product} completed{location}{when(evidence)}."]


def construction(evidence):
    vessel = evidence.get("shipName")
    if not vessel:
        return evidence["title"], [evidence.get("logEntry") or evidence["summary"] or evidence["title"]]
    site = evidence.get("location")
    location = f" at {site}" if site else ""
    design = evidence.get("shipClass")
    known_class = f" ({design} class)" if design else ""
    account = f"Construction of {vessel}{known_class} was completed{location}{when(evidence)}."
    if assignment := fact(evidence, "Assignment recorded at construction"):
        account += f" The entry records an initial assignment to {assignment.rstrip('.')}."
    return f"{vessel} completed", [account]


def colony(evidence):
    name = evidence.get("colonyName") or evidence.get("bodyName") or evidence["title"]
    where = evidence.get("bodyName") or evidence["systemName"]
    place = f" on {where}" if where and where != name else ""
    profile = evidence.get("colonyProfile") or {}
    number = profile.get("populationMillions")
    if evidence["kind"] == "colony-population" and number is not None and number > 0:
        residents = number * 1_000_000
        count = f"about {residents:,.0f} residents" if residents >= 1 else "a small positive population"
        account = [f"The first positive population recorded for {name}{place} was {count}. The site now had residents on the colony register.",
                   "A staffed site has recurring needs. Any future changes in transport, services or supplies belong to the settlement’s subsequent record."]
        return f"First residents appear in the {name} record", account
    label = profile.get("label")
    account = [f"{name}{place} appeared in the colony register for the first time in this sync."]
    if label:
        account.append(f"The facilities suggest a {label.lower()}. {profile.get('description') or ''}".strip())
    return evidence["title"], account


WRITERS = {
    "research": research, "civilian-colony": mining, "discovery": discovery,
    "colony": colony, "colony-population": colony, "terrain": terrain,
    "retirement": personnel, "commander-health": personnel, "mineral-exhaustion": mineral_exhaustion,
    "production": production, "ship-construction": construction,
}

IMPLICATIONS = {
    "terraforming": "This records a point in the world's environmental history. Later surveys can show how the atmosphere, ice cover and conditions for settlement developed after it.",
    "archaeology": "The recorded site gives a future expedition a place to begin tracing what survived.",
    "contact": "The detection gives diplomats and survey crews a point from which to follow later identifications and communications.",
    "combat": "Later movement and loss records can show whether the reported action altered the situation in this system.",
    "ship-destruction": "The loss belongs in the chronology of this system. The surviving record gives its own account of which ship or contact was destroyed.",
}


def offline_story(evidence):
    writer = WRITERS.get(evidence["kind"])
    if writer:
        return writer(evidence)
    paragraphs = [evidence.get("logEntry") or evidence["summary"] or evidence["title"]]
    implication = IMPLICATIONS.get(evidence["kind"])
    if implication:
        paragraphs.append(implication)
    return evidence["title"], paragraphs


def documented_lead(evidence):
    """Provide a fixed opening when the importer resolved the event's subject."""
    subject = {
        "research": "researchProject", "retirement": "commanderName", "commander-health": "healthObservation",
        "mineral-exhaustion": "mineral", "terrain": "newTerrain", "discovery": "systemName",
        "civilian-colony": "companyName", "colony": "colonyName", "colony-population": "colonyName",
        "production": "productionItem", "ship-construction": "shipName", "terraforming": "terraformingOutcome",
    }.get(evidence["kind"])
    if subject and evidence.get(subject):
        return offline_story(evidence)[1][0]
    return None


def scene_location(evidence, preposition):
    site = evidence.get("bodyName") or evidence.get("researchSite") or evidence.get("location")
    system = evidence.get("systemName")
    if site and (not system or site.casefold() != system.casefold()):
        return f" {preposition} {site}"
    if system:
        return f" in {system}" if system.casefold().endswith(" system") else f" in the {system} system"
    return ""


def scene_choice(evidence, choices, topic):
    return variant(
        {key: evidence.get(key) for key in ("eventId", "kind", "gameDate", "title", "location", "commanderName", "assignmentAtEvent")},
        choices, salt=topic,
    )


def duty(evidence):
    assignment = evidence.get("assignmentAtEvent") or ""
    if evidence.get("personnelAssignmentStatus") == "unassigned" or assignment.casefold() == "unassigned":
        return "", ""
    rendered = assignment.casefold()
    if rendered.startswith("academy commandant"):
        campus = assignment[len("academy commandant"):].strip(" -–—:().")
        if campus.casefold().startswith("at "):
            campus = campus[3:]
        if campus.casefold().startswith("of "):
            campus = campus[3:]
        return "academy", campus
    for prefix in ("commanding officer of ", "c.o. "):
        if rendered.startswith(prefix):
            return "command", assignment[len(prefix):]
    return "posting", assignment if assignment else ""


def duty_place(posting, post, evidence):
    if posting == "academy":
        return f" at the academy on {post}" if post else " at the academy"
    if posting == "command":
        return f" aboard {post}"
    return scene_location(evidence, "at")


def health_scene(evidence):
    name = evidence.get("commanderName") or "The officer"
    observation = (evidence.get("healthObservation") or "").casefold()
    outcome = evidence.get("healthOutcome")
    posting, post = duty(evidence)
    where = duty_place(posting, post, evidence)

    if outcome == "death" or observation.startswith(("died", "been killed")):
        if "accident" in observation:
            scene = scene_choice(evidence, (
                f"The tread shifted under {name}'s foot on the stairs{where}. They caught the rail with one hand, "
                "but the loose tread tipped and they fell backwards onto the landing. A witness knelt beside them "
                f"and called for a medic. {name} died before help reached the landing.",
                f"The lift{where} had stopped short of the floor. {name} had one foot across the gap when the car "
                "moved again. The attendant hit the emergency stop and called down to them. By the time the rescue "
                f"crew opened the doors, {name} had died.",
                f"A loaded trolley broke loose on the ramp{where}. {name} turned at the sound of the wheels "
                "and was struck before they could clear its path. The people at the foot of the ramp pulled the "
                f"trolley back and called for help. The impact had killed {name}.",
            ), "fatal accident")
        elif "natural causes" in observation:
            scene = scene_choice(evidence, (
                f"{name} woke in the night with a weight in their chest and pressed the call button beside the bed. "
                "The attendant heard breathing on the line, then silence. By the time the attendant reached "
                f"the room, {name} had died of a heart attack.",
                f"{name} was halfway through a sentence when their voice failed. Someone pulled a chair up behind "
                "them and called for help. A blood vessel in their brain had ruptured. Even as the medical team "
                f"gathered round the stretcher, {name} slipped out of consciousness and died.",
            ), "natural death")
        else:
            # A record of death alone doesn't establish an accident or an illness.
            return ()
        return (scene,)

    if outcome == "forced-retirement" or "forced retirement" in observation:
        diagnosis, limitation = scene_choice(evidence, (
            ("advanced glaucoma", "whole patches of the display disappeared when they looked straight at it"),
            ("an inner-ear disorder", "a turn of the head could bring on a spell of vertigo without warning"),
            ("a heart rhythm disorder", "they could lose consciousness with too little warning to call for help"),
        ), "medical retirement")
        question = {
            "academy": "the next intake at the academy" + (f" on {post}" if post else ""),
            "command": f"another watch aboard {post}",
        }.get(posting, "active duty")
        return (f"{name} asked the examining physician whether they could return for {question}. "
                f"The examination had confirmed {diagnosis}. The physician explained why it was unsafe: {limitation}. "
                f"{name} took a moment before asking, “Is that permanent?” The physician drew up a chair. "
                "It was. Medical retirement took effect that day.",)

    if not (observation or outcome):
        return ()
    origin, sign, diagnosis = scene_choice(evidence, (
        ("a fall against a stair rail", "the floor seemed to tip each time they turned their head", "an inner-ear injury"),
        ("a fall that trapped their wrist under a heavy door", "two fingers let go whenever they tried to make a fist", "nerve damage in the hand"),
        ("a fall in which they struck their head", "a bright crescent crossed their vision just before the pain began", "recurrent migraines"),
    ), "health condition")
    incident = f"After {origin}{where}, {name} found that {sign}. An examination pointed to {diagnosis}."
    if outcome == "ongoing-health-impact" or "long-term" in observation or "long term" in observation:
        incident += " They asked how long it would be before it stopped happening. The doctor expected the symptoms to persist."
    return (incident,)


def retirement_scene(evidence):
    name = evidence.get("commanderName") or "The retiree"
    posting, post = duty(evidence)
    site = duty_place(posting, post, evidence)
    if posting == "academy":
        return (f"For the final time as commandant, {name} called the cadets{site} to attention. "
                "The commandant returned their salute and stepped down from the dais. The cadets held their places "
                "until the commandant had passed through their ranks.",)
    if posting == "command":
        return (f"The watch stood to attention as {name} relinquished command of {post}. The officer of the watch "
                "asked permission to carry on. The retiring commander returned the salute and crossed the gangway for the last time.",)
    age = evidence.get("ageYears")
    age_at_retirement = f" at {age}" if age is not None else ""
    return (f"On the day {name} retired{age_at_retirement}, the officer receiving their service badge reached out "
            "to take it. The retiree felt the worn edge of the pin with a thumb before laying it in the officer's hand.",)


def research_scene(evidence):
    project = evidence.get("researchProject") or fact(evidence, "Research project") or "the study"
    lead = evidence.get("researchLead") or participant(evidence, "Science team lead") or "the lead researcher"
    where = scene_location(evidence, "at")
    field = (evidence.get("researchField") or "").casefold()
    if any(term in field for term in ("sensor", "communications", "electronic")):
        return (f"At the final trial of {project}{where}, a return flickered beneath the noise. {lead} covered "
                "the reference trace and asked the second observer to mark each repetition. When they uncovered "
                "the trace again, every mark coincided with a peak.",)
    if any(term in field for term in ("biology", "genetic")):
        return (f"At the final review of {project}{where}, {lead} laid two sets of observations side by side. "
                "Each team had worked independently. The same change appeared in both sets, right down to the "
                "point where it stopped. The researchers put the two curves up together to show their result.",)
    return (f"The last result for {project} came in{where} while {lead} was still standing at the display. "
            "One value had been circled on the prediction before the test began. The researcher uncovered "
            "it only after everyone could see the measured value. The two agreed.",)


def terrain_scene(evidence):
    where = scene_location(evidence, "on")
    new = evidence.get("newTerrain")
    if not new:
        return ()
    old = evidence.get("previousTerrain")
    old_map = f"The earlier map still showed {old} beneath the wheels. " if old else ""
    return (f"The survey driver{where} stopped at the last marker where the map and the ground still agreed. "
            f"{old_map}The surveyor opened the wider view. The same change extended beyond the range of the vehicle "
            f"in every direction. They marked the terrain {new}.",)


def discovery_scene(evidence):
    system = evidence.get("systemName") or "the new system"
    ship = participant(evidence, "Ship named in discovery history")
    aboard = f" aboard {ship}" if ship else ""
    return (f"The navigator{aboard} took a bearing on the unfamiliar stars and turned the old chart beneath the sight. "
            f"Nothing on it matched the view. A second fix from the same crossing agreed with the first. The navigator "
            f"marked their position on a fresh chart of {system}.",)


def mining_scene(evidence):
    where = scene_location(evidence, "on")
    operator = evidence.get("companyName") or "the mining company"
    outcome = (evidence.get("miningOutcome") or "").casefold()
    if "expan" in outcome:
        count = evidence.get("miningComplexes")
        expansion = f"now had {count:,} mining complexes" if type(count) is int else "had expanded its mining operation"
        return (f"The new ore line{where} started empty. The loader tipped a bucket onto the belt, and the foreman "
                f"walked alongside it until the first ore dropped into the receiving bay. {operator} {expansion}{where}.",)
    if any(term in outcome for term in ("closure", "disband", "closed", "removed")):
        return (f"The loader brought up the last ore{where} and set its bucket down against the bare floor. "
                f"The fitter at the head of the line cut the power. One by one the belts ran empty and stopped. "
                f"That was the end of mining there for {operator}.",)
    return ()


def mineral_scene(evidence):
    mineral = evidence.get("mineral") or "ore"
    where = scene_location(evidence, "at")
    extent = ("No other known deposit on the body held anything the miners could recover."
              if evidence.get("allDepositsExhausted") is True else f"That partial load was the last of the known {mineral} deposits.")
    return (f"The last carrier of {mineral}{where} came in underweight. The scale operator checked the zero "
            f"and weighed it again. The miners tipped the bucket forward to show the bare steel inside. {extent}",)


def construction_scene(evidence):
    ship = evidence.get("shipName") or "the new ship"
    where = scene_location(evidence, "at")
    design = evidence.get("shipClass")
    hull = f"the {design}-class hull" if design else "the hull"
    return (f"In the yard{where}, the last shore connection came away from {ship}. For a moment the work lights "
            f"alone picked out the shape of {hull}. Then its own running lights came up from bow to stern. "
            "The yard engineer declared the ship complete.",)


def production_scene(evidence):
    item = evidence.get("productionItem") or "the order"
    where = scene_location(evidence, "at")
    return (f"With one unit still to pass inspection, the production line{where} fell quiet. "
            f"The inspector checked the last unit against the first and released it. The counter for {item} "
            "rolled down to zero outstanding.",)


def settlement_scene(evidence):
    colony = evidence.get("colonyName") or evidence.get("bodyName") or "the settlement"
    facility = next((item["name"] for item in (evidence.get("colonyProfile") or {}).get("facilities") or [] if item.get("name")), None)
    marker = f" beside {facility}" if facility else ""
    if evidence["kind"] == "colony-population":
        return (f"The first residents of {colony} carried their luggage through the entrance together. "
                "The quarters smelled of fresh sealant. Someone found the light switch by touch, and for the first "
                "time the windows of the settlement shone with people moving behind them.",)
    if evidence["kind"] == "colony-change":
        return ()
    return (f"A worker{marker} at {colony} raised the aerial while a second held the base steady. "
            "The first time they called, their own voices came back through the speaker. On the second call "
            "another station answered and asked for the settlement's name. This time they could give it.",)


def terraforming_scene(evidence):
    where = scene_location(evidence, "on")
    outcome = (evidence.get("terraformingOutcome") or "").casefold()
    gas = evidence.get("terraformingGas")
    if outcome == "breathable-atmosphere":
        return (f"When the atmosphere became breathable{where}, a technician carried the portable monitor "
                "outside and took a fresh reading at the crew entrance. Only when the instrument agreed did "
                "the technician open their visor. Their colleague heard an unamplified voice across the ramp.",)
    if outcome == "ice-frozen":
        return (f"The two marker poles{where} had swung with the swell the previous night. By morning they stood "
                "motionless. A surveyor sounded the surface between them and heard the same hard note all the way across. "
                "The sheet had frozen over.",)
    if outcome == "ice-melted":
        return (f"At the edge of the ice sheet{where}, a surveyor watched the last narrow strip part under its own weight. "
                "The two pieces slipped below the surface. A wave ran the length of the channel where the ice had been.",)
    if gas:
        if outcome == "gas-removed":
            return (f"At the atmosphere station{where}, the trace for {gas} had drawn closer to the baseline "
                    "with every reading. The two lines finally met. A fresh sample left them indistinguishable.",)
        direction = "removal" if "remov" in outcome else "addition"
        if outcome.endswith("-target"):
            return (f"The operator at the atmosphere station{where} watched the trace for {gas} approach the "
                    f"marked {direction} target. When the second instrument confirmed the reading, the operator "
                    f"called a halt to the {direction} of {gas}.",)
        return (f"At the atmosphere station{where}, a technician set the new {gas} reading beside the one taken "
                f"before the {direction} run. The readings had begun to separate. A second instrument showed the same change.",)
    return ()


def archaeology_scene(evidence):
    where = scene_location(evidence, "at")
    focus = (evidence.get("title") or "").casefold()
    if "recover" in focus or "exploit" in focus:
        return (f"During the recovery{where}, a surveyor stopped the lift as a fragment cleared the ground. "
                "A smaller piece underneath carried the other half of a mark on its edge. The surveyor lowered "
                "the fragment, and the two pieces came up together in the sling.",)
    if "research" in focus:
        return (f"Under a low lamp{where}, a researcher turned a cast of the worn inscription. "
                "What had looked like a break in the surface cast the same shadow on each surviving example. "
                "The researcher could finally distinguish the repeated mark from the damage around it.",)
    return (f"A surveyor{where} lowered a lamp until a straight line showed across three apparently separate "
            "fragments. A colleague followed it from the far side and touched the groove where it emerged "
            "beyond the last break. They were standing over pieces of the same structure.",)


def contact_scene(evidence):
    where = scene_location(evidence, "near")
    return (f"At first contact{where}, the watch operator heard a pattern repeat beneath the noise. "
            "They lifted the headphones and the sound vanished. On the independent receiver across the room "
            "a second operator was already tapping out the same rhythm.",)


def combat_scene(evidence):
    where = scene_location(evidence, "near")
    if evidence["kind"] in {"ship-destruction", "ship-loss"}:
        ship = evidence.get("shipName") or "the ship"
        return (f"On the plot{where}, the single trace for {ship} broke into several. The watchkeeper called "
                "its identification twice. Only its fragments kept moving across the display.",)
    action = (evidence.get("title") or "combat").partition(" · ")[0].removesuffix(" reported").casefold()
    if "ground" in action:
        return (f"During the fighting{where}, a burst of impacts sent dust over the position. "
                "The signaller could see the figures alongside them only when another flash lit the dust. "
                "Through the noise came an answer to the call they had been repeating.",)
    if "boarding" in action:
        return (f"As the boarding party crossed the threshold{where}, the lights in the passage failed. "
                "In the swing of a hand lamp two groups caught sight of one another across the narrow space. "
                "The first impact rang through the deck.",)
    return (f"The first flare of the engagement{where} was bright enough to show on both the display and the "
            "dark glass beside it. Before the observer could point it out, another flare answered across the gap.",)


def service_scene(record, title, where, actor):
    if "command assignment" in title:
        match = re.fullmatch(r"(.{1,180}?) (?:was |has been )?assigned as (.{1,200}?)\.?", record, re.I)
        if match:
            name, post = match.groups()
            if post.casefold().startswith("commanding officer of "):
                ship = post[len("commanding officer of "):]
                return (f"The watch stood as {name} took command of {ship}{where}. The outgoing officer gave the state of "
                        "the ship aloud and waited. “I relieve you,” the new commander said. Only then did the watch change hands.",)
            return (f"At the handover{where}, {name} listened as the appointment to {post} was read aloud. "
                    "The outgoing officer took off the badge of office and passed it across. The appointment took effect there and then.",)
    if "experience" in title:
        match = re.match(r"The (.{1,100}?) bonus of (.{1,180}?) (?:has )?increased to ([\d.]+%)", record, re.I)
        if match:
            skill, name, rating = match.groups()
            action = {
                "crew training": "A crew member hesitated halfway through the drill. The officer asked them to start "
                                "at that point. On the second run the whole section finished together.",
                "ground combat training": "One section still needed a prompt to finish the exercise. The officer "
                                          "took them back to the missed signal. This time every member responded.",
                "logistics": "Two loads had been given the same transfer slot. The officer spotted the overlap while "
                             "there was still a berth free and sent the second load straight there.",
                "mining": "The second carrier weighed less than the first although both had left full. "
                          "The officer walked the conveyor and found the ore spilling between two belts.",
                "reaction": "The signal light came on before the examiner finished the countdown. "
                            "The officer had already answered it when the examiner looked up.",
                "political reliability": "Asked to give the orders in their own words, the officer repeated the "
                                         "unpopular clause as clearly as the one the room had cheered.",
            }.get(skill.casefold())
            if action:
                return (f"In the assessment that raised {name}’s {skill} rating to {rating}{where}, "
                        f"the decisive moment came on the last test. {action}",)
    if "senior officer required" in title:
        match = re.match(r"(.{1,180}?) is too junior to effectively command (.{1,180}?)\.", record, re.I)
        if match:
            name, unit = match.groups()
            rank = re.search(r"(?:rank of |rank is |rank: )(.{1,70}?) (?:is required|required)", record, re.I)
            limit = f"The command required an officer of the rank of {rank[1]}." if rank else "The post called for a more senior officer."
            return (f"During the command review of {unit}{where}, {name} gave their rank. The reviewing officer "
                    f"kept a finger against the higher grade beside the command. {limit}",)
    if "ship scrapped" in title:
        match = re.match(r"(.{1,180}?) has scrapped (?:the )?(.{1,180}?)(?: due to|\.|$)", record, re.I)
        if match:
            operator, ship = match.groups()
            return (f"The yard crew{where} disconnected shore power from {ship} and waited for the last light "
                    f"in the hull to go out. On the signal from {operator}, the crane lifted the first hull section clear.",)
    if title.startswith("new ") and any(label in title for label in ("officer", "administrator", "scientist")):
        role = title.removeprefix("new ")
        recruit = re.match(
            r"(.{1,150}?) (?:Ground Combat (?:Training|Offence|Defence|Logistics|Occupancy)|"
            r"Crew Training|Fleet Initiative|Reaction|Political Reliability|Light Tactical|Carrier Operations) [\d.]+%",
            record, re.I,
        )
        name = recruit[1] if recruit else actor
        if name:
            return (f"When {name}’s name was called{where}, the new {role} stepped forward. The official "
                    "spoke the words of appointment and held out a hand. The recruit left the line as a serving member.",)
    award = re.match(r"(.{1,180}?) (?:was |has been )?awarded (?:the )?(.{1,180}?)(?: based on the condition:|\.|$)", record, re.I)
    if award:
        name, honour = award.groups()
        reason = re.search(r"based on the condition:\s*(.+?)\.?$", record, re.I)
        citation = f"The citation was read aloud: “{reason[1].rstrip('.')}.” " if reason else ""
        return (f"{name} stepped forward{where} to receive the {honour}. {citation}"
                "The medal swung once as the clasp was fastened, then lay flat against the recipient’s uniform.",)
    promoted = re.match(r"(.{1,180}?) (?:was |has been )?promoted to (.{1,150}?)(?:\.|$)", record, re.I)
    if promoted:
        name, rank = promoted.groups()
        return (f"{name} stood at attention{where} while the old insignia came off. The officer presiding "
                f"fixed the new insignia in its place and stepped back to salute. “Congratulations, {rank}.”",)
    return ()


def generic_scene(evidence):
    title = (evidence.get("title") or "").partition(" · ")[0].rstrip(".").casefold()
    where = scene_location(evidence, "at")
    actor = next((person["name"] for person in evidence.get("participants", []) if person.get("name")), None)
    log = evidence.get("logEntry") or evidence.get("summary") or ""
    orders = re.fullmatch(r"(.{1,180}?) has completed orders\.\s*(.{1,300}?)\.?", log, re.I)
    if orders:
        unit, status = orders.groups()
        if status.casefold().startswith("orbiting "):
            body = status[len("orbiting "):]
            return (f"The plotted course of {unit} curved into a closed track around {body}. The navigator "
                    f"waited for the last correction to settle before calling it. “Orders complete. {status}.”",)
        return (f"On board {unit}, the watch compared the last instruction with the readout before "
                f"calling in: “Orders complete. {status}.”",)
    # Unrecognised catalogue entries still have their original account and source log.
    return service_scene(log, title, where, actor)


RECONSTRUCTIONS = {
    "commander-health": health_scene, "retirement": retirement_scene, "research": research_scene,
    "terrain": terrain_scene, "discovery": discovery_scene, "civilian-colony": mining_scene,
    "mineral-exhaustion": mineral_scene, "ship-construction": construction_scene, "production": production_scene,
    "colony": settlement_scene, "colony-observed": settlement_scene, "colony-established": settlement_scene,
    "colony-change": settlement_scene, "colony-population": settlement_scene, "terraforming": terraforming_scene,
    "archaeology": archaeology_scene, "construct": archaeology_scene, "contact": contact_scene,
    "first-contact": contact_scene, "diplomatic": contact_scene, "combat": combat_scene, "battle": combat_scene,
    "ship-destruction": combat_scene, "ship-loss": combat_scene,
}


def offline_reconstruction(evidence):
    return RECONSTRUCTIONS.get(evidence["kind"], generic_scene)(evidence)
