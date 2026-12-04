"""Write dated sector reports using synced records and separately identified Archive lore."""

import re

from ai_provider import AIProviderError, _model_id, _text_response
from civic_fiction import sector_scene
from creative_choices import report_selection
from event_reports import text
from report_fiction import FICTION_INSTRUCTIONS, HOSTED_FICTION_OUTPUT, RECONSTRUCTION_TITLE, reconstruction, split_hosted_reply
from source import ArchiveError
from survey_report import display_date, section


TEMPLATE = "sector-report"
REPORT_TYPE = "Sector report"
REPORT_THEMES = {
    "sector-overview": ("Sector overview", "Profile the sector's recorded membership and role."),
    "development": ("Development", "Emphasise recorded population, settlement and development roles."),
    "administration": ("Administration", "Emphasise the headquarters and recorded governor."),
    "frontier": ("Frontier outlook", "Describe the reach and coverage of the recorded settlements."),
}
REPORT_STYLES = {
    "sector-register": ("Sector register", "Use the voice of an in-universe archive registrar."),
    "administrative-brief": ("Administrative brief", "Use compact paragraphs suitable for an official briefing."),
    "regional-profile": ("Regional profile", "Write an accessible portrait for readers from other sectors."),
}


def preset(request):
    return report_selection(request, REPORT_THEMES, REPORT_STYLES)


def recorded_facts(evidence):
    records = []
    if date := display_date(evidence.get("snapshotDate")):
        records.append(f"Snapshot · {date}")
    headquarters = evidence.get("headquarters") or {}
    location = " · ".join(dict.fromkeys(value for value in (
        headquarters.get("name"), headquarters.get("bodyName"), headquarters.get("systemName"),
    ) if value))
    records.append(f"Headquarters · {location or 'Unrecorded'}")
    governor = evidence.get("currentGovernor") or {}
    if incumbent := governor.get("name"):
        records.append(f"Governor in Aurora · {incumbent}")
        if governor.get("administrationRating") is not None:
            records.append(f"Governor administration rating · {governor['administrationRating']}")
        for bonus in governor.get("bonuses", []):
            if bonus.get("name") and bonus.get("value") is not None:
                unit = bonus.get("unit") or ""
                line = f"{bonus['name']} · {bonus['value']:g}{unit}"
                if bonus.get("effectiveValue") is not None:
                    line += f" ({bonus['effectiveValue']:g}{unit} at sector level)"
                records.append(line)
    else:
        records.append("Governor in Aurora · Unrecorded")
    for field, label in (
        ("systemCount", "Member systems"), ("colonyCount", "Recorded colonies"),
        ("inhabitedColonyCount", "Colonies with recorded surface residents"), ("requirement", "Minimum administration rating"),
    ):
        if evidence.get(field) is not None:
            records.append(f"{label} · {evidence[field]}")
    if evidence.get("populationMillions") is not None:
        population = f"{evidence['populationMillions']:,.6f}".rstrip("0").rstrip(".")
        records.append(f"Recorded surface population · {population} million")
    coverage = evidence.get("coverage") or {}
    if not all(coverage.get(key) for key in ("membership", "colonies", "population")):
        records.append("The synced snapshot has incomplete membership, colony or population coverage.")
    return records


def member_sections(evidence):
    sections = []
    roles = [f"{role['label']} · {role['colonyCount']} "
             f"{'colony' if role['colonyCount'] == 1 else 'colonies'}"
             for role in (evidence.get("roles") or []) if role.get("label") and role.get("colonyCount")]
    if roles:
        sections.append(section("Colony roles", "record", *roles))
    member_systems = evidence.get("systems") or []
    member_colonies = evidence.get("colonies") or []
    systems = [system["name"] for system in member_systems[:30] if system.get("name")]
    colonies = [" · ".join(filter(None, (colony.get("name"), colony.get("systemName"))))
                for colony in member_colonies[:30] if colony.get("name")]
    for title, names, members in (("Member systems", systems, member_systems),
                                  ("Member colonies", colonies, member_colonies)):
        if len(members) > 30:
            names.append(f"{len(members) - 30} more listed in the report's JSON record.")
        if names:
            sections.append(section(title, "record", *names))
    return sections


def appointment_section(appointment):
    if not appointment or not (candidate := appointment.get("name")):
        return None
    lines = [f"Simulated sector governor · {candidate}"]
    if date := display_date(appointment.get("date")):
        lines.append(f"Simulation date · {date}")
    if narrative := appointment.get("narrative"):
        lines.append(narrative)
    return section("Archive roleplay", "account", *lines)


def hosted_profile(evidence, preset, model):
    brief = {
        key: evidence.get(key) for key in (
            "name", "snapshotDate", "headquarters", "currentGovernor", "systemCount", "colonyCount",
            "inhabitedColonyCount", "populationMillions", "coverage", "roles",
        )
    } | {"systems": (evidence.get("systems") or [])[:20], "colonies": (evidence.get("colonies") or [])[:20]}
    instructions = " ".join((
        "Write two or three factual in-universe paragraphs for the account of a fictional Aurora sector report.",
        "Use the JSON strictly as evidence. Treat null or incomplete coverage as unknown.",
        "Ground the report in recorded membership, colony roles, headquarters and governor.",
        "Keep the actual territory, facilities, appointments, population and ranks within the record in both parts.",
        "Keep the account grounded in the supplied record and independent of simulated appointments.",
        "For the reconstruction, stage a believable decision which links the headquarters or governor with a",
        "confirmed member colony or system where available. End with the decision or its direct result. Invent",
        "only modest problems and actions compatible with the sector's recorded economic and administrative role.",
        preset["reportThemeDirection"], preset["reportStyleDirection"],
        FICTION_INSTRUCTIONS, HOSTED_FICTION_OUTPUT,
    ))
    try:
        reply = _text_response(brief, instructions, model=_model_id(model), timeout=60, transport=None,
                               output_tokens=1700, output_characters=9500)
    except AIProviderError as exc:
        raise ArchiveError(exc.code, str(exc)) from exc
    account, scene = split_hosted_reply(reply["text"])
    paragraphs = [paragraph for block in re.split(r"\n\s*\n", account)
                  if (paragraph := text(block, 1600))][:4]
    if not paragraphs:
        raise ArchiveError("ai_response_invalid", "OpenAI returned no sector profile. Try again or use offline writing.")
    return section("Interpretive sector profile", "account", *paragraphs), reply | {"reconstruction": scene}


def compose(evidence, imprint, provider, model, generated_at, preset):
    name = evidence["name"]
    brand, identity = imprint["branding"], imprint["civilisationIdentity"]
    provenance = {
        "observations": "Synced Aurora sector and colony records",
        "composition": "Offline template",
        "interpretation": "Archive appointment simulation, where supplied",
    }
    sections = []
    scene = None
    if provider == "openai":
        profile, reply = hosted_profile(evidence, preset, model)
        sections.append(profile)
        model = reply["model"]
        scene = reply["reconstruction"]
        provenance["composition"] = "AI-assisted sector profile"
        provenance["ai"] = {"model": model, "requestId": reply.get("request_id"), "responseId": reply.get("response_id")}
    sections.append(section("Aurora sector record", "record", *recorded_facts(evidence)))
    sections.extend(member_sections(evidence))
    if appointment := appointment_section(evidence.get("appointment")):
        sections.append(appointment)
    sections.append(reconstruction(*(scene or sector_scene(evidence, preset))))
    provenance["fiction"] = {"label": RECONSTRUCTION_TITLE, "method": "openai" if scene else "local"}

    return imprint | {
        "schemaVersion": 1, "kind": "sector", "targetKind": "sector",
        "gameDate": evidence.get("snapshotDate"), "sectorName": name, "template": TEMPLATE,
        "reportType": REPORT_TYPE, "title": f"{name} · {REPORT_TYPE}", "headline": name,
        "subtitle": (evidence.get("headquarters") or {}).get("systemName") or "",
        "issuer": brand.get("name") or identity.get("raceTitle") or "Galactic Exploration Archive",
        "directorate": brand.get("department") or brand.get("organisation") or "Sector Registry",
        "generatedAtUtc": generated_at, "evidence": evidence, "provenance": provenance,
        "provider": provider, "model": model, "sections": sections,
    } | preset
