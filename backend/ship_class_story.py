"""Build a class specification from the synced design catalogue."""

import re

from ai_provider import AIProviderError, _model_id, _text_response
from creative_choices import report_selection
from event_reports import text
from fleet_story import limited
import naval_art_roles
import naval_report_choices as presets
from report_fiction import FICTION_INSTRUCTIONS, HOSTED_FICTION_OUTPUT, reconstruction, split_hosted_reply, variant
import ship_story
from source import ArchiveError
from survey_report import display_date, section


TEMPLATE = "ship-class-profile"
REPORT_TYPE = "Ship class technical report"
NARRATIVE_INSTRUCTIONS = (
    "In the account field, write two or three short in-universe paragraphs for the Aurora 4X ship class in this record. "
    "Use the JSON as evidence. Describe the class specifications, role, and documented fitted components, "
    "especially named campaign designs. Draw cautious conclusions and leave missing facts unknown. "
    "Keep specifications separate from the listed roster. Do not invent dimensions, dates, history, refits, "
    "damage, policy, or equipment in the account. Omit headings and Markdown."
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


def offline_reconstruction(evidence, choices):
    name, design = evidence["name"], evidence["design"]
    candidates = [item for item in evidence["majorComponents"] if item["name"]]
    fitting = variant({"class": name, "date": evidence["snapshotDate"]}, candidates, salt="fitting") if candidates else None
    hulls = [row for row in evidence["hulls"] if row["name"]]
    hull = variant({"class": name, "date": evidence["snapshotDate"]}, hulls, salt="roster") if hulls else None
    if hull:
        where = f" in {hull['systemName']}" if hull["systemName"] else ""
        context = f" They had asked a watch on {hull['name']}{where} to follow the demonstration."
    else:
        context = " They had invited the crew who would have to use the design material."
    if design.get("obsolete"):
        asset = f" for the {fitting['name']}" if fitting else " for the equipment they were discussing"
        return [
            f"The class librarian brought the {name} drawings back to her desk after they had been moved to the obsolete "
            f"register. A drawing{asset} had a fold through the one view she needed.{context} "
            "She could read it against the original, but the copy on the training floor looked like a closed seam.",
            "The apprentice who had collected the set was about to file it. The librarian asked him to find the seam "
            "on the workshop mock-up without asking anyone which way the fold ran. He came back with the printout in "
            "both hands and showed her the edge he had mistaken for solid material.",
            "They made a clean print while the old drawing was still to hand. The original went back into the obsolete "
            "register and the clean view stayed beside the training bench. The apprentice had been taught where "
            "to find drawings. That day he learned which parts of a drawing to check before passing it on.",
        ]
    if fitting and choices["reportTheme"] not in ("logistics-capacity", "people-at-sea"):
        mount = f"Several copies of the same fitting appeared on the design." if fitting.get("count", 0) > 1 else ""
        return [
            f"At a review of {name}, the crew tried to reach the {fitting['name']} on the training mock-up.{context} "
            f"{mount + ' ' if mount else ''}The reviewer who had set out the tools could reach every handle. "
            "The person wearing the gloves had to brace a knee against the enclosure to reach the last one.",
            "The class engineer could have accepted the test as a pass. Instead she gave the gloves to a mechanic "
            "who had joined that morning and asked him to describe where he wanted to put his weight. He asked for "
            "someone to stand behind him. At a second attempt they found the stance where both had room to work.",
            "She drew the standing positions on the exercise sheet. Nobody altered the class drawing. The mechanic's "
            "name went onto the demonstration roster and the next group had to work it out before anyone could help. "
            "For the people doing the job, the extra rehearsal mattered more than the tidy drawing.",
        ]
    if design.get("cargoCapacityTons", 0) > 0 and choices["reportTheme"] != "people-at-sea":
        cargo = ship_story.quantity(design["cargoCapacityTons"], "tonnes")
        return [
            f"The {name} review began with a load run that used the design figure of {cargo}.{context} "
            "The weight came out within the limit, but the load planner discovered halfway through the exercise "
            "that the crew would have to shift everything to reach the case they had promised to take out first.",
            "The duty loader insisted on placing that case before the remaining weights went into the mock-up. "
            "That meant discarding the layout he had taken most of a morning to prepare. The class engineer waited "
            "while he and an apprentice rebuilt it from the unloading end, with the lightest cases still in reach.",
            "During the second run the apprentice brought out the first case without moving anything else. "
            "The class figures stayed where they were in the catalogue. The loader asked her to teach the next "
            "shift what she had done, giving her the first exercise she had led on her own.",
        ]
    complement = design.get("designCrew")
    crew = (f"A planner had spread the class complement of {ship_story.quantity(complement)} across the watch stations. "
            if complement is not None else "A planner had sketched where an incoming watch might stand. ")
    return [
        f"The review team for {name} set the class layout out on the floor.{context} {crew}"
        "Two people trying to relieve the same watch stepped on each other's marks. Only one of them could "
        "reach the operator who had to brief them.",
        "A trainee took the place of the incoming supervisor and asked the outgoing operator to finish the briefing "
        "with her back to the layout. He could tell her what his station was doing. He couldn't tell whose hand was "
        "already on the console. She moved the relief briefing to a clear patch where they could face one another.",
        "On the next run the outgoing watch handed over without leaving anyone at an unmanned station. "
        "The trainee's little alteration went into the training notes alongside the class layout. "
        "When the team packed up, the planner asked her to run the next exercise.",
    ]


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
    scene = None
    if provider == "openai":
        prompt = {key: evidence[key] for key in ("name", "snapshotDate", "design")}
        prompt["majorComponents"] = evidence["majorComponents"][:12]
        prompt["namedHulls"] = evidence["hulls"][:8]
        instructions = ship_story.role_prompt(prompt, evidence, presets.writing_instructions(NARRATIVE_INSTRUCTIONS, choices),
                                             naval_roles)
        instructions += (" " + FICTION_INSTRUCTIONS + " Write about a design choice, trial, demonstration, or hands-on "
                         "crew problem specific to the class and named fittings. Treat a listed hull as a dated roster "
                         "entry and avoid implying a canonical deployment or class change. " + HOSTED_FICTION_OUTPUT)
        try:
            reply = _text_response(prompt, instructions, model=_model_id(model), timeout=60, transport=None,
                                   output_tokens=1800, output_characters=11000)
        except AIProviderError as exc:
            raise ArchiveError(exc.code, str(exc)) from exc
        account, scene = split_hosted_reply(reply["text"])
        summary = [cleaned for block in re.split(r"\n\s*\n", account) if (cleaned := text(block, 1600))][:4]
        if not summary:
            raise ArchiveError("ai_response_invalid", "OpenAI returned an empty class assessment. Try again or choose offline writing.")
        model = reply["model"]
        provenance.update({"composition": "AI-assisted assessment", "ai": {"provider": provider, "model": model,
                           "requestId": reply.get("request_id"), "responseId": reply.get("response_id")}})
    else:
        summary = offline_summary(evidence)
    provenance["fiction"] = {"label": "Dramatised reconstruction", "method": "openai" if scene else "local"}
    scene = scene or offline_reconstruction(evidence, choices)
    brand = imprint["branding"]
    identity = imprint["civilisationIdentity"]
    name, day = evidence["name"], evidence["snapshotDate"]
    briefing = [("Snapshot", display_date(day)), ("Hull type", evidence["design"].get("hullType"))]
    if evidence["coverage"].get("hulls"):
        briefing.append(("Rostered hulls", str(len(evidence["hulls"]))))
    sections = presets.arranged_sections("Technical assessment", summary, evidence_sections(evidence),
                                         evidence, choices, offline=provider == "local")
    sections.append(reconstruction(*scene))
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
