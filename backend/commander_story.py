"""Compose a commander career profile from one dated personnel record."""

import re

from ai_provider import AIProviderError, _model_id, _text_response
from civic_fiction import commander_scene
from creative_choices import report_selection
from event_reports import render_event_pdf, text
from fleet_story import limited, optional_text
from report_fiction import FICTION_INSTRUCTIONS, HOSTED_FICTION_OUTPUT, RECONSTRUCTION_TITLE, reconstruction, split_hosted_reply
from ship_story import quantity
from source import ArchiveError, finite_number
from survey_report import calendar, display_date, section


TEMPLATE = "career-profile"
REPORT_TYPE = "Commander career profile"
REPORT_THEMES = {
    "as-recorded": ("As recorded", ""),
    "career-progression": ("Career progression", "Focus on the recorded career start, progression and dated appointments."),
    "command-responsibility": ("Command responsibility", "Prioritise the officer's recorded rank, duties and command assignment."),
    "specialist-practice": ("Specialist practice", "Prioritise the person's recorded field, education and technical skills where named."),
    "civic-stewardship": ("Civic stewardship", "Emphasise administration and civic assignments supported by the record."),
    "service-and-honours": ("Service and honours", "Give documented awards, their dates and the recorded reasons for them priority."),
    "education-and-origins": ("Education and origins", "Emphasise the recorded academy, graduation world and entry into service."),
    "skills-and-readiness": ("Skills and readiness", "Prioritise recorded training, skills and bonus ratings and identify them as ratings."),
    "posting-and-location": ("Posting and location", "Keep the focus on the named assignment and any dated changes of posting retained in the chronology."),
    "service-transition": ("Service transition", "Focus on documented changes in status or assignment, preserving the relevant dates."),
    "career-in-retrospect": ("Career in retrospect", "Look across the available career dates and honours without inventing a reputation, legacy or private life."),
}
REPORT_STYLES = {
    "career-profile": ("Career profile", ""),
    "personnel-brief": ("Personnel brief", "Write a short roster brief with rank, service and assignment first."),
    "archival-biography": ("Archival biography", "Use measured biographical prose and keep it within what the service documents establish."),
    "service-timeline": ("Service timeline", "Give the recorded dates and sequence of postings priority."),
    "appointment-memo": ("Appointment memo", "Use a practical appointments-office voice and centre the recorded posting and relevant skills."),
    "honours-citation": ("Honours citation", "Use dignified citation prose with only the awards and award reasons on record."),
    "specialist-profile": ("Specialist profile", "Explain the named specialisation and qualification fields in plain language."),
    "museum-catalogue": ("Museum catalogue", "Use an economical interpretive description for a general audience reading the service record."),
    "editorial-profile": ("Editorial profile", "Write an approachable profile that leads with the most specific recorded feature of this person's work."),
    "registrar-summary": ("Registrar's summary", "Use a documentary checklist voice and retain the distinction between status, assignment and honours."),
    "retrospective-account": ("Retrospective account", "Use a reflective but fully sourced account of the career entries; avoid imagined recollections."),
}
REPORT_FOCUS = {
    "career-progression": (("Career start", "start"), ("Rank", "rank"), ("Posting", "assignment")),
    "command-responsibility": (("Rank or service", "rank"), ("Posting", "assignment"), ("Recorded skills", "skillNames")),
    "specialist-practice": (("Speciality", "specialty"), ("Education", "education"), ("Recorded skills", "skillNames")),
    "civic-stewardship": (("Administration rating", "rating"), ("Posting", "assignment"), ("Education", "education")),
    "service-and-honours": (("Recorded honours", "honourNames"), ("Career start", "start")),
    "education-and-origins": (("Graduation world", "graduationWorld"), ("Education", "education"), ("Career start", "start")),
    "skills-and-readiness": (("Recorded skills", "skillNames"), ("Speciality", "specialty"), ("Administration rating", "rating")),
    "posting-and-location": (("Posting", "assignment"), ("Graduation world", "graduationWorld"), ("Rank or service", "rank")),
    "service-transition": (("Status", "statusLabel"), ("Retirement", "retirement"), ("Death", "death"), ("Posting", "assignment")),
    "career-in-retrospect": (("Career start", "start"), ("Recorded honours", "honourNames"), ("Status", "statusLabel")),
}
REPORT_FORMATS = {
    "personnel-brief": ("Personnel summary", "compact", ()),
    "archival-biography": ("Biographical account", "feature", ()),
    "service-timeline": ("Career overview", "record", ("Career chronology",)),
    "appointment-memo": ("Posting and responsibility", "compact", ("Personnel record", "Recorded skills and bonuses")),
    "honours-citation": ("Citation account", "record", ("Honours",)),
    "specialist-profile": ("Professional focus", "record", ("Recorded skills and bonuses",)),
    "museum-catalogue": ("Catalogue account", "compact", ("Honours",)),
    "editorial-profile": ("Career in focus", "feature", ()),
    "registrar-summary": ("Registrar's assessment", "record", ("Personnel record",)),
    "retrospective-account": ("Retrospective account", "feature", ("Career chronology", "Honours")),
}
BRANCH_LABELS = {"naval": "Naval officer", "ground": "Ground force officer", "scientist": "Scientist",
                 "administrator": "Administrator", "other": "Other personnel"}
BRANCH_CLASSIFICATIONS = {"naval": "military", "ground": "military", "scientist": "scientific"}
STATUS_LABELS = {"active": "Active", "retired": "Retired", "deceased": "Deceased"}
NARRATIVE_INSTRUCTIONS = (
    "Write a concise factual career profile in the account field for one fictional Aurora 4X officer, scientist or administrator. "
    "Treat the supplied JSON only as recorded evidence. Describe the recorded posting, documented career progression, "
    "and any relevant recorded skills or honours. Keep dated career events and facts from the current personnel "
    "snapshot distinct. Qualifications and bonuses are recorded ratings. Aurora's homeworld field describes the "
    "population where the commander record was created. In the account, avoid inferring achievements, promotions, "
    "personal history, circumstances of death, motivations, abilities not listed, or opinions from personality traits. "
    "If a fact is unavailable, leave it unspecified. Write two or three factual paragraphs. In the separate "
    "reconstruction, dramatise a particular dilemma at an established posting, training location or career stage. "
    "Show how a colleague responds to the subject's decision. Place retired or deceased personnel in a clearly "
    "earlier memory if portraying them at work. Treat voice and emphasis choices as style for this scene."
)


def dated(value):
    return value if calendar(value) else None


def named_rows(rows, fields):
    return [{field: optional_text(row, field, limit) for field, limit in fields.items()}
            for row in rows or () if isinstance(row, dict)]


def approved_facts(label, snapshot):
    source = snapshot["commander"]
    facts = {field: optional_text(source, field, 220) for field in (
        "rank", "rankAbbreviation", "specialty", "assignment", "health", "homeworld", "education", "graduationWorld",
    )}
    origin = source.get("origin")
    if isinstance(origin, dict) and origin.get("source") == "archive-lore":
        if world := optional_text(origin, "world", 220):
            facts["origin"] = {
                "source": "archive-lore", "world": world,
                "systemName": optional_text(origin, "systemName", 220),
                "biography": optional_text(origin, "biography", 1500),
            }
    facts.update({key: dated(source.get(key)) for key in ("careerStartDate", "retirementDate", "deathDate")})
    for key in ("ageYears", "administrationRating"):
        facts[key] = finite_number(source.get(key))
    skills = []
    for item in source.get("skills") or ():
        name = optional_text(item, "name", 140)
        value = finite_number(item.get("value"))
        if name and value is not None:
            skills.append({"name": name, "value": value, "unit": optional_text(item, "unit", 18) or ""})
    medals = []
    for item in source.get("medals") or ():
        if name := optional_text(item, "name", 200):
            medals.append({"name": name, "date": dated(item.get("date")), "count": finite_number(item.get("count")),
                           "description": optional_text(item, "description", 380), "reason": optional_text(item, "reason", 220)})
    timeline = [{"date": dated(item["date"]), "description": item["description"]}
                for item in named_rows(source.get("timeline"), {"date": 16, "description": 500}) if item["description"]]
    branch, status = source.get("branch"), source.get("status")
    return facts | {
        "name": label["commanderName"], "snapshotDate": dated(snapshot.get("gameDate")),
        "branch": branch if branch in BRANCH_LABELS else None,
        "status": status if status in STATUS_LABELS else None,
        "assigned": source.get("assigned") if type(source.get("assigned")) is bool else None,
        "skills": skills, "traits": [item for value in source.get("traits") or () if (item := text(value, 180))],
        "medals": medals, "timeline": timeline,
    }


def profile_label(evidence):
    return evidence.get("rank") or BRANCH_LABELS.get(evidence.get("branch"))


def offline_assessment(evidence):
    name = evidence["name"]
    lines = [f"The personnel register identifies {name}" +
             (f" as {label}." if (label := profile_label(evidence)) else ".")]
    if status := STATUS_LABELS.get(evidence["status"]):
        lines.append(f"The record lists their service status as {status.lower()}.")
    if posting := evidence["assignment"]:
        if evidence["status"] in ("retired", "deceased"):
            lines.append(f"The register retains the posting {posting}.")
        else:
            lines.append(f"The recorded posting is {posting}.")
    if start := display_date(evidence["careerStartDate"]):
        lines.append(f"Their recorded career start was {start}.")
    paragraphs = [" ".join(lines)]
    highlights = []
    if specialty := evidence["specialty"]:
        highlights.append(f"The record identifies {specialty} as their speciality.")
    if medals := list(dict.fromkeys(row["name"] for row in evidence["medals"])):
        highlights.append(f"Recorded honours include {', '.join(medals[:3])}.")
    if evidence["timeline"]:
        highlights.append("The career chronology lists the dated entries retained in the save.")
    if highlights:
        paragraphs.append(" ".join(highlights))
    return paragraphs


def hosted_assessment(evidence, model, preset):
    prompt = evidence | {key: evidence[key][:limit] for key, limit in (
        ("skills", 16), ("traits", 12), ("medals", 12), ("timeline", 16),
    )}
    prompt.pop("governorPosting", None)
    prompt.pop("origin", None)
    if body := (evidence.get("governorPosting") or {}).get("bodyName"):
        prompt["postingWorld"] = body
    try:
        instructions = " ".join(filter(None, (NARRATIVE_INSTRUCTIONS, preset["reportThemeDirection"],
                                              preset["reportStyleDirection"], FICTION_INSTRUCTIONS, HOSTED_FICTION_OUTPUT)))
        reply = _text_response(prompt, instructions, model=_model_id(model), timeout=60, transport=None,
                               output_tokens=1700, output_characters=9500)
    except AIProviderError as exc:
        raise ArchiveError(exc.code, str(exc)) from exc
    account, scene = split_hosted_reply(reply["text"])
    paragraphs = [cleaned for block in re.split(r"\n\s*\n", account) if (cleaned := text(block, 1600))][:4]
    if not paragraphs:
        raise ArchiveError("ai_response_invalid", "OpenAI returned no career assessment. Try again or choose offline writing.")
    return paragraphs, scene, {"model": reply["model"], "requestId": reply.get("request_id"), "responseId": reply.get("response_id")}


def evidence_sections(evidence, *, chronological=False):
    service = [("Service branch", BRANCH_LABELS.get(evidence["branch"])), ("Rank", evidence["rank"]),
               ("Service status", STATUS_LABELS.get(evidence["status"])), ("Posting", evidence["assignment"]),
               ("Speciality", evidence["specialty"]), ("Aurora homeworld field", evidence["homeworld"]),
               ("Graduation world", evidence.get("graduationWorld")),
               ("Education", evidence["education"]), ("Health", evidence["health"]),
               ("Career start", display_date(evidence["careerStartDate"])),
               ("Retirement", display_date(evidence["retirementDate"])), ("Death", display_date(evidence["deathDate"]))]
    if (age := evidence["ageYears"]) is not None:
        age_label = "Age at snapshot" if evidence["status"] == "active" else "Age at end of service"
        service.append((age_label, quantity(age, "years")))
    if (rating := evidence["administrationRating"]) is not None:
        service.append(("Administration rating", quantity(rating)))
    sections = [section("Personnel record", "record", *[f"{label} · {value}" for label, value in service if value])]
    skills = [f"{row['name']} · {quantity(row['value'], row['unit'])}" for row in evidence["skills"]]
    if skills:
        sections.append(section("Recorded skills and bonuses", "record", *limited(skills, 24)))
    if evidence["traits"]:
        sections.append(section("Recorded personality traits", "record", *limited(evidence["traits"], 24)))
    medals = []
    for row in evidence["medals"]:
        count = row["count"]
        medal = f"{row['name']} × {quantity(count)}" if count is not None and count > 1 else row["name"]
        medals.append(" · ".join(filter(None, (display_date(row["date"]), medal, row.get("reason"), row["description"]))))
    if medals:
        sections.append(section("Honours", "record", *limited(medals, 24)))
    entries = evidence["timeline"]
    if chronological:
        entries = sorted(entries, key=lambda row: (row["date"] is None, row["date"] or ""))
    history = [" · ".join(filter(None, (display_date(row["date"]), row["description"]))) for row in entries]
    sections.append(section("Career chronology", "record", *limited(history, 40)) if history else
                    section("Career chronology", "record", "No career entries were available in this snapshot."))
    if origin := evidence.get("origin"):
        place = " · ".join(filter(None, (origin["world"], origin.get("systemName"))))
        sections.append(section("Archive lore", "interpretation", f"Homeworld · {place}", origin.get("biography")))
    return sections


def report_preset(request):
    return report_selection(request, REPORT_THEMES, REPORT_STYLES)


def thematic_section(evidence, preset):
    fields = REPORT_FOCUS.get(preset["reportTheme"])
    if not fields:
        return None
    values = evidence | {
        "start": display_date(evidence["careerStartDate"]), "rank": profile_label(evidence),
        "retirement": display_date(evidence["retirementDate"]), "death": display_date(evidence["deathDate"]),
        "statusLabel": STATUS_LABELS.get(evidence["status"]),
        "rating": quantity(rating) if (rating := evidence["administrationRating"]) is not None else None,
        "skillNames": ", ".join(dict.fromkeys(item["name"] for item in evidence["skills"][:4])),
        "honourNames": ", ".join(dict.fromkeys(item["name"] for item in evidence["medals"][:4])),
    }
    lines = [f"{label} · {value}" for label, key in fields if (value := values.get(key))]
    return section(preset["reportThemeLabel"], "record", *lines) if lines else None


def compose(evidence, imprint, provider, model, generated_at, *, preset=None):
    preset = preset if preset is not None else report_preset({})
    brand, identity = imprint["branding"], imprint["civilisationIdentity"]
    provenance = {"observations": "Synced Aurora commander and career records", "composition": "Offline template"}
    scene = None
    if provider == "openai":
        assessment, scene, ai = hosted_assessment(evidence, model, preset)
        model = ai["model"]
        provenance.update({"composition": "AI-assisted personnel assessment", "ai": ai})
    else:
        assessment = offline_assessment(evidence)
    provenance["fiction"] = {"label": RECONSTRUCTION_TITLE, "method": "openai" if scene else "local"}
    briefing = [{"label": label, "value": value} for label, value in (
        ("Snapshot", display_date(evidence["snapshotDate"])), ("Rank or branch", profile_label(evidence)),
        ("Status", STATUS_LABELS.get(evidence["status"])), ("Posting", evidence["assignment"]),
    ) if value]
    name = evidence["name"]
    title, layout, emphasis = REPORT_FORMATS.get(preset["reportStyle"], ("Career assessment", "archive", ()))
    supporting = evidence_sections(evidence, chronological=preset["reportStyle"] == "service-timeline")
    if emphasis:
        rank = {heading: index for index, heading in enumerate(emphasis)}
        supporting.sort(key=lambda part: rank.get(part["title"], len(rank)))
    if focus := thematic_section(evidence, preset):
        supporting.insert(0, focus)
    account = section(title, "account", *assessment)
    sections = [*supporting, account] if layout == "record" else [account, *supporting]
    sections.append(reconstruction(*(scene or commander_scene(evidence, preset))))
    presentation = {"presentationLayout": layout} if layout != "archive" or preset["reportThemeDirection"] else {}
    return imprint | {
        "schemaVersion": 1, "kind": "commander", "targetKind": "commander", "gameDate": evidence["snapshotDate"],
        "commanderName": name, "template": TEMPLATE, "reportType": REPORT_TYPE, "title": f"{name} · {REPORT_TYPE}",
        "headline": name, "subtitle": profile_label(evidence) or "Personnel record",
        "issuer": brand.get("name") or identity.get("raceTitle") or "Galactic Exploration Archive",
        "directorate": brand.get("department") or brand.get("organisation") or "Personnel Service",
        "generatedAtUtc": generated_at, "evidence": evidence, "briefing": briefing, "provenance": provenance,
        "provider": provider, "model": model, "artworkTitle": "Commander portrait",
        "artworkCaption": "An illustration from the commander’s gallery. Physical appearance is interpretive.",
        "sections": sections,
    } | preset | presentation


def render(document, picture, emblem):
    try:
        return render_event_pdf(document, artwork=picture, emblem=emblem)
    except ArchiveError as exc:
        if exc.code == "report_render_failed":
            raise ArchiveError(exc.code, "The commander report could not be rendered.") from exc
        raise
