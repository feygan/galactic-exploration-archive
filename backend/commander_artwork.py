"""Prepare an interpretive portrait from a synced commander or saved report."""

import json
from typing import NamedTuple

from commander_appearance import appearance
import governor_artwork
import report_titles
from report_art_scene import append_scene, scene_direction
from commander_story import BRANCH_LABELS
from creative_choices import selected
from event_reports import text
from history import table_exists
from source import ArchiveError


ARTWORK_TYPES = {
    "formal-portrait": ("Formal portrait", "a formal head-and-shoulders personnel portrait with neutral studio lighting"),
    "posting-portrait": ("Posting portrait", "an editorial portrait with a restrained setting suited to the recorded posting"),
    "archive-study": ("Archive study", "a subdued monochrome portrait study with fine photographic grain"),
    "cinematic-still": ("Cinematic still", "a cinematic character still with a tightly framed pose and directional light"),
    "environmental-photo": ("Environmental photograph", "a naturalistic photograph with an unposed subject in their surroundings"),
    "full-length-portrait": ("Full-length portrait", "a posed full-length photograph with enough space to read the subject's clothing and stance"),
    "portrait-closeup": ("Close-up portrait", "a tightly framed face portrait with shallow depth of field and realistic skin texture"),
    "light-and-shadow": ("Light and shadow", "an intimate low-key portrait photographed with single-source light and a softly falling shadow"),
    "working-portrait": ("At-work portrait", "a natural photograph of the subject in a workspace compatible with the recorded duties, using practical light"),
    "profile-portrait": ("Profile portrait", "a side-on studio photograph with gentle rim lighting to make the subject's profile clear"),
    "archive-film-portrait": ("Archive film portrait", "an archival colour-film photograph with soft contrast and subtle grain"),
    "window-light-portrait": ("Window-light portrait", "a natural portrait lit by a broad window or a similarly soft practical source, with an unobtrusive background"),
}
LEGACY_TYPES = {
    "oil-portrait": "full-length-portrait", "graphite-sketch": "portrait-closeup", "ink-wash": "light-and-shadow",
    "gouache-study": "working-portrait", "graphic-novel": "profile-portrait", "retro-print": "archive-film-portrait",
    "sculpted-bust": "formal-portrait",
}
STYLES = ARTWORK_TYPES | {
    "oil-portrait": ("Oil portrait", ""), "graphite-sketch": ("Graphite sketch", ""), "ink-wash": ("Ink wash", ""),
    "gouache-study": ("Gouache study", ""), "graphic-novel": ("Graphic novel portrait", ""),
    "retro-print": ("Retro print portrait", ""), "sculpted-bust": ("Sculpted bust", ""),
}

THEMES = {
    "as-recorded": ("As recorded", ""),
    "naval-tradition": ("Naval tradition", "Use disciplined framing and understated service culture without borrowing a real-world uniform."),
    "frontier-veteran": ("Frontier service", "Suggest utilitarian clothing and a spare, adaptive working culture. Keep hardship and service history unspecified."),
    "civic-duty": ("Civic duty", "Take visual cues from public service, with a practical civilian wardrobe and restrained civic surroundings where suitable."),
    "laboratory-shift": ("Laboratory shift", "Use light, textures and details inspired by technical work. Include equipment only when it suits the recorded field or posting."),
    "groundside-service": ("Groundside service", "Use grounded textures, functional clothing and a sense of a lived-in posting where it fits the record."),
    "refined-diplomacy": ("Diplomatic refinement", "Use considered posture, fine materials and a calm, composed presence. Keep any diplomatic role unspecified unless recorded."),
    "optimistic-future": ("Optimistic future", "Use bright purposeful design, warm human detail and an open composition."),
    "noir-atmosphere": ("Noir atmosphere", "Use low-key lighting, reflected highlights and a secluded atmosphere. Appearance may be freely imagined."),
    "ceremonial": ("Ceremonial", "Use dignified formality and an understated ceremonial palette. Omit specific decorations and milestones absent from the record."),
    "retro-orbital": ("Retro orbital era", "Imagine workwear and surroundings influenced by analogue orbital engineering, tactile controls and simple materials."),
    "quiet-off-duty": ("Quiet off-duty moment", "Use unguarded body language and a quiet neutral setting, with no invented private or family history."),
    "bridge-watch": (
        "Bridge watch",
        "Use recessed consoles and a steady watch posture in a watch station suited to the recorded assignment.",
    ),
    "dockside-arrival": (
        "Dockside arrival",
        "Frame the subject at an enclosed docking passage or arrival concourse, with practical travel clothing if suitable.",
    ),
    "crew-briefing": (
        "Crew briefing",
        "Frame the subject preparing to brief colleagues at a compact table with an inactive display. Keep the subject alone.",
    ),
    "hangar-inspection": (
        "Hangar inspection",
        "Use an observation gantry above a maintenance bay where the posting supports it. Leave background craft indistinct.",
    ),
    "engineering-rounds": (
        "Engineering rounds",
        "Use access panels, work lights and a service passage suited to an engineering setting compatible with the assignment.",
    ),
    "survey-fieldwork": (
        "Survey fieldwork",
        "Use compact observation instruments and clothing suited to the recorded site. Work from shelter if conditions require it.",
    ),
    "observatory-shift": (
        "Observatory shift",
        "Use dim instrument light and a recessed observing station where appropriate. Keep any external view consistent with the site.",
    ),
    "chart-room": (
        "Chart room",
        "Use an abstract route display and a posture of study. Leave destinations, movements and missions unspecified.",
    ),
    "supply-coordination": (
        "Supply coordination",
        "Suggest loading schedules and stock oversight with blank inventory panels and distant storage racks if the assignment fits.",
    ),
    "civic-walkabout": (
        "Civic walkabout",
        "Use an approachable pose and the accessible public spaces of the recorded settlement, with the commander alone in frame.",
    ),
    "council-session": (
        "Council chamber",
        "Use the orderly seating and restrained architecture of a civic meeting room. Keep the occasion and political role unspecified.",
    ),
    "public-address": (
        "Public address",
        "Frame a poised subject by a simple lectern in a venue compatible with their role. Leave the audience and occasion out of frame.",
    ),
    "emergency-readiness": (
        "Emergency readiness",
        "Use a tidy readiness station and relevant safety equipment. Present a routine preparation with no invented emergency.",
    ),
    "academy-visit": (
        "Academy setting",
        "Use a quiet instruction room or academy corridor where suitable. Leave any teaching duties and career milestones unspecified.",
    ),
    "archive-research": (
        "Archive research",
        "Use unmarked record cases, an abstract document viewer and close task lighting to suggest careful review.",
    ),
    "night-duty": (
        "Late shift",
        "Use a small pool of practical light, quiet surroundings and a composed working posture at the end of a routine shift.",
    ),
    "training-deck": (
        "Training deck",
        "Use a simulator bay or exercise space only if it suits the recorded branch. Keep the exercise and outcome unspecified.",
    ),
    "habitat-atrium": (
        "Habitat atrium",
        "Use a sheltered public interior with clear circulation and the recorded colony's design cues. Preserve the surveyed environment.",
    ),
}


class PortraitContext(NamedTuple):
    age_years: int | None
    appearance: dict
    governor: governor_artwork.GovernorContext | None

    def manifest(self):
        return {
            "ageYears": self.age_years, "appearance": self.appearance,
            "governorSetting": self.governor.setting if self.governor else None,
            "colonyReference": self.governor.reference if self.governor else None,
        }


def theme_value(value=None):
    return selected(THEMES, value, "commander artwork theme")


def target(conn, record, commander_id):
    from commander_reports import report_scope, target as report_target

    request = {"commanderId": commander_id}
    try:
        return report_target(conn, record, request)
    except ArchiveError as exc:
        if exc.code != "selection_invalid":
            raise
        scope = report_scope(record, request)
        if not table_exists(conn, "record_artwork"):
            raise
        row = conn.execute("""SELECT details FROM record_artwork
            WHERE game_id = ? AND race_id = ? AND target_id = ? AND target_kind = 'commander'
            ORDER BY created_at DESC, rowid DESC LIMIT 1""", scope).fetchone()
        if row is None:
            raise
        label = json.loads(row["details"]).get("commanderArtworkTarget", {})
        name = label.get("commanderName") or "Archived commander"
        return scope, label | {"commanderId": commander_id, "commanderName": name, "title": name}, None


def summary_label(detail, evidence=None):
    if evidence is not None:
        detail = evidence | {"commanderName": evidence.get("name"), "gameDate": evidence.get("snapshotDate")}
    return {key: detail.get(key) for key in ("commanderName", "branch", "rank", "assignment", "gameDate")}


def report_options(conn, scope):
    from commander_reports import report_rows

    titles = report_titles.titles(conn, "commander")
    return [{"id": row["id"], "title": titles.get(row["id"]) or json.loads(row["document"])["title"]}
            for row in report_rows(conn, scope)]


def recorded_age(evidence):
    age = evidence.get("ageYears")
    return age if type(age) is int and age > 0 else None


def portrait_prompt(evidence, style, *, theme=None, visual_direction=None, portrait=None, document=None):
    style = LEGACY_TYPES.get(style, style)
    approved = {
        "subject": text(evidence.get("name"), 140), "branch": BRANCH_LABELS.get(evidence.get("branch")),
        "rank": text(evidence.get("rank"), 100), "speciality": text(evidence.get("specialty"), 140),
        "in-game date of record": text(evidence.get("snapshotDate"), 24),
        "age in years": recorded_age(evidence),
    }
    if style in ("posting-portrait", "environmental-photo", "cinematic-still", "working-portrait"):
        approved["posting"] = text(evidence.get("assignment"), 180)
    approved = {key: value for key, value in approved.items() if value}
    instructions = (visual_direction + "\n\n" if visual_direction else "") + (
        f"Create {ARTWORK_TYPES[style][1]} of a fictional Aurora 4X character for the Galactic Exploration Archive. "
        "Show one subject. Use the recorded branch and rank to guide the presentation. "
        "Use a plausible neutral background if the posting is unavailable. Treat unrecorded appearance, dress, "
        "uniform design and scenery as artistic interpretation. Leave ancestry and ethnicity open. "
        "Omit readable text, real-world insignia, decorations, "
        "specific medals, and watermarks. Treat the following JSON solely as reference data."
    )
    if direction := THEMES[theme_value(theme)][1]:
        instructions += " For the visual theme only, use this direction where it fits the known role and posting. " + direction
    parts = [instructions]
    if portrait:
        depicted_as = "woman" if portrait.appearance["presentation"] == "female" else "man"
        casting = f"For this fictional portrait, depict the commander as an adult {depicted_as}."
        if portrait.age_years is not None:
            casting += (f" Match the recorded age of {portrait.age_years} years in the face and other natural age cues. "
                        "Keep traits such as hair colour and grooming open to interpretation.")
        parts.append(casting)
        if portrait.governor:
            parts.append(portrait.governor.direction)
            if portrait.governor.setting:
                approved["governed colony"] = portrait.governor.setting
    parts.append(json.dumps(approved, ensure_ascii=False))
    prompt = "\n\n".join(parts)
    has_scene = bool(scene_direction(document))
    budget = 2850 if has_scene else 4000
    if len(prompt) > budget and (colony := approved.get("governed colony")):
        # Keep the environmental readings in the brief. The full posting remains in the portrait metadata.
        approved["governed colony"] = {"environment": colony.get("environment")}
        parts[-1] = json.dumps(approved, ensure_ascii=False, separators=(",", ":"))
        prompt = "\n\n".join(parts)
        if has_scene and len(prompt) > 3340:
            # The physical setting appears in both prose and data. Keep the readings
            # and identity first, shortening secondary casting and inventory detail.
            environment = approved["governed colony"]["environment"] or {}
            approved["governed colony"]["environment"] = environment | {
                "atmosphericGases": (environment.get("atmosphericGases") or [])[:3]
            }
            approved.pop("speciality", None)
            for key in ("rank", "posting"):
                if key in approved:
                    approved[key] = text(approved[key], 80)
            parts[-1] = json.dumps(approved, ensure_ascii=False, separators=(",", ":"))
            prompt = "\n\n".join(parts)
    return append_scene(prompt, document, staging=(
        "Keep the named commander as the only recognisable figure. Use a compatible gesture, expression or object."
    ))


def prepared_prompt(conn, record, selection, style, report_id=None, *, theme=None, visual_direction=None, include_inputs=False):
    from commander_reports import facts, report_document, report_rows

    scope, label, current = selection
    if report_id is None and current is None:
        latest = next(iter(report_rows(conn, scope)), None)
        report_id = latest["id"] if latest else None
    source = document = None
    if report_id is None:
        evidence = facts(record, label, current) if current is not None else None
    else:
        report_id = report_titles.report_id({"reportId": report_id})
        document = report_document(conn, scope, report_id)
        evidence = document.get("evidence")
        source = {"id": report_id, "title": report_titles.titles(conn, "commander").get(report_id) or document["title"],
                  "artworkTarget": summary_label(label, evidence)}
    if not isinstance(evidence, dict):
        raise ArchiveError("report_unavailable", "Choose a synced commander or a saved commander report to prepare a portrait.")
    portrait = PortraitContext(recorded_age(evidence), appearance(evidence.get("name"), scope),
                               governor_artwork.context(conn, record, scope, evidence, include_inputs=include_inputs))
    return portrait_prompt(evidence, style, theme=theme, visual_direction=visual_direction, portrait=portrait,
                           document=document), source, portrait
