"""Choose a fictional colony presentation without altering synced evidence."""

import json

from typing import NamedTuple

from event_reports import text
from source import ArchiveError
from survey_report import calendar, display_date, validate_baseline


THEMES = {
    "record-led": ("As recorded", "Use the recorded scale and functions. Keep the style restrained where details are unknown."),
    "frontier-western": ("Frontier Western", "Use a rugged backwater aesthetic with practical prefab shelters, dusty work yards and weathered finishes where the landscape supports them."),
    "industrial-company": ("Industrial company town", "Use utilitarian work quarters, service gantries and heavy industrial materials around recorded facilities."),
    "research-enclave": ("Research enclave", "Give any recorded research facilities the feel of a remote observatory or scientific field campus."),
    "orbital-crossroads": ("Spaceport crossroads", "Use compact, layered transport architecture and strong wayfinding shapes around recorded logistics facilities."),
    "historic-civic": ("Historic civic centre", "Use enduring stone or metal civic architecture, formal public spaces and visible layers of settlement history as a visual treatment."),
    "garden-settlement": ("Garden settlement", "Use an open, low-rise settlement aesthetic around the permitted ecology. Use courtyards and sheltered landscape where the environment requires it."),
    "arcology-metropolis": ("Arcology metropolis", "Use a dense, vertical city aesthetic with walkways and integrated services wherever the recorded population and facilities support it."),
    "hypertech-utopia": ("Hyper-tech utopia", "Use a luminous, advanced civic aesthetic with elegant structures, clean transport forms and open public space at the recorded scale."),
    "salvage-yard": ("Salvage settlement", "Use repaired cladding, repurposed modules and exposed service frames. Suggest adaptation through materials and architecture."),
    "cooperative-commonwealth": ("Cooperative settlement", "Use modest communal courtyards, repeated modular dwellings and shared workspaces where settlement scale supports them."),
    "underground-refuge": ("Subsurface refuge", "Use recessed entryways, excavated volumes and light wells where the documented terrain allows a sheltered settlement."),
    "arid-caravan": ("Arid trade post", "Use compact shaded passages, wind screens, layered canopies and dust-resistant finishes wherever recorded conditions permit."),
    "polar-enclave": ("Polar enclave", "Use low insulated forms, elevated connections and warm service lighting suited to a remote cold-climate settlement. Follow the recorded temperature and terrain."),
    "coastal-harbour": ("Coastal harbour town", "Use clustered harbour-like forms and weatherproof facades. Place them on an actual shore only if the recorded hydrosphere supports it."),
    "agricultural-terraces": ("Terraced cultivation", "Use terraced geometry around recorded agricultural or environmental facilities. Apply the forms to sheltered landscaping if open cultivation is implausible."),
    "corporate-city": ("Corporate city", "Use ordered plazas, severe glass and metal elevations and consistent industrial finishes. Let the architecture suggest a corporate aesthetic without assigning ownership."),
    "retro-space-age": ("Retro space age", "Use rounded modules, enamel panels, antenna silhouettes and warm analog lighting. Fit their scale to the documented settlement."),
    "civic-monumental": ("Monumental capital", "Use axial plans, broad civic approaches and substantial materials where the record supports that scale. Express the style through a single focal building at small sites."),
    "adaptive-ecotech": ("Adaptive eco-tech", "Use responsive shading, material reuse and architecture fitted to terrain. Treat visible greenery according to the selected biosphere."),
    "frontier-fort": ("Fortified frontier", "Use protected courtyards, recessed openings and compact defensive architecture. Include specific documented installations where available."),
    "cliffside-galleries": ("Cliffside galleries", "Fit stacked galleries and protected walkways to recorded steep terrain. Keep the structures compact on gentler ground."),
    "expedition-camp": ("Expedition camp", "Arrange documented facilities in a compact cluster of low, detachable field modules with sheltered connections."),
    "geodesic-habitats": ("Geodesic habitats", "Cluster faceted shells and short enclosed corridors around the recorded site functions. Keep the structures at the documented scale."),
    "ring-plan": ("Ring-plan settlement", "Use curved building bands around a central sheltered court, with radial walkways where the site scale supports them."),
    "elevated-platforms": ("Elevated platforms", "Group documented structures on raised platforms with clear space underneath. Base supports and elevation on the terrain and site scale."),
    "arcaded-district": ("Arcaded district", "Use continuous covered walkways, narrow passages and layered overhangs around the recorded facilities."),
    "cloistered-settlement": ("Cloistered settlement", "Use inward-facing courtyards, recessed entrances and quiet passageways. Adapt the layout to the recorded facilities."),
    "neon-district": ("Neon street district", "Use close-set facades, deep overhangs and practical coloured lighting. Keep the density and visible activity appropriate to the site."),
    "solar-modernist": ("Solar modernism", "Use broad sunshades, low profiles and repeated angled fins. Include power installations only where the record supports them."),
}
BIOSPHERES = {
    "survey": ("Follow planetary survey", "Follow the archived ecological assessment where available."),
    "barren": ("Barren landscape", "Depict a visibly lifeless exterior. Use the recorded geology and atmosphere as the setting."),
    "microbial": ("Microbial frontier", "Suggest the selected interpretation with subtle surface films or mineral staining in suitable habitats. Keep larger life out of view."),
    "sparse-native": ("Sparse alien ecology", "Suggest isolated, low-profile native growth in the more sheltered niches allowed by the environment."),
    "lush-alien": ("Lush alien ecology", "Use a rich alien ecosystem only where the physical environment could support the look. In extreme conditions, frame this as imagined sheltered habitat."),
    "introduced": ("Introduced Earthlike greenery", "Show familiar greenery as an introduced element contained within compatible cultivated spaces where necessary."),
    "managed": ("Managed habitats", "Use contained or sheltered, carefully arranged green spaces as a visual treatment where colony scale and conditions support them."),
    "lichen-tundra": ("Lichen tundra", "Imagine patchy crusts and cushion-like growth in suitable exposed terrain, or in sheltered test plots under extreme conditions."),
    "lichen-desert": ("Desert biological crusts", "Imagine fine branching dark crusts, seasonal blooms and scattered hardy growth at sheltered edges. Fit exterior life to the environment."),
    "crystal-reef": ("Reef-like alien life", "Imagine branching, mineral-like organisms in a suitable aquatic or sheltered setting. Keep visible rock and biology visually distinguishable."),
    "fungal-woodland": ("Fungal woodland", "Imagine layered, spore-bearing forms and branching mats in compatible habitats. In extreme conditions, confine the treatment to sheltered spaces."),
    "tidal-ecology": ("Tidal ecology", "Imagine banded intertidal growth, drifting mats and pools at a documented shore or in a contained habitat. Respect the recorded hydrosphere."),
    "pelagic-life": ("Open-water ecology", "Imagine large shapes just below the water's surface or suspended microscopic blooms. Evoke this through a contained aquatic habitat where there is no confirmed ocean."),
    "subsurface-life": ("Subsurface ecology", "Imagine sheltered microbial or low-profile growth in shaded fissures and caverns. Keep the open surface consistent with the recorded conditions."),
    "bioluminescent-life": ("Bioluminescent ecology", "Imagine limited biological light in low-light niches or contained exhibits. Keep daylight colours and ambient light plausible."),
    "seasonal-bloom": ("Seasonal bloom", "Imagine brief pulses of low vegetation or filament growth in compatible terrain, with perennial life restricted to sheltered niches."),
    "hydroponic-crops": ("Hydroponic crops", "Use clearly cultivated life in sheltered racks or growing bays at a believable scale. Keep it recognisable as introduced agriculture."),
    "rewilded-enclosures": ("Rewilded enclosures", "Imagine complex introduced ecosystems growing in managed reserves or contained habitat where the site can support them."),
    "terraforming-trials": ("Terraforming trials", "Imagine carefully bounded experimental plots. Include infrastructure only where the recorded facilities support it, and keep original conditions legible outside the plots."),
    "restoration-mosaic": ("Ecological restoration mosaic", "Imagine a patchwork of protected and recovering habitats, visually separating managed restoration from existing terrain."),
    "glacial-edge": ("Glacial edge blooms", "Imagine thin coloured growth in compatible ice margins or sheltered cold exhibits. Preserve the documented distribution of ice."),
    "kelp-forest": ("Kelp forests", "Imagine tall anchored fronds in compatible waters. Use a contained aquatic habitat where such waters are unsupported."),
    "dryland-rosettes": ("Dryland rosettes", "Imagine scattered rosettes with thick leaves in sheltered dry ground or contained displays. Keep surrounding terrain sparse."),
    "floating-wetland": ("Floating wetland mats", "Imagine low floating vegetation with root curtains in compatible still water or a contained basin. Follow the recorded hydrosphere."),
    "geothermal-oasis": ("Geothermal oasis", "Imagine compact growth around known warm springs, or use a sheltered exhibit. Keep undocumented vents and springs out of the landscape."),
    "cloud-forest": ("Cloud forest", "Imagine close layers of mossy growth and drip-catching foliage in compatible humid terrain or a misted enclosure."),
    "highland-meadow": ("Highland meadow", "Imagine low wind-shaped grasses and flowers in compatible uplands. Use enclosed beds if the exterior is unsuitable."),
    "glasshouse-orchards": ("Glasshouse orchards", "Imagine ordered rows of introduced trees under shelter. Keep their scale appropriate to the recorded colony."),
    "giant-frond-groves": ("Giant frond groves", "Imagine spaced groves of broad fronds raised on branching stems in compatible habitat or a sheltered display."),
    "salt-flat-halos": ("Salt-flat halos", "Imagine thin rings of vividly coloured growth around documented briny margins, or evoke them in a small contained exhibit."),
}
DEFAULT_THEME = "record-led"
DEFAULT_BIOSPHERE = "survey"
DEFAULT_REPORT_STYLE = "archive-profile"


class ReportStyle(NamedTuple):
    label: str
    direction: str
    heading: str
    opening: str = ""
    priorities: tuple[str, ...] = ()


REPORT_STYLES = {
    "archive-profile": ReportStyle(
        "Archive profile", "Use a measured register entry covering the settlement and its role.", "Colony assessment",
    ),
    "governors-brief": ReportStyle(
        "Governor's briefing",
        "Lead with settlement status, administration and recorded capacity. Write for an official reviewing the posting.",
        "Briefing for the governor", "The current administrative record for {name} is summarised here.",
        ("Settlement record", "Colony classification"),
    ),
    "planning-dossier": ReportStyle(
        "Infrastructure planning dossier",
        "Read the recorded installations as a planning baseline. Emphasise dependencies supported by the record.",
        "Infrastructure baseline", "The recorded installations at {name} provide a baseline for infrastructure planning.",
        ("Facility inventory", "Shipyards", "Environment"),
    ),
    "field-dispatch": ReportStyle(
        "Field dispatch",
        "Open with place and setting. Use concise observational language and treat unknown environmental detail carefully.",
        "Field dispatch", "This dispatch covers the terrain, settlement and recorded facilities of {name}.",
        ("Environment", "Settlement record"),
    ),
    "fiscal-register": ReportStyle(
        "Economic register",
        "Focus on documented stockpiles and economic installations. Use register language and avoid estimates of unobserved output.",
        "Economic overview", "The installation and inventory records provide an economic snapshot of {name}.",
        ("Stockpiles", "Shipyards", "Facility inventory"),
    ),
    "survey-companion": ReportStyle(
        "Survey companion",
        "Introduce the relationship between the settlement and the surveyed world. Elevate any recorded environmental limitations.",
        "Environmental assessment", "The site record for {name} is presented alongside the available planetary survey evidence.",
        ("Planetary survey context", "Environment", "Colony classification"),
    ),
    "facility-register": ReportStyle(
        "Installation register",
        "Use tight inventory language. Lead with the facility mix and any role directly supported by it.",
        "Installation summary", "The register lists the available installation holdings and designated role of {name}.",
        ("Facility inventory", "Colony classification"),
    ),
    "civic-gazette": ReportStyle(
        "Civic gazette",
        "Write for a civilian reader. Lead with people, settlement role and the recorded political status in plain language.",
        "The settlement in brief", "This local profile brings together the people, place and public record of {name}.",
        ("Settlement record", "Environment", "Colony classification"),
    ),
    "frontier-logbook": ReportStyle(
        "Frontier logbook",
        "Write a compact dated log entry. Concentrate on the recorded state of the outpost at that moment.",
        "Settlement log entry", "Log entry for {name}. The record below captures the settlement at the time of the snapshot.",
        ("Colony classification", "Environment", "Facility inventory"),
    ),
    "atlas-entry": ReportStyle(
        "Settlement atlas entry",
        "Write a geographic profile that foregrounds the host body, system and settlement footprint.",
        "Atlas entry", "The settlement atlas indexes {name} by its host world and system.",
        ("Environment", "Planetary survey context", "Settlement record"),
    ),
    "archival-abstract": ReportStyle(
        "Archival abstract",
        "Use a concise register summary led by the settlement designation, then capsule the available population and role.",
        "Summary of record", "This abstract extracts the key fields of the archive record for {name}.",
        ("Colony classification", "Settlement record", "Planetary survey context"),
    ),
}
ASSESSMENTS = {
    "native-life": "The archived survey indicates a native biosphere.",
    "sterile": "The archived survey did not indicate a native biosphere.",
    "undetermined": "The archived survey leaves native biosphere status undetermined.",
}


def survey_biosphere(conn, record, body_id, system_id, date):
    """Read dated ecological evidence only from the matching body and stellar host."""
    from dossier import context, report_rows

    campaign = record["campaign"]
    body = campaign["bodies"].get(str(body_id))
    if not body or body["systemId"] != system_id:
        return None
    selection = context(record, body_id)[4]
    latest_date = calendar(date)
    for row in report_rows(conn, body_id, selection, active_only=True):
        if not row["document"]:
            continue
        baseline = json.loads(row["document"]).get("baseline")
        if not validate_baseline(baseline):
            continue
        initial_date = calendar(baseline.get("initialDate"))
        survey_date = calendar(row["game_date"]) or initial_date
        if latest_date and survey_date and survey_date > latest_date:
            continue
        if latest_date and initial_date and initial_date > latest_date:
            continue
        ecology = baseline["ecologicalBaseline"]
        status = baseline["nativeStatus"]
        introductions = []
        for item in ecology["introductions"]:
            if not isinstance(item, dict):
                continue
            description = text(item.get("description"), 120)
            source = text(item.get("source"), 80)
            if description and source:
                introductions.append({"description": description, "source": source})
                if len(introductions) == 3:
                    break
        return {
            "reportId": row["id"], "gameDate": survey_date.isoformat() if survey_date else None,
            "nativeStatus": status, "originConfidence": baseline["originConfidence"],
            "assessment": ASSESSMENTS[status],
            "functionalEcology": text(ecology.get("functionalEcology"), 460) or None,
            "uncertainty": text(ecology.get("uncertainty"), 200) or None, "introductions": introductions,
        }
    return None


def survey_summary(survey):
    if not survey:
        return "No matching archived biosphere assessment is available. Native life remains unspecified."
    date = display_date(survey.get("gameDate"))
    assessment = survey["assessment"]
    if date:
        assessment = f"Survey dated {date}. {assessment}"
    if survey["originConfidence"] == "interpretive":
        assessment += " The survey labels this an interpretation."
    return assessment


def choice(catalogue, requested, fallback, message):
    if requested is None:
        return fallback
    if not isinstance(requested, str) or requested not in catalogue:
        raise ArchiveError("input_invalid", message)
    return requested


def selections(theme=None, biosphere=None, inherited=None):
    inherited = inherited or {}
    inherited_theme = inherited.get("theme")
    inherited_biosphere = inherited.get("biosphere")
    theme = choice(THEMES, theme, inherited_theme if inherited_theme in THEMES else DEFAULT_THEME,
                   "Choose a supported colony settlement theme.")
    biosphere = choice(BIOSPHERES, biosphere, inherited_biosphere if inherited_biosphere in BIOSPHERES else DEFAULT_BIOSPHERE,
                       "Choose a supported colony biosphere treatment.")
    return {"theme": theme, "themeLabel": THEMES[theme][0], "themeDirection": THEMES[theme][1],
            "biosphere": biosphere, "biosphereLabel": BIOSPHERES[biosphere][0], "biosphereDirection": BIOSPHERES[biosphere][1]}


def manifest(survey=None, inherited=None):
    active = selections(inherited=inherited)
    return {
        "themes": [{"id": key, "label": label} for key, (label, _direction) in THEMES.items()],
        "defaultTheme": active["theme"],
        "biospheres": [{"id": key, "label": label} for key, (label, _direction) in BIOSPHERES.items()],
        "defaultBiosphere": active["biosphere"], "surveyBiosphereSummary": survey_summary(survey),
    }


def report_style(value=None):
    return choice(REPORT_STYLES, value, DEFAULT_REPORT_STYLE, "Choose a supported colony report style.")


def report_styles():
    return {
        "reportStyles": [{"id": key, "label": style.label} for key, style in REPORT_STYLES.items()],
        "defaultReportStyle": DEFAULT_REPORT_STYLE,
    }


def biosphere_instruction(creative, survey):
    if creative["biosphere"] != DEFAULT_BIOSPHERE:
        return ("Treat the selected biosphere as an alternate artistic interpretation, never a surveyed condition. "
                + creative["biosphereDirection"])
    if not survey or survey["nativeStatus"] == "undetermined":
        return "Keep native life visually unspecified."
    if survey["nativeStatus"] == "sterile":
        return "Do not depict a native biosphere. Keep any speculative landscaping outside the image."
    return ("Suggest the survey's native ecosystem within the measured environment. "
            "Treat any visible organisms as a cautious illustration of the archived assessment.")
