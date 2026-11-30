"""Photorealistic science fiction design references for campaign artwork."""

from typing import NamedTuple

from creative_choices import selected as choose


class VisualStyle(NamedTuple):
    label: str
    ships: str
    colony: str
    commander: str
    event: str


DEFAULT = "archive-realism"
STYLES = {
    DEFAULT: VisualStyle(
        "Archive realism",
        "Use plausible materials and service details suited to the recorded design and role.",
        "Use practical structures and believable materials suited to the recorded site and its purpose.",
        "Use credible fabrics and equipment suited to the documented job, with natural skin texture.",
        "Use observational framing and lighting consistent with the recorded setting.",
    ),
    "star-trek": VisualStyle(
        "Star Trek",
        "Use streamlined research-led engineering, pale ceramic skins, integrated lighting and refined seams.",
        "Use spacious civic architecture, generous windows, clean finishes and inviting workspaces.",
        "Use tailored service clothing with restrained colour blocking, soft practical light and an attentive posture.",
        "Use a clean exploratory setting, bright practical lighting and a composed camera at crew level.",
    ),
    "star-wars": VisualStyle(
        "Star Wars",
        "Use a lived-in finish with layered plating, inset machinery, heat staining and visibly serviced joints.",
        "Use weathered masonry, reused metal fittings, crowded service areas and practical local shading.",
        "Use layered workwear, worn hardware and a strong silhouette, with tactile, individually weathered fabrics.",
        "Use a lived-in space-opera setting, practical equipment, physical wear and expressive directional light.",
    ),
    "the-expanse": VisualStyle(
        "The Expanse",
        "Use exposed load-bearing structures, pressure sections, radiator panels and crisp vacuum lighting.",
        "Use stacked pressure-rated construction, sealed connectors and visible service access.",
        "Use durable workwear and pressure-compatible fittings suited to the posting, with natural practical light.",
        "Use grounded hard-science realism: functional spaces, consequential scale and strong light falloff.",
    ),
    "babylon-5": VisualStyle(
        "Babylon 5",
        "Use strongly differentiated shapes, geometric panel rhythm and deep, jewel-toned practical accents.",
        "Use layered concourses, broad structural arches and strong colour cues between public and service spaces.",
        "Use structured garments with distinctive collars or layered fabrics, backed by rich practical colour.",
        "Use layered diplomatic or station interiors where relevant, theatrical practical lighting and clear spatial depth.",
    ),
    "stargate": VisualStyle(
        "Stargate",
        "Use angular expedition hardware, practical aerospace paneling and occasional restrained stone-like textures.",
        "Juxtapose compact expedition equipment or industrial construction with existing terrain and historical materials.",
        "Use practical expedition layers and field equipment where consistent with the posting, under direct photographic light.",
        "Combine a field-expedition camera with a sense of archaeological scale when supported by the location.",
    ),
    "battlestar-galactica": VisualStyle(
        "Battlestar Galactica",
        "Use carrier-like serviceability, substantial protective forms, hand-worked plating and muted military tones.",
        "Use utilitarian bulkheads, practical safety lighting, maintenance wear and inhabited working spaces.",
        "Use duty-worn fabrics, restrained tailoring, and subdued practical light with natural expression.",
        "Use embedded documentary framing, industrial surfaces and subdued light that feels available on location.",
    ),
    "2001-space-odyssey": VisualStyle(
        "2001: A Space Odyssey",
        "Use restrained geometric modules, clean white finishes, ordered apertures and crisp reflections in hard sunlight.",
        "Use precise modular interiors, bright diffused lighting and a disciplined mid-century space-age palette.",
        "Use pristine, simply tailored expedition clothing, with quiet symmetry and even architectural light.",
        "Use deliberate symmetry, spacious framing and calm, clinically bright spacecraft or architectural lighting.",
    ),
    "alien": VisualStyle(
        "Alien",
        "Use heavy industrial shells, ribbed service channels, chunky fittings and practical pools of light.",
        "Use damp or scuffed industrial surfaces where plausible, recessed machinery and isolated maintenance lights.",
        "Use work-issued layers with tactile wear, minimal insignia and subdued light from nearby equipment.",
        "Use tight industrial framing, aged equipment and low-key practical light fitted to the documented event.",
    ),
    "blade-runner": VisualStyle(
        "Blade Runner",
        "Use dark technical surfaces, focused accent light and striking silhouettes against layered urban or orbital depth.",
        "Use dense layered architecture where settlement size supports it, with coloured signs and glass reflections.",
        "Use textural outerwear, understated tailoring, coloured reflections and sharp contrast at face level.",
        "Use urban noir lighting and layers of reflected colour where compatible with the recorded environment.",
    ),
    "district-9": VisualStyle(
        "District 9",
        "Use irregular panel weathering, repair patches and harsh daylight on physically plausible materials.",
        "Use improvised enclosures, visibly repurposed fittings and blunt practical shelter design where appropriate.",
        "Use ordinary institutional or field workwear in natural light, with an unposed documentary presence.",
        "Use field-report framing, harsh daylight and the texture of real infrastructure and everyday work.",
    ),
    "doctor-who": VisualStyle(
        "Doctor Who",
        "Use unexpected but coherent geometry, expressive accents and physical fabrication details.",
        "Use contrasting periods of architecture and inventive practical interiors adapted to the actual site.",
        "Use a distinctive ensemble mixing period touches and contemporary fabrics, with warmer character lighting.",
        "Use an unusual practical setting, expressive colour and character-scale wonder grounded in the recorded situation.",
    ),
    "dune": VisualStyle(
        "Dune",
        "Use monumental shapes, austere apertures, muted stone or dark metal finishes and a strong reading of scale.",
        "Use monumental, climate-responsive volumes with deep shadow, carved-looking surfaces and severe geometry.",
        "Use layered or sculptural tailoring in mineral colours, with ceremonial poise where the role supports it.",
        "Use restrained colour, hard directional light and architectural scale appropriate to the recorded setting.",
    ),
    "elysium": VisualStyle(
        "Elysium",
        "Use clean orbital-grade finishes for well-maintained systems and conspicuous practical hardware for service vessels.",
        "Use sharply readable functional infrastructure and a contrast of polished and worn surfaces where compatible.",
        "Use contemporary-looking construction or civic fabrics, with practical hardware and bright natural exposure.",
        "Use high-contrast location photography and a clear distinction between refined and working environments where recorded.",
    ),
    "farscape": VisualStyle(
        "Farscape",
        "Use biomorphic curves, tactile layered surfaces and irregular silhouettes over credible built structures.",
        "Use unusual organic contours in real materials, varied colour and hand-finished details.",
        "Use asymmetrical layered fabrics, rich colour and physical costume textures suitable for the actual character.",
        "Use lively practical lighting, eccentric material combinations and an intimate camera among the participants.",
    ),
    "firefly": VisualStyle(
        "Firefly",
        "Use compact utility geometry, replaceable weathered cladding, workshop finishes and warm work lights.",
        "Use frontier construction, practical shade, exposed repairs and a tactile wood-and-metal material palette.",
        "Use practical frontier layers and work boots, with worn but cared-for fabrics and warm natural light.",
        "Use intimate frontier framing, warm practical light and a modest working environment where the record supports it.",
    ),
    "for-all-mankind": VisualStyle(
        "For All Mankind",
        "Use plausible programme hardware, insulation blankets, bolted pressure modules and clear service access.",
        "Use pragmatic habitat pressure sections, service tracks, seals and equipment shaped by the recorded conditions.",
        "Use period-inflected aerospace field clothing, practical equipment and straightforward documentary lighting.",
        "Use a credible mission-documentary look with period-influenced screens and utilitarian operations spaces.",
    ),
    "foundation": VisualStyle(
        "Foundation",
        "Use ambitious monumental silhouettes, precise dark surfaces and refined architectural light features.",
        "Use procession-scale architecture, deliberate geometric repetition and fine surface craftsmanship where appropriate.",
        "Use impeccably structured ceremonial or academic tailoring, with sculptural posture and balanced architectural light.",
        "Use measured, elegant camera placement in imposing engineered spaces, with restrained atmospheric depth.",
    ),
    "interstellar": VisualStyle(
        "Interstellar",
        "Use plausible expedition hardware, orderly modules, insulation and broad, physically credible natural light.",
        "Use spare practical infrastructure with clear sightlines into the local landscape and environmental conditions.",
        "Use understated expedition layers, gently weathered material and available light with a quiet natural performance.",
        "Set intimate practical foreground detail against the vast scale of the recorded environment.",
    ),
    "lost-in-space": VisualStyle(
        "Lost in Space",
        "Use expedition-ready modular forms, clean pressure surfaces, articulated access and convincing equipment detail.",
        "Use protective compact habitats and adaptable equipment arranged around the site's actual terrain and conditions.",
        "Use clean expedition layers and task-specific equipment, with broad natural light or warm habitat illumination.",
        "Use a clear adventure-film composition, tactile expedition equipment and readable environmental scale.",
    ),
    "mad-max": VisualStyle(
        "Mad Max",
        "Use salvaged-looking panels, heavy fabricated fasteners and visible repair craftsmanship where the condition supports it.",
        "Use rugged improvised structures, patched surfaces and forceful silhouettes adapted to local conditions.",
        "Use repurposed functional gear and hand-repaired layers, rendered with hard light and tactile materials.",
        "Use dynamic practical framing, strong silhouettes and a dry, hard-light look where the evidence permits it.",
    ),
    "red-dwarf": VisualStyle(
        "Red Dwarf",
        "Use retro industrial panelling, practical bulky components, scuffed enamel and straightforward work lights.",
        "Use plain working interiors, tactile switches and practical improvised occupancy details where appropriate.",
        "Use everyday workwear with muted retro colours, natural body language and warm, slightly uneven practical light.",
        "Use ordinary working environments, analogue equipment and an intimate, deadpan documentary viewpoint.",
    ),
    "the-orville": VisualStyle(
        "The Orville",
        "Use expressive sweeping contours, varnished-looking light alloy and carefully integrated practical lighting.",
        "Use open, polished exploratory interiors with curved partitions, warm accents and clear circulation.",
        "Use bright, approachable service tailoring, finely finished fabrics and clean, friendly portrait lighting.",
        "Use optimistic expedition staging, polished practical materials and bright, easy-to-read ensemble composition.",
    ),
    "tron": VisualStyle(
        "Tron",
        "Use precision dark composites, clean topology and narrow luminous accents that plausibly light nearby surfaces.",
        "Use geometric spaces with light integrated into seams and paths, and physically convincing matte and reflective materials.",
        "Use sharply tailored layers with small luminous details, reflected accent light and realistic fabric and skin.",
        "Use disciplined geometric framing with narrow emissive light and realistic surfaces, reflections and depth.",
    ),
    "westworld": VisualStyle(
        "Westworld",
        "Use exact manufactured surfaces, understated dark trim and carefully arranged modern industrial detail.",
        "Use sharp modern controls and materials alongside the familiar local vernacular where the setting supports it.",
        "Use meticulously fitted period or modern clothing suited to the role, with restrained photographic portrait light.",
        "Use a composed photographic frame with a contrast between familiar physical settings and refined technology where warranted.",
    ),
}


SUBJECTS = {
    "ship": "ships", "ship-class": "ships", "fleet": "ships",
    "colony": "colony", "commander": "commander", "event": "event",
}


def manifest():
    return {"visualStyles": [{"id": key, "label": style.label} for key, style in STYLES.items()],
            "defaultVisualStyle": DEFAULT}


def selected(value=None):
    return choose(STYLES, value, "sci-fi visual style")


def direction(style_id, target_kind):
    style = STYLES[selected(style_id)]
    cues = getattr(style, SUBJECTS.get(target_kind, "event"))
    return (
        f"Photorealistic cinematic image. Visual style: {style.label}. {cues} "
        "Use believable lighting, surfaces and camera optics. Preserve recorded conditions and the exact designs and "
        "markings of supplied references. Use original campaign characters, costumes, props, insignia and compositions."
    )
