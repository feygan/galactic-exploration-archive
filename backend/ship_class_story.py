"""Build a class specification from the synced design catalogue."""

import re

from ai_provider import AIProviderError, _model_id, _text_response
from creative_choices import report_selection
from event_reports import text
from fleet_story import limited
import naval_art_roles
import naval_report_choices as presets
import ship_story
from source import ArchiveError
from survey_report import display_date, section


TEMPLATE = "ship-class-profile"
REPORT_TYPE = "Ship class technical report"
NARRATIVE_INSTRUCTIONS = (
    "Write two or three short in-universe paragraphs for the fictional Aurora 4X ship class in this record. "
    "Use the JSON as evidence. Describe the class specifications, role, and documented fitted components, "
    "especially named campaign designs. Draw cautious conclusions and leave missing facts unknown. "
    "Keep specifications separate from the listed roster. Do not invent dimensions, dates, history, refits, "
    "damage, policy, or equipment. Use blank lines between paragraphs and omit headings or Markdown."
)


def facts(label, current):
    raw = current["design"]
    design = {key: ship_story.optional_text(raw, key) for key in ("name", "hullType", "hullAbbreviation")}
    for fields in ship_story.DESIGN_GROUPS.values():
        design.update(ship_story.measures(raw, fields))
    for key in ("commercial", "obsolete"):
        if type(raw.get(key)) is bool:
            design[key] = raw[key]
    components = [ship_story.component_record(row) for row in current["components"]]
    return {
        "name": label["className"], "className": label["className"], "classId": label["classId"],
        "snapshotDate": ship_story.date_field(label, "gameDate"), "design": design, "components": components,
        "majorComponents": [row for row in components if row["custom"]],
        "coverage": {key: value for key, value in current.get("coverage", {}).items() if type(value) is bool},
        "hulls": [{key: ship_story.optional_text(row, key) for key in ("name", "fleetName", "systemName")}
                  for row in current["hulls"]],
    }


def offline_summary(evidence):
    design = evidence["design"]
    role = f" The catalogue records a {design['hullType']} hull." if design.get("hullType") else ""
    summary = f"The naval design catalogue identifies this class as {evidence['name']}.{role}"
    specifications = []
    if "tonnage" in design:
        specifications.append(f"a designed displacement of {ship_story.quantity(design['tonnage'], 't')}")
    if "designCrew" in design:
        specifications.append(f"a design crew of {ship_story.quantity(design['designCrew'])}")
    if specifications:
        summary += f" The design records {' and '.join(specifications)}."
    names = [item["name"] for item in evidence["majorComponents"] if item["name"]]
    return [summary] + ([f"Fittings identified as campaign designs include {', '.join(names[:4])}."] if names else [])


def evidence_sections(evidence):
    design = evidence["design"]
    sections = []
    for heading, fields in ship_story.DESIGN_GROUPS.items():
        lines = ship_story.metric_lines(design, fields)
        if heading == "Class design":
            if design.get("hullType"):
                lines.insert(0, f"Hull type — {design['hullType']}")
            if "commercial" in design:
                lines.append("Commercial design for maintenance" if design["commercial"] else "Military design for maintenance")
            if design.get("obsolete"):
                lines.append("Marked obsolete in the class catalogue")
        if lines:
            sections.append(section(heading, "record", *lines))
    custom = [ship_story.component_line(item) for item in evidence["majorComponents"]]
    coverage = evidence["coverage"]
    if not custom:
        custom = ["No campaign-designed fittings are identified." if coverage.get("components") and coverage.get("componentNames")
                  else "Component provenance is unavailable in this snapshot."]
    sections.append(section("Campaign-designed components", "record", *limited(custom, 32)))
    other = [ship_story.component_line(item) for item in evidence["components"] if not item["custom"]]
    if other:
        sections.append(section("Other fitted components", "record", *limited(other, 32)))
    hulls = [" — ".join(filter(None, (row["name"], row["fleetName"], row["systemName"]))) for row in evidence["hulls"]]
    if not hulls:
        hulls = ["No hulls appear in the visible naval roster." if coverage.get("hulls") else "The naval roster is unavailable."]
    sections.append(section("Roster at time of sync", "record", *limited(hulls, 30)))
    return sections


def compose(evidence, imprint, provider, model, generated_at, *, choices=None, naval_roles=None):
    if choices is None:
        choices = report_selection({}, presets.SHIP_THEMES, presets.REPORT_STYLES)
    if naval_roles is None:
        naval_roles = naval_art_roles.selection({})
    role_labels = naval_art_roles.labels(naval_roles)
    provenance = {"observations": "Synced Aurora class design and naval roster", "composition": "Offline template"}
    if provider == "openai":
        prompt = {key: evidence[key] for key in ("name", "snapshotDate", "design")}
        prompt["majorComponents"] = evidence["majorComponents"][:12]
        instructions = ship_story.role_prompt(prompt, evidence, presets.writing_instructions(NARRATIVE_INSTRUCTIONS, choices),
                                             naval_roles)
        try:
            reply = _text_response(prompt, instructions, model=_model_id(model), timeout=60, transport=None)
        except AIProviderError as exc:
            raise ArchiveError(exc.code, str(exc)) from exc
        summary = [cleaned for block in re.split(r"\n\s*\n", reply["text"]) if (cleaned := text(block, 1600))][:4]
        if not summary:
            raise ArchiveError("ai_response_invalid", "OpenAI returned an empty class assessment. Try again or choose offline writing.")
        model = reply["model"]
        provenance.update({"composition": "AI-assisted assessment", "ai": {"provider": provider, "model": model,
                           "requestId": reply.get("request_id"), "responseId": reply.get("response_id")}})
    else:
        summary = offline_summary(evidence)
    brand = imprint["branding"]
    identity = imprint["civilisationIdentity"]
    name, day = evidence["name"], evidence["snapshotDate"]
    briefing = [("Snapshot", display_date(day)), ("Hull type", evidence["design"].get("hullType"))]
    if evidence["coverage"].get("hulls"):
        briefing.append(("Rostered hulls", str(len(evidence["hulls"]))))
    sections = presets.arranged_sections("Technical assessment", summary, evidence_sections(evidence),
                                         evidence, choices, offline=provider == "local")
    return imprint | choices | {
        "schemaVersion": 1, "kind": "ship-class", "targetKind": "ship-class", "gameDate": day,
        "className": name, "template": TEMPLATE, "reportType": REPORT_TYPE,
        "title": f"{name} — {REPORT_TYPE}", "headline": name,
        "subtitle": evidence["design"].get("hullType") or "Ship class design",
        "issuer": brand.get("name") or identity.get("raceTitle") or "Galactic Exploration Archive",
        "directorate": brand.get("department") or brand.get("organisation") or "Naval Operations",
        "generatedAtUtc": generated_at, "evidence": evidence, "provenance": provenance,
        "briefing": [{"label": label, "value": value} for label, value in briefing if value],
        "provider": provider, "model": model, "artworkTitle": "Class artwork",
        "navalRoles": naval_roles, "navalRoleLabels": role_labels,
        "artworkCaption": "Illustration from the ship class artwork collection.",
        "sections": ship_story.role_sections(sections, evidence, naval_roles, role_labels),
    }
