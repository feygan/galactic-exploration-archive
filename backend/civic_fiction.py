"""Dated fictional scenes for civil and personnel reports."""

from report_fiction import variant


def choice_key(evidence, direction):
    return {"name": evidence["name"], "date": evidence.get("snapshotDate"), "direction": direction}


ACADEMY_EXERCISES = {
    "military": (
        ("A cadet sent a relief crew to a berth indicated on the previous shift's chart. The training console showed their empty shuttle at the wrong door while the pilot's spare air ticked away.",
         "asked the cadet to keep the last instruction on the screen, seek a distinct berth confirmation and relay the correction to every watch. The investigating team had to explain why three people had trusted the same old chart.",
         "The corrected berth call reached the next watch a full minute sooner. The cadet who had sent the original shuttle now wrote the exercise for the next class."),
        ("In a fleet exercise, a junior watchkeeper read a training order aloud just as a second order arrived with an identical call sign. Half the class moved markers and half waited, leaving their simulated convoy without a clear escort.",
         "held the clock while the watchkeeper checked who had actually received each order. They made the class rebuild the next call together, using every station that had missed the correction.",
         "On the replay, the quiet cadet on the far console caught the discrepancy first. The exercise record ended with their name against the instruction that brought the convoy back together."),
    ),
    "science": (
        ("Two cadets arguing over the same rock sample got different results because one had warmed it under the bench lamp. Their tutor reached to erase the run before the visitors came in.",
         "asked the students to save both readings and demonstrate why the results differed. One cadet had to describe the heating mistake in front of the class while the other checked the new control.",
         "When the visiting class arrived, the failed reading was still on the board. Both cadets could explain the discrepancy, and the next group received a cold reference sample with clear handling notes."),
        ("The students had promised an afternoon demonstration with a remote survey instrument. Ten minutes before the audience arrived, a trainee realised that the demonstration image came from an older calibration run.",
         "put the decision back to the trainee who had found the error. They brought the audience to the bench, showed the faulty calibration and asked a visitor to witness the next reading.",
         "The live image took longer to arrive than the polished version. The visitors stayed to watch it sharpen, and the trainee saved the timestamp beside the first frame."),
    ),
    "civic": (
        ("Two cadets were given the same exercise in assigning temporary accommodation. One could house everyone on paper because the schedule booked two groups into the same wheelchair-accessible lift during the first arrival window.",
         "asked the class to rerun the allocation with a resident present at the desk. When the resident explained the cost of a second journey, the cadets moved a whole group together and freed staff time to meet them.",
         "Their final schedule housed fewer people on the first shift. By evening it had housed every person who could actually make the journey, and the resident agreed to review the next intake too."),
        ("At a training hearing, cadets were ready to approve a service timetable based on the average number of passengers. A volunteer night worker asked them to read the last departure aloud.",
         "gave the panel five minutes to find a workable connection for that passenger. They brought the driver into the discussion and settled on a trial stop that one shift could cover.",
         "When the exercise ended, the cadet who had written the first timetable asked the night worker to come back for the review. The revised departure time had already drawn two other names onto the passenger list."),
    ),
    None: (
        ("An instructor put a broken training relay on the bench and asked two students to explain the failure. One blamed the relay until a quieter student noticed it had failed only when a second station was brought online.",
         "asked the students to swap roles and repeat the test in front of the waiting class. The first student had to chart when each connection was made while the second operated the console.",
         "Their joint diagram gave the next class a test it could repeat. The first student stayed afterward to add the point at which they had stopped listening to their partner."),
    ),
}


def academy_scene(evidence, preset):
    academy = evidence["name"]
    body = evidence.get("bodyName")
    location = body or evidence.get("colonyName") or evidence.get("systemName")
    preposition = "on" if body else "in"
    opening = f"At {academy}" + (f" {preposition} {location}" if location and location.casefold() not in academy.casefold() else "")
    cast = (evidence.get("auroraCommandant") or {}).get("name") or "The training supervisor"
    exercise = variant(choice_key(evidence, preset["reportTheme"]), ACADEMY_EXERCISES.get(
        evidence.get("academyType"), ACADEMY_EXERCISES[None]), salt="academy-exercise")
    problem, decision, result = exercise
    return [f"{opening}, the afternoon exercise went off schedule. {problem}", f"{cast} {decision}", result]


COLONY_PROBLEMS = {
    "extraction": (
        "A loader operator stopped a production run when a maintenance inspection found the feed gate closing against a bent guide. The next ore load was already queued outside.",
        "sent the waiting load to be held separately and gave the fitter the next access slot. A haulage dispatcher had to tell a waiting crew why their shift would now finish with one fewer trip.",
        "The first load through the adjusted gate fed steadily enough for the operator to stay on the controls instead of watching the alarm. The dispatcher promised the waiting crew the first slot on the next shift.",
    ),
    "manufacturing": (
        "A downstream fitter returned a pallet of finished parts. They passed the factory gauge one by one, but the batch seized as soon as it was fitted as a set.",
        "gave the fitter and the outgoing line crew the last test slot together. They found that wear in a fixture left every new piece just close enough to the same limit to fail in combination.",
        "The plant stopped the next dispatch long enough to keep two batches separate. The fitter left a working assembly on the bench, and the incoming crew used it as their first check.",
    ),
    "terraforming": (
        "An operator noticed that two instruments covering the same shift disagreed just when a long scheduled run was due to start. A recent instrument service had changed which readings the station used as its comparison.",
        "released the operators from the planned start and asked them to repeat the reading with a second instrument. The delay cost the next crew its booked window, so the crews arranged the check together.",
        "The independent reading came through before the shift ended. The waiting crew kept its place in the queue, and the supervisor added a comparison to the next handover.",
    ),
    "fuel": (
        "The bay crew caught a mismatched cargo seal just before a fuel shipment was due to go out. The delivery manifest had been copied from the previous shift and pointed to the wrong load.",
        "called the receiving crew before the vehicle moved and arranged a joint seal check. An operator took personal responsibility for the delayed handover so the next shift would have somebody to contact.",
        "The right vehicle left late with a manifest both crews had checked. The dispatcher removed the old template and left a link to the signed load, so the error could not repeat on the following trip.",
    ),
    "shipbuilding": (
        "A yard supervisor lost an afternoon repair slot when a replacement fitting arrived drilled to the drawing before the last revision. A service crew was already standing by to take the repaired hull back.",
        "called the service crew to the bench. They agreed to use their standby time to check access for the revised fitting while a yard fitter prepared a fresh replacement.",
        "The hull missed its original release. The service crew gained enough time to practice reaching the joint without stripping the neighbouring compartment, a change they carried into their next inspection.",
    ),
    "logistics": (
        "The shift dispatcher discovered that a late freight booking had taken the handling slot reserved for a returning service crew. The same trolley had been promised to both.",
        "asked the dispatcher to split the handover by changing where each load was collected. The returning crew offered two people for the move, so the freight could be checked before its next departure.",
        "By the end of the shift the service crew had its space back. The freight clerk kept the revised loading sketch for the next dispatcher when a similar conflict appeared.",
    ),
}


def colony_scene(evidence, creative, style):
    name = evidence["name"]
    facilities = [row for row in (evidence.get("facilities") or ()) if (row.get("amount") or 0) > 0]
    focused = [(row, role) for row in facilities for role in row.get("roles") or () if role in COLONY_PROBLEMS]
    seed = choice_key(evidence, (creative.get("theme"), style))
    governor = evidence.get("governor") or "The shift lead"
    if focused:
        facility, role = variant(seed, focused, salt="colony-installation")
        problem, decision, result = COLONY_PROBLEMS[role]
        crew = "a visiting crew" if evidence.get("populationMillions") == 0 else "the incoming shift"
        if not variant(seed, (True, False), salt="colony-work"):
            return [
                f"At {name}, {crew} reached {facility['name']} carrying a replacement case. "
                "The old part had been disconnected before anyone tried the new one. The new case had travelled from stores with its packing diagram, but one of the brackets drawn on the page had never been put in the case.",
                f"{governor} asked the person who had collected the kit to call the stores clerk directly. The outgoing worker could still refit the old part if the next operation needed the installation. The clerk offered to carry the correct bracket out in person so both workers could check it together.",
                "The old part went back in long enough for the waiting crew to finish its work. Before either worker left, they fitted the actual bracket against the drawing and signed the kit back with the missing piece marked in red.",
            ]
        return [f"At {name}, {crew} got an unexpected call from {facility['name']}. {problem}", f"{governor} {decision}", result]

    site = evidence.get("bodyName") or evidence.get("systemName")
    where = f"{name} ({site})" if site and site not in name else name
    if evidence.get("populationMillions") == 0:
        return [
            f"The visiting service crew brought one work kit to {where}. A booking error had paired a full maintenance visit "
            "with a short inspection window, and their only prepared spare would have stayed behind after the crew left.",
            f"{governor} asked the visiting crew to finish the inspection first. They could bring the kit back if the measurements "
            "called for it. One crew member stayed at the hatch to call the readings back to the ship as they were taken.",
            "The spare travelled home with them. The next crew received a list of measurements for this site rather than a generic "
            "work order, so they could spend their visit on the one place the readings had pointed to.",
        ]
    return variant(seed, (
        [
            f"At {where}, two arrivals turned up with the same booking slip. One had waited through an entire connecting shift "
            "with a case of equipment that needed a particular lifting point.",
            f"{governor} checked which arrival could unload by hand and cleared the equipment case through first. The other crew "
            "volunteered to move its hand cargo so both parties could make the last departure.",
            "The second crew elected to keep the shared transfer time for the next visit. They already knew who would be "
            "waiting on the other end, and they asked the dispatcher to give the new booking both names.",
        ],
        [
            f"A visiting technician checked in at {where} for a short inspection. The part they had brought with them was the "
            "right one to replace, but their notes listed the previous crew's measurement as a reading from the new part.",
            f"{governor} asked the technician and the outgoing watch to compare the two labels before the spare went into service. "
            "They repeated the reading with both people watching and confirmed that the spare could go back into stores.",
            "The next technician arrived to find two dated entries and an exact repeat test. The outgoing watch had agreed to "
            "answer questions directly, so nobody had to decide again which measurement the old note meant.",
        ],
    ), salt="colony-daily-work")


COMMANDER_WORK = {
    "naval": (
        "During a relief watch a junior officer noticed that a contact had drifted from the track on the handover sheet. The old watch had copied its last accepted position after a delayed update.",
        "ordered the incoming watch to request a second observation and asked the outgoing operator to stay at the console through the check. That meant explaining to the rest of the station why the relief was running late.",
        "The revised position reached the next watch as a report with a time and a witness. The officer who had first raised the discrepancy asked to carry that practice over to the rest of the handover.",
    ),
    "ground": (
        "A junior officer returned from a relief exercise with a crew listed as present that had never reached the rendezvous. The briefing sheet had given both crews the same arrival slot.",
        "called the missing crew before restarting the exercise and asked its leader to give the group a route and an independently checked arrival point. The crew that had already arrived volunteered the spare time to practice a clean handover.",
        "When the exercise resumed, the relief crews found each other without waiting for their instructor. The officer who had made the first count used the new handover method the next day.",
    ),
    "scientist": (
        "A colleague had pencilled a neat conclusion onto a run sheet only to find that the reference reading had come from an earlier test. It was already near the deadline for the next team to set up its work.",
        "put both readings on the same bench and invited the next team to witness a replacement test. The result was late, and the colleague who had spotted the bad reference helped draft the revised instructions.",
        "The incoming team caught the same error in a second work order the following morning. They called the colleague directly and waited for the fresh reference before committing another afternoon to the trial.",
    ),
    "administrator": (
        "Two staffing requests claimed the same qualified relief team because a previous departure and an amended start had been filed separately. One service could stay open an hour longer if someone answered for the delay.",
        "asked the requests' authors to speak to each other and gave them time to arrange a staggered start. The only permitted change was the one both services could guarantee to the people waiting for help.",
        "The relief team got a single handover, signed by both offices. The two coordinators used each other's names the next time they negotiated the same scarce cover.",
    ),
    "academy": (
        "A trainee reported that an assessment had been completed on equipment they had never actually used. A copied class roster gave every group the same training slot.",
        "split the students into two real sessions and asked the trainee to show exactly where the false result had entered the assessment. The other students spent longer waiting and saw their colleague explain why.",
        "The trainee was first to demonstrate the setup at the second session. The instructor saved their corrected roster as the basis for the next intake.",
    ),
    "other": (
        "A colleague brought in two versions of a work order with the same initials and different destinations. The outgoing team was about to send the second version onward as a correction.",
        "asked the colleague to keep both copies and ring the receiving team while they could still wait. Together they identified the version the receiving team was prepared to take and cancelled the other one.",
        "The next transmission named the person at each end. The colleague had started the shift afraid of stopping a handover, and ended it teaching the next team when to make that call.",
    ),
}

COMMANDER_SECOND_SHIFT = {
    "naval": (
        "A junior rating reached a training berth with a stiff coupling that should have been changed before the drill. Their relief arrived carrying a kit prepared for a different fitting.",
        "took their own station out of the drill and put the two ratings together on the coupling. They had to explain the delay on the same channel as the other crews, who were already waiting outside.",
        "The two ratings changed the exercise briefing before the next deck took over. The younger one, who had planned to let the relief discover the bad kit alone, stayed to demonstrate its replacement.",
    ),
    "ground": (
        "A relief crew wheeled its practice stretcher through the planned lane and discovered that a cart left by the previous exercise filled the last turn. The team behind them was already following the same route.",
        "took that crew off the lane before the second team reached it. The two crew leaders walked the detour together and put the waiting team in charge of testing the cleared direction.",
        "After the drill the first crew stayed to guide the next arrival through the turn. They could show the problem from the stretcher handles instead of describing it from a map.",
    ),
    "scientist": (
        "A visiting researcher left a probe running through a handover. The power indicator and the machine's progress reading disagreed, and the next user had an appointment they could no longer both keep.",
        "offered to give up the next reserved block and asked the two users to compare the live readout while the instrument was still running. The visitor could watch the failure reproduce before the equipment went off-line.",
        "The next user left with enough time for a shorter run. They also had a witnessed fault to share with the following team, which mattered more than the clean timetable everyone had planned.",
    ),
    "administrator": (
        "A service clerk was about to break up a short-term care intake across two locations when one carer arrived at the door. Their own cover had ended early, and the first group still had nobody to meet it.",
        "asked the receiving team which people it could see together. They borrowed one block of staff time from the second desk and went down with the carer to explain which appointments could still go ahead.",
        "By the end of the block, the two desks had agreed to share one reception slot for the next intake. The carer who had come to object offered to help test the arrangement.",
    ),
    "academy": (
        "A cadet found out during a teaching demonstration that the broken instrument on the bench was the spare intended for a second class. The first class wanted to finish quickly and send it on as it was.",
        "asked the first cadet to stop the demonstration at the point where the fault became visible. Half the class fetched the spare bench and half rehearsed how they would describe the failure to the people who would arrive next.",
        "The next class arrived to a working bench and a real problem to investigate. The cadet chose to stay and explain the fault in person, the way the instructor had explained the interruption to them.",
    ),
}


def commander_scene(evidence, preset):
    name = evidence["name"]
    posting = evidence.get("assignment") if evidence.get("assigned") is not False else None
    if posting and posting.casefold().startswith("unassigned"):
        posting = None
    previous = evidence.get("status") in ("retired", "deceased")
    site = (evidence.get("governorPosting") or {}).get("bodyName")
    branch = evidence.get("branch")
    theme = preset.get("reportTheme")
    if not posting or theme == "education-and-origins":
        school = evidence.get("education")
        world = evidence.get("graduationWorld")
        key = choice_key(evidence, theme)
        basis = (f"In a training exercise at {school}" if school else "During a training exercise")
        if world and (not school or world not in school):
            basis += f" on {world}"
        first = (
            "The class could get the right reading with the wrong setup because everyone was copying an earlier class's result.",
            "asked their partner to leave the readout uncovered while they moved the sensor. The two of them lost their next turn because they could now see the reading did not change at all.",
            "The tutor let them demonstrate the failure once the rest of the class had finished. The partner who had been embarrassed at the delay took the lead when it came to showing the others where to look.",
        )
        issue, judgement, outcome = variant(key, (first, COMMANDER_WORK["other"]), salt="commander-training")
        return [f"{basis}, {name} shared a station with another student. {issue}", f"{name} {judgement}", outcome]
    location = f" on {site}" if site and site.casefold() not in posting.casefold() else ""
    key = "academy" if "academy" in posting.casefold() or "commandant" in posting.casefold() else branch
    primary = COMMANDER_WORK.get(key, COMMANDER_WORK["other"])
    alternate = COMMANDER_SECOND_SHIFT.get(key)
    seed = choice_key(evidence, (posting, theme))
    issue, judgement, outcome = variant(seed, (primary, alternate), salt="commander-shift") if alternate else primary
    frame = f"Earlier in {name}'s service, " if previous else ""
    field = evidence.get("specialty") if theme == "specialist-practice" or branch == "scientist" else None
    focus = f" The work drew on {name}'s experience in {field}." if field else ""
    lead = "a" if previous else "A"
    return [f"{frame}{lead} handover at the posting listed as {posting}{location} was already running long.{focus} {issue}",
            f"{name} {judgement}", outcome]


SECTOR_PROBLEMS = (
    (
        "asked for a replacement service crew after a missed transport handover. The crew on the first booking had gone to the headquarters berth while its equipment waited at the receiving end.",
        "brought the two dispatchers onto the same call and gave them one clear handover. That meant freeing the next transport slot and telling a team that had already prepared for it exactly how long it would have to wait.",
        "The service crew left together with its equipment on the revised booking. At the next coordination call, both dispatchers read the departure instructions back to each other before either one cleared its dock.",
    ),
    (
        "had a delayed replacement part and asked the district office to carry it as priority freight. Another crew had already claimed the same outgoing slot with a full manifest.",
        "asked the receiving clerk to explain how long their site could manage and offered the rear hold on a later departure. The crew in the first slot agreed to meet the later transport, so the part would only need to change hands once.",
        "The receiving clerk made the handover just before going off shift. They rang the district office from the box, so the person who had held the booking open heard the delivery confirmed before packing up.",
    ),
    (
        "sent two incompatible shift schedules for an incoming inspection team. One assumed a single representative could meet the team through two separate handovers.",
        "asked the representative which meeting they most needed to attend and gave the other handover to a local aide. The two crews explained their access constraints together, rather than sending another pair of calendars to headquarters.",
        "The aide took the second call with the inspection team. That gave the local representative enough time to settle the first handover and left someone at the site who could answer the team's questions the following day.",
    ),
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
    caller = f"A coordinator at {destination}" if destination else "The coordinator of a local service crew"
    setback, action, result = variant(seed, SECTOR_PROBLEMS, salt="sector-case")
    roles = [row["label"] for row in evidence.get("roles") or () if row.get("label")]
    meeting = f" A regional call on {variant(seed, roles, salt='sector-role').lower()} was due to start." if roles else ""
    return [f"At {desk}, the shift had just changed.{meeting} {caller} {setback}",
            f"{governor} {action}", result]
