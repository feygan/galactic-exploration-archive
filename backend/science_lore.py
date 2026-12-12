"""Persistent fictional archaeology, keyed to the evidence released by Sync.

Only science_history edits the master. Reports and plates consume the small,
stage-limited records returned by body_science. Nothing in this module asks
Aurora for data or makes a discovery roll.
"""

from hashlib import sha256


def _pick(seed, label, options):
    digest = sha256(f"{seed}/{label}".encode("utf-8")).digest()
    return options[int.from_bytes(digest[:8], "big") % len(options)]


# Each line of enquiry starts with something that a team could see, even
# before the builders are known. Keep the first description fixed on site.
STUDIES = (
    ("Twelve low doorways open onto a single sill. A trough worn across it stops just short of the last door.",
     "Were goods passed from household to household? The last doorway has the best view along the sill.",
     "The joints narrow towards the unworn end. The sill might once have carried a moving load.",
     "One possibility is that the twelfth entrance was a late addition. If the work stopped here, what changed?"),
    ("The roof has fallen in long strips. On the underside of each strip someone cut a detailed plan of the floor below.",
     "The smallest rooms get the largest symbols. A visitor might have used them to find a particular occupant.",
     "Stitch the plans together and the same line runs off every edge. It may have continued into another building.",
     "One plan depicts a room the team cannot find. It could represent an extension still on the drawing board."),
    ("The paving dips into a shallow bowl. A seam runs through the middle, too regular to be a fracture.",
     "Teams on opposite rims can see one another while the centre stays out of sight. A contest is one possible use.",
     "Every slab has an identical lifting recess, even where the stones differ sharply in size.",
     "Only the lower half of the bowl has been resurfaced. A smaller gathering may have used it in its last years."),
    ("A line of narrow pedestals survives along the edge of a sunken court. Each carries a different pattern of empty sockets.",
     "Paired wear marks suggest frequent visits by two people at a time. The court may have been a place to settle accounts.",
     "A cast of one socket fits another pedestal when turned through half a circle. The fittings could have travelled.",
     "Nothing has snapped off inside the sockets. The occupants may have taken their fittings away intact."),
    ("Behind a collapsed arch the surveyors find a flight of steps descending sideways, each tread branching in two.",
     "The broad upper steps offer a view of both branches. A guide could have directed two queues at once.",
     "The two routes cover precisely the same distance. Was the journey itself being measured?",
     "Thin repairs on one route sit above much older repairs on the other. The traffic appears to have shifted."),
    ("Slender ribs fan out across a recessed wall. The spaces between them preserve flakes of several earlier finishes.",
     "There is a different pattern of wear in every bay. These might have been the pitches of individual traders.",
     "The ribs can be taken apart from either end. They seem designed to pack flat for a journey.",
     "The final finish cuts across three old divisions. Perhaps a dwindling group needed the space for another purpose."),
    ("The first intact floor bears hundreds of small circles. In the side light each resolves into a spiral cut from the centre out.",
     "The cuts vary in confidence. Could this have been a practice floor where novices worked beside experts?",
     "Adjacent spirals share a starting angle even at opposite ends of the floor. A common sight line could account for it.",
     "In one corner the spirals run over an old repair. People kept coming here long after the floor began to fail."),
    ("A narrow gallery has two parallel tracks down its length. The inner track still curves around an obstacle that has vanished.",
     "One track shows frequent stops beside the wall. Were people delivering something from room to room?",
     "The bend has the same radius as the surviving recesses at either end. A single travelling frame would fit all three.",
     "The empty space inside the bend may mark the first piece of the gallery to be dismantled."),
    ("Seven frames stand one inside another. From a single patch of polished paving all seven appear to be a single line.",
     "Only one observer fits on the worn patch. The others may have had to wait their turn to see the alignment.",
     "The surveyor can move one frame out of line by pressing on its base. The foundation seems deliberately flexible.",
     "Packing pieces at the feet of the frames suggest repeated attempts to keep the view intact as the ground shifted."),
    ("Under a bank of rubble, a partition survives almost to its original height. Shallow pockets cover both faces.",
     "The thinner pockets contain tiny apertures. They could have allowed a private exchange between strangers.",
     "The aperture edges carry the scars of small clamps. A removable fitting seems likely.",
     "A row of plugged pockets lies beneath a later layer of smaller ones. The practice may have fallen out of favour by degrees."),
)


PRESERVATION = (
    "A skin of dark dust has preserved the bevel on every cut.",
    "A diagonal fault has shifted one end of the site almost a metre.",
    "The excavators can follow a single repair in pale mortar from end to end.",
    "Along the outer edge an exposed foundation reveals a second, smaller layout beneath.",
    "A low bank of fragments around the perimeter seems to have sheltered the middle.",
    "One long scar across the ground cuts clean through the oldest masonry.",
    "The oldest surfaces survive only in the narrow gaps between later additions.",
    "The fallen masonry has kept the finest work intact.",
    "The surveyors picked out the boundaries by following a line of colour still bright under a thin crust.",
    "Along one edge the top layer has peeled back in a single sheet.",
)


def site_appearance(seed):
    shape = _pick(seed, "survey", STUDIES)[0]
    return f"{shape} {_pick(seed, 'preservation', PRESERVATION)}"


# An independent visual tradition, anatomy and social history give neighbouring
# sites a recognisable family resemblance without making them copies.
PALETTES = (
    "cobalt enamel and ivory ceramic", "pewter tiles with amber glass edges",
    "dark red stone and chalk-white inlays", "saffron lacquer over slate-grey ribs",
    "matte green metal and thin violet filigree", "black porcelain and pale gold leaf",
    "russet composite and silver mesh", "indigo glass in fluted copper frames",
    "smoke-grey crystal and rose-coloured fittings", "ochre plates with dark teal borders",
)
MARKS = (
    "three nested crescents", "an open triangle with a broken spine", "a comb of five short strokes",
    "two squares joined at one corner", "a seven-pointed star missing its centre",
    "a ladder of alternating dots", "a long loop around a pair of circles", "three staggered chevrons",
    "a spiral with a forked tail", "a diamond cut by a single undulating line",
)
BODIES = (
    "Pairs of grips at three heights suggest that the builders could use several limbs at once.",
    "Full-length portraits show a short body balanced between tall, jointed limbs. The smallest portraits have the longest legs.",
    "Two bands of lenses run round the heads on the oldest reliefs. A builder might have seen an entire room at a glance.",
    "The figures in family groups share a single long mantle. The anatomists have yet to decide where one individual ends.",
    "Most figures stand on a broad pad fringed with tiny feet. The track marks on the oldest floor casts are an excellent match.",
    "A familiar pose in the portraits has the two halves of a pleated crest drawn together. It may have been the polite way to listen.",
    "The sculptors took particular care over the fine rows of feelers under each chin. No two arrangements are quite alike.",
    "Most tools carry a three-lobed grip. The same outline appears at the tips of the builders' long, flexible forelimbs.",
)

# The six elements unfold together. The apparent ending is local evidence.
# A new dig can legitimately challenge its interpretation.
HISTORIES = (
    ("A dwelling passed to whoever agreed to make good its oldest outstanding repair. The ward kept the promises on public display.",
     "Craftspeople marked every replaceable part with the pattern of its successor. Even a broken piece could be used to order another.",
     "One household tablet carries 417 names in different hands. Beside the last is a promise to mend the hinge that woke the neighbours.",
     "The yards exported sets of gauges with a space left for the receiving town to add its own mark.",
     "In the last years of the Long Tenure, {name} proposed that an absent tenant should keep their place on the list. The vote was unanimous.",
     "The same words close a remarkable number of the lists. “Held in trust until our return.” They may mark a planned absence whose end is lost to us."),
    ("Neighbourhoods elected a keeper of time. Only the keeper could declare two late arrivals to have arrived together.",
     "The workshops specialised in clocks that could be taken apart, carried separately and reunited without losing a beat.",
     "An appeal records two siblings born in different districts. Each claimed to be the elder, and each produced a clock.",
     "Travelling timekeepers sold tables of corrections. A dirty mark on one table recurs in copies several generations apart.",
     "The Concord of Hours broke down when {name} found that a whole district had been observing a holiday a day early for years.",
     "Later timetables give each district its own column. Their final entries end months apart, suggesting a succession of departures."),
    ("The smallest households sent a single delegate to the council. The largest were obliged to send two who disagreed.",
     "Makers cast thin sheets that could reproduce a speaker's vibrations. Both sides of a debate would fit on one sheet.",
     "A few sheets preserve the sound of the audience. During a debate on public quiet, someone in the back row kept a perfect beat.",
     "The marks of rival foundries appear together on the sheets. Each apparently guaranteed that the other's copy was accurate.",
     "In the Open Session, {name} moved to let distant settlements cast votes without travelling. The proposal survived by a single vote.",
     "The last sessions contain a full roll call and almost no room noise. Public life may simply have moved out of the chamber."),
    ("Routes belonged to the people who travelled them. Each returning party could amend a public map in the presence of a witness.",
     "A relief map could be read by touch in complete darkness. Its ridges flexed to show a descent in the opposite direction.",
     "One short detour bears a child's signature. The new path takes in a fine view before rejoining the direct route.",
     "Map sellers carried blank borders on every sheet so that a traveller could bring back a little more of the world.",
     "During the Great Revision, the surveyor {name} left an old road on a new map, although its destination had changed names twice.",
     "Copies grow scarce as the route falls towards the edge of the charts. Through traffic may have shifted elsewhere, taking the town's livelihood with it."),
    ("Most public offices were held by lot. A citizen could refuse once by offering to teach the next holder a skill.",
     "Teaching pieces show how a complicated mechanism comes apart. Each piece also forms the key to the next one.",
     "One novice marked every part with a different colour. Successive instructors preserved even the stain where two colours ran together.",
     "Model sets turn up with deliberately missing pieces. Apprentices had to make their own before they could qualify to travel.",
     "In the Wandering School years, {name} took a class out on its first circuit. Each pupil had to return with a new way of doing an old job.",
     "Late registers list a growing number of teachers with no fixed address. The school may have outlived every building it used."),
    ("The granaries had no permanent overseer. Each neighbourhood took the keys in turn and published its count in verse.",
     "Storage vessels carried a thin skin that changed colour with the load inside. A porter could read an entire stack from a distance.",
     "A comic verse accuses a steward of eating the missing measure. In smaller characters the steward has supplied an excellent rhyme in reply.",
     "The same tare marks recur on vessels of very different designs. Merchants could evidently trade without unpacking the cargo.",
     "In the Lean Reckoning, {name} persuaded three wards to pool their reserves. At first the ledger still kept their shares separate.",
     "The last inventory fits on a single small tile. Everything was issued in travelling portions, down to the keeper's own ration."),
    ("The civil register gave every adult two names. A person could lend the second to a stranger who needed a local guarantor.",
     "Two thin seals laid together make a pattern quite invisible in either alone. A transaction required both parties to be present.",
     "A love letter carries a pair of seals. Read together, they promise to guarantee one another for life.",
     "The oldest seal houses kept drawers of patterns accepted in other districts. Several drawers contain more than one script.",
     "During the Season of Guests, {name} began lending a name to a succession of newcomers. Eventually the name itself became an address.",
     "The final register has more borrowers than sponsors. A place recorded as abandoned might have gone on under an entirely different name."),
    ("The right to perform a story passed down a family line. The ending belonged to the audience on the night.",
     "A portable theatre folded into a case barely wider than the performers' masks. The hinges were designed to count each opening.",
     "One mask has been patched from the inside a dozen times. Someone kept enlarging the eyeholes as the performer grew.",
     "Troupes hired scenery by weight. A tour account shows that the same mountain could be carried as six separate pieces.",
     "The earliest surviving version of the Last Circuit names {name} as both the youngest performer and the author of its oldest song.",
     "The tour stops mid-list, just before the company was due home. A second hand added a new ending on the back. It promises another season."),
)


def master_history(seed):
    """Create once for an identified civilisation. Never serialize this object as evidence."""
    name = _pick(seed, "name", ("Ket", "Iru", "Sovan", "Athel", "Ul", "Shev", "Vessa", "Har", "Tir", "Ish"))
    name += _pick(seed, "ending", ("ari", "el", "un", "esh", "in", "eth", "an", "oi", "au", "ir"))
    palette = _pick(seed, "finish", PALETTES)
    mark = _pick(seed, "mark", MARKS)
    history = _pick(seed, "tradition", HISTORIES)
    keys = ("culture", "technology", "custom", "industry", "history", "legacy")
    return {
        "motif": f"The builders favoured {palette}. Their masons signed the work with {mark}.",
        "physiology": _pick(seed, "anatomy", BODIES),
        **{key: text.format(name=name) for key, text in zip(keys, history)},
    }


def reveal_master(master, stage, site_count=1):
    """Rebuild an allow-listed projection instead of removing known secrets."""
    fields = []
    if stage in ("identified", "recovering", "completed"):
        fields.extend(("motif", "culture", "technology"))
        # A second site can put a domestic custom in context even when
        # neither team has recovered an installation.
        extra = 3 if stage != "identified" else max(0, site_count - 1)
        fields.extend(("custom", "physiology", "industry")[:extra])
    if stage == "completed":
        fields.extend(("history", "legacy"))
    return {key: master[key] for key in fields if isinstance(master.get(key), str)}


# A physical feature, an observation, hypotheses, a discriminating test and
# an *active-only* scene. The last item never enters the dormant record.
CONSTRUCTS = (
    ("Nine nested rings of black metal span a chamber forty metres across. Each ring rests on three fine ivory pivots.",
     "Fine grooves on the pivots chart the travel of every ring. Only the innermost has completed a full turn.",
     "The first drawing looks like a calendar. A second team thinks the rings held samples at precisely repeatable angles.",
     "Photograph the pivots from both sides to establish whether the grooves run with the rings or against them.",
     "All nine rings turned edge on to the observers. For a moment the forty-metre array cast a single narrow shadow."),
    ("A wall of hollow amber rods rises in shallow terraces to a height of thirty metres. Each bore ends in a split silver cup.",
     "The excavation model showed an apparent gap in the middle terrace. A second scan found a rod there as clear as the space around it.",
     "The rods could have sorted a signal by its pitch. The spare cups would also suit an instrument tuned by exchanging parts.",
     "Compare the resonances of the clear rod with those of its two amber neighbours.",
     "A sequence of pale lines climbed the terraces. Each reached the clear rod at the same instant, then took a different way back."),
    ("Two vaulted shells of fluted blue ceramic face one another over a gap of eleven metres. They have no visible floor.",
     "The team counted 811 flutes on one side and 810 on the other. They sent a new team to count again.",
     "The mismatch would put exactly one pair of flutes in line at a time. It might also be the result of a remarkably careful repair.",
     "Map the width of the gap at each pair of flutes, starting at the crown of the vaults.",
     "A slim bridge of light crossed the gap. It walked from flute to flute, pausing at the extra one."),
    ("A broad hexagonal plate of tarnished copper floats a handspan above a cut stone plinth. Its lower face carries a delicate relief.",
     "A camera slid beneath the rim found the relief repeated in reverse on the base, down to a scratch across one corner.",
     "The matching faces look like a stamp and its impression. The scratch makes a copying instrument another possibility.",
     "Track the displaced corner against a reference point fixed beyond the edge of the plinth.",
     "The copper plate rose high enough for the team to see both faces together. A new ridge worked its way across the gap."),
    ("Hundreds of white ceramic sails stand on hair-thin spindles in a sunken oval seventy metres long.",
     "The team set a survey marker beside a cracked sail. In every subsequent image the crack pointed straight at the marker.",
     "An array built to register movement might look like this, although a simple change in viewing angle could account for the crack.",
     "Move the marker out of sight and compare simultaneous views from opposite ends of the oval.",
     "The sails turned in a widening circle around the marker. The cracked sail was the last to move."),
    ("A red glass filament winds between two rows of squat grey arches. The entire run would cover nearly a kilometre if laid straight.",
     "The team found a tiny gap at each crossing. The ends are polished to the same curve as the opposite arch.",
     "The gaps might once have held shutters, or the empty spaces themselves may have been part of the instrument.",
     "Compare the polished faces at the two most distant crossings under identical side lighting.",
     "Points of light raced along the filament and came to rest in the gaps. The glass itself went dark."),
    ("A sphere of overlapping graphite scales sits in a cradle of twelve white struts. A spiral of clear windows runs from pole to pole.",
     "In photographs taken through successive windows, a single internal stair appears to branch into several that never meet.",
     "The stair could be an optical effect. A smaller group still favours a folded interior reached through the cradle.",
     "Compare the apparent depth of a single tread from three neighbouring windows.",
     "The scales lifted in sequence. Through the open shell the surveyors could finally follow the stair all the way round to its beginning."),
    ("A bundle of violet columns hangs from the roof of a square vault. Their polished tips end just above a grid of shallow wells.",
     "The grid seemed to be missing a well. A thin cover, almost invisible at floor level, concealed the last one.",
     "A bank of comparators would need a protected reference. The covered well could equally be a store for a missing component.",
     "Use a paired reading over the covered well and an open one before disturbing the cover.",
     "The columns descended together. One stopped early, directly above the hidden well. A map of the other wells appeared across its tip."),
)


def construct_identity(seed):
    form, detail, interpretation, test, _ = _pick(seed, "structure", CONSTRUCTS)
    call = _pick(seed, "expedition", ("Oriel", "Vesper", "Lark", "Sextant", "Perihelion", "Petrel", "Lucent", "Sable"))
    number = _pick(seed, "station", range(1, 1000))
    edge = _pick(seed, "perimeter", (
        "A low rail of gold wire marks the perimeter.",
        "A shallow trench lined with glass tiles encloses the structure.",
        "A pair of striped monoliths flank the approach.",
        "It stands inside a delicate cage of bright vanes.",
        "A band of scarlet runs round the base of the enclosure.",
        "Thin bands of silver thread hang like curtains across the approach.",
        "An intricate mosaic of dark blue mirrors surrounds the base.",
        "A line of pearly studs leads out towards a tiny observation alcove.",
    ))
    return {"designation": f"{call} {number:03}", "form": f"{form} {edge}", "detail": detail,
            "interpretation": interpretation, "test": test}


FIELD_FINDS = (
    ("Surveyor's rubbing", "When the two halves were laid together the broken line curved into the outline of a small, spread fan."),
    ("Object in situ", "A polished bead is still trapped in its own mould. The casting broke when someone tried to ease it free."),
    ("Field notebook", "The junior surveyor asked to plot the things we had discarded as packing. They form the best-preserved circle on the plan."),
    ("Scale drawing", "A second set of marks, too small to see without magnification, repeats every fifth mark of the larger scale."),
)
TEXTS = (
    ("Transit notice", "“Passengers carrying festival scenery must book the full width of the platform.”"),
    ("School exercise", "“Draw the road from home. Exchange your work with a neighbour. Find your way back.”"),
    ("Personal correspondence", "“You asked me what the view was like here. I enclose the key. I want to see your face when you open the door.”"),
    ("Public complaint", "“We have waited through three meetings for a decision on the bench. Most of us have had to stand.”"),
    ("Ceremonial inscription", "“Count those who have come. Leave one space between each, for the company they keep in memory.”"),
    ("Market advertisement", "“A new set of weights for your old ones. Bring your own witness. We have lost ours.”"),
    ("Astronomer's marginal note", "“The wandering light has been exactly where the apprentice predicted on every occasion. I owe the apprentice an apology.”"),
    ("Household inventory", "“One set of travelling cups. One lid. One cup, entirely beyond repair, to be kept with the rest.”"),
    ("Festival programme", "“The race will start at the long shadow. Last year's winner is reminded to return the starting bell.”"),
    ("Apprentice's receipt", "“Received in good order one box of tools. For the first time the box bears my name.”"),
)
FAREWELLS = (
    ("Dispatcher's last entry", "“We have taken the seats out of the waiting room. There is room now for everyone.”"),
    ("Unsent reply", "“Of course I remember the way home. What I cannot remember is which of us suggested leaving.”"),
    ("Packing instruction", "“Please keep the two halves of the town plan on separate transports. Either will tell you how to draw the other.”"),
    ("Household message", "“If you get there before us, take the corner by the window. We have kept yours here.”"),
)
EXCAVATION_FINDS = (
    ("Expedition log", "“The faint marks in the first photograph are our own footprints. The bright ones underneath them are still unexplained.”"),
    ("Survey plate", "The corner of the plate shows a small discarded shim. It carries the same finely worked finish as the huge structure beside it."),
    ("Recorder's note", "“We spent half a shift looking for an echo. There is a second set of marks under the first, offset by the width of a hair.”"),
    ("Field sketch", "A pencil drawing shows a cable disappearing under a ledge. A later hand has drawn a question mark where its shadow ought to be."),
)
ACTIVATION_FINDS = (
    ("Observer's log", "“The record starts a few seconds late. I was busy pointing. So, it turns out, was everyone else.”"),
    ("Instrument log", "The first half of the chart is a straight line. The first person to see the line break signed the margin in large, unsteady letters."),
    ("Witness account", "“We each drew what we had seen before anyone spoke. All six sketches picked out the same moment.”"),
)


def fragment_stage(item, kind):
    """Infer the original pool for finds written before their stage was saved."""
    pair = (item["title"], item["text"])
    if kind == "construct":
        return "active" if pair in ACTIVATION_FINDS else "dormant"
    if pair in FAREWELLS:
        return "completed"
    return "identified" if pair in TEXTS else "discovered"


def fragment(seed, kind, stage, seen=()):
    """Write a find from a successful draw, or replace an existing find."""
    if kind == "construct":
        pool = ACTIVATION_FINDS if stage == "active" else EXCAVATION_FINDS
    elif stage == "completed":
        pool = FAREWELLS
    elif stage in ("identified", "recovering"):
        pool = TEXTS
    else:
        pool = FIELD_FINDS  # No deciphered records at an unidentified site.
    unused = [pair for pair in pool if pair[1] not in seen]
    if unused:
        title, text = _pick(seed, "find", unused)
    else:
        # A large settlement can outlast the short texts. The accession
        # number is local to the collection, independent of Aurora IDs.
        material = _pick(seed, "material", ("ceramic", "silver", "stone", "crystal", "glass", "metal"))
        shape = _pick(seed, "shape", ("disc", "ring", "clasp", "pendant", "seal", "weight", "buckle", "tile"))
        sign = _pick(seed, "sign", ("a chipped edge polished smooth by use", "a tiny image of a familiar skyline",
                                    "a repair more elaborate than the piece itself", "a row of marks too fine to read unaided",
                                    "a second, much older pattern under the first"))
        title = "Small finds register"
        number = len(seen) + 1
        text = f"Item {number}. A {material} {shape} with {sign}."
        while text in seen:
            number += 1
            text = f"Item {number}. A {material} {shape} with {sign}."
    return {"title": title, "text": text}


def _lore(*parts):
    text = " ".join(part for part in parts if part)
    return "Archive lore · " + text if text else ""


def _fragments(site):
    for item in site.get("fragments", ()):
        when = f" · {item['date']}" if item.get("date") else ""
        yield f"Recovered fragment · {item['title']}{when} · Archive lore\n{item['text']}"


def _ruin_notes(site):
    appearance = site.get("appearance", "")
    # The saved appearance, not the seed or the current size of the catalogue,
    # determines the matching hypotheses in subsequent editions.
    daily, reach, decline = next((s[1:] for s in STUDIES if appearance.startswith(s[0])), ("", "", ""))
    others = site.get("relatedSites", [])
    stage = site.get("knowledgeStage", site["stage"])
    lore = reveal_master(site.get("lore", {}), stage, len(others) + 1) if site.get("civilisation") else {}
    # Field hypotheses can change. Keep them distinct from the wider history
    # that other excavations can illuminate, even on a resurvey of this body.
    def with_history(question, heading, *keys):
        account = " ".join(lore[key] for key in keys if lore.get(key))
        if not account:
            return _lore(question)
        history = f"{site['civilisation']} · {heading}\n{account}"
        return _lore(question + "\n" + history) if question else _lore(history)

    connection = ""
    if others and lore:
        associated = ", ".join(others[:3])
        connection = f"Compare the maker's mark with the examples from {associated}. A shared design could have travelled with people or with goods."
    return {
        "Site Survey": [_lore(appearance, lore.get("motif"))],
        "Government and Daily Life": [
            with_history(daily, "Life in the settlement", "culture", "custom"),
            *([_lore(lore["physiology"])] if lore.get("physiology") else []),
            *_fragments(site),
        ],
        "Technology and Wider Reach": [
            with_history(reach, "The workshops", "technology", "industry"),
            *([_lore(connection)] if connection else []),
        ],
        "Decline and Disappearance": [
            with_history(decline, "Late records", "history", "legacy"),
        ],
    }


def _activation(lore):
    return next((s[4] for s in CONSTRUCTS if lore["form"].startswith(s[0])), "")


def _research(construct):
    """Interpret the *revealed* benefit. Never derive a field from form or type."""
    field = construct.get("researchField") or construct.get("research")
    if not field:
        return "The team has an activation record to work from. Which laboratory can make use of it remains an open question."
    themes = (
        (("power", "propulsion"),
         "A test mass on the station balance seemed briefly lighter with every cycle. The propulsion group can now compare its models against a repeatable change in apparent inertia."),
        (("construction", "production", "industrial"),
         "The survey images show a hairline crack closing layer by layer. The fabrication team has an entire sequence to study where it once had only a finished joint."),
        (("biolog", "genetic"),
         "A pattern divided and rejoined, preserving a tiny irregularity each time. The group studying inheritance can follow the copying error across an entire series."),
        (("sensor", "electronic", "communication"),
         "A second, much fainter pulse lay inside the first. Knowing when it would return let the observatory recover a whole family of signals it had filed as noise."),
        (("logistics", "ground", "transport"),
         "The lines on the recorder formed a moving queue. Every interruption sent the queue by a different route, giving planners a set of diversions they could replay at leisure."),
        (("defen", "material", "energy"),
         "A single point on the model took the load first. The pattern that spread from it gave the materials group a record of how the load passed from one layer to the next."),
        (("space", "orbital"),
         "The returning pattern lined up with a second copy taken from orbit. The observers now have a common reference for measurements made at very different distances."),
    )
    result = next((text for terms, text in themes if any(term in field.casefold() for term in terms)),
                  "A long series of tiny variations repeated in exactly the same order. Teams can now try competing models against the same sequence instead of waiting for another observation.")
    return f"The {field} researchers compared the first recording with the next. {result}"


def construct_response(site):
    """The register can show the same event as the published dossier."""
    if site["stage"] != "active" or not site.get("lore"):
        return ""
    return f"{_activation(site['lore'])} {_research(site)}".strip()


def _construct_notes(site, construct, observations):
    lore = site.get("lore")
    if not lore:
        return {"3. Excavation Notes": list(_fragments(site))}
    active = site["stage"] == "active" and (
        construct.get("active") is True or construct.get("active") is None and construct.get("status") == "active"
    )
    terrain = observations.get("dominantTerrain")
    setting = f" in the mapped {terrain} region" if terrain else ""
    first = f"The party on {site['bodyName']} marked its first observation point{setting} as {lore['designation']}."
    if active:
        result = _research(construct)
    else:
        result = _pick(lore["designation"], "baseline", (
            "The team sealed its predictions in separate envelopes. They will open them together when there is a response to compare.",
            "One blank page faces the first tracing in the expedition book. The observers have left it for the first measurable response.",
            "A wager over the purpose of the structure remains unsettled. The only entry in the laboratory ledger is the price of two dinners.",
        ))
    return {
        "1. Site Summary": [_lore(first)],
        "2. Construct Description": [_lore(lore["form"])],
        "3. Excavation Notes": [_lore(lore["detail"]), *_fragments(site)],
        "4. Interpretation": [_lore(lore["interpretation"], _activation(lore) if active else "")],
        "5. Research Dividend": [_lore(result)],
        "6. Recommendation": [_lore(lore["test"])],
    }


def _append_notes(section, notes):
    """Insert new material at the foot of each existing subsection."""
    paragraphs = []
    pending = []
    for text in section["paragraphs"]:
        if text in notes:
            paragraphs.extend(pending)
            pending = [line for line in notes[text] if line]
        paragraphs.append(text)
    section["paragraphs"] = paragraphs + pending


def enrich_science_sections(sections, science_context, observations):
    """Enrich only sections already approved for this body and this survey."""
    if not science_context:
        return
    ruins = science_context.get("ruins", [])
    constructs = {s["constructId"]: s for s in science_context.get("constructs", []) if s.get("present")}
    visible = {c.get("constructId"): c for c in observations.get("constructs", [])}
    for section in sections:
        if section.get("kind") == "archaeology" and ruins:
            site = ruins[0]
            if site.get("present") or observations.get("recoveryCompleted"):
                _append_notes(section, _ruin_notes(site))
        elif section.get("kind") == "construct":
            key = section.get("constructId")
            if key in constructs and key in visible:
                _append_notes(section, _construct_notes(constructs[key], visible[key], observations))


def art_direction(science_context, kind=None, construct_id=None):
    """Return only visual details unlocked by the time of this edition."""
    if not science_context:
        return ""
    details = []
    if kind in (None, "ruins", "archaeology"):
        for site in science_context.get("ruins", []):
            if not site.get("present") and site.get("stage") != "completed":
                continue
            if site.get("appearance"):
                if site["stage"] == "completed":
                    details.append("Reconstruct the site as it appeared before recovery.")
                details.append(site["appearance"])
            if site.get("civilisation") and site["stage"] != "discovered":
                details.append(site.get("lore", {}).get("motif", ""))
    if kind in (None, "construct", "xenotechnology"):
        for site in science_context.get("constructs", []):
            if not site.get("present") or (construct_id is not None and site["constructId"] != construct_id):
                continue
            lore = site.get("lore")
            if not lore:
                continue
            details.append(lore["form"])
            if site["stage"] == "active":
                details.append(_activation(lore))
            else:
                details.append("Show the undisturbed structure under survey lighting. Leave its purpose unresolved.")
    return " ".join(part for part in details if part)
