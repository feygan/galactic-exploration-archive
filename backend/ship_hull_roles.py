"""Translate recorded Aurora hull roles into original visual massing guidance."""

from hashlib import sha256
from math import isfinite
import re
from typing import NamedTuple

from source import clean_text


class HullRole(NamedTuple):
    label: str
    geometry: str
    variations: tuple[str, ...]


ROLES = {
    "fuel-harvester": HullRole(
        "Fuel harvesting",
        "Build a broad collection mouth into widely separated processing lobes. Keep a clear approach to the fitted "
        "harvesting faces. Let collection banks and protected fuel routing dominate the hull massing.",
        ("Split the front around one broad intake corridor.", "Stack collector banks above and below a deep clear channel.",
         "Flare the side banks around a skeletally light centre.", "Set the collection faces into a wide swept shallow bowl."),
    ),
    "survey": HullRole(
        "Survey and exploration",
        "Give the sensor forebody a distinctive silhouette with clear viewing arcs. Separate it from the compact "
        "propulsion volume with a narrow waist, and keep the fitted survey systems clear of occupied hull faces.",
        ("Keep the instrument forebody low and wide.", "Offset the instrument forebody from the drive centreline.",
         "Use a compact, lobed instrument nose around a narrow service spine.",
         "Use a thin, swept sensor platform raised clear of the central hull."),
    ),
    "construction": HullRole(
        "Construction and engineering",
        "Shape the hull around a transverse working gap, with the recorded engineering volume alongside it. "
        "Use the gap and equipment clearances to break up the silhouette.",
        ("Use a robust open-sided working frame.", "Put the occupied volumes at the corners of a square working frame.",
         "Use two parallel work flanks separated by a visible gap.", "Offset the working face to one side of the hull."),
    ),
    "freighter": HullRole(
        "Freight carriage",
        "Let the recorded cargo volume dominate the silhouette. Use broad loading faces, a compact crew block and a "
        "separate drive volume. Leave clearance at documented cargo transfer fittings.",
        ("Arrange the hold masses in an integrated broad midbody.", "Place a deep hold volume below a narrow bridge spine.",
         "Use a low, wide pair of freight blocks linked by a restrained structural web.",
         "Stack the central hold masses vertically with flush lateral loading faces."),
    ),
    "mining": HullRole(
        "Mining and extraction",
        "Build the outline around an exposed working face with unobstructed clearance toward the extraction target. "
        "Let the fitted mining and processing volumes define an uneven, industrial massing.",
        ("Put the working face low beneath the main body.", "Cantilever the working section from a short upright mass.",
         "Open an offset working bay through the outer outline."),
    ),
    "tanker": HullRole(
        "Fuel transport and transfer",
        "Make containment volume the defining form, with broad tank shoulders linked by a protected transfer route. "
        "Keep the bridge envelope compact and the fitted refuelling interfaces accessible.",
        ("Use two long rounded containment masses.", "Group bulbous protected tank volumes around one narrow central passage.",
         "Make a continuous smooth containment body with a shallow service ridge."),
    ),
    "carrier": HullRole(
        "Carrier operations",
        "Let recorded hangar and flight volume determine the width and deck clearances. Give fitted apertures a "
        "recognisable relationship to the body rather than implying the form of a generic gunship.",
        ("Use a wide low flight volume with an offset bridge.", "Use a tall hull around a deep protected flight opening.",
         "Separate two long flight shoulders with a protected central service mass."),
    ),
    "colonist-transport": HullRole(
        "Colonist transport",
        "Make fitted passenger accommodation or colony carriage the main mass. Express it with spacious, repeated "
        "habitation sections and a small distinct service and drive volume.",
        ("Use a generous central habitation drum.", "Nest low accommodation terraces within a wide protected envelope.",
         "Use a series of broad rounded living sections gathered into one coherent body."),
    ),
    "troop-transport": HullRole(
        "Personnel and troop transport",
        "Put the main volume into compact protected accommodation. Reserve clear exterior approaches for recorded "
        "embarkation or transfer fittings, with a clearly subordinate bridge mass.",
        ("Use short overlapping accommodation blocks.", "Arrange protected bays across a broad shallow body.",
         "Use a tight tall body with the access faces inset."),
    ),
    "passenger": HullRole(
        "Passenger service",
        "Give passenger accommodation a generous uninterrupted volume above a subordinate service section. "
        "Use repeated habitation rhythms in the outline and preserve space at recorded transfer fittings.",
        ("Use a long low sweep of accommodation.", "Use a tall, curved bank of habitable levels.",
         "Separate an elevated accommodation body from a compact service body."),
    ),
    "tug": HullRole(
        "Tow and recovery",
        "Use a compact handling body with a visibly clear working face and protected force paths. Orient the hull "
        "around available towing or salvage fittings and keep their line of action unobstructed.",
        ("Use an offset compact cab over a broad working face.", "Wrap short side arms around the working clearance.",
         "Keep the drive mass wide and the handling end narrow."),
    ),
    "maintenance": HullRole(
        "Maintenance and fleet support",
        "Organise the silhouette around fitted service or repair volume with generous clear working faces. "
        "Keep occupied modules grouped to one side so service approaches remain legible.",
        ("Open a midbody recess as the service face.", "Form opposed service blocks around a guarded recess.",
         "Raise an engineering mass over a clear handling edge."),
    ),
    "terraforming": HullRole(
        "Terraforming operations",
        "Let the recorded processing equipment define a broad working side with clear physical separation from "
        "crew spaces. Keep the processing and distribution faces legible within the outline.",
        ("Use a broad bowl-like processing silhouette.", "Stack processing layers with generous space between faces.",
         "Use a vertical process mass offset from a low habitation body."),
    ),
    "command": HullRole(
        "Command and coordination",
        "Make the command volume the clearest silhouette feature. Fit the recorded coordination and sensor equipment "
        "around that volume with unobstructed sightlines and keep service spaces well separated.",
        ("Raise the command centre above low shoulders.", "Set the command body into a high broad foredeck.",
         "Use an offset, clearly legible command mass on a low body."),
    ),
    "patrol": HullRole(
        "Patrol and escort",
        "Use a compact silhouette with a defined observation end, clear sightlines for documented fittings, and an "
        "integrated drive end. Keep the form agile-looking without adding aircraft surfaces.",
        ("Use a shallow angled body.", "Shape an upright pressure body around a small forebody.",
         "Taper a broad protected midbody to a compact navigation section."),
    ),
    "combatant": HullRole(
        "Fleet combatant",
        "Use a tightly integrated protected mass and leave distinct sightlines where recorded sensors or weapons are "
        "mounted. Give the armour envelope a recognisable profile scaled to the actual hull.",
        ("Use a low, broad armoured profile.", "Make a compact deep-bellied citadel.",
         "Give a narrow core heavy offset protective flanks."),
    ),
    "scout": HullRole(
        "Reconnaissance and scouting",
        "Keep the inhabited volume small and concentrate visible form around the documented reconnaissance or "
        "propulsion fit. Preserve clear sightlines and leave distinctive gaps around any sensor volume.",
        ("Use a small asymmetric sensor ledge.", "Arrange a narrow core beneath a shallow faceted forebody.",
         "Use a compact wedge with a thin separated observation mass."),
    ),
    "small-craft": HullRole(
        "Small craft",
        "Use a short, self-contained pressure body with compact drive integration. Make the access face and core "
        "volume distinguishable at the recorded scale, leaving specific appendages to the fittings.",
        ("Use a low, rounded pressure body.", "Use a faceted compact wedge.", "Use a short upright pressure body."),
    ),
    "station": HullRole(
        "Station and fixed installation",
        "Organise occupied, service and working volumes around a fixed central structure. Distribute usable access "
        "around the installation where supported by the record.",
        ("Use a radial massing around a compact core.", "Suspend substantial volumes from a framed central plane.",
         "Use asymmetric branches from a restrained central structure."),
    ),
    "utility": HullRole(
        "Utility and support",
        "Put the main volume where the recorded task and fitted hardware need it. Distinguish the working envelope, "
        "crew body and drive mass using clear changes in width and depth.",
        ("Use a wide working end and a short recessed crew section.", "Use a deep off-centre body with a light connection to the drive volume.",
         "Use a stacked body with a short distinct working face."),
    ),
    "unclassified": HullRole(
        "Unclassified hull",
        "Find a distinctive silhouette in the recorded mass and fittings. If those are sparse, use a restrained "
        "purposeful volume with one strong change in width or depth and keep specific equipment unspecified.",
        ("Use a deep central mass and a tapered connection.", "Use a shallow broad body with a distinctive recessed edge.",
         "Use an off-centre body joined to one compact secondary volume.", "Use a low compound silhouette with a narrow step between masses."),
    ),
}

ROLE_PATTERNS = tuple((re.compile(pattern), role) for pattern, role in (
    (r"\bfuel harvester\b", "fuel-harvester"),
    (r"\b(?:mining|miners?|orbital miner)\b", "mining"),
    (r"\b(?:construction|dockyard|shipyard|stabilisation|stabilization|jump gate)\b", "construction"),
    (r"\b(?:terraformer|terraforming)\b", "terraforming"),
    (r"\b(?:carrier|dreadcarrier|battlestar|fighter storage|fighter transport|mothership)\b", "carrier"),
    (r"\b(?:maintenance|repair|replenishment|resupply)\b", "maintenance"),
    (r"\b(?:tug|salvage|salvager)\b", "tug"),
    (r"\b(?:tanker|oiler)\b", "tanker"),
    (r"\b(?:colonist|colony ship|exodus)\b", "colonist-transport"),
    (r"\b(?:troop|marine transport|legion transport|assault transport|boarding vessel|landing ship)\b", "troop-transport"),
    (r"\b(?:freighter|superfreighter|cargo ship|cargo shuttle|collier|mass conveyor|ordnance transport|ammunition transport)\b", "freighter"),
    (r"\b(?:passenger|liner|spaceliner|hospital ship|diplomatic ship|recreational ship)\b", "passenger"),
    (r"\b(?:survey|geosurvey|gravsurvey|exploration|explorer|science vessel)\b", "survey"),
    (r"\b(?:base|station|satellite|platform|starbase|fortress|anchorage|outpost|starport|defence centre|orbital habitat)\b", "station"),
    (r"\b(?:command|leader)\b", "command"),
    (r"\b(?:patrol|escort|cutter|corvette|police)\b", "patrol"),
    (r"\b(?:scout|recon|reconnaissance|observer|elint|intelligence|surveillance|early warning)\b", "scout"),
    (r"\b(?:fighter|bomber|shuttle|dropship|runabout|lander|lifeboat|attack craft|interceptor|pinnace)\b", "small-craft"),
    (r"\b(?:battleship|battlecruiser|cruiser|destroyer|frigate|dreadnought|superdreadnought|monitor|gunboat|gunship|raider|minelayer|titan)\b", "combatant"),
    (r"\b(?:support|supply|utility|courier|buoy deployment|tender)\b", "utility"),
))

# These cues use component labels and name types rather than the hull's name or the size of its engines.
FITTING_PATTERNS = tuple((re.compile(pattern), tag) for pattern, tag in (
    (r"sorium harvester|fuel harvester|atmospheric harvest", "harvest"),
    (r"jump (?:point )?stabili[sz]|jump gate", "stabilise"),
    (r"transfer - cargo|cargo shuttle|cargo handling", "cargo-transfer"),
    (r"cargo hold|transport - cargo|cargo storage", "cargo"),
    (r"geo(?:logical)? survey|grav(?:itational)? survey|survey - (?:geological|gravitational)", "survey"),
    (r"transfer - fuel|refuell?ing", "fuel-transfer"),
    (r"fuel storage", "fuel"),
    (r"hangar|flight control", "flight"),
    (r"colonist|cryo", "colonists"),
    (r"troop|boarding bay", "troops"),
    (r"orbital min|ore extract", "mining"),
    (r"terraform", "terraform"),
    (r"shipyard|construction|fabricat", "build"),
    (r"tractor|tow cable|salvage", "towing"),
    (r"maintenance|repair", "repair"),
    (r"jump drive", "jump"),
    (r"\bsensor\b|\bsensors\b", "sensor"),
    (r"command and control|flag bridge|\bbridge\b", "command"),
    (r"\bengine\b|\bengines\b|\bion drive\b", "engine"),
    (r"weapon|launcher|turret|cannon", "weapon"),
))

ROLE_FITTINGS = {
    "fuel-harvester": ("harvest", "fuel-transfer", "fuel"), "survey": ("survey", "sensor", "jump"),
    "construction": ("stabilise", "build", "repair"), "freighter": ("cargo", "cargo-transfer"),
    "mining": ("mining", "cargo"), "tanker": ("fuel-transfer", "fuel"), "carrier": ("flight",),
    "colonist-transport": ("colonists",), "troop-transport": ("troops",), "passenger": ("colonists", "troops"),
    "tug": ("towing",), "maintenance": ("repair", "cargo-transfer"), "terraforming": ("terraform",),
    "command": ("command", "sensor"), "patrol": ("sensor", "weapon"), "combatant": ("weapon", "sensor"),
    "scout": ("sensor", "survey", "jump"), "small-craft": ("engine", "command"),
}

CAPABILITY_ROLES = (
    ("harvest", "fuel-harvester"), ("stabilise", "construction"), ("mining", "mining"), ("terraform", "terraforming"),
    ("build", "construction"), ("survey", "survey"), ("towing", "tug"), ("colonists", "colonist-transport"),
    ("troops", "troop-transport"), ("flight", "carrier"), ("cargo", "freighter"),
)

STABILISER = HullRole(
    "Jump point stabilisation",
    "Make the recorded jump point stabilisation module the dominant structural mass, arranged around a clear "
    "stabilisation aperture. Keep the engineering and crew envelopes subordinate and the field axis unobstructed.",
    ("Use an open C-shaped field frame.", "Use a deep hollow field frame with two unequal shoulders.",
     "Use a transverse fork around the field aperture.", "Use a low annular field frame subdivided into heavy arcs."),
)


def positive_number(value):
    return value if type(value) in (int, float) and isfinite(value) and value > 0 else 0


def role_terms(value):
    return re.sub(r"[^\w]+", " ", clean_text(value).casefold()).strip()


def fitted_records(evidence):
    rows = evidence.get("components") or evidence.get("majorComponents") or ()
    for row in rows:
        if not isinstance(row, dict) or not (count := positive_number(row.get("count"))):
            continue
        name, kind = clean_text(row.get("name")), clean_text(row.get("type"))
        if not name:
            continue
        terms = f"{kind} {name}".casefold()
        tag = next((tag for pattern, tag in FITTING_PATTERNS if pattern.search(terms)), None)
        yield tag, count * positive_number(row.get("sizeTons")), {"name": name[:115], "type": kind[:65], "count": count}


def visual_role(hull_type, signals, design):
    terms = role_terms(hull_type)
    if role := next((role for pattern, role in ROLE_PATTERNS if pattern.search(terms)), None):
        return role
    for tag, role in CAPABILITY_ROLES:
        if tag in signals:
            return role
    if positive_number(design.get("surveyGeological")) or positive_number(design.get("surveyGravitational")):
        return "survey"
    for key, role in (("colonistCapacity", "colonist-transport"), ("troopCapacity", "troop-transport"),
                      ("hangarCapacityTons", "carrier"), ("cargoCapacityTons", "freighter")):
        if positive_number(design.get(key)):
            return role
    return "utility" if terms == "transport" else "unclassified"


def variation_index(evidence, design, length):
    class_id = evidence.get("classId") or design.get("classId")
    if type(class_id) is int and class_id > 0:
        return class_id % length
    name = role_terms(evidence.get("className") or design.get("name"))
    return sha256(name.encode("utf-8")).digest()[0] % length if name else 0


def hull_design(evidence):
    """Build class-stable visual guidance without asserting an actual hull shape."""
    design = evidence.get("design") or {}
    hull_type = clean_text(design.get("hullType") or evidence.get("hullType"))
    fittings = list(fitted_records(evidence))
    signals = {tag for tag, _mass, _row in fittings if tag}
    role = visual_role(hull_type, signals, design)
    profile = STABILISER if role == "construction" and ("stabilise" in signals or "stabilis" in role_terms(hull_type)) else ROLES[role]
    priority = dict.fromkeys((*ROLE_FITTINGS.get(role, ()), "engine", "jump"))
    preferred = {tag: level for level, tag in enumerate(priority)}
    fittings.sort(key=lambda item: (preferred.get(item[0], len(preferred)), -item[1]))
    return {
        "role": role, "roleName": profile.label, "geometry": profile.geometry,
        "classVariation": profile.variations[variation_index(evidence, design, len(profile.variations))],
        "fittings": [row for _tag, _mass, row in fittings[:5]],
    }
