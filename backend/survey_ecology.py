"""Terrain-led hypotheses and the fictional initial survey adjudication."""

from dataclasses import dataclass
from secrets import randbelow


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
    name = (terrain or "").casefold()
    if any(word in name for word in ("sulphur", "nitrogen ice", "methane ice", "methane frost", "ammonia frost", "ammonia ice")):
        return HABITATS["ice"]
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
    if any(word in name for word in ("prairie", "steppe", "savanna")):
        return HABITATS["open"]
    if any(word in name for word in ("desert", "chaparral")):
        return HABITATS["arid"]
    return HABITATS.get(name, HABITATS["unresolved"])


def solvent_strength(observations):
    temperature = observations["surfaceTemperatureC"]
    pressure = observations["atmospherePressureAtm"]
    hydrosphere = observations["hydrospherePercent"]
    if temperature is None or pressure is None:
        return 0
    if pressure < 0.006 or temperature < -195 or temperature > 150:
        return 0
    if 0 <= temperature <= 60 and hydrosphere and hydrosphere >= 10 and pressure >= 0.04:
        return min(40, 28 + int(hydrosphere / 8))
    gases = observations["gases"]
    names = {gas["name"].casefold() for gas in gases if (gas.get("partialPressureAtm") or 0) > 0}
    if -195 <= temperature <= -145 and names & {"methane", "ethane"}:
        return 11
    if -78 <= temperature <= -33 and "ammonia" in names:
        return 9
    if hydrosphere and -50 <= temperature <= 90:
        return 6
    return 0


def assess_native(observations, in_game_date):
    """Apply four bounded fictional scouting factors once and retain the outcome."""
    temperature = observations["surfaceTemperatureC"]
    pressure = observations["atmospherePressureAtm"]
    if temperature is None or pressure is None:
        status, source = "undetermined", None
    elif (observations.get("bodyType") or "").casefold() in ("gas giant", "superjovian", "super-jovian"):
        status, source = "undetermined", None
    else:
        solvent = solvent_strength(observations)
        stellar_flux = observations.get("stellarFluxEarth")
        usable_starlight = 12 if stellar_flux is not None and 0.1 <= stellar_flux <= 5 else 3
        gas_count = len(observations["gases"])
        chemistry = min(25, usable_starlight + min(6, gas_count * 2))
        protection = min(20, 12 if 0.08 <= pressure <= 8 else (4 if pressure >= 0.006 else 0))
        age = observations["systemAgeGyr"]
        continuity = 0 if age is None or solvent < 10 else min(15, round(age * 2))
        likelihood = min(95, solvent + chemistry + protection + continuity) if solvent else 0
        status = "native-life" if randbelow(100) + 1 <= likelihood else "sterile"
        source = "local-d100"

    terrain = observations["dominantTerrain"]
    habitat = habitat_for(terrain)
    if status == "native-life":
        functional_ecology = (
            f"The working reconstruction places native activity in {habitat.distribution}. "
            f"It would depend on {habitat.mechanism}. Local survival could favour dormancy, low exposure "
            "or slow turnover when access to that resource is interrupted."
        )
    else:
        functional_ecology = None
    return {
        "schemaVersion": 1,
        "assessmentMethod": "aurora-dossier-d100-v1",
        "initialDate": in_game_date,
        "nativeStatus": status,
        "originConfidence": "undetermined" if status == "undetermined" else "interpretive",
        "ecologicalBaseline": {
            "terrain": terrain,
            "functionalEcology": functional_ecology,
            "uncertainty": habitat.constraint,
            "introductions": [],
        },
        "rollingSource": source,
    }
