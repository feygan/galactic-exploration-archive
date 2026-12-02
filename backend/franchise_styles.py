"""Photorealistic science fiction design references for campaign artwork."""

from typing import NamedTuple

from creative_choices import selected as choose


class VisualStyle(NamedTuple):
    label: str
    ships: str
    ship_geometry: str
    colony: str = ""
    commander: str = ""
    event: str = ""


DEFAULT = "archive-realism"
SHARED_STYLES = {
    DEFAULT: VisualStyle(
        "Archive realism",
        "Use plausible materials and service details suited to the recorded design and role.",
        "Build the silhouette around the working volumes and thrust axis. Group bridge, role-critical spaces and fitted drives into clearly distinct masses with useful clearances.",
        "Use practical structures and believable materials suited to the recorded site and its purpose.",
        "Use credible fabrics and equipment suited to the documented job, with natural skin texture.",
        "Use observational framing and lighting consistent with the recorded setting.",
    ),
    "star-trek": VisualStyle(
        "Star Trek",
        "Use streamlined research-led engineering, pale ceramic skins, integrated lighting and refined seams.",
        "Shape swept or elliptical forward volumes around a narrower connecting body. Use separated, gently swept outboard drive or service bodies where the recorded fit and mission allow them.",
        "Use spacious civic architecture, generous windows, clean finishes and inviting workspaces.",
        "Use tailored service clothing with restrained colour blocking, soft practical light and an attentive posture.",
        "Use a clean exploratory setting, bright practical lighting and a composed camera at crew level.",
    ),
    "star-wars": VisualStyle(
        "Star Wars",
        "Use a lived-in finish with layered plating, inset machinery, heat staining and visibly serviced joints.",
        "Build a deep wedge or stepped block silhouette around a strong spine. Use cut-back flanks, raised structural shoulders and a staggered, recessed stern assembly.",
        "Use weathered masonry, reused metal fittings, crowded service areas and practical local shading.",
        "Use layered workwear, worn hardware and a strong silhouette, with tactile, individually weathered fabrics.",
        "Use a lived-in space-opera setting, practical equipment, physical wear and expressive directional light.",
    ),
    "the-expanse": VisualStyle(
        "The Expanse",
        "Use exposed load-bearing structures, pressure sections, radiator panels and crisp vacuum lighting.",
        "Stack pressure decks along the primary thrust axis. Define a load-bearing drive base and use short, braced outriggers only to support the ship's distinct working volumes.",
        "Use stacked pressure-rated construction, sealed connectors and visible service access.",
        "Use durable workwear and pressure-compatible fittings suited to the posting, with natural practical light.",
        "Use grounded hard-science realism: functional spaces, consequential scale and strong light falloff.",
    ),
    "babylon-5": VisualStyle(
        "Babylon 5",
        "Use strongly differentiated shapes, geometric panel rhythm and deep, jewel-toned practical accents.",
        "Use a strong keel and a crescent or forked planform with tapering triangular limbs. Set the outer masses well apart so the gaps are readable from overhead.",
        "Use layered concourses, broad structural arches and strong colour cues between public and service spaces.",
        "Use structured garments with distinctive collars or layered fabrics, backed by rich practical colour.",
        "Use layered diplomatic or station interiors where relevant, theatrical practical lighting and clear spatial depth.",
    ),
    "stargate": VisualStyle(
        "Stargate",
        "Use angular expedition hardware, practical aerospace paneling and occasional restrained stone-like textures.",
        "Use a swept chevron around a low central body with flared shoulders. Tuck the mission volumes into the shoulders and use angular aft recesses to shelter the fitted machinery.",
        "Juxtapose compact expedition equipment or industrial construction with existing terrain and historical materials.",
        "Use practical expedition layers and field equipment where consistent with the posting, under direct photographic light.",
        "Combine a field-expedition camera with a sense of archaeological scale when supported by the location.",
    ),
    "battlestar-galactica": VisualStyle(
        "Battlestar Galactica",
        "Use carrier-like serviceability, substantial protective forms, hand-worked plating and muted military tones.",
        "Run an armoured central girder between long parallel side volumes with deep access gaps. Gather the fitted drives in the aft spine and its shoulders.",
        "Use utilitarian bulkheads, practical safety lighting, maintenance wear and inhabited working spaces.",
        "Use duty-worn fabrics, restrained tailoring, and subdued practical light with natural expression.",
        "Use embedded documentary framing, industrial surfaces and subdued light that feels available on location.",
    ),
    "2001-space-odyssey": VisualStyle(
        "2001: A Space Odyssey",
        "Use restrained geometric modules, clean white finishes, ordered apertures and crisp reflections in hard sunlight.",
        "Space sharply defined geometric modules along a slim connector. Give the largest functional volume one clear shape and leave the section breaks readable from a distance.",
        "Use precise modular interiors, bright diffused lighting and a disciplined mid-century space-age palette.",
        "Use pristine, simply tailored expedition clothing, with quiet symmetry and even architectural light.",
        "Use deliberate symmetry, spacious framing and calm, clinically bright spacecraft or architectural lighting.",
    ),
    "alien": VisualStyle(
        "Alien",
        "Use heavy industrial shells, ribbed service channels, chunky fittings and practical pools of light.",
        "Build a deep main slab with strongly stepped undersides and recessed longitudinal working channels. Concentrate the propulsion fit in a visibly heavier rear frame.",
        "Use damp or scuffed industrial surfaces where plausible, recessed machinery and isolated maintenance lights.",
        "Use work-issued layers with tactile wear, minimal insignia and subdued light from nearby equipment.",
        "Use tight industrial framing, aged equipment and low-key practical light fitted to the documented event.",
    ),
    "blade-runner": VisualStyle(
        "Blade Runner",
        "Use dark technical surfaces, focused accent light and striking silhouettes against layered urban or orbital depth.",
        "Use a low, compressed profile with a tapered forward canopy, projecting rectangular shoulders and a recessed belly. Bury fitted drive outlets deep in the silhouette.",
        "Use dense layered architecture where settlement size supports it, with coloured signs and glass reflections.",
        "Use textural outerwear, understated tailoring, coloured reflections and sharp contrast at face level.",
        "Use urban noir lighting and layers of reflected colour where compatible with the recorded environment.",
    ),
    "district-9": VisualStyle(
        "District 9",
        "Use irregular panel weathering, repair patches and harsh daylight on physically plausible materials.",
        "Offset unequal load-bearing bodies around a clear thrust axis. Support them with visibly substantial joints, leaving irregular deep gaps and stepped edges between the main masses.",
        "Use improvised enclosures, visibly repurposed fittings and blunt practical shelter design where appropriate.",
        "Use ordinary institutional or field workwear in natural light, with an unposed documentary presence.",
        "Use field-report framing, harsh daylight and the texture of real infrastructure and everyday work.",
    ),
    "doctor-who": VisualStyle(
        "Doctor Who",
        "Use unexpected but coherent geometry, expressive accents and physical fabrication details.",
        "Build around a faceted bell or unequal curved lobes joined by a tapered bridge. Use a single bold opening or recessed throat to give the shape a recognisable profile.",
        "Use contrasting periods of architecture and inventive practical interiors adapted to the actual site.",
        "Use a distinctive ensemble mixing period touches and contemporary fabrics, with warmer character lighting.",
        "Use an unusual practical setting, expressive colour and character-scale wonder grounded in the recorded situation.",
    ),
    "dune": VisualStyle(
        "Dune",
        "Use monumental shapes, austere apertures, muted stone or dark metal finishes and a strong reading of scale.",
        "Shape a monumental solid mass, such as a flattened ovoid or a tall tapered prism. Carve only a few deep openings and bring the fitted drives inside the near-continuous outer contour.",
        "Use monumental, climate-responsive volumes with deep shadow, carved-looking surfaces and severe geometry.",
        "Use layered or sculptural tailoring in mineral colours, with ceremonial poise where the role supports it.",
        "Use restrained colour, hard directional light and architectural scale appropriate to the recorded setting.",
    ),
    "elysium": VisualStyle(
        "Elysium",
        "Use clean orbital-grade finishes for well-maintained systems and conspicuous practical hardware for service vessels.",
        "Sweep a fixed outer shell over an offset service spine. Make a flowing upper edge contrast with wide knife-cut side openings exposing the role-critical volumes below.",
        "Use sharply readable functional infrastructure and a contrast of polished and worn surfaces where compatible.",
        "Use contemporary-looking construction or civic fabrics, with practical hardware and bright natural exposure.",
        "Use high-contrast location photography and a clear distinction between refined and working environments where recorded.",
    ),
    "farscape": VisualStyle(
        "Farscape",
        "Use biomorphic curves, tactile layered surfaces and irregular silhouettes over credible built structures.",
        "Build a tapered abdomen and asymmetrically arched lobes. Let folded fin-like shell members create deep curved gaps while keeping the vessel physically fabricated.",
        "Use unusual organic contours in real materials, varied colour and hand-finished details.",
        "Use asymmetrical layered fabrics, rich colour and physical costume textures suitable for the actual character.",
        "Use lively practical lighting, eccentric material combinations and an intimate camera among the participants.",
    ),
    "firefly": VisualStyle(
        "Firefly",
        "Use compact utility geometry, replaceable weathered cladding, workshop finishes and warm work lights.",
        "Give the hull a short forward cabin, broad utilitarian midbody and compact, rounded aft machinery. Use pronounced side shoulders instead of stretching the same cabin along a truss.",
        "Use frontier construction, practical shade, exposed repairs and a tactile wood-and-metal material palette.",
        "Use practical frontier layers and work boots, with worn but cared-for fabrics and warm natural light.",
        "Use intimate frontier framing, warm practical light and a modest working environment where the record supports it.",
    ),
    "for-all-mankind": VisualStyle(
        "For All Mankind",
        "Use plausible programme hardware, insulation blankets, bolted pressure modules and clear service access.",
        "Group short pressure cans around a compact structural frame, with a visibly separate thrust stage where fitted. Leave service gaps and openings between dockable sections.",
        "Use pragmatic habitat pressure sections, service tracks, seals and equipment shaped by the recorded conditions.",
        "Use period-inflected aerospace field clothing, practical equipment and straightforward documentary lighting.",
        "Use a credible mission-documentary look with period-influenced screens and utilitarian operations spaces.",
    ),
    "foundation": VisualStyle(
        "Foundation",
        "Use ambitious monumental silhouettes, precise dark surfaces and refined architectural light features.",
        "Use an architectural silhouette of nested crescents or stepped frames of contrasting thicknesses. Carve one monumental void into the outline beside the principal working mass.",
        "Use procession-scale architecture, deliberate geometric repetition and fine surface craftsmanship where appropriate.",
        "Use impeccably structured ceremonial or academic tailoring, with sculptural posture and balanced architectural light.",
        "Use measured, elegant camera placement in imposing engineered spaces, with restrained atmospheric depth.",
    ),
    "interstellar": VisualStyle(
        "Interstellar",
        "Use plausible expedition hardware, orderly modules, insulation and broad, physically credible natural light.",
        "Use a lightweight radial service frame around a narrow axial hub, with rounded mission volumes at a few sturdy attachment points. Leave the intervening space visibly open.",
        "Use spare practical infrastructure with clear sightlines into the local landscape and environmental conditions.",
        "Use understated expedition layers, gently weathered material and available light with a quiet natural performance.",
        "Set intimate practical foreground detail against the vast scale of the recorded environment.",
    ),
    "lost-in-space": VisualStyle(
        "Lost in Space",
        "Use expedition-ready modular forms, clean pressure surfaces, articulated access and convincing equipment detail.",
        "Cluster the working volumes in a compact, blunt teardrop hull. Give the flanks deep protective cut-outs and integrate the fitted propulsion into distinct rounded pockets.",
        "Use protective compact habitats and adaptable equipment arranged around the site's actual terrain and conditions.",
        "Use clean expedition layers and task-specific equipment, with broad natural light or warm habitat illumination.",
        "Use a clear adventure-film composition, tactile expedition equipment and readable environmental scale.",
    ),
    "mad-max": VisualStyle(
        "Mad Max",
        "Use salvaged-looking panels, heavy fabricated fasteners and visible repair craftsmanship where the condition supports it.",
        "Use an angled triangulated cage to support one dominant raked hull mass and shorter, offset working modules. Leave coarse, uneven gaps at substantial structural joints.",
        "Use rugged improvised structures, patched surfaces and forceful silhouettes adapted to local conditions.",
        "Use repurposed functional gear and hand-repaired layers, rendered with hard light and tactile materials.",
        "Use dynamic practical framing, strong silhouettes and a dry, hard-light look where the evidence permits it.",
    ),
    "red-dwarf": VisualStyle(
        "Red Dwarf",
        "Use retro industrial panelling, practical bulky components, scuffed enamel and straightforward work lights.",
        "Build blunt, upright work volumes with terraced upper decks and a prominent aft engineering bulk. Attach practical shoulders in clearly separated blocks beside the main body.",
        "Use plain working interiors, tactile switches and practical improvised occupancy details where appropriate.",
        "Use everyday workwear with muted retro colours, natural body language and warm, slightly uneven practical light.",
        "Use ordinary working environments, analogue equipment and an intimate, deadpan documentary viewpoint.",
    ),
    "the-orville": VisualStyle(
        "The Orville",
        "Use expressive sweeping contours, varnished-looking light alloy and carefully integrated practical lighting.",
        "Sweep overlapping ribbon-like hull volumes around a central core, with continuous curved gaps between the ribbons. Keep the principal mission volume distinctive from overhead.",
        "Use open, polished exploratory interiors with curved partitions, warm accents and clear circulation.",
        "Use bright, approachable service tailoring, finely finished fabrics and clean, friendly portrait lighting.",
        "Use optimistic expedition staging, polished practical materials and bright, easy-to-read ensemble composition.",
    ),
    "tron": VisualStyle(
        "Tron",
        "Use precision dark composites, clean topology and narrow luminous accents that plausibly light nearby surfaces.",
        "Make a thin, faceted polygon frame tracing open voids around a more solid operations capsule. Tie the broad planes together with crisp diagonal braces.",
        "Use geometric spaces with light integrated into seams and paths, and physically convincing matte and reflective materials.",
        "Use sharply tailored layers with small luminous details, reflected accent light and realistic fabric and skin.",
        "Use disciplined geometric framing with narrow emissive light and realistic surfaces, reflections and depth.",
    ),
    "westworld": VisualStyle(
        "Westworld",
        "Use exact manufactured surfaces, understated dark trim and carefully arranged modern industrial detail.",
        "Nest manufacturable solid shapes around a strict orthogonal core, with measured seams between stepped outer slabs. Hide the propulsion fit in a recessed throat when practical.",
        "Use sharp modern controls and materials alongside the familiar local vernacular where the setting supports it.",
        "Use meticulously fitted period or modern clothing suited to the role, with restrained photographic portrait light.",
        "Use a composed photographic frame with a contrast between familiar physical settings and refined technology where warranted.",
    ),
}


ADDITIONAL_STYLES = {
    "space-1999": VisualStyle(
        "Space: 1999",
        "Use mineral-white pressure panels, dark isolation joints, exposed fasteners and hard lunar-style light.",
        "Build an open lattice bridge between rounded pressure nodes. Nest the main working body low within the truss and leave service clearances around it.",
        "Use rounded, pale pressure modules, raised lattice walkways and amber instrument strips in a modular base shaped by the site.",
        "Use fitted retro aerospace layers, contrasting collars and restrained fabric accents with hard light softened for the face.",
    ),
    "space-battleship-yamato": VisualStyle(
        "Space Battleship Yamato",
        "Use painted plate steel, broad deck surfaces and real shipyard fabrication detail under directional light.",
        "Give the ship a deep oceanic keel, a high flared prow and terraced dorsal decks. Draw a continuous swept lower line towards the recessed aft drive assembly.",
        "Use stepped terraces that suggest ship decks, sealed metal façades and tall observation levels where the facility inventory supports them.",
        "Use crisp naval-inspired tailoring, a clean silhouette and strong side light, with civilian layers when the posting calls for them.",
    ),
    "mobile-suit-gundam": VisualStyle(
        "Mobile Suit Gundam",
        "Use practical painted aerospace panels, dark structural joints, contrasting access covers and believable service wear.",
        "Build a compact faceted core with broad, angular outrigger shoulders. Step their ends back at different depths and leave clear vertical and horizontal offsets between main volumes.",
        "Use angular structural bays, high-contrast access panels and clear service lanes scaled to the recorded settlement.",
        "Use angular quilting, modular closures and a small bright fabric accent on practical clothing suited to the recorded role.",
    ),
    "legend-of-the-galactic-heroes": VisualStyle(
        "Legend of the Galactic Heroes",
        "Use disciplined panel seams and a refined satin fleet finish, with controlled highlights along long fairings.",
        "Build an elongated tapered hull with a low continuous crest and closely paired longitudinal cheeks. Taper the forward outline and gather rearward mass into a broad, compact propulsion base.",
        "Use long axial approaches, formal symmetry and layered stone or satin-metal façades suited to the settlement's scale.",
        "Use restrained formal fabrics, precise vertical seams and a composed pose in balanced, understated light.",
    ),
    "cowboy-bebop": VisualStyle(
        "Cowboy Bebop",
        "Use faded maritime coatings, oxidised seams, practical work lights and carefully repaired access panels.",
        "Use the silhouette of a converted commercial trawler. Balance a deep blunt prow against an off-centre deckhouse and a wide, low aft working surface.",
        "Use maritime salvage textures, converted service sheds and warm practical fixtures where the inventory supports buildings.",
        "Use individually worn layers, relaxed tailoring and warm, off-axis practical light for a candid portrait.",
    ),
    "starship-troopers": VisualStyle(
        "Starship Troopers",
        "Use dry utilitarian paint, heavy industrial fasteners, tight light pools and subtle miniature-photography texture at convincing scale.",
        "Build a heavy ventral slab under spaced upright dorsal masses. Carve deep transverse setbacks between blocks, keeping the tall sections visibly supported by the lower hull.",
        "Use straight circulation routes, blunt prefabricated structures and overhead work lights adapted to the recorded site.",
        "Use squared shoulders, matte practical fabrics and crisp directional light, with formality appropriate to the actual branch.",
    ),
    "macross": VisualStyle(
        "Macross",
        "Use broad painted armour, recessed inspection seams and dark interior cavity surfaces with restrained aviation-style accents.",
        "Build a fixed fortress-like spine with staggered flank bodies and pronounced gaps. Set back the central forebody so the outer working masses define the profile.",
        "Use layered aviation-inspired construction, deep structural openings and bright inhabited passages where the colony scale supports them.",
        "Use aviation-inspired layer cuts, clean fastening lines and warm reflected light, adapting the wardrobe to the actual role.",
    ),
    "titan-ae": VisualStyle(
        "Titan A.E.",
        "Use abrasion on salvaged alloy, layered heat shielding and warm reflected light over substantial physical structures.",
        "Join unequal curved hull shells at oblique angles to a short central keel. Leave a pronounced diagonal seam between the large working section and a low, tucked propulsion assembly.",
        "Use curved reclaimed-alloy shelters fitted together at oblique angles, with repaired seams and warm reflected light.",
        "Use repaired work layers, contrasting warm cloth and cool fasteners, and reflected light with a natural skin finish.",
    ),
    "treasure-planet": VisualStyle(
        "Treasure Planet",
        "Use warm laminated materials, brushed metal bands and fine hand-finished joinery at realistic spacecraft scale.",
        "Give the hull a raked prow, deep curved keel and high fore and aft volumes separated by a low waist. Express the tall nautical silhouette through fairings and existing structural supports.",
        "Use curved structural ribs, terraced walkways and brass-toned joinery in weatherproof materials suited to the recorded atmosphere.",
        "Use nautical coat lines, layered natural-looking fabrics and subtle metal fastenings, adapted to the recorded duties.",
    ),
    "space-above-and-beyond": VisualStyle(
        "Space: Above and Beyond",
        "Use muted aerospace coatings and prominent service joints, with low-lit machinery apertures and practical manoeuvring light.",
        "Put a slab-sided upper block high over a narrow lower keel. Run long inset side channels between stepped load-bearing ribs and keep the underside open around the working volume.",
        "Use low-profile working structures, enclosed service corridors and recessed maintenance lighting suited to the site's actual facilities.",
        "Use matte service clothing with simple fastenings and low practical light, matching the recorded posting and rank.",
    ),
}


STYLES = SHARED_STYLES | ADDITIONAL_STYLES
NAVAL_TARGETS = frozenset(("ship", "ship-class", "fleet"))
FULL_STYLE_TARGETS = NAVAL_TARGETS | {"colony", "commander", "terraforming", "academy", "sector"}
SUBJECTS = {
    "ship": "ships", "ship-class": "ships", "fleet": "ships",
    "colony": "colony", "commander": "commander", "event": "event", "terraforming": "colony",
    "academy": "colony",
    "sector": "colony",
}


def available_styles(target_kind):
    return STYLES if target_kind in FULL_STYLE_TARGETS else SHARED_STYLES


def manifest(target_kind=None):
    return {"visualStyles": [{"id": key, "label": style.label} for key, style in available_styles(target_kind).items()],
            "defaultVisualStyle": DEFAULT}


def selected(value=None, target_kind=None):
    return choose(available_styles(target_kind), value, "sci-fi visual style")


def ship_geometry(style_id=None):
    """Describe the franchise's structural influence on an original hull."""
    return STYLES[selected(style_id, "ship")].ship_geometry


def direction(style_id, target_kind, *, include_geometry=True):
    style = STYLES[selected(style_id, target_kind)]
    cues = getattr(style, SUBJECTS.get(target_kind, "event"))
    if target_kind in NAVAL_TARGETS and include_geometry:
        cues = ("Use the following geometry for hulls designed from the recorded role and fittings, "
                "where no exact class image is supplied. " + style.ship_geometry + " " + cues)
    return (
        f"Photorealistic cinematic image. Visual style: {style.label}. {cues} "
        "Use believable lighting, surfaces and camera optics. Preserve recorded conditions and the exact designs and "
        "markings of supplied references. Use original campaign characters, costumes, props, insignia and compositions."
    )
