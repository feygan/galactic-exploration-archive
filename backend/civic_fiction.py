"""Dated fictional scenes for civil and personnel reports."""

from report_fiction import variant


def choice_key(evidence, direction):
    return {"name": evidence["name"], "date": evidence.get("snapshotDate"), "direction": direction}


ACADEMY_EXERCISES = {
    "military": (
        ("a cadet sent the practice shuttle to an empty berth. The pilot was reading today's chart. The cadet still had yesterday's on the console.",
         "froze the exercise before the shuttle docked. The cadet called the pilot and asked for the berth marking visible through the window.",
         "They found each other on the new chart. The cadet gave the corrected approach and landed the shuttle on the second attempt."),
        ("two cadets answered the same call sign during a convoy exercise. Both moved their escorts to the lead ship, leaving the rear of the convoy bare.",
         "stopped the clock and asked each cadet to point out the ship they believed they were escorting. The two fingers landed on the same marker.",
         "The cadets agreed distinct calls and put one escort back at the rear. This time each could hear which of them the convoy needed."),
    ),
    "science": (
        ("two cadets tested halves of the same sample and got different readings. One half had spent the morning beneath the bench lamp.",
         "asked them to measure the temperatures before touching the instrument. One cadet moved the lamp and waited for the warmer half to cool.",
         "The readings agreed on the second run. The cadets kept the first results beside them, with the sample temperatures written underneath."),
        ("a trainee recognised the image at a survey demonstration. It was yesterday's calibration frame. The live instrument had yet to send a picture.",
         "handed the controls to the trainee, who turned the instrument towards a visitor raising one hand.",
         "For a moment the old landscape stayed on the screen. Then the hand appeared. The audience had seen exactly how long a live observation took to arrive."),
    ),
    "civic": (
        ("the housing exercise placed two arriving families in their rooms by noon. The timetable sent both through the same accessible lift on its last trip.",
         "asked the cadets to walk the journey with the resident advising the class. At the lift door she showed them how much room her chair took.",
         "They booked a second trip and moved one family's arrival time. Both families now had appointments they could actually keep."),
        ("cadets had almost approved a trial bus timetable when a night worker pointed out the last departure. It left five minutes before her shift ended.",
         "gave the cadets the driver's roster. They found five minutes of waiting time at an empty terminal and moved that wait to the factory stop.",
         "The night worker traced her trip home across the board. The connection held and the driver's shift still ended on time."),
    ),
    None: (
        ("a training relay cut out only when a second station joined the exercise. The first student at the bench was ready to discard it.",
         "asked the second student to bring the station online while the first watched the connections. Its lead pulled a loose plug sideways.",
         "They reseated the plug and switched both stations on. The relay held, and both students could reproduce the fault for the class."),
    ),
}


def academy_scene(evidence, preset):
    academy = evidence["name"]
    body = evidence.get("bodyName")
    location = body or evidence.get("colonyName") or evidence.get("systemName")
    preposition = "on" if body else "in"
    opening = f"At {academy}" + (f" {preposition} {location}" if location and location.casefold() not in academy.casefold() else "")
    cast = (evidence.get("auroraCommandant") or {}).get("name") or "The training supervisor"
    exercises = ACADEMY_EXERCISES.get(evidence.get("academyType"), ACADEMY_EXERCISES[None])
    problem, decision, result = variant(choice_key(evidence, preset["reportTheme"]), exercises, salt="academy-exercise")
    return [f"{opening}, {problem}", f"{cast} {decision}", result]


COLONY_PROBLEMS = {
    "extraction": (
        ("the operator stopped the ore feed when a bent guide caught the gate halfway shut. A second load was already tipping towards it.",
         "gave the fitter time to straighten the guide and told the loader to hold the second load in its bucket.",
         "The empty gate swung cleanly on the test. The operator waved the loader forward and fed the waiting ore through without spilling it."),
        ("the ore scales read a full bucket while the bucket still hung empty. Packed grit had jammed the scale arm against its stop.",
         "held the next dispatch while the crew cleared the arm and weighed a known test load.",
         "The pointer stopped on the right mark. The dispatcher accepted the next load and set aside the suspect weight for a second check."),
    ),
    "manufacturing": (
        ("a fitter returned a batch of parts that passed the factory gauge separately but jammed when assembled together.",
         "kept the dispatch at the bench while the fitter built a set from an earlier batch. Side by side, the assemblies showed where the worn jig had shifted each hole.",
         "The line crew reset the jig and used the good assembly to check the next set before packing it."),
        ("the first part out of a new jig fitted perfectly. The second wouldn't sit flat. A thin shaving had lodged under the locating pin.",
         "asked the operator to lift the pin and try the second part again before anyone cut a replacement.",
         "It settled squarely into the jig. The operator placed the shaving beside the gauge for the incoming shift to see."),
    ),
    "terraforming": (
        ("two instruments gave different readings just as the plant crew were preparing to start a run.",
         "held the start while an operator compared each instrument with the same reference. One was still displaying the offset from its last service.",
         "Once the operator cleared the offset, both readings agreed. The plant crew could set the controls from a measurement they had checked."),
        ("a plant operator saw a reading hold steady even as the test signal changed. The display was showing the last saved value.",
         "held the next run while the operator switched to a live feed and asked a colleague to change the test signal again.",
         "The display moved with it. The crew restored the normal feed and wrote down the first fresh reading before starting work."),
    ),
    "fuel": (
        ("a fuel tanker was ready to leave when the loader noticed its seal number belonged to yesterday's manifest.",
         "asked the receiving crew to read back their booking while the driver read the number stamped on the seal.",
         "The loader found the correct entry one line lower. The driver took the corrected manifest, and the receiving crew knew which tanker to admit."),
        ("a tank gauge still showed a delivery in progress after the driver had disconnected. Nobody could sign for the quantity on that display.",
         "called the driver back to witness a local reading. Together they found the remote gauge had stopped updating.",
         "The clerk signed for the measured delivery. The receiving crew marked the faulty gauge and read the next load at the tank."),
    ),
    "shipbuilding": (
        ("a hull fitting arrived with its holes drilled to an earlier drawing. A waiting service crew could see daylight through the edge where it should have sat flush.",
         "gave the service crew the revised template while a yard fitter prepared the replacement. They checked the template against the hull before the new fitting was drilled.",
         "The replacement sat flush on its first trial. The old fitting went back to stores with its drawing revision marked."),
        ("a fitter could reach a joint while the hull panel lay on the bench. With the panel upright in its frame, the neighbouring bracket blocked the tool.",
         "called the installation crew to try the sequence on the frame. They fitted the joint first and brought the bracket into place afterwards.",
         "The crew tightened both from the bench side. Their foreman marked the assembly order on the panel before it went to the hull."),
    ),
    "logistics": (
        ("a returning service crew found their trolley booked to a freight consignment. Their own equipment was too heavy to carry off by hand.",
         "asked the dispatcher to bring the freight to the service bay. The crew could unload its kit and take the waiting consignment on the same trolley.",
         "The freight left on its booked trip. The service crew got its equipment ashore without waiting another shift."),
        ("two crates with identical routing labels reached the same bay. Only one was due on the departing carrier.",
         "held the loading trolley while the receiving clerk called out the serial number on the booking. The driver rolled both crates far enough to read the plates.",
         "The clerk sent the matching crate up the ramp and put the other back in the bay for relabelling."),
    ),
}


def colony_scene(evidence, creative, style):
    name = evidence["name"]
    facilities = [row for row in evidence.get("facilities") or () if (row.get("amount") or 0) > 0]
    focused = [(row, role) for row in facilities for role in row.get("roles") or () if role in COLONY_PROBLEMS]
    seed = choice_key(evidence, (creative.get("theme"), style))
    governor = evidence.get("governor") or "The shift lead"
    if focused:
        facility, role = variant(seed, focused, salt="colony-installation")
        problem, decision, result = variant(seed, COLONY_PROBLEMS[role], salt="colony-work")
        if evidence.get("populationMillions") == 0:
            opening = f"During a service visit to {name}'s {facility['name']}"
        else:
            opening = f"At {name}'s {facility['name']}"
        return [f"{opening}, {problem}", f"{governor} {decision}", result]

    site = evidence.get("bodyName") or evidence.get("systemName")
    where = f"{name} ({site})" if site and site not in name else name
    if evidence.get("populationMillions") == 0:
        return [
            f"The visiting crew at {where} had one spare and time for a single inspection. The work order gave two different sizes for the joint.",
            f"{governor} asked the fitter to measure it before opening the sealed spare. Its label gave the larger size. The joint took the smaller.",
            "The fitter took the sealed spare back aboard. The next visit could bring the right part without wasting a second journey.",
        ]
    return variant(seed, (
        [f"At {where}, two crews arrived with the same booking for the loading bay. One had a case that only the bay hoist could lift.",
         f"{governor} asked the other crew to unload by hand through the side door while the hoist lifted the case.",
         "Both crews cleared the bay before the next arrival. The driver carrying the heavy case had no need to take it back for another trip."],
        [f"A visiting technician at {where} was about to fit a spare on the strength of a reading copied from the last visit. The date beside it was wrong.",
         f"{governor} called the outgoing technician to repeat the measurement with the visitor watching.",
         "The reading fell inside the working range. They dated the new result together and sent the unused spare back to stores."],
    ), salt="colony-daily-work")


COMMANDER_WORK = {
    "naval": (
        ("a junior officer pointed out a contact where the handover plot showed empty space. An old position had been carried forward.",
         "kept both watches at the console and asked for a fresh observation. The new fix appeared under the junior officer's finger.",
         "The officer who had passed on the old position called the correction to the relief crew himself."),
        ("a rating stopped a berth drill when a stiff coupling refused to release. The tool in the relief kit was for a smaller fitting.",
         "held the exercise there and sent the rating with the coupling number to collect the matching tool.",
         "It released on the first turn. The rating checked the size stamped on the spare before putting it back in the relief kit."),
    ),
    "ground": (
        ("two relief teams reported ready for an exercise, but only one reached the rendezvous. Both meeting points were marked with the same number.",
         "called the missing team's leader and asked what they could see. A loading ramp put them at the other end of the yard.",
         "The two leaders met at the ramp and walked back together. Each could point out the correct meeting place before the relief began."),
        ("a practice stretcher jammed at the last turn of an evacuation drill. A cart took up just enough space to stop the bearers getting round.",
         "halted the following team while the bearers tried the side passage with the stretcher still loaded.",
         "They cleared the turn together. The next team followed them through without lifting the stretcher on edge."),
    ),
    "scientist": (
        ("a colleague had nearly signed off a measurement against yesterday's reference. The apparatus had been reset since then.",
         "put the original result aside and ran a fresh reference with the colleague at the bench.",
         "The apparent difference disappeared. The colleague withdrew the claim and kept both readings to show why."),
        ("a probe showed power throughout a trial, but the recording stopped halfway through. A colleague wanted to interpret the silent stretch as a finding.",
         "repeated the last setting while the colleague watched the recorder itself. Its counter stalled again although the probe stayed powered.",
         "They kept the first half of the trace and marked the gap as missing data. Nobody had to guess what happened inside it."),
    ),
    "administrator": (
        ("two service desks had been promised the same relief worker. A queue was already forming at one of them.",
         "brought both supervisors to the desks. One could cover the first hour in person if the relief worker took over before the next appointments.",
         "The worker received one timetable. Both queues had someone behind the desk when their appointments began."),
        ("a care worker arrived with two clients due at separate desks at the same time. Both needed her help through the interview.",
         "asked the second desk to hold its slot while the worker accompanied the first client. A clerk brought the second client's papers over.",
         "The worker took both clients home after their interviews. Neither had to make the journey again to finish the paperwork."),
    ),
    "academy": (
        ("a cadet appeared on the pass list for a practical examination they had never taken. Two classes shared the same slot on the copied roster.",
         "called the cadet to the bench and watched them set up the equipment. The first attempt stalled at a step they had only seen from the gallery.",
         "The instructor took them through it. On the second attempt the cadet could perform the check that had already been credited to them."),
        ("a cadet found that the demonstration instrument was broken. A second class was waiting outside to use the same bench.",
         "asked the cadet to reproduce the fault while an instructor brought the spare to the bench.",
         "The cadet showed the next class exactly where the reading stuck. The students tried the same step on the spare and saw the difference."),
    ),
    "other": (
        ("two work orders bore the same initials and gave different destinations. The outgoing team had the freight ready to move.",
         "rang the receiving team and asked one of them to read back the booking while the loader waited.",
         "The loader turned the crate to the right bay. The wrong destination was crossed out before the next team could pick it up."),
    ),
}


def commander_scene(evidence, preset):
    name = evidence["name"]
    posting = evidence.get("assignment") if evidence.get("assigned") is not False else None
    if posting and posting.casefold().startswith("unassigned"):
        posting = None
    theme = preset.get("reportTheme")
    status = evidence.get("status")
    if status in ("retired", "deceased") and theme != "education-and-origins" and (not posting or theme == "service-transition"):
        object_name = {"naval": "plotting kit", "ground": "field notebook",
                       "scientist": "sample lens", "administrator": "appointment book"}.get(evidence.get("branch"), "workbook")
        if status == "deceased":
            return [
                f"After {name} died, a former colleague brought a pair of photographs to the memorial. One was a formal portrait. "
                f"In the other, {name} leaned over a desk to lend a junior colleague a hand.",
                f"The junior colleague recognised the {object_name} in the picture. She told the gathering about the first time "
                f"{name} had lent it to her and stayed to help her learn the job.",
                f"She put the second photograph beside the portrait. The people who had never met {name} could now pick out "
                "the younger face, and knew why its owner had come.",
            ]
        return [
            f"When {name} retired, a former colleague brought the {object_name} they had used on their first shift together. "
            "He meant it as a farewell gift. He was still using it himself.",
            f"{name} turned it over. The colleague's initials, scratched there when he was new, were still legible. "
            "‘You've got another shift tomorrow. Take it with you.’",
            "He took it back. At work the next morning he set it in the usual spot, this time on his side of the desk.",
        ]
    if not posting or theme == "education-and-origins":
        school = evidence.get("education")
        world = evidence.get("graduationWorld")
        where = f" at {school}" if school else ""
        if world and (not school or world not in school):
            where += f" on {world}"
        return variant(choice_key(evidence, theme), (
            [f"During a training exercise{where}, {name} moved a sensor across the bench. The reading stayed exactly where the instructor said it should be, even with the sensor disconnected.",
             f"{name} asked a partner to switch from the saved trace to the live one and moved the sensor again.",
             "This time the line fell away when the plug came out. The pair repeated the exercise and handed in a reading they could reproduce."],
            [f"During a training exercise{where}, {name} and a partner were given the same delivery to route. Their instructions sent it to different rooms.",
             f"{name} held the package while the partner called the receiving desk. One of the slips still carried the previous class's destination.",
             "They delivered it together. The tutor asked which slip had given it away, and the partner could point to the old room number."],
        ), salt="commander-training")

    site = (evidence.get("governorPosting") or {}).get("bodyName")
    role, _, target = posting.partition(": ")
    branch = "academy" if "academy" in posting.casefold() or "commandant" in posting.casefold() else evidence.get("branch")
    issue, judgement, outcome = variant(choice_key(evidence, (posting, theme)),
                                         COMMANDER_WORK.get(branch, COMMANDER_WORK["other"]), salt="commander-shift")
    if role.casefold() == "naval command":
        duty = "in naval command" + (f" with {target}" if target else "")
    elif role.casefold() == "assignment recorded":
        duty = "on duty"
    else:
        duty = f"serving as {role.lower()}"
        if target:
            link = "on" if branch == "academy" else "for"
            duty += f" {link} {target}"
    if site and site.casefold() not in posting.casefold():
        duty += f" on {site}"
    if branch == "scientist" and not target and (specialty := evidence.get("specialty")):
        duty += f" in {specialty}"
    period = "earlier posting" if evidence.get("status") in ("retired", "deceased") else "time"
    return [f"During {name}'s {period} {duty}, {issue}", f"{name} {judgement}", outcome]



SECTOR_PROBLEMS = (
    ("asked for a second transport. The first had left the service crew at one berth and its tool cases at another.",
     "put both dispatchers on the same call. One could send the cases across the yard while the other held the crew's departure.",
     "The driver counted the cases aboard with the crew watching. They left on their original transport after all."),
    ("needed a replacement part by the end of the shift. The scheduled freight carrier had already filled its hold.",
     "called the receiving clerk. A later service could still make the deadline if someone met it at the berth instead of waiting for routine unloading.",
     "The clerk met the carrier and took the part straight to the waiting crew. It reached their bench before they went off duty."),
    ("had one local representative booked for two inspection visits at the same hour. Each team needed someone to open the site.",
     "asked the representative which visit needed their technical advice. An aide collected the keys for the other.",
     "Both teams found someone at the door. The representative stayed through the inspection that needed their knowledge."),
)


def sector_scene(evidence, preset):
    name = evidence["name"]
    hq = evidence.get("headquarters") or {}
    governor = (evidence.get("currentGovernor") or {}).get("name") or "The duty coordinator"
    desk = f"the {name} desk at {hq['name']}" if hq.get("name") else f"the {name} coordination desk"
    sites = list(dict.fromkeys(colony["name"] for colony in evidence.get("colonies") or ()
                               if colony.get("name") and colony["name"] != hq.get("name")))
    seed = choice_key(evidence, preset["reportTheme"])
    destination = variant(seed, sites, salt="sector-member") if sites else hq.get("name")
    caller = f"the coordinator at {destination}" if destination else "the local coordinator"
    setback, action, result = variant(seed, SECTOR_PROBLEMS, salt="sector-case")
    return [f"On a call to {desk}, {caller} {setback}", f"{governor} {action}", result]
