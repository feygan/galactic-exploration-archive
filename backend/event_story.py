"""Offline event headlines and copy used when hosted writing is disabled."""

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


SCENES = {
    "terrain": (
        "A survey driver felt the rover lurch as its wheels left the old track. Pale dust swept low enough to hide the "
        "stakes ahead. The pilot wanted to continue while there was light, but the second set of wheel marks ended at a "
        "ridge the map made look flat. They turned back, planted a bright marker, and sent their replacement route before "
        "the signal faded. The next crew would arrive with a different chart."
    ),
    "discovery": (
        "The navigation watch waited for the second bearing before taking their hands off the controls. One point on the "
        "board had become a heading the next watch could repeat. An officer asked for a return fix while the crew still "
        "had a clean view of the jump point. The new system could wait a few minutes. Getting home with a route anyone "
        "else could follow was the first piece of work."
    ),
    "research": (
        "A technician kept the last case on the bench while the lights in the corridor switched to the night cycle. "
        "The team had arranged tomorrow’s follow-up around one assumption the new result might overturn. She called the "
        "person who would take the next shift and asked them to leave the old run in place. One comparison while both sets "
        "were still to hand could spare them weeks of working from the wrong starting point."
    ),
    "civilian-colony": (
        "The last technician left the work lights on until the lift cleared the deck. Most of the equipment could travel "
        "again, though the heavy frames would stay where they stood until someone came back for them. On the return trip "
        "the crew waited for the usual call to turn around and load a second pallet. It never came. For the first time "
        "in weeks, every seat on the lift was occupied and nothing was strapped to its cargo rack."
    ),
    "retirement-assigned": (
        "A junior officer took the duty channel before sunrise and made the opening call twice. The first still felt like "
        "practice. On the second, someone on the far watch called in a fault and waited as the new voice tried to decide "
        "whether to wake the standby crew. By the time the watch changed again, the officer had learned the outgoing "
        "commander’s work in a way the formal handover had never conveyed."
    ),
    "retirement": (
        "A former colleague offered to take the old training bag away. Its owner opened it, found an unmarked practice "
        "weight at the bottom and held it out to the youngest trainee. The trainee took the weight with both hands. "
        "It was the first lesson the old hand had given without needing to get back on time."
    ),
    "health-death": (
        "A colleague picked up the second cup by habit. They stood for a moment with both cups in their hands, then set "
        "one on the sill and went back to open the door. Others had come to share a memory. They could hear someone "
        "laughing in the hall at a story only the person they had lost could have made funny."
    ),
    "commander-health": (
        "A colleague drew up a spare chair and moved the midday meeting to another room. The two of them stayed a few "
        "minutes longer by the window, saving the question everyone had been too polite to ask until the corridor was quiet."
    ),
    "ship-construction": (
        "The yard crew waited at the gangway while a young engineer carried the last tool case back across it. For months "
        "every sound from the hull had belonged to someone’s work order. Now the noise of a closed hatch meant the new crew "
        "had begun to claim the ship. The engineer heaved the case onto the deck and turned back for one more look before "
        "the gangway came in."
    ),
    "production": (
        "A pallet sat at the loading edge while the line behind it slowed and stopped. The shift chief could send the crew "
        "home as soon as the count matched, but the next team had already rung twice asking when it could clear the waybays. "
        "She let the empty mover return first, then signalled the crew to bring the complete load across in one trip."
    ),
    "colony": (
        "The first person through the service hatch could hear the fans running on the other side. The site had power and "
        "just enough room to move a supply trolley without blocking the door. The team put the spares near the entrance so "
        "the next arrival could do something useful before tackling the stores. An empty wall became the place they marked "
        "what to bring on the next flight."
    ),
    "colony-population": (
        "A family at the landing bay waited for their boxes while the local crew carried drinking water inside. One child "
        "put a hand to a doorway to see how cold it was. By the evening the route from the bay to the habs had become a path "
        "people knew by the sounds of vents and conversation. The last box stayed outside until someone realised it had no "
        "name on it."
    ),
    "mineral-exhaustion": (
        "The hauler arrived for the last load and found its hopper far lighter than usual. The loader operator sent the same "
        "signal as on every other day, so the driver pulled up to the weigh station out of habit. When the result came back, "
        "they changed the destination on the cab display. The next crew would begin the journey somewhere else."
    ),
    "archaeology": (
        "A surveyor brushed a line clear with the edge of a glove, then stepped back from it. The path everyone had been "
        "using ran across a shape that was easier to see from the doorway. She stopped the next person at the threshold "
        "and called for a lamp. Only when they could see the entire outline did anyone move again."
    ),
    "contact": (
        "A watch officer heard a new sound in the headset and lifted one earpiece to be sure it was coming from the set. "
        "The crew stayed on their heading while the signal repeated. There was time to listen and perhaps time to be heard. "
        "The officer raised a hand to hold the next transmission while the others matched the pattern."
    ),
}


def offline_reconstruction(evidence):
    kind = evidence["kind"]
    if kind == "civilian-colony" and evidence.get("miningOutcome", "").casefold() == "expansion":
        return ("The crew left a space between the old extractor frames and the new ones so a hauler could turn without "
                "backing into anyone’s shift. It took three tries before the driver found the right angle. By the fourth "
                "trip the load was moving cleanly, and the shift chief could hear the radio relax.")
    if kind == "research" and (project := evidence.get("researchProject")):
        site = evidence.get("bodyName") or evidence.get("researchSite")
        setting = f"On {site}, a" if site else "A"
        return (f"{setting} technician set aside the last work sample from {project} instead of clearing the bench. "
                "The next shift could compare it with the older material while it was still there. When the corridor "
                "lights dimmed, they left one bench lamp burning and slid the spare chair into place.")
    if kind == "commander-health" and evidence.get("healthObservation", "").startswith(("died", "been killed")):
        return SCENES["health-death"]
    if kind == "retirement" and evidence.get("personnelAssignmentStatus") == "assigned":
        return SCENES["retirement-assigned"]
    if kind == "mineral-exhaustion" and (mineral := evidence.get("mineral")):
        site = evidence.get("bodyName")
        setting = f"On {site}, a" if site else "A"
        end = ("There would be no new sample from this site to place beside it." if evidence.get("allDepositsExhausted") is True
               else "They cleared a space for the next inspection.")
        return (f"{setting} survey hand kept the last {mineral} sample separate from the others. A colleague had come for a fresh piece "
                f"and stood waiting while the hand looked over the empty tray. They offered the old sample instead. {end}")
    return SCENES.get(kind, "")
