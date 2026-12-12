"""A persistent, fictional natural history for a single survey baseline.

Build one connected community, from a source of energy through consumers
and recyclers. A name, shape, scale and feeding relationship travel together
in the saved report, including when the report is opened without a model.
"""

from math import log10


STAGES = (
    "Single-celled pioneers", "Microbial communities", "Early multicellular life",
    "Complex multicellular life", "Established food webs", "Large animal life",
    "Social and problem-solving animals",
)

# Each setting pairs a visible habitat with a possible evolutionary pressure.
# The water routes also serve under-ice environments with their own energy source.
SETTINGS = {
    "ocean": (
        ("the lee of submerged ridges", "Repeated surges tore the first colonies loose. Their descendants can reattach from either end."),
        ("a belt of drifting surface rafts", "Once the rafts began to overlap, their shaded undersides gave a second community somewhere to live."),
        ("the edges of deep upwellings", "Rich currents rising through poor water would have rewarded anything able to track a moving boundary."),
    ),
    "wetland": (
        ("shallow channels between reed-like stands", "A channel can change course in a single flood. Tough packets of young survive the crossing in the mud."),
        ("the flooded hollows of a broad delta", "The oldest growth lies beneath successive layers of silt. Every buried generation seems to have left a route back to the surface."),
    ),
    "woodland": (
        ("clearings along a forested escarpment", "The collapse of old growth opens narrow lanes of light. A whole generation can mature before those lanes close again."),
        ("the junctions of a layered canopy", "Successive generations grew outwards to intercept falling nutrients. In the oldest stands, little reaches the ground."),
    ),
    "land": (
        ("the sheltered sides of low ridges", "Colonies that grew across the wind caught drifting grains. The ridges they built eventually changed the local wind itself."),
        ("a chain of sheltered valley floors", "Long periods of isolation gave each valley a slightly different strain. Where two valleys meet, both patterns persist side by side."),
        ("the margins of retreating pools", "Early growth tracked the receding edge. A succession of narrow bands now marks the limits of past wet seasons."),
    ),
    "under ice": (
        ("a proposed brine channel beneath the ice", "As the roof froze downwards it concentrated salts in a few passages. The community now follows the migrating brine."),
        ("a possible cavity between ice and warm rock", "Long intervals between pulses of heat favoured lineages that seal their tissues and resume growth at the next thaw."),
    ),
    "pockets": (
        ("sealed reservoirs beneath a mineral cap", "Neighbouring reservoirs may have evolved in isolation until a fracture joined them. Two distinct growth patterns meet along the seam."),
        ("the inner walls of pressurised fissures", "The first colonies could only spread along cracks. Their descendants leave a shell that holds the passage open as the rock shifts."),
        ("a buried network of solvent films", "Each pulse of fluid advances the living edge by a few grains. Older deposits shelter the next wave of growth."),
    ),
    "Methane": (
        ("the shallows of a hypothetical hydrocarbon lake", "Slow waves fold a skin of organic material in on itself. Lineages that could live inside the folds survived the loss of each outer layer."),
        ("channels beneath a floating hydrocarbon crust", "When the crust split, drifting pieces carried whole communities across the basin. Distinct colonies now share the same pattern of branching scars."),
        ("a sheltered network of liquid hydrocarbon seeps", "Feeding grounds shift with each seep. The earliest migrants may have travelled by clinging to the fragments of their own nursery."),
    ),
    "Ammonia": (
        ("the stepped edges of an ammonia basin", "Each retreat of the solvent leaves a terrace of dormant growth. The oldest terraces still respond when the fluid returns."),
        ("the shaded side of pale mineral spires", "A brief warming once isolated the shaded colonies. Their descendants fold their soft tissues behind a translucent shield as temperatures rise."),
        ("the banks of a proposed ammonia stream", "The first colonies survived changes in flow by storing solvent in sealed chambers. Empty chambers now shelter the next generation."),
    ),
    "Sulphur dioxide": (
        ("dry ledges above a field of gas vents", "The oldest shells diverted the rising gas sideways. A fresh fringe of growth developed along the new route, leaving a staircase of abandoned shells."),
        ("a lattice of mineral seams in a dry basin", "The early colonies grew along individual seams. Where two crossed, the exchange of nutrients gave rise to larger, interlocking structures."),
        ("the sheltered hollows of a sulphurous plain", "Successive layers of mineral armour trapped fine dust. The accumulated beds now support growth well beyond the original outcrops."),
    ),
}

# The energy pathway and the producer's form must make sense even on a dark
# moon or below a permanent roof of ice. No producer requires sunlight there.
RESOURCES = {
    "Oxygen": ("mineral spring deposits", "the boundary between oxygenated fluid and reduced minerals"),
    "Anoxic water": ("dissolved minerals in oxygen-poor brine", "chemical differences between fresh seep fluid and spent brine"),
    "Methane": ("the exchange of hydrogen and carbon compounds", "fresh organic particles entering the hydrocarbon layer"),
    "Ammonia": ("a gradient of dissolved nitrogen compounds", "the exchange of salts across an ammonia-rich film"),
    "Sulphur dioxide": ("sulphur compounds rising through porous stone", "chemical contrasts across layers of sulphur-rich minerals"),
}

# A shared adaptation makes related forms recognisable across artwork, as well
# as giving a field party something specific to look for on its return.
ADAPTATIONS = {
    "Oxygen": (
        "Fine branching channels carry oxygen straight through its tissues. When activity rises, each branch darkens in turn.",
        "It stores oxygen in dark nodules that fade to silver as the supply runs low.",
        "Ridges in its outer skin open into tiny fans to increase the area available for gas exchange.",
    ),
    "Anoxic water": (
        "It houses a second, much smaller organism inside its skin. The partnership lets it extract energy from oxygen-poor fluid.",
        "A row of heat-sensitive pits guides it towards fresh mineral seepage even in total darkness.",
        "Parallel bands in its translucent shell mark each change in the salinity of the surrounding brine.",
    ),
    "Methane": (
        "The waxy outer shell stays flexible in the cold. A single beat of its feeding fringes can take an hour.",
        "Tiny bubbles trapped under its skin scatter light in coppery bands. The spacing changes as the hydrocarbon fluid cools.",
        "A slow pulse travels the length of its body, flushing spent hydrocarbons through pores at the far end.",
    ),
    "Ammonia": (
        "Its transparent armour traps a film of ammonia close to the skin. When the film thins, the armour turns milky white.",
        "When the temperature rises, it draws its soft tissues into a nest of overlapping crystal plates.",
        "One side of its shell carries pale vanes that close over the solvent reservoir at the first sign of warming.",
    ),
    "Sulphur dioxide": (
        "It sheds its outer mineral plates one at a time. Each carries a fine imprint of the gas channels underneath.",
        "Porous fans concentrate sulphur dioxide in folds under a metallic skin. They close in sequence when the gas supply falls.",
        "Nodules of bright yellow sulphur grow beneath a dark shell and slowly wear through it as the animal ages.",
    ),
}

# Common name, visible structure and movement or distinctive behaviour.
FORMS = {
    "microbe": (
        ("wheel", "a ring of linked cells with one dark gap", "turns the gap towards a fresh supply of nutrients"),
        ("spindle", "a tapered cell enclosing a tight spiral", "unwinds its core before division"),
        ("lens", "a clear disc with a fringe of beating hairs", "spins free when the local chemistry changes"),
        ("chain", "a string of cells joined by flexible collars", "breaks into short, independently growing lengths"),
        ("lantern", "a capsule with two luminous poles", "flashes in sequence with its neighbours"),
    ),
    "aquatic producer": (
        ("sail", "a rippled membrane held open by inflated ribs", "folds flat under a passing current"),
        ("harp", "a fan of long filaments under tension", "releases its young when all the filaments vibrate together"),
        ("lace", "a floating net of hollow tubes", "closes around drifting grains one mesh at a time"),
        ("column", "a stack of translucent cups", "buds new cups in the direction of the strongest flow"),
    ),
    "land producer": (
        ("spire", "a column of overlapping shields", "turns a fresh face outwards when the outer plates wear away"),
        ("bell", "a cluster of hollow cones on a common base", "sheds a cloud of spores when the cones resonate"),
        ("comb", "a bank of thin parallel vanes", "aligns every vane with the prevailing flow"),
        ("mantle", "a broad sheet raised on jointed supports", "draws its edges inwards during periods of stress"),
    ),
    "aquatic animal": (
        ("kite", "a flat body with two undulating wings", "folds into a narrow dart to accelerate"),
        ("drifter", "a buoyant chamber trailing a curtain of feelers", "changes depth by compressing its chamber"),
        ("paddleback", "a ribbon edged with paired fins", "sends a travelling wave from head to tail"),
        ("jet", "a hollow spindle with a ring of eyes", "expels a pulse of fluid to reverse direction"),
        ("rake", "a row of hinged blades below a translucent float", "steers by angling the outer blades"),
    ),
    "land animal": (
        ("strider", "a low body slung between six articulated legs", "passes its weight from side to side without lifting its middle feet"),
        ("roller", "a muscular loop enclosing a cluster of sensory pits", "uncoils to cross broken ground"),
        ("crawler", "a train of overlapping plates on countless tiny feet", "reverses its gait in a ripple of moving armour"),
        ("fanfoot", "a barrel-shaped body on three spreading pads", "tests the ground with each pad before committing its weight"),
        ("sickle", "a curved shell balanced over a single muscular foot", "pivots on its tip to change direction"),
    ),
    "flyer": (
        ("glider", "a pair of pleated wings around a rigid keel", "rides rising air with its wings locked open"),
        ("aerostat", "a thin bladder with a trailing sensory ribbon", "vents a little gas to descend"),
    ),
    "recycler": (
        ("stitch", "fine threads that bridge separate fragments", "pulls the fragments into a compact bundle"),
        ("bead", "a row of sacs along a branching strand", "swells as each sac fills with dissolved matter"),
        ("burr", "a ball of hooked fibres with a porous centre", "splits when the fibres become overloaded"),
    ),
}

COLOURS = ("Amber", "Ivory", "Cobalt", "Jade", "Ochre", "Copper", "Indigo", "Rust", "Silver", "Violet",
           "Opal", "Scarlet", "Slate", "Pearl", "Golden", "Rose", "Umber", "Azure", "Saffron", "Crimson")


def _setting(niche, o, rng):
    if niche.setting != "surface":
        return niche.setting
    if niche.chemistry not in ("Oxygen", "Anoxic water"):
        return niche.chemistry
    terrain = (o.get("dominantTerrain") or "").casefold()
    if niche.chemistry == "Anoxic water" or (o.get("hydrospherePercent") or 0) >= 95 or terrain == "ocean":
        return "ocean"
    if any(s in terrain for s in ("forest", "taiga", "jungle")):
        return "woodland"
    if terrain in ("swamp", "archipelago"):
        return "wetland"
    return rng.choice(("land", "ocean")) if (o.get("hydrospherePercent") or 0) > 50 else "land"


def _stage(niche, o, rng):
    age = o.get("systemAgeGyr")
    limit = niche.limit
    if age is not None:
        limit = min(limit, 2 if age < 0.5 else 4 if age < 1.5 else 6 if age < 3 else 7)
    if (o.get("bodyType") or "").casefold() in ("asteroid", "comet"):
        limit = min(limit, 2)
    # Mature, well-supported communities should be commonplace on good worlds.
    weights = (4, 8, 12, 19, 25, 26, 6)
    return rng.choices(range(1, limit + 1), weights=weights[:limit])[0]


def _scale(rng, low, high):
    """Sample across orders of magnitude, then use field-guide units."""
    metres = 10 ** rng.uniform(log10(low), log10(high))
    for unit, factor in (("m", 1), ("cm", 100), ("mm", 1000), ("micrometres", 1_000_000)):
        value = metres * factor
        if value >= 1 or factor == 1_000_000:
            return f"{value:.2g} {unit}" if value < 10 else f"{value:.0f} {unit}"


def build_biosphere(niche, o, rng):
    stage = _stage(niche, o, rng)
    setting = _setting(niche, o, rng)
    habitat, history = rng.choice(SETTINGS[setting])
    aquatic = setting in ("ocean", "under ice", "Methane")
    medium = "aquatic" if aquatic else "land"
    light = o.get("stellarFluxEarth")
    resource = rng.choice(RESOURCES[niche.chemistry])
    if niche.setting == "surface" and light and light >= 0.05 and rng.random() < 0.6:
        resource = rng.choice(("filtered starlight", "light scattered across its outer skin"))
    gravity = max(0.25, o.get("gravityEarth") or 1)
    adult_limit = (0, 0.00002, 0.00015, 0.008, 0.6, 5, 45, 26)[stage]
    if setting == "pockets":
        adult_limit = min(adult_limit, 0.005)
    if stage >= 5:
        adult_limit *= 2.5 if aquatic else min(2, 1 / gravity)
    organisms = []
    colours = rng.sample(COLOURS, 8)
    shapes = {key: list(forms) for key, forms in FORMS.items()}

    def record(role, form, low, high, activity):
        options = shapes[form]
        name, shape, action = options.pop(rng.randrange(len(options)))
        name = colours.pop() + " " + name
        size = _scale(rng, low, high)
        organism = {"name": name, "role": role, "size": size, "appearance": shape,
                    "behaviour": f"It {action}. {activity}"}
        organisms.append(organism)
        return name

    tiny = stage <= 2
    producer = record("Producer", "microbe" if tiny else medium + " producer",
                      adult_limit * 0.05, adult_limit, f"Its growth depends on {resource}.")
    if stage > 1:
        animal = "microbe" if tiny else medium + " animal"
        grazer = record("Grazer", animal, adult_limit * 0.02, adult_limit * 0.45, rng.choice((
            f"It strips the growing edge of the {producer}, leaving a distinctive scalloped border.",
            f"It feeds on the {producer} and carries away live fragments that can establish a new colony.",
            f"It returns to the same {producer} repeatedly, taking only the tender new growth.",
        )))
        if stage >= 4:
            flying = not aquatic and niche.setting == "surface" and o["atmospherePressureAtm"] >= 0.5 and gravity <= 1.4
            hunter = record("Predator", "flyer" if flying and rng.random() < 0.35 else animal,
                            adult_limit * 0.12, adult_limit * 0.7, rng.choice((
                f"It follows the chemical trail of the {grazer} and strikes as its prey stops to feed.",
                f"It waits beside the {producer} until it can feel the vibrations of an approaching {grazer}.",
                f"It imitates the chemical signature of a damaged {producer} to lure the {grazer} within reach.",
            )))
        if stage >= 5:
            if rng.random() < 0.5:
                record("Symbiont", "microbe", 0.000001, 0.00008,
                       f"It takes shelter on the {grazer} and digests fibres its host would otherwise discard.")
            else:
                record("Parasite", "microbe", 0.000001, 0.00008,
                       f"It passes from the {grazer} to the {hunter} during a kill, completing its life cycle.")
            record("Scavenger", animal, adult_limit * 0.01, adult_limit * 0.24,
                   f"It arrives after the {hunter} departs and prises loose the remaining scraps.")
        if stage >= 6:
            if rng.random() < 0.5:
                role = "Apex predator"
                diet = f"It hunts the {hunter}, cutting off the path back to its feeding grounds."
            else:
                role = "Colonial grazer"
                diet = f"Thousands of linked individuals feed as one, clearing broad tracks through the {producer}."
            if stage == 7:
                diet += rng.choice((
                    " Young groups copy a route demonstrated just once, a possible sign of learned behaviour.",
                    " Different groups pass on distinct patterns of warning signals. Cross-fostering could distinguish learning from inheritance.",
                    " Repeated use of loose mineral splinters to free trapped food suggests tool use. A controlled trial could rule out chance.",
                ))
            record(role, animal, adult_limit * 0.45, adult_limit, diet)
        record("Decomposer", "recycler", 0.000002, min(adult_limit, 0.2),
               f"It breaks down dead tissue and returns nutrients to the {producer}.")
    if stage >= 3:
        # Highlight the animal nearest the top of this particular food web.
        focal = next(item for item in reversed(organisms)
                     if item["role"] in ("Grazer", "Predator", "Apex predator", "Colonial grazer"))
        focal["behaviour"] += " " + rng.choice(ADAPTATIONS[niche.chemistry])
    else:
        focal = organisms[0]
    if stage == 1:
        history = f"Successive layers of spent cells could mark the first expansion of the {producer}. The living band follows the freshest supply of nutrients."
    elif stage == 2:
        history = f"Isolated patches of the {producer} may once have exhausted their own food supply. Recycling within the community now sustains several generations in the same patch."
    if niche.setting == "pockets":
        history += " This interpretation depends on a trapped solvent below the surface. Its presence still needs testing."
    profile = {
        "chemistry": niche.chemistry, "complexity": STAGES[stage - 1],
        "habitat": habitat, "naturalHistory": history, "organisms": organisms,
    }
    chemistry = niche.chemistry.lower()
    summary = (
        f"The reconstruction places {profile['complexity'].lower()} here, with a metabolism based on {chemistry}. "
        f"The best place to look for the {focal['name']} would be {habitat}. "
        f"It measures {focal['size']} and has {focal['appearance']}."
    )
    return profile, summary


def biosphere_paragraphs(baseline):
    """Render the saved community only. Earlier and imported reports may lack it."""
    ecology = baseline.get("ecologicalBaseline")
    profile = ecology.get("biosphere") if isinstance(ecology, dict) else None
    if baseline.get("nativeStatus") != "native-life" or not isinstance(profile, dict):
        return []
    history = profile.get("naturalHistory")
    result = [history] if isinstance(history, str) and history else []
    organisms = profile.get("organisms")
    if isinstance(organisms, list):
        for item in organisms[:8]:
            if isinstance(item, dict) and all(isinstance(item.get(k), str) for k in
                                              ("name", "role", "size", "appearance", "behaviour")):
                result.append(f"{item['name']} ({item['role'].lower()}, {item['size']}) has {item['appearance']}. "
                              f"{item['behaviour']}")
    return result
