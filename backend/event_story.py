"""Offline event headlines and copy used when hosted writing is disabled."""

from survey_report import display_date


def fact(evidence, label):
    return next((row["value"] for row in evidence.get("recordDetails", []) if row["label"].casefold() == label.casefold()), None)


def participant(evidence, role):
    return next((item["name"] for item in evidence.get("participants", []) if item["role"].casefold() == role.casefold()), None)


def research(evidence):
    project = evidence.get("researchProject") or fact(evidence, "Research project")
    lead = evidence.get("researchLead") or participant(evidence, "Science team lead")
    site = evidence.get("bodyName") or evidence.get("researchSite")
    team = f"The science team led by {lead}" if lead else "The research team"
    if project:
        where = f" on {site}" if site else ""
        lead_sentence = f"{team} completed {project}{where}."
        meaning = (
            "For future genetics work, the result could offer a baseline for comparisons across samples. "
            "Whether the project produced a reference sequence or a new analytical method remains open."
            if "genome sequence" in project.casefold() else
            f"{project} now has a completion date. Its first application will be the next milestone for the programme."
        )
        return f"{project} completed", [lead_sentence, meaning]
    return evidence["title"], [evidence["summary"] or evidence["title"]]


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
        return f"{operator} expands on {site}", [evidence.get("logEntry") or evidence["summary"],
            "The expansion gives the site a measurable footprint in the civilian mining record. Later output will show how much the additional capacity delivered."]
    return evidence["title"], [evidence.get("logEntry") or evidence["summary"] or evidence["title"]]


def discovery(evidence):
    name = evidence["systemName"] or evidence["title"].removesuffix(" discovered")
    civilisation = evidence.get("civilisationName") or "The civilisation"
    day = display_date(evidence["gameDate"])
    date_phrase = f" on {day}" if day else ""
    account = [f"{name} entered {civilisation}’s known galaxy{date_phrase}. The discovery gave future surveys a named destination."]
    activity = evidence.get("discoveryActivity") or {}
    fleet = next((row["name"] for row in activity.get("contemporaneous", []) if row["kind"] == "fleet-transit"), None)
    credited = [row["name"] for row in evidence.get("participants", []) if row["role"] == "Ship named in discovery history"]
    if credited:
        account.append(f"The ship history for {', '.join(credited)} names {name} in a discovery entry at that time.")
    elif fleet:
        account.append(f"{fleet} logged a transit at the discovery timestamp. Its entry leaves the destination unnamed.")
        if activity.get("laterSurvey"):
            account[-1] += " The dated survey entries below show where its work later took it."
    connection = next((row["value"] for row in (evidence.get("currentContext") or {}).get("facts", [])
                       if row["label"].startswith("Explored jump connection")), None)
    if connection:
        as_of = display_date(evidence["currentContext"]["gameDate"])
        account.append(f"By {as_of}, the chart showed an explored connection with {connection}. The system now had a recorded place in the jump network as well as a name in the discovery ledger.")
    return f"{name} enters the charts", account


def terrain(evidence):
    world = evidence.get("bodyName") or evidence.get("systemName")
    older, newer = evidence.get("previousTerrain"), evidence.get("newTerrain")
    if world and newer:
        change = f"from {older} to {newer}" if older else f"to {newer}"
        account = [f"{world}’s dominant terrain shifted {change}. The change updates the terrain class for the world as a whole, including the maps used to plan ground operations there."]
        if stated := evidence.get("statedCause"):
            reason = stated[0].lower() + stated[1:].rstrip(".")
            account.append(f"Aurora attributes the transition to {reason}.")
        return f"{world} shifts to {newer} terrain", account
    if world:
        return f"Dominant terrain changes on {world}", [evidence.get("logEntry") or evidence["summary"] or evidence["title"]]
    return evidence["title"], [evidence.get("logEntry") or evidence["summary"] or evidence["title"]]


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
}

IMPLICATIONS = {
    "production": "Completion puts the item on the production record. Any transfer or assignment that follows is a separate logistical step.",
    "retirement": "The departure closes a career entry. The consequences for a posting depend on who took over and when.",
    "commander-health": "The health record is one moment in the officer’s service. Its effect on duties depends on the recorded outcome and any subsequent orders.",
    "mineral-exhaustion": "Supply planning now has a point of comparison for later extraction, redeployment or transfers.",
    "ship-construction": "The new hull is an addition to the fleet register. The first assignment will establish its role in service.",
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
    "retirement": (
        "A junior officer took the duty channel before sunrise and made the opening call twice. The first still felt like "
        "practice. On the second, someone on the far watch called in a fault and waited as the new voice tried to decide "
        "whether to wake the standby crew. By the time the watch changed again, the officer had learned the outgoing "
        "commander’s work in a way the formal handover had never conveyed."
    ),
    "commander-health": (
        "A relief officer arrived expecting a quiet watch and found the rest of the staff still deciding who could leave. "
        "The automated board had already shifted the duty roster. It had no way to account for the person who wanted to "
        "stay nearby until they heard how their colleague was doing. The relief officer took the remaining calls and let "
        "them wait."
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
    return SCENES.get(kind, "")
