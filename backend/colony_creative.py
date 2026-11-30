"""Choose a fictional colony presentation without altering synced evidence."""

import json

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
}
BIOSPHERES = {
    "survey": ("Follow planetary survey", "Follow the archived ecological assessment where available."),
    "barren": ("Barren landscape", "Depict a visibly lifeless exterior. Use the recorded geology and atmosphere as the setting."),
    "microbial": ("Microbial frontier", "Suggest the selected interpretation with subtle surface films or mineral staining in suitable habitats. Keep larger life out of view."),
    "sparse-native": ("Sparse alien ecology", "Suggest isolated, low-profile native growth in the more sheltered niches allowed by the environment."),
    "lush-alien": ("Lush alien ecology", "Use a rich alien ecosystem only where the physical environment could support the look. In extreme conditions, frame this as imagined sheltered habitat."),
    "introduced": ("Introduced Earthlike greenery", "Show familiar greenery as an introduced element contained within compatible cultivated spaces where necessary."),
    "managed": ("Managed habitats", "Use contained or sheltered, carefully arranged green spaces as a visual treatment where colony scale and conditions support them."),
}
DEFAULT_THEME = "record-led"
DEFAULT_BIOSPHERE = "survey"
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
    for row in report_rows(conn, body_id, selection):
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
