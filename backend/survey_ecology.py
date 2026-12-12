"""Terrain-led hypotheses and the fictional initial survey adjudication.

These weights describe an Archive story, not Aurora's race generator. A world
can sustain a food web in one pocket without being a suitable homeworld.
"""

from dataclasses import dataclass
from math import log2
from random import Random
from secrets import randbelow

from survey_biosphere import build_biosphere, biosphere_paragraphs


@dataclass(frozen=True)
class Habitat:
    distribution: str
    mechanism: str
    constraint: str
    investigation: str


HABITATS = {
    "archipelago": Habitat(
        "isolated land margins, sheltered shores and candidate shelf environments",
        "light or chemical gradients across fluid and substrate boundaries",
        "fragmentation and the stability of any surface solvent",
        "Compare sheltered and exposed margins, with a chemical profile taken across each boundary.",
    ),
    "forest": Habitat(
        "sheltered relief and persistently moist patches where the local terrain permits them",
        "a possible layered producer community and recycling of material along light and moisture gradients",
        "seasonality, moisture continuity and protection from exposure",
        "Compare exposed and sheltered sites for the same patterns in reflective and chemical measurements.",
    ),
    "open": Habitat(
        "patches along drainage and moisture gradients across open terrain",
        "seasonally changing producer activity and material recycling close to the substrate",
        "the duration of favourable moisture and temperature conditions",
        "Measure the stability of candidate moisture gradients before interpreting surface cover as biological.",
    ),
    "swamp": Habitat(
        "shallow fluid and substrate interfaces wherever inundation can be established",
        "energy exchange between exposed layers and sheltered chemically reduced sediment",
        "unknown fluid depth, salinity and continuity",
        "Characterise the fluid first, then sample comparable interfaces without assuming a uniform oxygen regime.",
    ),
    "arid": Habitat(
        "protected pores, shaded depressions and transient wetting fronts",
        "short intervals of chemical activity followed by dormancy",
        "limited access to a durable solvent and sparse transport of nutrients",
        "Search protected substrate for solvent residues, with exposed dry material as a control.",
    ),
    "ice": Habitat(
        "ice and substrate boundaries or isolated protected thermal pockets",
        "slow chemical turnover where energy and a mobile solvent could coincide",
        "frozen cover supplies neither liquid solvent nor usable energy on its own",
        "Separate volatile storage from active circulation with thermal and phase measurements.",
    ),
    "hydrocarbon": Habitat(
        "sheltered lowlands or fresh boundaries within carbon-rich terrain",
        "alternative solvent chemistry sustained by local energy gradients, if phase measurements permit it",
        "slow kinetics and the uncertain persistence of any liquid hydrocarbons",
        "Measure the chemical inventory and phases across protected and exposed sites before inferring liquid reservoirs.",
    ),
    "ammonia": Habitat(
        "basin margins, shaded substrate and chemically distinct relief",
        "possible ammonia-bearing mixtures coupled to local chemical gradients",
        "solvent phase and chemical compatibility within the recorded thermal regime",
        "Test for stable ammonia-bearing mixtures across temperature gradients and discriminate them from solid salts.",
    ),
    "sulphur": Habitat(
        "sheltered mineral boundaries and local chemical gradients",
        "alternative chemistry drawing on energy across the mineral and fluid interface",
        "uncertain phase behaviour, acidity and compatibility with any solvent",
        "Establish gas and volatile chemistry directly before assigning a composition to the named terrain.",
    ),
    "volcanic": Habitat(
        "cooler margins and sheltered boundaries around thermally disturbed terrain",
        "local chemical gradients where replenishment and solvent stability can coexist",
        "surface disruption and the persistence of regions cool enough for a candidate solvent",
        "Survey thermal contrasts to distinguish physical alteration from presently active processes.",
    ),
    "unresolved": Habitat(
        "protected interfaces, exposure gradients and any independently confirmed volatile reservoirs",
        "local chemical energy and material exchange in protected settings",
        "uncertain solvent phase and limited evidence of habitat continuity",
        "Compare the most protected sites with exposed controls and test for a reproducible chemical contrast.",
    ),
}


def habitat_for(terrain):
    name = (terrain or "").casefold().replace("sulfur", "sulphur")
    if "sulphur forest" in name:
        return HABITATS["sulphur"]
    if any(word in name for word in ("sulphur", "nitrogen ice", "methane ice", "methane frost", "ammonia frost", "ammonia ice")):
        return HABITATS["ice"]
    if name == "ocean":
        return HABITATS["archipelago"]
    if any(word in name for word in ("hydrocarbon", "ethane", "tholin", "cryovolcanic")):
        return HABITATS["hydrocarbon"]
    if any(word in name for word in ("ammonia", "pale forest", "crystal spire", "cryogenic")):
        return HABITATS["ammonia"]
    if any(word in name for word in ("cinnabar", "brimstone", "marcasite", "fumarole", "acid frost")):
        return HABITATS["sulphur"]
    if any(word in name for word in ("lava", "stratovolcano", "magma", "cinder", "pyroclastic")):
        return HABITATS["volcanic"]
    if any(word in name for word in ("tundra", "ice field")):
        return HABITATS["ice"]
    if any(word in name for word in ("forest", "taiga", "jungle", "sub-tropical")):
        return HABITATS["forest"]
    if any(word in name for word in ("prairie", "steppe", "savanna", "grassland")):
        return HABITATS["open"]
    if any(word in name for word in ("desert", "chaparral", "chapparal", "arid")):
        return HABITATS["arid"]
    return HABITATS.get(name, HABITATS["unresolved"])


@dataclass(frozen=True)
class Niche:
    chemistry: str
    setting: str
    suitability: int
    limit: int  # Highest complexity supported in this habitat, from 1 to 7.


# Gas aliases, indicative mean temperature band, maximum thermal extension
# per pressure doubling and terrain clues for sheltered reservoirs. These are
# intentionally broad narrative envelopes, not liquid phase calculations.
CHEMISTRIES = (
    ("Methane", ("methane", "ch4", "ethane"), -182, -142, 6, 63,
     ("methane", "ethane", "hydrocarbon", "tholin")),
    ("Ammonia", ("ammonia", "nh3"), -78, -18, 8, 60,
     ("ammonia", "pale forest", "crystal spire")),
    ("Sulphur dioxide", ("sulphur dioxide", "so2"), -76, 44, 12, 58,
     ("sulphur", "brimstone", "marcasite", "cinnabar", "fumarole", "acid frost")),
)


def _inventory(observations, pressure):
    active, frozen = {}, set()
    for gas in observations.get("gases") or ():
        name = (gas.get("name") or "").casefold().replace("sulfur", "sulphur").replace("vapor", "vapour")
        name = name.translate(str.maketrans("₂₃₄", "234"))
        if gas.get("frozenOut"):
            frozen.add(name)
            continue
        partial = gas.get("partialPressureAtm")
        if partial is None:
            partial = pressure * ((gas.get("percentage") or 0) / 100)
        if pressure > 0 and partial > 0:
            active[name] = min(pressure, partial)
    return active, frozen


def _niches(observations):
    t = observations.get("surfaceTemperatureC")
    p = observations.get("atmospherePressureAtm")
    if t is None or p is None or p < 0 or t < -250 or t > 170:
        return
    water = observations.get("hydrospherePercent") or 0
    phase = observations.get("hydrosphereType")
    terrain = (observations.get("dominantTerrain") or "").casefold().replace("sulfur", "sulphur")
    gases, frozen = _inventory(observations, p)
    oxygen = max(gases.get("oxygen", 0), gases.get("o2", 0))
    wet = water > 0 and (phase == "Liquid" or phase is None and t >= 0)
    ice = water > 0 and (phase == "Ice sheet" or phase is None and t < 0)
    heated = any(word in terrain for word in ("volcan", "vent", "rift", "fumarole", "lava"))
    pressure_steps = min(4, log2(max(1, p)))

    for chemistry, names, low, high, step, base, terrain_clues in CHEMISTRIES:
        gas = max(gases.get(name, 0) for name in names)
        deposits = frozen.intersection(names) or any(word in terrain for word in terrain_clues)
        if not (gas or deposits):
            continue
        if chemistry == "Sulphur dioxide" and (water or phase == "Vapour" or "water vapour" in gases):
            continue
        if chemistry == "Ammonia" and wet:
            continue
        high += pressure_steps * step
        if low <= t <= high and gas >= 0.001 and p >= 0.02 and oxygen < 0.01:
            score = base + (10 if gas >= 0.05 else 0) + (5 if deposits else 0)
            yield Niche(chemistry, "surface", score, 7)
        elif low - 45 <= t <= high + 20 and (deposits or gas):
            # Frozen inventories and hostile atmospheres can only suggest
            # isolated refuges. Never describe these as breathable air.
            yield Niche(chemistry, "pockets", 32 if deposits else 22, 4)

    if wet and p >= 0.01 and -15 <= t <= 90 + pressure_steps * 5:
        aerobic = oxygen >= 0.005
        score = 60 + min(12, int(water / 3)) + (10 if aerobic else 0)
        if t < -5 or t > 65 or p < 0.06:
            score -= 22
        yield Niche("Oxygen" if aerobic else "Anoxic water", "surface", score, 7 if aerobic else 6)
    elif ice or terrain == "ice fields" or "water vapour" in frozen:
        if t <= 15:
            bonus = 9 if heated or observations.get("isMoon") else 0
            yield Niche("Anoxic water", "under ice", 36 + min(16, int(water / 4)) + bonus, 6)
    elif (water or "water vapour" in gases) and -120 <= t <= 135:
        yield Niche("Anoxic water", "pockets", 34, 4)
    elif p >= 0.02 and -65 <= t <= 105 and (len(gases) >= 2 or oxygen):
        # Even with no mapped surface water, trace films can be part of
        # a fictional subsurface community. Never infer an open sea here.
        yield Niche("Anoxic water", "pockets", 14, 3)
    elif heated and -140 <= t <= 145:
        yield Niche("Anoxic water", "pockets", 8, 2)


def solvent_strength(observations):
    """Preserve the 0–40 scale used to choose a survey's lead question."""
    return min(40, max((n.suitability for n in _niches(observations)), default=0) // 2)


def _chance(niche, observations):
    if niche is None:
        return 0
    p = observations["atmospherePressureAtm"]
    age = observations.get("systemAgeGyr")
    flux = observations.get("stellarFluxEarth")
    energy = 5 if flux is not None and 0.02 <= flux <= 5 and niche.setting == "surface" else 0
    protection = 5 if niche.setting != "surface" or 0.08 <= p <= 12 else 0
    continuity = 0 if age is None else min(10, round(age * 2)) - (15 if age < 0.5 else 0)
    score = niche.suitability + energy + protection + continuity
    if (observations.get("bodyType") or "").casefold() in ("asteroid", "comet"):
        score //= 4
    return min(98, max(1, score))


def assess_native(observations, in_game_date, *, world_key=()):
    """Roll once per new baseline. Generate all subsequent detail locally."""
    terrain = observations.get("dominantTerrain")
    habitat = habitat_for(terrain)
    ecology = {
        "terrain": terrain, "functionalEcology": None, "uncertainty": habitat.constraint, "introductions": [],
    }
    status, source = "undetermined", None
    giant = observations.get("gaseousBody") or (observations.get("bodyType") or "").casefold() in (
        "gas giant", "superjovian", "super-jovian",
    )
    if not giant and observations.get("surfaceTemperatureC") is not None and observations.get("atmospherePressureAtm") is not None:
        niche = max(_niches(observations), key=lambda n: n.suitability, default=None)
        roll = randbelow(100) + 1
        source = "local-d100"
        if roll <= _chance(niche, observations):
            status = "native-life"
            rng = Random(f"biosphere-1:{world_key}:{niche.chemistry}:{niche.setting}:{roll}")
            profile, summary = build_biosphere(niche, observations, rng)
            ecology.update(biosphere=profile, functionalEcology=summary)
        else:
            status = "sterile"
    return {
        "schemaVersion": 1,
        "assessmentMethod": "aurora-dossier-d100-v1",
        "initialDate": in_game_date,
        "nativeStatus": status,
        "originConfidence": "undetermined" if status == "undetermined" else "interpretive",
        "ecologicalBaseline": ecology,
        "rollingSource": source,
    }
