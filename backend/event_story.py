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


def scene_site(evidence):
    return evidence.get("location") or evidence.get("bodyName") or evidence.get("researchSite") or evidence.get("systemName")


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


def duty_place(posting, post, site):
    if posting == "academy":
        return f" at the academy on {post}" if post else " at the academy"
    if posting == "command":
        return f" aboard {post}"
    return f" at {site}" if site else ""


def health_scene(evidence):
    name = evidence.get("commanderName") or "The officer"
    observation = (evidence.get("healthObservation") or "").casefold()
    outcome = evidence.get("healthOutcome")
    posting, post = duty(evidence)
    where = duty_place(posting, post, scene_site(evidence))
    if outcome == "death" or observation.startswith(("died", "been killed")):
        cause = ("had died in an accident" if "accident" in observation else
                 "had died of natural causes" if "natural causes" in observation else "had died")
        if posting == "academy":
            return (
                f"The senior instructor put down the day's lesson and told the cadets{where} that {name} {cause}.",
                "One cadet asked to share a memory. It was of failing an oral exam and finding the commandant still there afterwards, ready to go through the question again. Two others remembered being given that same extra hour.",
                "The instructor stayed after class that afternoon. The first cadet through the door brought the question they had meant to ask the commandant.",
            )
        if posting == "command":
            return (
                f"The crew{where} learned at breakfast that {name} {cause}. The officer announcing it had to say it twice for the far table to hear.",
                "A watchkeeper asked to tell the family about the night the commander brought a meal down to their station. Nobody on duty that night had known who cooked it until the galley hand raised a hand across the table.",
                "The two sat down together after the meal to write the family one letter.",
            )
        return (
            f"A former colleague arranged to see the family after learning that {name} {cause}. They brought a photograph from their first week together.",
            "They had come to share a memory of an exhausting shift. The family knew the photograph well, but none of them knew why everybody in it was laughing. The visitor turned it over and wrote the story on the back before leaving it with them.",
        )

    forced = outcome == "forced-retirement" or "forced retirement" in observation
    if forced:
        condition, limitation = scene_choice(evidence, (
            ("advanced glaucoma", "parts of an ordinary display vanished from view even when they looked straight at it"),
            ("an inner-ear disorder", "turning to answer a question could bring on a spell of vertigo without warning"),
            ("a heart rhythm disorder", "they could lose consciousness with too little warning to call for help"),
        ), "medical retirement")
        opening = (f"On hearing the diagnosis of {condition}, {name} had one question. “Can I go back on duty?” "
                   f"The physician explained the risk: {limitation}. The medical retirement would take effect that day.")
        if posting == "academy":
            return (
                opening,
                f"Back{where}, the commandant broke the news to the senior instructor. “I told the cadets I would see them through their final assessment. Will you come with me while I tell them?”",
                "The commandant told the cadets about the diagnosis and said goodbye in person. Then the senior instructor took the commandant's place at the front to explain how the class would finish its training.",
            )
        if posting == "command":
            return (
                opening,
                f"The watch had kept a place for the commander at the next briefing aboard {post}. {name} went down before it started to tell them why they would have to run it themselves.",
                "The watch officer offered to keep the chair empty. The commander drew it out for them and stayed just long enough to hear them open the briefing.",
            )
        if post:
            return (
                opening,
                f"The first call {name} made was to the colleague expecting them back at their post as {post}. The colleague had been covering a week's work. Now they both had to think beyond Friday.",
                "Together they rang the people who had been waiting for a personal answer. The hardest call was the last, to someone who had kept an afternoon free to welcome them back.",
            )
        return (
            opening,
            f"A friend had driven {name} to the appointment and was still waiting outside. “I thought we'd be coming back here for another test,” the friend said.",
            "They sat in the parked car while the retiree called home. For the first time they had to say out loud that their service was over.",
        )
    if not (observation or outcome):
        return generic_scene(evidence)

    condition, origin, symptom, change = scene_choice(evidence, (
        ("a lasting inner-ear injury", "a fall against a stair rail", "turning quickly made the floor appear to tilt", "take a seat when the room began to turn"),
        ("nerve damage in one hand", "a fall that pinned one wrist under a heavy door", "two fingers gave way around a cup", "use the controls one-handed"),
        ("recurrent migraines", "a fall in which they struck their head", "a bright light could blot out the centre of a page", "work in steady light"),
    ), "health condition")
    opening = (f"After {origin}{where}, {name} found that {symptom}. An examination pointed to {condition}.")
    if outcome == "medical-problem" or (not outcome and "long-term" not in observation and "long term" not in observation):
        return (opening, f"A friend waited for {name} outside the consulting room. On the way home they practised how to "
                         f"{change}. When the friend offered to tell everyone, they asked for time to make those calls themselves.")
    if posting == "academy":
        return (
            opening,
            f"The commandant asked the senior instructor to run the practical exercises so they could {change} and still hear each cadet's assessment.",
            "At the next exercise a cadet raised a hand and looked towards the commandant for the signal to begin. The commandant motioned towards the instructor, then settled in to hear the cadet explain the result.",
        )
    if posting == "command":
        return (
            opening,
            f"On the next watch aboard {post}, the commander showed the watch officer how they would {change}. They agreed on a signal for the officer to take over if a spell interrupted an order.",
            "The first time it happened the crew heard one voice finish the instruction. The commander could wait for the symptoms to pass without leaving the watch guessing.",
        )
    return (
        opening,
        f"Learning to {change} made even a visit tiring. {name} told a close friend who had been dropping in for an hour at a time.",
        "The next visit was short enough for them to finish a conversation. Before the friend left, they made a time for another.",
    )


def retirement_scene(evidence):
    name = evidence.get("commanderName") or "The retiree"
    posting, post = duty(evidence)
    where = duty_place(posting, post, scene_site(evidence))
    if posting == "academy":
        return (f"On the morning of {name}'s retirement, the final class{where} waited for the commandant to set one last problem. The commandant invited the cadets to set one instead.",
                "They chose a question the class had never agreed on. The retiree listened to both answers until the bell, then left the two chalk diagrams up for the instructor taking the next class.")
    if post:
        role = f" as {post}" if posting == "posting" else ""
        return (f"At the end of their last briefing{role}{where}, {name} reached for the microphone out of habit. A colleague was already there to take questions. The retiree set it down between them.",
                "Someone asked about the first job on the next shift. It was a familiar question. This time the colleague answered it, and the retiree got to leave while the room was still at work.")
    return (f"On the day {name} retired, a former colleague turned up with breakfast at the hour both used to report for duty.",
            "They ate it slowly. The colleague still had a shift to get to and gathered up the cups as soon as the clock sounded. The retiree put a second pot on and watched their friend hurry away.")


def research_scene(evidence):
    project = evidence.get("researchProject") or fact(evidence, "Research project") or "the study"
    lead = evidence.get("researchLead") or participant(evidence, "Science team lead") or "the lead researcher"
    lead = lead[:1].upper() + lead[1:]
    site = scene_site(evidence)
    where = f" at {site}" if site else ""
    field = (evidence.get("researchField") or "").casefold()
    if any(term in field for term in ("sensor", "communications", "electronic")):
        return (f"As work on {project} drew to a close{where}, the faintest return on the team's display was still being mistaken for interference.",
                f"{lead} covered the labels and asked a second observer to mark where the trace repeated. Their marks landed on the same intervals. At the final briefing the team showed the faint trace first, so the people who would use the result knew what to look for.")
    if any(term in field for term in ("biology", "genetic")):
        return (f"At the final review of {project}{where}, an incoming researcher laid two sample records side by side. A result the team had called typical appeared in only one of them.",
                f"{lead} traced the difference to how the starting samples had been labelled. The team marked which example supported its conclusion. The newcomer left with a result they could explain and a clear reason to set the other example aside.")
    first = scene_choice(evidence, (
        "a colleague trying to repeat the team's explanation got as far as the last step and stopped",
        "the researcher who would inherit the project found that two earlier examples gave different answers",
    ), "research review")
    return (f"At the closing review of {project}{where}, {first}.",
            f"{lead} went back to the example that had convinced the team. Together they worked through the assumption it depended on and tried the other case again.",
            "The colleague gave the final explanation. This time they could say where the result held and point to the example that showed its limit.")


def terrain_scene(evidence):
    site = scene_site(evidence)
    where = f" on {site}" if site else ""
    old = evidence.get("previousTerrain") or "the earlier survey"
    new = evidence.get("newTerrain") or "the new terrain classification"
    return (f"The survey driver{where} stopped at the last route marker. The map still showed {old}. The new survey had reclassified the terrain as {new}, and the old tyre tracks ended halfway across the slope.",
            "The driver took the gentler crossing with the surveyor walking ahead. On the far side they marked the route they had actually travelled. The next vehicle followed their track without having to test the old crossing with a full load.")


def discovery_scene(evidence):
    system = evidence.get("systemName") or "the new system"
    credited = participant(evidence, "Ship named in discovery history")
    where = f" aboard {credited}" if credited else ""
    return (f"The navigator{where} entered the first bearings for {system}. Before the chart went out, a colleague tried using it the other way round and found two possible return lines.",
            "They took a second fix and worked backwards from it. One line missed the crossing altogether. The navigator struck it out and handed the corrected chart back. This time the colleague could plot a way home unaided.")


def mining_scene(evidence):
    site = scene_site(evidence)
    where = f" on {site}" if site else ""
    operator = evidence.get("companyName") or "the mining company"
    outcome = (evidence.get("miningOutcome") or "").casefold()
    if "expan" in outcome:
        count = evidence.get("miningComplexes")
        expansion = f"expanded to {count:,} complexes" if type(count) is int else "expanded its workings"
        return (f"When {operator} {expansion}{where}, the first truck from the new workings arrived at the ore bay alongside one from the old line. There was room to unload only one.",
                "The dispatcher went down to meet the drivers and staggered the two collections. On the next run the newcomer backed straight into the empty bay. It was the first extra load they could send without holding up the old crew.")
    if any(term in outcome for term in ("closure", "disband", "closed", "removed")):
        return (f"On the final shift for {operator}{where}, the loader brought up the last ore and left the empty bucket on the floor. There was nothing left in the workings to send another crew after.",
                "With the complexes closing, two fitters stripped the handles off the tools they had shared for years. Each took one. At the transport they parted for the first time without making a plan to meet on the next shift.")
    return (f"At the workings run by {operator}{where}, the foreman walked the haul route with the driver who had to explain the latest figures.",
            "The driver stopped at the loading point and counted the space between carriers. From the cab the foreman could see how an extra run on paper could leave two vehicles waiting for the same load. They took that finding back to the crew.")


def mineral_scene(evidence):
    mineral = evidence.get("mineral") or "ore"
    site = scene_site(evidence)
    where = f" at {site}" if site else ""
    next_step = ("With every known deposit on the body exhausted, the dispatcher took the site off the collection route."
                 if evidence.get("allDepositsExhausted") is True else f"The dispatcher cancelled the next {mineral} collection.")
    return (f"The last carrier of {mineral}{where} came in underweight. The scale operator checked the zero and weighed it again. The shortfall was real. The crew had already scraped the working face clean.",
            f"{next_step} The driver took the partial load out. The next crew would hear about the exhausted deposit before they set out with an empty carrier.")


def construction_scene(evidence):
    ship = evidence.get("shipName") or "the new ship"
    site = scene_site(evidence)
    where = f" at {site}" if site else ""
    design = evidence.get("shipClass")
    hull = f"the {design}-class hull" if design else "the hull"
    assignment = fact(evidence, "Assignment recorded at construction")
    ending = f" The crew could now report {ship} ready for {assignment}." if assignment else " The yard team took their hands off the controls."
    return (f"When construction of {ship} finished{where}, the yard engineer invited the incoming watch to close up {hull} for the first time. Two hatch motors answered the same call.",
            f"The engineer showed the watchkeeper the second hatch on the plan. They tried again, calling each hatch separately and waiting for both indicators.{ending}")


def production_scene(evidence):
    item = evidence.get("productionItem") or "the order"
    site = scene_site(evidence)
    where = f" at {site}" if site else ""
    return (f"When production of {item} finished{where}, the shift supervisor took the person accepting the order down to see the work.",
            "The visitor asked to see the last piece checked as well as the first. One had passed before the shift changed, the other afterwards. The two inspectors showed how each had checked the same tolerance. Only then did the waiting crew accept the completed job.")


def settlement_scene(evidence):
    colony = evidence.get("colonyName") or evidence.get("bodyName") or "the settlement"
    facility = next((item["name"] for item in (evidence.get("colonyProfile") or {}).get("facilities") or [] if item.get("name")), None)
    station = f" by {facility}" if facility else " by the stores"
    if evidence["kind"] == "colony-population":
        return (f"At {colony}, a resident came to the stores with an empty water can before the scheduled delivery. The clerk's list covered the work crews. It had no entry for the people now living beside them.",
                "The resident took the clerk down the row of occupied quarters. By the time the carrier arrived, it had a count of households to supply and someone at each door to take the cans in.")
    return (f"Two workers at {colony} met a supply carrier{station}. The driver knew the colony's name from the register but had never seen the approach.",
            "One worker rode in the cab to show the driver where there was room to turn a loaded vehicle. The other waited at the unloading point. When the next driver called for directions, the first could talk them in.")


def terraforming_scene(evidence):
    site = scene_site(evidence)
    where = f" on {site}" if site else ""
    outcome = (evidence.get("terraformingOutcome") or "").casefold()
    gas = evidence.get("terraformingGas") or "the gas"
    if outcome == "breathable-atmosphere":
        return (f"When the atmosphere became breathable{where}, a technician carried the portable monitor outside and took a fresh reading at the crew entrance.",
                "Only when the instrument agreed did the technician open their visor. Their colleague heard an unamplified voice from the other end of the ramp for the first time, then opened their own.")
    if outcome in {"ice-frozen", "ice-melted"}:
        frozen = outcome == "ice-frozen"
        change = "froze" if frozen else "melted"
        consequence = ("at the edge of the new ice. A surveyor sounded it before anyone tried to cross"
                       if frozen else "where meltwater had covered the marked crossing. A surveyor moved the marker uphill")
        return (f"After the ice sheet {change}{where}, the field crew stopped their carrier {consequence}.",
                "The driver waited for the surveyor's signal and marked the point where the old route ended. The crew following with heavier equipment now had a reason to stop there.")
    if gas != "the gas":
        direction = "removal of" if "remov" in outcome else "addition of"
        return (f"The technician following the {direction} {gas}{where} called a colleague over to read the local atmosphere gauge. A small last movement of the needle was easy to miss.",
                "The colleague checked the reading against a second instrument before passing it to the crew. They could now compare the change reported for the world with the conditions at their own station.")
    return (f"When the atmospheric update came in{where}, the field engineer took a second instrument to the worksite. The crew needed to know whether conditions there had changed enough to alter their routine.",
            "They compared readings at the entrance before deciding how to equip the next shift. The engineer left the tested instrument there so the people going outside could see for themselves.")


def archaeology_scene(evidence):
    site = scene_site(evidence)
    where = f" at {site}" if site else ""
    focus = (evidence.get("title") or "").casefold()
    if "recover" in focus or "exploit" in focus:
        return (f"During the recovery{where}, a surveyor stopped the lift just as a fragment cleared the ground. A smaller piece underneath carried the other half of a mark on its edge.",
                "They photographed the two together before separating them for transport. The researcher unpacking them later could put the mark back together without guessing which edges had touched.")
    return (f"Examining the site{where}, a surveyor lowered a lamp until a straight line showed across three apparently separate fragments. A colleague on the far side could follow the same line.",
            "They left the fragments in place and took one picture across the whole group. It gave the next researcher a view of the find as it lay before anybody tried to explain what it had been.")


def contact_scene(evidence):
    site = scene_site(evidence)
    where = f" near {site}" if site else ""
    return (f"At first contact{where}, the watch operator replayed the unfamiliar signal for the colleague taking the other receiver. They disagreed about where the pattern began.",
            "Each marked a copy without seeing the other's. Both had heard the same repetition a few seconds apart. They passed those two readings on together so the next listener could hear exactly what the watch had detected.")


def combat_scene(evidence):
    site = scene_site(evidence)
    where = f" near {site}" if site else ""
    if evidence["kind"] in {"ship-destruction", "ship-loss"}:
        ship = evidence.get("shipName") or "the ship"
        return (f"After the loss of {ship}{where}, a watchkeeper held the last position on the display while the other tracks moved on. The next watch needed to know where the ship had last been seen.",
                "The watchkeeper marked the time beside the position and left the ship's circuit open on a spare receiver. The relief operator took that seat with a place to listen and a bearing to give anyone who asked.")
    action = (evidence.get("title") or "combat").partition(" · ")[0].removesuffix(" reported").casefold()
    return (f"During the {action}{where}, two calls reached the watch at once. One gave a position. The other drowned out its last figure, and the operator stopped the plotter before they entered a guess.",
            "The operator asked for the missing figure alone. When the reply came, the plotter moved the mark. The other watch could now see where the call had come from while its sender still had the channel.")


def service_scene(evidence, title, where, actor):
    record = evidence.get("logEntry") or evidence.get("summary") or ""
    if "command assignment" in title:
        match = re.fullmatch(r"(.{1,180}?) (?:was |has been )?assigned as (.{1,200}?)\.?", record, re.I)
        name, post = match.groups() if match else (actor or "The incoming officer", "the new post")
        return (f"Taking up duty as {post}{where}, {name} asked the outgoing watch to show them the first decision that would come to their desk.",
                "A watchkeeper brought over a request they had been waiting to clear. The new officer heard the grounds for it, gave an answer, and stayed to see that it reached the person who had asked. The watch knew whose call it was now.")
    if "experience" in title:
        match = re.match(r"The (.{1,100}?) bonus of (.{1,180}?) (?:has )?increased to ([\d.]+%)", record, re.I)
        capability, name = match.group(1, 2) if match else ("the skill", actor or "the officer")
        return (f"Asked what had improved their {capability}{where}, {name} opened an old exercise at the step they once needed help with.",
                "They ran the difficult part again for a colleague, then handed it over. When the colleague hesitated at the same step, the officer could say exactly what had once tripped them up.")
    if "senior officer required" in title:
        match = re.match(r"(.{1,180}?) is too junior to effectively command (.{1,180}?)\.", record, re.I)
        if match:
            name, unit = match.groups()
            return (f"At {unit}{where}, {name} spread the duty rosters across a desk. Two sections had each planned on using the same people. It was just the sort of clash a more experienced commander might have caught in the briefing.",
                    "The commander called both section heads back and asked them to settle the clash together. It took a second meeting to do what the staff had expected to finish in one.")
    if "ship scrapped" in title:
        match = re.match(r"(.{1,180}?) has scrapped (?:the )?(.{1,180}?)(?: due to|\.|$)", record, re.I)
        if match:
            operator, ship = match.groups()
            return (f"On the last morning aboard {ship}{where}, the yard crew gave a representative from {operator} time to make one final round before scrapping began.",
                    "They took down the nameplate and carried it to the dock. The workers who had kept the vessel running gathered there for a photograph with the one piece they could still recognise from shore.")
    if title.startswith("new ") and any(label in title for label in ("officer", "administrator", "scientist")):
        new_role = title.removeprefix("new ")
        recruit = re.match(
            r"(.{1,150}?) (?:Ground Combat (?:Training|Offence|Defence|Logistics|Occupancy)|"
            r"Crew Training|Fleet Initiative|Reaction|Political Reliability|Light Tactical|Carrier Operations) [\d.]+%",
            record, re.I,
        )
        name = recruit[1] if recruit else actor or f"the new {new_role}"
        return (f"On their first morning{where}, {name} arrived early enough to help set the room up. Someone handed them a visitor's badge before realising they had come to join the service.",
                f"The instructor exchanged it for the new {new_role}'s service badge and introduced them to the others by name. When a second newcomer hesitated at the door, the first was there to make room.")
    award = re.match(r"(.{1,180}?) (?:was |has been )?awarded (?:the )?(.{1,180}?)(?: based on the condition:|\.|$)", record, re.I)
    if award:
        name, honour = award.groups()
        reason = re.search(r"based on the condition:\s*(.+?)\.?$", record, re.I)
        basis = f" for {reason[1]}" if reason else ""
        return (f"As {name} stepped forward{where} to receive the {honour}{basis}, an old colleague came quietly to the front to see.",
                "After the presentation the recipient took the medal off for a moment so their friend could hold it. The friend turned it over in their palm and asked to fasten it back onto the uniform.")
    promoted = re.match(r"(.{1,180}?) (?:was |has been )?promoted to (.{1,150}?)(?:\.|$)", record, re.I)
    if promoted:
        name, rank = promoted.groups()
        return (f"The first person to address {name} by the new rank of {rank}{where} was a colleague who had served alongside them.",
                "The colleague had come with a question they used to take to someone else. The newly promoted officer started to point them down the corridor, thought better of it, and pulled up a chair to hear them out.")
    return None


def generic_scene(evidence):
    title = (evidence.get("title") or "the event").partition(" · ")[0].rstrip(".")
    site = scene_site(evidence)
    where = f" at {site}" if site else ""
    actor = next((person["name"] for person in evidence.get("participants", []) if person.get("name")), None)
    if scene := service_scene(evidence, title.casefold(), where, actor):
        return scene
    log = evidence.get("logEntry") or evidence.get("summary") or ""
    orders = re.match(r"(.{1,180}?) has completed orders\.\s*(.+?)\.?$", log, re.I)
    if orders:
        unit, status = orders.groups()
        return (f"With orders complete, the watch on {unit} checked the final position before calling in. The reply from the plotter was brief: “{status}.”",
                "The watchkeeper repeated it back. The crew could stand down from the completed job, and whoever gave the next order knew where to find them.")
    # Unknown catalogue types may have no parsed subject or outcome. Anchor the exchange in
    # one intact sentence from this entry rather than guessing a different incident or result.
    lead = next((s for s in re.split(r"(?<=[.!?])\s+", log) if s and len(s.split()) <= 45), "")
    if lead in {"Aurora recorded this event in the player's game log.", title}:
        lead = ""
    name = actor or "the duty officer"
    opening = f"The call about {title}{where} reached {name} as the shift gathered."
    if lead:
        message = lead if lead.endswith((".", "!", "?")) else lead + "."
        return (f"{opening} One of the crew asked for the exact words. “{message}”",
                "The receiver went round the table so everyone could hear the message for themselves. They let it finish before anyone tried to put a different meaning on it.")
    return (opening, "The crew listened to the brief report together. When one of them asked for details, the caller had none to add. They left the question open for the next person with first-hand news.")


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
