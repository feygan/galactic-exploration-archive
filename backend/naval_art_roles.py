"""Optional ship-type directions shared by naval artwork and reports."""

from typing import NamedTuple

from source import ArchiveError


class ShipType(NamedTuple):
    label: str
    geometry: str
    focus: tuple[str, ...]


NONE = "none"
GROUPS = {
    "military": ("Military", {
        "fleet-command-ship": ShipType("Fleet command ship", "Set a broad, protected command block above low, stable shoulders.",
                                       ("documented command appointments", "coordination and communications fittings")),
        "dreadnought": ShipType("Dreadnought", "Use a deep, massive citadel with broad outer shoulders and short transitions to the drive block.",
                                 ("displacement and protection", "recorded concentrations of armament")),
        "battleship": ShipType("Battleship", "Concentrate mass in a thick protected midsection with clearly defined forward and rear sections.",
                               ("armour and shields", "the main fitted armament")),
        "battlecruiser": ShipType("Battlecruiser", "Use a longer, tapering protected body with a clearly separated propulsion volume.",
                                  ("power and design speed", "the balance of documented armament and protection")),
        "heavy-cruiser": ShipType("Heavy cruiser", "Place a substantial central body between a distinct bow and strongly defined drive shoulders.",
                                  ("the recorded cruising fit", "armament and deployment endurance")),
        "light-cruiser": ShipType("Light cruiser", "Use a shallower body with a narrow waist and a compact forward volume.",
                                  ("displacement and design speed", "the distribution of installed systems")),
        "destroyer": ShipType("Destroyer", "Build a tapered main body with a compact, clearly defined drive end and exposed sightlines for recorded fittings.",
                              ("mobility and deployment figures", "the documented weapons and sensor fit")),
        "frigate": ShipType("Frigate", "Group the bridge, working volume and drive into three short, clearly articulated masses.",
                            ("deployment endurance", "available escort-related fittings")),
        "corvette": ShipType("Corvette", "Use a short pressure body with a steep change in depth between its bow and drive housing.",
                             ("compact design and crew", "the fitted systems that determine its recorded role")),
        "patrol-cutter": ShipType("Patrol cutter", "Use a squat outline with a pronounced navigation end and a compact drive block.",
                                  ("patrol assignments on record", "crew and operating endurance")),
        "fleet-carrier": ShipType("Fleet carrier", "Let recorded hangar volume determine a broad flight body with clear approaches to documented apertures.",
                                  ("hangar and flight-support fittings", "embarked craft where listed")),
        "escort-carrier": ShipType("Escort carrier", "Make any recorded hangar a compact, recessed working volume beside a closely grouped drive and crew section.",
                                   ("available hangar volume", "deployment and associated fleet records")),
        "fighter": ShipType("Fighter", "Use a short, self-contained crew body with fitted propulsion close to its centreline.",
                              ("the recorded craft complement", "compact propulsion and installed systems")),
        "interceptor": ShipType("Interceptor", "Taper a small inhabited volume into a prominent propulsion section with a clean thrust line.",
                                  ("design speed and propulsion", "the documented detection or engagement equipment")),
        "bomber": ShipType("Bomber", "Give any recorded ordnance bay a protected central volume while keeping habitation compact.",
                             ("documented ordnance capacity", "crew and drive endurance")),
        "missile-arsenal-ship": ShipType("Missile arsenal ship", "Group documented magazine volumes into a dense, protected core with a clear exterior profile.",
                                         ("recorded magazines and launcher fit", "documented ordnance supply")),
        "point-defence-escort": ShipType("Point defence escort", "Keep a low, open profile around the viewing arcs of recorded point-defence fittings.",
                                          ("recorded point-defence fittings", "sensor coverage documented in the design")),
        "electronic-warfare-ship": ShipType("Electronic warfare ship", "Set aside clean approach and sightline space for any documented electronic systems.",
                                            ("recorded electronic warfare or intelligence fittings", "sensor and signature data")),
        "reconnaissance-scout": ShipType("Reconnaissance scout", "Use a compact body with an unobstructed observation end and little projecting structure.",
                                         ("recorded survey or reconnaissance tasking", "sensors and travel endurance")),
        "assault-transport": ShipType("Assault transport", "Group any recorded personnel accommodation behind a protected embarkation face.",
                                       ("recorded troop or boarding capacity", "embarkation and transport fittings")),
    }),
    "logistics": ("Logistics", {
        "freighter": ShipType("Freighter", "Let recorded hold volume dominate a broad midbody and keep the crew block compact.",
                                ("cargo capacity and handling fittings", "the load or assignments actually recorded")),
        "bulk-hauler": ShipType("Bulk hauler", "Use one deep, continuous cargo body around documented bulk capacity.",
                                  ("the recorded scale of bulk capacity", "known materials and transfer arrangements")),
        "container-transport": ShipType("Container transport", "Rhythmically articulate documented cargo volumes into repeated bays with accessible handling edges.",
                                         ("cargo handling and modular capacity on record", "documented cargo movements")),
        "cargo-shuttle": ShipType("Cargo shuttle", "Use a short transport body with a broad working end kept clear for recorded loading fittings.",
                                    ("cargo shuttle fittings and capacity", "the documented transfer context")),
        "tanker": ShipType("Tanker", "Group recorded containment volume into broad tank shoulders with a clear transfer face.",
                              ("fuel capacity versus fuel aboard", "recorded transfer fittings")),
        "fuel-harvester": ShipType("Fuel harvester", "Build a wide collection mouth around documented harvesters and keep their approach clear.",
                                     ("fitted harvesters and storage", "recorded harvesting or transfer operations")),
        "fleet-replenishment-ship": ShipType("Fleet replenishment ship", "Arrange recorded fuel and cargo spaces around an accessible service side.",
                                             ("transfer and replenishment fittings", "the recorded stock and supply assignments")),
        "ordnance-tender": ShipType("Ordnance tender", "Integrate recorded stores as grouped protected compartments with a separate access section.",
                                      ("ordnance storage and transfer capacity", "documented replenishment arrangements")),
        "maintenance-tender": ShipType("Maintenance tender", "Put recorded service stores and workspaces around a modest, open-sided service recess.",
                                         ("maintenance supplies and support fittings", "the distinction between design capacity and stores aboard")),
        "repair-ship": ShipType("Repair ship", "Make any recorded repair workspace the dominant working volume, with clear adjacent approach space.",
                                  ("repair facilities and equipment recorded", "documented condition and support activity")),
        "construction-ship": ShipType("Construction ship", "Use separated working masses beside a clearly open transverse workspace for recorded construction equipment.",
                                       ("recorded construction equipment", "known project assignments and working constraints")),
        "jump-point-stabiliser": ShipType("Jump-point stabiliser", "When the module is fitted, form an open stabilisation aperture between structural shoulders.",
                                           ("the fitted jump-point stabilisation module", "documented assignments and mobility")),
        "tug": ShipType("Tug", "Shape a compact handling body around the line of action of any documented towing fit.",
                           ("recorded towing equipment", "propulsion and the documented tow assignment")),
        "salvage-ship": ShipType("Salvage ship", "Give any recorded recovery fit a broad, unobstructed working face and a separate crew volume.",
                                   ("recorded recovery fittings", "documented salvage activity and storage")),
        "mining-ship": ShipType("Mining ship", "Set a recessed extraction face away from the occupied hull, sized to any recorded working equipment.",
                                  ("mining equipment and ore capacity", "recorded extraction activity")),
        "refinery-ship": ShipType("Refinery ship", "Make recorded processing spaces visible as layered masses away from habitation.",
                                    ("the recorded refining fit", "storage and documented processing support")),
        "terraforming-ship": ShipType("Terraforming ship", "For fitted processing plant, use a wide working face physically separated from habitation.",
                                       ("recorded terraforming equipment", "working locations and assignments on record")),
        "colonist-transport": ShipType("Colonist transport", "Gather documented accommodation into large, protected habitation volumes above a compact service body.",
                                        ("designed colonist capacity versus occupants aboard", "known routes and support facilities")),
        "passenger-liner": ShipType("Passenger liner", "Use a continuous accommodation envelope above a recessed service section, sized to recorded capacity.",
                                     ("the recorded accommodation fit", "service range and assigned routes")),
        "hospital-ship": ShipType("Hospital ship", "Group any documented medical spaces in broad, accessible protected decks with clear circulation.",
                                   ("recorded medical or personnel facilities", "transfer arrangements and capacity on the record")),
    }),
    "science": ("Science", {
        "geological-survey": ShipType("Geological survey ship", "Give documented instruments a low observation face with clear lines toward a body below the ship.",
                                       ("recorded geological survey systems", "survey coverage and assignments on record")),
        "gravitational-survey": ShipType("Gravitational survey ship", "Give any recorded gravimetric fit a distinct, clear volume away from the drive mass.",
                                          ("recorded gravitational survey instrumentation", "documented survey coverage or jump-point work")),
        "deep-space-explorer": ShipType("Deep-space explorer", "Arrange installed instruments ahead of separate, substantial endurance and propulsion volumes.",
                                         ("design endurance and known deployment history", "recorded exploration systems")),
        "first-contact-vessel": ShipType("First-contact vessel", "Make any documented communications or reception volume the clear centre of the silhouette.",
                                          ("recorded communications or diplomatic facilities", "known contact-related assignments")),
        "stellar-observatory": ShipType("Stellar observatory", "Preserve unobstructed sightlines from recorded stellar instruments past a compact service body.",
                                         ("documented stellar observation equipment", "known observing locations and tasks")),
        "planetary-survey": ShipType("Planetary survey ship", "Use a broad body-facing platform around recorded remote-survey instruments, distinct from propulsion.",
                                      ("documented planetary survey instrumentation", "specific bodies that appear in the record")),
        "atmospheric-research": ShipType("Atmospheric research ship", "Give documented sampling or observation hardware a clean face on a compact pressure body.",
                                          ("recorded sampling or atmospheric monitoring fittings", "the observation environment established by the archive")),
        "astrometric-survey": ShipType("Astrometric survey ship", "Keep fitted observation points on an orderly, unobstructed baseline with a modest central support volume.",
                                        ("documented positional instruments", "recorded coverage and observed systems")),
        "radio-astronomy": ShipType("Radio astronomy ship", "Where arrays are recorded, keep their sightline clear of crew volumes and place drives to the rear.",
                                     ("recorded receivers or observing equipment", "known radio observations and schedules")),
        "high-energy-observatory": ShipType("High-energy observatory", "Separate documented observation heads visibly from wider service and thermal volumes.",
                                             ("documented high-energy observation instruments", "recorded observation targets or constraints")),
        "exobiology-research": ShipType("Exobiology research ship", "Gather any documented lab space into a protected central volume distinct from sample handling.",
                                         ("recorded laboratory and containment fittings", "samples or research assignments actually logged")),
        "archaeological-survey": ShipType("Archaeological survey ship", "Give any recorded survey and recovery fittings a clear body-facing working side.",
                                           ("documented planetary survey or recovery systems", "site and expedition records where available")),
        "oceanographic-research": ShipType("Oceanographic research ship", "Group recorded water-observation or environmental instruments below the main inhabited section.",
                                            ("recorded remote-sensing or environmental systems", "documented ocean targets and survey coverage")),
        "probe-tender": ShipType("Planetary probe tender", "Use a compact service body with open approaches to any recorded probe or launch fittings.",
                                   ("documented probe support and handling fittings", "deployment entries on record")),
        "array-tender": ShipType("Long-baseline array tender", "Keep unobstructed working space around any recorded deployment fittings along one side of the hull.",
                                   ("recorded array support or deployment equipment", "documented array assignments")),
        "cartography-ship": ShipType("Cartography ship", "Place any documented mapping instruments at opposite ends of a stable, low-profile observation body.",
                                       ("recorded mapping or survey instruments", "the coverage and outputs actually described")),
        "magnetosphere-research": ShipType("Magnetosphere research ship", "Set any documented field instruments on clear outlines away from propulsion and service volumes.",
                                            ("documented field instruments", "the recorded observation environment")),
        "sample-return": ShipType("Sample-return ship", "Keep documented containment and transfer spaces distinct from the main crew volume.",
                                   ("recorded containment or transfer arrangements", "documented sample custody and destinations")),
        "mobile-laboratory": ShipType("Mobile laboratory", "Consolidate recorded laboratories into the dominant pressurised mass, with a compact service connection.",
                                        ("documented research facilities, workspace and staff", "assigned research work on record")),
        "research-support-vessel": ShipType("Research support vessel", "Keep service volumes and access to recorded transfer fittings visibly separate from crew spaces.",
                                             ("recorded stores and transfer facilities", "documented support responsibilities")),
    }),
}


def manifest():
    return {"navalRoleGroups": [
        {"id": group, "label": label, "options": [{"id": NONE, "label": "N/A"}] + [
            {"id": key, "label": option.label} for key, option in options.items()
        ]}
        for group, (label, options) in GROUPS.items()
    ]}


def selection(request):
    value = request.get("navalRoles")
    supplied = {} if value is None else value
    if not isinstance(supplied, dict) or any(group not in GROUPS for group in supplied):
        raise ArchiveError("input_invalid", "Choose ship types from Military, Logistics, and Science.")
    roles = {}
    for group, (label, options) in GROUPS.items():
        key = supplied.get(group, NONE)
        if not isinstance(key, str) or (key != NONE and key not in options):
            raise ArchiveError("input_invalid", f"Choose a supported {label.lower()} ship type.")
        roles[group] = key
    return roles


def active(roles):
    for group, (label, options) in GROUPS.items():
        if option := options.get(roles.get(group, NONE)):
            yield group, label, option


def labels(roles):
    return {group: option.label for group, _label, option in active(roles)}


def report_focus(roles):
    return {group: option.focus for group, _label, option in active(roles)}


def direction(roles, medium):
    entries = list(active(roles))
    if not entries:
        return ""
    if medium == "artwork":
        header = ("Use the selected ship types to guide the silhouette where they fit the recorded role and hardware. "
                  "Keep the actual capabilities and any exact class image authoritative.")
        descriptions = [f"{group} · {option.label}. {option.geometry}" for _id, group, option in entries]
    elif medium == "report":
        header = ("Use the selected ship types to choose the emphasis. Describe only supported capabilities, and state "
                  "when specialised details are unavailable. The selected types are editorial focus choices.")
        descriptions = [f"{group} · {option.label}. Focus on {' and '.join(option.focus)}."
                        for _id, group, option in entries]
    else:
        raise ValueError("Unknown naval role medium")
    return "\n".join([header, *descriptions])
