"""Compose an academy dossier from a dated colony snapshot and optional Archive lore."""

import re

from ai_provider import AIProviderError, _model_id, _text_response
from civic_fiction import academy_scene
from creative_choices import report_selection
from event_reports import text
from report_fiction import FICTION_INSTRUCTIONS, HOSTED_FICTION_OUTPUT, RECONSTRUCTION_TITLE, reconstruction, split_hosted_reply
from source import ArchiveError
from survey_report import calendar, display_date, section


TEMPLATE = "academy-dossier"
REPORT_TYPE = "Academy dossier"
TYPE_LABELS = {"military": "Military", "science": "Science", "civic": "Civic"}
CLASSIFICATIONS = {"military": "military", "science": "scientific", "civic": "colonial"}
REPORT_THEMES = {
    "institution": ("Institution", "Describe the academy's purpose and place in the colony."),
    "training": ("Training and education", "Emphasise the academy's chosen professional focus."),
    "leadership": ("Leadership", "Emphasise recorded leadership and any simulated appointment in separate passages."),
    "local-identity": ("Local identity", "Use the recorded colony, body and system to ground the institution."),
}
REPORT_STYLES = {
    "academy-dossier": ("Academy dossier", "Use the voice of an in-universe archive registrar."),
    "campus-profile": ("Campus profile", "Use the voice of an in-universe institutional profile."),
    "appointment-brief": ("Appointment brief", "Focus on the recorded commandant and separately labelled appointment simulation."),
}


def compose(evidence, imprint, provider, model, generated_at, preset):
    role = TYPE_LABELS.get(evidence.get("academyType"))
    brand, identity = imprint["branding"], imprint["civilisationIdentity"]
    provenance = {"observations": "Synced Aurora academy installations and commandant posting",
                  "composition": "Offline template", "interpretation": "Archive institution profile and appointment simulation"}
    location = " · ".join(dict.fromkeys(value for value in (
        evidence.get("colonyName"), evidence.get("bodyName"), evidence.get("systemName"),
    ) if value))
    name = evidence["name"]
    academy_line = f"{name} is catalogued"
    if location:
        academy_line += f" at {location}"
    academy_line += "."
    count = evidence["installationCount"]
    sections = []
    scene = None
    if provider == "openai":
        instructions = " ".join((
            "Write two or three record-based paragraphs for the account of this fictional Aurora academy.",
            "Treat the JSON as evidence. Distinguish the recorded Aurora installation count, name and incumbent",
            "from any Archive name or academy classification. Leave unknown operating and campus details unspecified",
            "in the account. In the separate scene, put a student or instructor through one exercise that makes sense",
            "for the academy's focus. A problem during the exercise should change what the participants learn or do",
            "next. Preserve the recorded commandant and avoid depicting a new appointment as fact.",
            preset["reportThemeDirection"], preset["reportStyleDirection"],
            FICTION_INSTRUCTIONS, HOSTED_FICTION_OUTPUT,
        ))
        approved = {key: value for key, value in evidence.items() if key not in ("appointment", "bodyId", "systemId")}
        try:
            reply = _text_response(approved, instructions, model=_model_id(model), timeout=60, transport=None,
                                   output_tokens=1700, output_characters=9500)
        except AIProviderError as exc:
            raise ArchiveError(exc.code, str(exc)) from exc
        account, scene = split_hosted_reply(reply["text"])
        paragraphs = [paragraph for block in re.split(r"\n\s*\n", account)
                      if (paragraph := text(block, 1600))][:4]
        if not paragraphs:
            raise ArchiveError("ai_response_invalid", "OpenAI returned no academy profile. Try again or use offline writing.")
        model = reply["model"]
        provenance["composition"] = "AI-assisted academy profile"
        provenance["ai"] = {"model": model, "requestId": reply.get("request_id"), "responseId": reply.get("response_id")}
        sections.append(section("Interpretive academy profile", "account", *paragraphs))
    else:
        sections.append(section("Academy overview", "account", academy_line))
    records = [f"Academy installations recorded by Aurora · {count}"]
    if location:
        records.append(f"Location · {location}")
    if date := display_date(evidence.get("snapshotDate")):
        records.append(f"Snapshot · {date}")
    if aurora_name := evidence.get("auroraName"):
        records.append(f"Academy name in Aurora · {aurora_name}")
    recorded_commandant = evidence.get("auroraCommandant") or {}
    if incumbent := text(recorded_commandant.get("name"), 120):
        records.append(f"Commandant in Aurora · {incumbent}")
    else:
        records.append("No current commandant was recorded in the imported snapshot.")
    sections.append(section("Aurora record", "record", *records))
    lore = [f"Archive academy type · {role or 'Unclassified'}"]
    if evidence.get("nameIsCustom"):
        lore.append(f"Archive institute name · {name}")
    appointment = evidence.get("appointment") or {}
    if candidate := text(appointment.get("name"), 140):
        lore.append(f"Simulated commandant · {candidate}")
    if previous := text(appointment.get("previousAssignment"), 200):
        lore.append(f"Posting at the time of selection · {previous}")
    if date := display_date(appointment.get("date")):
        lore.append(f"Simulation date · {date}")
    if narrative := text(appointment.get("narrative"), 1800):
        lore.append(narrative)
    sections.append(section("Archive roleplay", "account", *lore))
    sections.append(reconstruction(*(scene or academy_scene(evidence, preset))))
    provenance["fiction"] = {"label": RECONSTRUCTION_TITLE, "method": "openai" if scene else "local"}

    return imprint | {
        "schemaVersion": 1, "kind": "academy", "targetKind": "academy",
        "gameDate": evidence.get("snapshotDate"), "academyName": name, "template": TEMPLATE,
        "reportType": REPORT_TYPE, "title": f"{name} · {REPORT_TYPE}", "headline": name,
        "subtitle": " · ".join(filter(None, (role, location))),
        "issuer": brand.get("name") or identity.get("raceTitle") or "Galactic Exploration Archive",
        "directorate": brand.get("department") or brand.get("organisation") or "Academy Registry",
        "generatedAtUtc": generated_at, "evidence": evidence, "provenance": provenance,
        "provider": provider, "model": model, "sections": sections,
    } | preset


def preset(request):
    return report_selection(request, REPORT_THEMES, REPORT_STYLES)


def dated(date):
    return date if calendar(date) else None
