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


def health_scene(evidence):
    name = evidence.get("commanderName") or "The officer"
    observation = (evidence.get("healthObservation") or "").casefold()
    outcome = evidence.get("healthOutcome")
    posting, post = duty(evidence)
    site = scene_site(evidence)
    if outcome == "death" or observation.startswith(("died", "been killed")):
        place = f" at the academy on {post}" if posting == "academy" and post else f" at {site}" if site else ""
        visitor = "A former cadet" if posting == "academy" else "A former colleague"
        opening = (f"{visitor} arrived{place} to share a memory of {name}. They had rehearsed a good story for the gathering, "
                   "about an exercise during which every instructor wanted the right answer and the newest student was "
                   "the only one willing to point out that the question was wrong.")
        second = ("They tried telling it the way the person they had lost would have told it, leaving just enough space in "
                  "the middle for the room to guess what happened next. A laugh came from the back, followed by a voice "
                  "that remembered the same exercise from the other side. The two versions barely agreed. For a minute "
                  "the room had something more useful to do than decide whose grief was allowed to show.")
        ending = ("A quiet visitor asked if anyone had written the exercise down. By the time the chairs went back, "
                  "there were two versions on the table and a third being argued over in the doorway. The first person "
                  "to leave promised to take all of them along for the people who could not get there.")
        return opening, second, ending

    condition, origin, symptom, adaptation = scene_choice(evidence, (
        ("a lasting injury to the inner ear", "a hard fall against a stair rail",
         "the room seemed to keep turning after a sudden movement", "avoiding stairs and stopping to rest between meetings"),
        ("nerve damage in one hand", "a fall that trapped a wrist against a heavy door",
         "two fingers gave way without warning", "letting someone else carry equipment and using a voice recorder"),
        ("recurrent migraines after a concussion", "a head injury in an abrupt fall",
         "a strip of white light could make it impossible to focus", "working in steady light and holding shorter sessions"),
    ), "health condition")
    if posting == "academy":
        academy = f"the academy on {post}" if post else "the academy"
        opening = (f"During an exercise at {academy}, {name} suffered {origin}. They waved the cadets on and finished the "
                   f"session. When {symptom}, the commandant put it down to fatigue. A second episode, in front of the "
                   f"same class, ended that explanation. An examination pointed to {condition}.")
        companion = "the senior instructor"
        task = "an examination exercise that depended on the commandant calling the changes"
        outcome_line = ("The senior instructor could run the floor while the commandant kept the debrief. That meant "
                        "changing how the academy taught the exercise, and admitting to the cadets why it had changed.")
        final = ("At the next exercise, a cadet raised a hand halfway through the drill to say they had lost their "
                 "bearings. The instructor paused the room and asked them to explain. The commandant waited in their "
                 "seat for the answer. It was the first time in weeks anyone had interrupted a drill for the right reason.")
    elif posting == "command":
        opening = (f"{name} was reviewing the next watch for {post} when {symptom}. The officer had suffered {origin} "
                   f"and expected the effects to pass. When the same thing happened the next day, an examination "
                   f"pointed to {condition}. A watch officer saw the commander's hesitation and caught the unfinished "
                   "instruction before it became a different order down the chain.")
        companion = "the watch officer"
        task = f"the next briefing for {post}"
        outcome_line = ("The watch officer could run a practice briefing and insist that any interrupted instruction be "
                        "repeated back. The habit would cost a few minutes. It gave the junior watch a proper way to ask.")
        final = ("At the practice briefing, the youngest watchkeeper called for a repeat before the senior officer "
                 "could. The rest of the watch left space to hear it. That was the part of the new drill the crew kept.")
    else:
        location = f" at {site}" if site else ""
        opening = (f"{name} noticed something was wrong{location} when {symptom}. What had seemed a routine recovery "
                   f"from {origin} turned out to have left {condition}. A colleague who had come by to ask about an old "
                   "project found the conversation stalled. They put the project aside and asked what would make a "
                   "visit possible on the bad days.")
        companion = "the colleague"
        task = f"the next meeting about {post}" if post else "a visit with colleagues who wanted to help"
        outcome_line = ("They could share the work in shorter visits and let someone else finish once the symptoms "
                        "returned. It meant giving up the small privilege of deciding alone when work was done.")
        final = ("At the next visit the colleague came with a question that needed a judgement, not a day's work. "
                 "They waited for the answer and took the task away themselves. There was still time to talk about "
                 "something neither of them could turn into a duty.")
    forced = outcome == "forced-retirement" or "forced retirement" in observation
    response = (f"Retirement meant giving up more than {task}. {name} asked {companion} to promise that the next person "
                "would get to make their own decisions. Their contribution now would be to show where the difficult "
                "calls were, rather than trying to keep an unofficial hand on them.") if forced else (
        f"{name} had been getting through each day by {adaptation}. That would not be enough for {task}. "
        f"“Tell me which part you can take,” they asked {companion}. {outcome_line}")
    if forced:
        final = ("On the last visit, someone brought a question they had already answered for themselves. "
                 f"{name} listened, asked them to explain why, and left the decision as it stood. On the way out "
                 "they realised that, for the first time that week, no one had asked them to be the person they had been.")
    return opening, response, final


def retirement_scene(evidence):
    name = evidence.get("commanderName") or "The retiree"
    posting, post = duty(evidence)
    place = f" at the academy on {post}" if posting == "academy" and post else f" aboard {post}" if posting == "command" else ""
    if post or evidence.get("personnelAssignmentStatus") == "assigned":
        opening = (f"At the final handover{place}, {name} asked a junior colleague to run through the decision they "
                   "were least looking forward to making alone. They expected a question about authority. Instead the "
                   "junior colleague described a watch that was already carrying too much work and a standby team "
                   "that would only see part of the problem.")
        if post and posting == "posting":
            opening += f" It was the sort of problem that had made {post} feel like a job rather than a title."
        return (
            opening,
            "They rehearsed the call on an unconnected channel. The first time through, the retiree supplied all the words. "
            "On the second attempt they kept quiet, staying on hand just long enough to hear the other person notice an "
            "assumption that the old watch had let pass.",
            f"{name} signed out without adding a correction to the handover. The junior colleague kept the practice "
            "channel in use. By the next change of watch they had handed the microphone to someone newer and asked "
            "them which decision they were afraid to make.",
        )
    return (
        f"{name} had spent the afternoon of retirement trying to make a bag of old practice equipment small enough to "
        "fit in somebody else's cupboard. A former colleague arrived with a new trainee in tow. They had come to collect "
        "the equipment. The trainee, who had already heard two contradictory accounts of how it was used, asked for a demonstration.",
        "The retiree set up a timing exercise and let the trainee get it wrong twice. The second mistake was different. "
        f"{name} moved the target nearer and asked the trainee to explain why the first attempt had felt safer.",
        "When they left, they took the equipment. The next morning the trainee sent a message with a question that the "
        "retiree had gone years without anyone asking. It was the first morning they could spend as long as they wanted on an answer.",
    )


def research_scene(evidence):
    project = evidence.get("researchProject") or fact(evidence, "Research project") or "the completed research"
    lead = evidence.get("researchLead") or participant(evidence, "Science team lead") or "the science lead"
    where = scene_site(evidence)
    room = f" in the research rooms at {where}" if where else " in the research rooms"
    field = (evidence.get("researchField") or "").casefold()
    if any(term in field for term in ("sensor", "communications", "electronic")):
        return (
            f"The team wrapping up {project}{room} had one clear trace to hand over and one that everyone agreed "
            "looked like interference. The relief analyst found it on a second view, farther from the main return "
            "but at the same interval. They had to ask a room full of people ready to go home if the tidy trace "
            "was the one they should be taking with them.",
            f"{lead[:1].upper() + lead[1:]} could let the relief carry on from the accepted case. Instead the team "
            "spent its last slot repeating the comparison with the order of the readings concealed from the person "
            "making the call. The next researcher had to mark the troublesome return before they knew which view it came from.",
            "They handed over both traces and a way to tell them apart. The relief analyst took the uncertain one "
            "to the next briefing. It gave the new team a sensible place to start and let the outgoing team put "
            "the work down without pretending it had answered a larger question.",
        )
    if any(term in field for term in ("biology", "genetic")):
        return (
            f"For the handover of {project}{room}, the incoming researcher had been promised a clean run. The one "
            "example they could remember was the ugly one. The teams had treated two starting samples as equivalent "
            "and spent half a shift talking past each other before anyone checked the original labels.",
            f"{lead[:1].upper() + lead[1:]} asked both shifts to reconstruct that mistake using spare materials. "
            "Nobody had to reveal the final result. The newcomer had to catch the point at which the two samples "
            "could no longer answer the same question. Two experienced hands disagreed about when it happened.",
            "The trainee brought the disputed examples to the next meeting. Instead of asking whether the old study "
            "could be trusted, the new team asked what each sample could actually tell them. That changed which "
            "question they were prepared to put first in the follow-on work.",
        )
    opening = scene_choice(evidence, (
        f"At the end of the shift{room}, a researcher from {project} took a working example off the wall. The incoming "
        "team had been promised a clean copy. This one still carried the mistake that had cost the team most of their time.",
        f"The team finishing {project}{room} had half an hour before they had to turn the space over. The researcher "
        "packing the shared work had already set aside the material that made the result look easiest to understand. "
        "When a newcomer tried to repeat that explanation, they got the answer right for the wrong reason.",
    ), "research handover")
    return (
        opening,
        f"{lead[:1].upper() + lead[1:]} called the two shifts together. The team could give the newcomers a conclusion "
        "to repeat or let them work through the case that had changed their minds. They cleared a space at the centre "
        "bench and ran a handover in which the newcomer had to choose what to check first. The rest of the team had "
        "to wait until they could explain why.",
        "The last item out of the room was the working example, still carrying its rough edges. The incoming researcher "
        "asked to keep it close by for the next study, and made space on their own bench. It would be harder to mistake "
        "the beginning of the new work for something the last team had already settled.",
    )


def terrain_scene(evidence):
    where = scene_site(evidence)
    origin = evidence.get("previousTerrain")
    change = evidence.get("newTerrain")
    place = f" at the survey site on {where}" if where else " at the survey site"
    return (
        f"A survey driver{place} eased off the throttle where the old track went across a slope. The visible stakes "
        "gave a clean line. The previous crew's wheel marks, much less reassuring, ended below them. A passenger "
        "looked back at the lights behind them and asked whether the route was better on the other side.",
        f"The driver had been briefed using {origin or 'the earlier terrain survey'}. "
        + (f"The new assessment classified the dominant terrain as {change}. " if change else "The terrain change had made the old classification less useful. ")
        + "Neither label said whether the two of them could get across that particular slope. They planted a marker on "
        "the ground they had actually driven and backed up far enough to test a different crossing without committing the vehicle.",
        "They reached the other side late. At the end of the run, the driver drew two lines on the route sketch. "
        "The preferred line followed the crossing they had tested. The other ended at a bright marker, where a crew "
        "arriving in poor visibility could decide to stop before losing a vehicle and the people in it.",
    )


def discovery_scene(evidence):
    system = evidence.get("systemName") or "the new system"
    credited = participant(evidence, "Ship named in discovery history")
    place = f"aboard {credited}" if credited else "on the navigation watch"
    return (
        f"The first fix {place} made {system} look easy to chart. Then the navigator compared it with the return "
        "bearing and found that two notes, taken scarcely a minute apart, did not describe the same point. The relief "
        "watch had been waiting to go off duty. They stayed at their stations while the navigator asked someone who "
        "had not seen the initial fix to repeat it.",
        "They could name the discovery with the bearings they already had. They could not promise the next crew a way "
        "back on that evidence. The navigator set the first plot aside and made the relief watch explain its own line. "
        "When the two solutions finally agreed, no one erased the wrong one. It showed where a tired observer could still go astray.",
        f"The plot that left the watch carried the name {system} and a warning beside the return bearing. The officer "
        "relieving them put a pencil line through the easier approach. The chart was going to belong to a crew that "
        "had never been there. It had to tell them where to be cautious as well as where to go.",
    )


def mining_scene(evidence):
    site = scene_site(evidence)
    where = f" on {site}" if site else ""
    operator = evidence.get("companyName") or "the mining company"
    outcome = (evidence.get("miningOutcome") or "").casefold()
    count = evidence.get("miningComplexes")
    if "expan" in outcome:
        extra = f" With {count:,} complexes now in the operation, one driver could hold up several queues." if type(count) is int else ""
        return (
            f"{operator[:1].upper() + operator[1:]} brought the expanded operation{where} into use while the old shift was "
            "still working. The first ore truck off the new line met a maintenance carrier on the approach."
            + extra + " The carrier could not reverse without sending someone out to guide it.",
            "The shift leader could have kept the ore moving by moving maintenance out of the way. Instead they halted "
            "both queues, climbed into the carrier with its driver and followed the turn the crew would have to make "
            "every day. From that seat they could see which warning light disappeared behind a support.",
            "They reopened the route with space reserved for the service traffic. Output had to wait that afternoon. "
            "When the next carrier came through, the ore crew had room to move and could see who was working before "
            "they went through the same crossing.",
        )
    if any(term in outcome for term in ("closure", "disband", "closed", "removed")):
        return (
            f"On the last shift{where}, a worker for {operator} was asked to count what could go on the next lift. "
            "The haul cages would fit. The extractor frames would not. One worker had spent years keeping those "
            "frames in service and wanted to take a length of steel each of the previous shifts had repaired.",
            "The load supervisor had room for the crew and a small amount of salvage. They put the salvage back off "
            "the lift and saved the space for the worker's bag, which someone had already put in the discard pile. "
            "Inside were photographs of the first shift beside the same frames, long before they were patched.",
            "At departure they could see the frames from the transport seat. The worker took a photograph, then "
            "handed the camera to the person beside them so the crew could get one picture together before leaving. "
            "The next trip they planned would be to see each other, outside the shift that had brought them there.",
        )
    return (
        f"A crew from {operator} found the approach to its workings{where} blocked by a hauler with a bad coupling. "
        "People in the stores could keep feeding the outgoing line for a little while. If they did it for too long, "
        "they would have to ask the next shift to choose between finishing the loads and getting the hauler out.",
        "The shift lead put a crew on the coupling and walked the driver through a second route. Only one carrier at "
        "a time could make that turn. They gave the driver the first slot and asked the outgoing crews to wait for a "
        "clear call, even though it meant losing time on their own turn.",
        "When the next crew took over, they had a way around the stalled loads and the people who knew how to use it. "
        "The shift lead left them to choose when the main approach was worth reopening.",
    )


def mineral_scene(evidence):
    mineral = evidence.get("mineral") or "ore"
    site = scene_site(evidence)
    where = f" at {site}" if site else ""
    all_deposits = evidence.get("allDepositsExhausted") is True
    decision = ("The next crew would have to survey a different body before planning a replacement load."
                if all_deposits else "The next crew might still have work at the site, but their route could no longer assume a load of that mineral.")
    return (
        f"The {mineral} crew{where} called the scale operator back as the last carrier came in underweight. "
        "They ran it over the bridge again, in case mud or a bad zero had moved the reading. The same figure came "
        "back. The waiting driver could hear the people in dispatch asking what they should tell the next shift.",
        f"The shift lead wanted to hold the carrier until they could send a normal load. The operator opened the hopper "
        f"and let the lead look in. What remained of the {mineral} could not make up the difference. The crew split out "
        "a labelled sample for whoever had to choose the next survey site and let the partial load go.",
        f"{decision} Instead of waiting at the weigh station, the driver took the first run with the revised route in "
        "the cab. The empty queue made more of an impression than the last number on the scale.",
    )


def construction_scene(evidence):
    ship = evidence.get("shipName") or "the new vessel"
    site = scene_site(evidence)
    design = evidence.get("shipClass")
    attached = fact(evidence, "Assignment recorded at construction")
    detail = f" for {attached}" if attached else ""
    inherited = f" The yard team knew the {design} design. The incoming crew still had to learn this particular hull." if design else ""
    return (
        f"The relief engineer met the new crew on the gangway to {ship}" + (f" at {site}" if site else "")
        + f". Their first practice run{detail} stopped before they cleared the docking approach. One watchkeeper "
        "reported a hatch shut. Another, farther aft, could still hear the motor turning." + inherited,
        "The yard could close the handover once the crew had acknowledged the report. The relief engineer asked them "
        "to run it again with nobody from the yard touching a control. The crew split the route in two, put a person "
        "where they could see the inspection lamp and traced the noise to a second hatch cycling on its own schedule.",
        "On the last run the new watch called both hatches by name. The engineer carried their tool box back over the "
        f"gangway and let the crew make the next check. When {ship} called back, the person who answered the yard did "
        "not need to ask where anyone was standing.",
    )


def production_scene(evidence):
    item = evidence.get("productionItem") or "the finished production run"
    site = scene_site(evidence)
    where = f" from {site}" if site else ""
    return (
        f"The outgoing crew brought {item}{where} to the dispatch line in time for the receiving shift. A loader "
        "put the first parcel on the rack and found the lashings fouled the unloading latch. The driver could get "
        "the load out on time. The crew at the other end would have to unload it with fewer hands.",
        "The shift chief asked the youngest loader to climb into the receiving position and describe what they could "
        "reach. From there the problem was obvious. Moving the front row by a hand's width would leave space for a "
        "person to work, but it meant taking down most of the rack they had just finished.",
        "By departure the load still carried the same count. It took an extra run of the mover to get it out, "
        "and the receiving crew could undo the latches in order. They left their own rack that way for the next "
        "delivery, when none of the people who had packed the first one would be there to explain it.",
    )


def settlement_scene(evidence):
    colony = evidence.get("colonyName") or evidence.get("bodyName")
    site = f" at {colony}" if colony else ""
    profile = evidence.get("colonyProfile") or {}
    facility = next((item["name"] for item in profile.get("facilities") or [] if item.get("name")), None)
    use = f" with the crew assigned to {facility}" if facility else ""
    if evidence["kind"] == "colony-population":
        return (
            f"The first residents arriving{site} came through the same bay as the supplies. A child went to pick up a "
            "crate and put it straight back. It was bolted to the floor. The worker minding the bay realised that "
            "people knew how to find the next load but had nowhere obvious to put a coat or look for a neighbour.",
            f"One resident stayed behind{use} to help change that. They moved the next delivery's waiting line around "
            "one side of the bay and put a bench where the arrivals would see it. The crew needed space for the big "
            "loads, so the residents volunteered to meet the next arrival themselves and keep the route open.",
            "The following evening there were cups on the bench and nobody standing among the crates looking for "
            "someone to tell them where to go. The people on the next shift took a seat and were asked their names.",
        )
    return (
        f"The first crew through the working bay{site} found enough power for the lights and room for one trolley. "
        "A second team arrived with spares just as the first needed to move the kit that had made the place usable. "
        "They had scheduled both jobs for the hour when everybody would already be on hand.",
        f"A crew member{use} walked the whole route with an empty trolley. The quickest way in would trap the loaded "
        "one against the bay door. They made space to put a small cache within reach of anybody bringing stores, then "
        "took turns passing the supplies down the cleared side instead of racing the next crew to the hatch.",
        "At relief, a new team came through and started working before the first people had put their gloves away. "
        "Later the two crews discovered they had made a place where supplies could come in without anybody having "
        "to leave their work to show the new arrivals around.",
    )


def terraforming_scene(evidence):
    site = scene_site(evidence)
    where = f" on {site}" if site else ""
    gas = evidence.get("terraformingGas")
    tracer = f"the {gas} readings" if gas else "the new atmospheric readings"
    outcome = (evidence.get("terraformingOutcome") or "").casefold()
    if "thicken" in outcome or "pressure" in outcome:
        question = "whether they had crossed the crew's working pressure limit at this site"
    elif gas:
        question = f"what the change in {gas} meant for this particular approach"
    else:
        question = "what the milestone meant for local working limits"
    return (
        f"A crew bringing equipment down{where} were about to repeat a familiar approach when the environmental "
        f"watch asked them to wait. The wider report left them wondering {question}. The last local "
        "instrument check was older than the report, and the equipment had already been prepared for descent.",
        f"The duty engineer compared {tracer} with the last local check and found a gap where a second measurement "
        "should have been. They could count the environmental milestone in the progress tally. They would not use "
        "the milestone as the call to loosen the crew's limits. They moved one check out of the busy landing slot.",
        "The incoming crew had time to ask what would change on the ground and what would stay in force for that "
        "shift. When they did land, they kept the equipment ready for the conditions they had actually checked. "
        "The next shift went back to the local instruments before changing its own approach.",
    )


def archaeology_scene(evidence):
    site = scene_site(evidence)
    where = f" at {site}" if site else ""
    return (
        f"A surveyor{where} found that the easiest path through the worksite ran across a line visible only when "
        "the lamp was low. Someone from the recovery team had already arranged the crates along it. If everybody "
        "carried on with the plan, the first load would cross all the places the surveyor wanted to see together.",
        "The surveyor asked for ten minutes with the lamps held at the entrance. Their colleague asked what ten "
        "minutes would buy. The surveyor stood at the far side and showed them how fragments they had treated as "
        "separate lay along the same mark. Together they moved the crates back and photographed the ground as a whole.",
        "The delay cost the crew part of their working window. It also left the next team a view of the relationships "
        "the first photographs would have lost. When the crew went back to their work they brought the lamp with them, "
        "and asked the recovery team where else they should stop first.",
    )


def contact_scene(evidence):
    site = scene_site(evidence)
    where = f" near {site}" if site else ""
    return (
        f"The watch{where} had just begun to hand over when a transmission repeated in a way the relief operator "
        "could not fit to their ordinary traffic. They called the person leaving the watch back. Both listened "
        "separately and wrote down which parts of the pattern they thought belonged together.",
        "One wanted to close the range for a better fix. The other pointed out the difference between getting more "
        "of the signal and giving the sender cause to think somebody was moving in. They stayed on course long "
        "enough to give the relief operator a second reception from the old bearing.",
        "By the end of the watch both operators could show where their readings agreed. They left the interpretation "
        "to the people who would have to decide how to respond, with enough of the reception intact for those people "
        "to hear the uncertainty between the repeating parts.",
    )


def combat_scene(evidence):
    site = scene_site(evidence)
    where = f" near {site}" if site else ""
    if evidence["kind"] in {"ship-destruction", "ship-loss"}:
        return (
            f"A watchkeeper{where} called for the same ship twice and got no reply. The recorded loss meant someone "
            "had to decide how long to leave its circuit open. The relief watch had other signals to hear, and nobody "
            "wanted the missing ship to have to break through a crowded channel if someone could still answer.",
            "They ran the quieter set for the missing call and moved the rest of the watch to another circuit. A "
            "junior operator volunteered to stay with it. On their second call they dropped the set wording and asked "
            "whether anyone could hear. From the other desk came an instruction to put the time alongside every reply.",
            "At relief, the junior operator passed on a quiet circuit instead of striking it out. The next watch "
            "had a place to record a call if one came. They also had enough room on the other set to hear the ships "
            "that still needed their attention.",
        )
    return (
        f"During the reported action{where}, a watch's receiver carried two calls at once. The nearer voice sounded "
        "more urgent. The more distant one was trying to give a location. A new operator reached for the transmit "
        "switch, and the senior watchkeeper tapped their wrist before they could speak over either call.",
        "The operator repeated the location first. The nearer voice waited for a clear channel and came back with "
        "what it needed. The little delay meant giving up the comfort of answering the person who sounded most "
        "frightened. Someone on the far side of the watch began to plot both calls separately.",
        "At the change of watch, neither operator could tell the relief how the whole action had gone. They could "
        "tell them who had asked for help, where to look for the people still calling, and why they had kept a second "
        "channel open. The relief crew sat down with an immediate job and an honest picture of what they could hear.",
    )


def service_scene(evidence, title, where, actor):
    record = evidence.get("logEntry") or evidence.get("summary") or ""
    if "command assignment" in title:
        match = re.fullmatch(r"(.{1,180}?) (?:was |has been )?assigned as (.{1,200}?)\.?", record, re.I)
        name, post = match.groups() if match else (actor or "The incoming officer", "the new post")
        return (
            f"On the first watch{where}, {name} asked to do a walk-through as {post} without the usual escort. "
            "A junior colleague stopped the officer at a closed hatch. The watch ahead was nearly twice as long "
            "as the route they had been shown the day before.",
            f"{name} could have called everyone back into line and kept to the familiar tour. Instead the officer "
            "asked the junior colleague to take the lead and stop at the stations people tended to skip on tours. "
            "They took longer than planned and found a crew whose work was regularly falling between the two watches.",
            "For the next handover, the officer asked both watches to walk that part of the route together. The "
            "junior colleague got to show them where the work was piling up. When the next call came through, nobody "
            "had to send back down the corridor to find out who was on it.",
        )
    if "experience" in title:
        match = re.match(r"The (.{1,100}?) bonus of (.{1,180}?) (?:has )?increased to \d", record, re.I)
        capability, name = match.groups() if match else ("the new skill", actor or "the person on duty")
        return (
            f"The change in {capability} came after a call{where} on which {name} had to choose before everyone "
            "else was ready. The signals from two stations disagreed. One colleague wanted to wait for confirmation. "
            "The other could say what had changed at their station, and why the old assumption mattered.",
            f"{name[:1].upper() + name[1:]} asked the two colleagues to explain what each was looking at before "
            "anyone tried to reconcile the numbers. They discovered the orders they were discussing applied to "
            "different pieces of work. They had to ask a third colleague to wait while they put the two calls back in order.",
            "The next day the person running the watch tried the same exercise without giving people the answer. "
            "The two stations took it in turns to describe their work. By the time they had finished, a new "
            "operator knew which question to ask before the next disputed call.",
        )
    if not any(term in title for term in ("promotion", "promoted", "medal", "commendation")):
        return None
    award = re.match(r"(.{1,180}?) (?:was |has been )?awarded (?:the )?(.{1,180}?)(?: based on the condition:|\.|$)", record, re.I)
    promoted = re.match(r"(.{1,180}?) (?:was |has been )?promoted to (.{1,150}?)(?:\.|$)", record, re.I)
    subject = next((match for match in (award, promoted) if match), None)
    name, honour = subject.groups() if subject else (actor or "The person called forward", "the occasion")
    return (
        f"{name} heard their name again{where} as the first applause for {honour} died away. A colleague on the "
        "edge of the crowd had come straight off a long shift to be there and was about to slip away unnoticed. "
        "There had been plenty of time to thank the people everyone already knew.",
        "The colleague had supplied the dull work everybody had needed and nobody had wanted to talk about. "
        "The person called forward caught up with them in the passage and asked them to come back. They could "
        "at least tell the assembled people what the colleague had done in words someone new would understand.",
        "They came back together. When questions started, the person at the centre of the gathering passed "
        "one to the colleague who could answer. The next time a new hand needed help with the same job, they "
        "knew whose door to try.",
    )


def generic_scene(evidence):
    title = (evidence.get("title") or "").partition(" · ")[0].rstrip(".")
    site = scene_site(evidence)
    where = f" at {site}" if site else ""
    actor = next((person["name"] for person in evidence.get("participants", []) if person.get("name")), None)
    if scene := service_scene(evidence, title.casefold(), where, actor):
        return scene
    focus = title or "the event"
    return (
        f"The first person asked to respond to {focus.lower()}{where} was already halfway through a different "
        "job. Their counterpart on relief could take one piece of work, but needed to know what could wait. "
        "They stepped out to where both could see the people waiting for an answer and asked which decision "
        "would leave somebody on their own if it went wrong.",
        "One of those people had already made a careful start. The two workers listened to them before setting "
        "a time for the next call. They gave one person room to finish and asked another to stay where they could "
        "interrupt if the situation changed. That gave the person making the call somewhere to turn.",
        "By the time the original shift left, the next person knew who had agreed to help and what would require "
        "a new decision. It took longer than handing over an instruction. When the next question came, there was "
        "somebody present who had heard why the first choice had been made.",
    )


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
