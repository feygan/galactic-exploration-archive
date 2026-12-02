"""Artwork associated with a synced or archived campaign subject."""

from hashlib import sha256
import json
import re
from typing import NamedTuple

import academy_artwork
import colony_artwork
import commander_artwork
from creative_choices import options, selected
import dossier
import event_artwork
import fleet_artwork
import franchise_styles
from exploration import ensure_visible
from history import event_context, table_exists
import naval_art_roles
from report_art_scene import append_scene
import report_titles
import sector_artwork
import ship_artwork
import ship_class_artwork
from source import ArchiveError
import terraforming_artwork


STYLES = {
    "system": {
        "stellar-panorama": ("Stellar panorama", "a wide astronomical scene framed around the recorded stars"),
        "system-field-plate": ("System field plate", "a clean illustrated field plate with isolated groups for confirmed stellar components"),
        "orbital-observatory": ("Observatory illustration", "an observational image with restrained lighting and a scientific archive aesthetic"),
    },
    "star": {
        "stellar-portrait": ("Stellar portrait", "a full-disc portrait with the star as the clear centre of attention"),
        "photosphere-study": ("Photosphere study", "a close view of the star's limb and visible physical structure"),
        "stellar-observatory": ("Observatory illustration", "a richly lit telescope-style observation of the selected star against deep space"),
    },
}
REPORT_GALLERIES = {"fleet": fleet_artwork, "ship": ship_artwork, "ship-class": ship_class_artwork,
                    "colony": colony_artwork, "commander": commander_artwork, "academy": academy_artwork,
                    "sector": sector_artwork}
FRANCHISE_GALLERIES = REPORT_GALLERIES | {"event": event_artwork, "terraforming": terraforming_artwork}
THEME_GALLERIES = {"event": event_artwork, "fleet": fleet_artwork, "commander": commander_artwork,
                   "ship": ship_artwork, "ship-class": ship_artwork, "terraforming": terraforming_artwork,
                   "academy": academy_artwork, "sector": sector_artwork}
SHIP_GALLERIES = ("ship", "ship-class")
ALLOWED_SUFFIXES = {".png", ".jpeg", ".jpg", ".webp"}


class ImageBrief(NamedTuple):
    prompt: str
    source_report: dict | None = None
    ship_evidence: dict | None = None
    class_references: list | None = None
    creative: dict | None = None
    portrait: commander_artwork.PortraitContext | None = None
    hull_design: dict | None = None
    naval_role_settings: dict | None = None
    terraforming: terraforming_artwork.ArtworkBrief | None = None


def context(conn, record, target_kind, target_id):
    campaign = record["campaign"]
    if target_kind == "system":
        system = ensure_visible(campaign["systems"], target_id, "system")
        detail = {
            "title": system["name"], "systemId": target_id, "systemName": system["name"],
            "gameDate": campaign.get("gameDate"),
        }
    elif target_kind == "star":
        star = ensure_visible(campaign.get("stars", {}), target_id, "star")
        system_id = star["systemId"]
        system = ensure_visible(campaign["systems"], system_id, "system")
        detail = {
            "title": f"{system['name']} · {star['name']}", "systemId": system_id, "systemName": system["name"],
            "starId": target_id, "starName": star["name"], "gameDate": campaign.get("gameDate"),
        }
    elif target_kind == "event":
        event = event_context(conn, record, target_id)
        detail = {key: event.get(key) for key in ("title", "summary", "systemId", "systemName", "gameDate")}
        detail["eventKind"] = event["kind"]
    elif target_kind == "terraforming":
        _campaign, body, star, system, _selection, _ready = dossier.context(record, target_id)
        title = body.get("name") or f"Body #{target_id}"
        detail = {"title": title, "systemId": body["systemId"], "systemName": system["name"],
                  "bodyId": target_id, "bodyName": title, "starName": (star or {}).get("name"),
                  "gameDate": campaign.get("gameDate")}
    elif isinstance(target_kind, str) and target_kind in REPORT_GALLERIES:
        _scope, detail, current = REPORT_GALLERIES[target_kind].target(conn, record, target_id)
        detail["currentSnapshot"] = current is not None
    else:
        raise ArchiveError("selection_invalid", "Select an archive subject for this artwork.")
    identity = (campaign["gameId"], record["settings"]["raceId"], target_kind, str(target_id))
    return identity, detail


def artwork_types(target_kind):
    gallery = FRANCHISE_GALLERIES.get(target_kind)
    return gallery.ARTWORK_TYPES if gallery else STYLES[target_kind]


def style_value(target_kind, value=None):
    gallery = FRANCHISE_GALLERIES.get(target_kind)
    if gallery and isinstance(value, str):
        value = gallery.LEGACY_TYPES.get(value, value)
    return selected(artwork_types(target_kind), value, "artwork type" if gallery else "artwork style")


def theme_value(target_kind, value=None):
    if target_kind in SHIP_GALLERIES and value is None:
        return None
    gallery = THEME_GALLERIES.get(target_kind)
    return gallery.theme_value(value) if gallery else None


def artwork_items(conn, identity):
    if not table_exists(conn, "record_artwork"):
        return []
    rows = conn.execute(
        """SELECT id, kind, name, mime_type, created_at, details FROM record_artwork
           WHERE game_id = ? AND race_id = ? AND target_kind = ? AND target_id = ? AND kind = 'artwork'
           ORDER BY created_at DESC, rowid DESC""", identity,
    )
    return [dossier.asset_manifest(row) | json.loads(row["details"]) for row in rows]


def manifest(conn, record, request, *, resolved=None):
    target_kind, target_id = request.get("targetKind"), request.get("targetId")
    identity, detail = resolved if resolved is not None else context(conn, record, target_kind, target_id)
    items = artwork_items(conn, identity)
    settings = dossier.preferences(record["settings"])
    styles = artwork_types(target_kind)
    if gallery := FRANCHISE_GALLERIES.get(target_kind):
        detail.update(franchise_styles.manifest(target_kind))
        detail["legacyArtworkTypes"] = gallery.LEGACY_TYPES
        detail["legacyArtworkTypeLabels"] = {key: gallery.STYLES[key][0] for key in gallery.LEGACY_TYPES}
    if target_kind == "event" or target_kind in REPORT_GALLERIES or target_kind in STYLES:
        if target_kind == "event":
            sources = event_artwork.report_options(conn, target_id)
        elif target_kind in STYLES:
            from stellar_reports import report_rows

            scope = (identity[0], identity[1], detail["systemId"], detail.get("starId"))
            names = report_titles.titles(conn, "stellar")
            sources = [{"id": row["id"], "title": names.get(row["id"]) or json.loads(row["document"])["title"]}
                       for row in report_rows(conn, scope)]
        else:
            gallery = REPORT_GALLERIES[target_kind]
            sources = gallery.report_options(conn, (identity[0], identity[1], target_id))
        requested_report = request.get("sourceReportId")
        source_report = next((item for item in sources if item["id"] == requested_report), None) if requested_report is not None else (
            sources[0] if sources else None
        )
        if requested_report is not None and source_report is None:
            raise ArchiveError("report_unavailable", f"Select an existing report revision for this {target_kind}.")
        detail["reportSources"] = sources
        if source_report:
            detail["sourceReport"] = source_report
        if target_kind in REPORT_GALLERIES:
            detail["canPrepareArtwork"] = detail["currentSnapshot"] or bool(sources)
    if target_kind in THEME_GALLERIES:
        theme_gallery = THEME_GALLERIES[target_kind]
        detail["themes"] = options(theme_gallery.THEMES)
        detail["defaultTheme"] = theme_gallery.theme_value(None)
    if target_kind == "terraforming":
        detail["canPrepareArtwork"] = terraforming_artwork.has_scenario(record, request)
    if target_kind in SHIP_GALLERIES:
        detail.update(naval_art_roles.manifest())
        detail["designPlateStyles"] = [key for key in styles if ship_artwork.has_design_plate(key)]
        detail.update(ship_class_artwork.standard_metadata(conn, identity, detail))
    if target_kind == "colony" and detail["canPrepareArtwork"]:
        selection = colony_artwork.target(conn, record, target_id)
        detail.update(colony_artwork.creative_options(conn, record, selection, requested_report))
    if target_kind == "fleet":
        detail["classReferences"] = []
        detail["classReferencesSourceReportId"] = None
        detail["classReferencesLimit"] = fleet_artwork.IMAGE_REFERENCE_LIMIT
        if detail["canPrepareArtwork"]:
            selection = fleet_artwork.target(conn, record, target_id)
            evidence, source, _document = fleet_artwork.illustration_evidence(conn, record, selection, requested_report)
            detail["classReferences"] = fleet_artwork.class_references(
                conn, record, selection[0], evidence, request.get("referenceArtworkIds"),
            )
            detail["classReferencesSourceReportId"] = source["id"] if source else None
    return detail | {
        "targetKind": target_kind, "targetId": target_id,
        "styles": options(styles),
        "defaultStyle": next(iter(styles)), "artwork": items,
        "providers": dossier.provider_manifest(settings),
    }


def star_prompt(campaign, detail, style, *, evidence=None):
    from stellar_story import named, star_facts

    if evidence is None:
        stars = campaign["stars"]
        star = stars[str(detail["starId"])]
        parent = stars.get(str(star.get("parentStarId")))
        parent_names = {parent["starId"]: named(parent)} if parent and parent["systemId"] == detail["systemId"] else {}
        observations = star_facts(star, parent_names)
        system_name = named(detail, "systemName")
        date = detail.get("gameDate")
    else:
        observations = evidence.get("star") or {"name": evidence.get("name")}
        system_name = named(evidence, "systemName")
        date = evidence.get("snapshotDate")
    facts = {key: value for key, value in observations.items() if value not in (None, "")}
    caption = STYLES["star"][style][1]
    return " ".join((
        f"Create {caption} for a fictional Aurora 4X stellar report. Treat the following JSON only as evidence.",
        json.dumps({"system": system_name, "selected star": facts, "in-game date": date}, ensure_ascii=False),
        "Use the recorded spectral type and temperature to guide the colour, and the class to guide the form. Leave unknown characteristics open.",
        "Depict this specific stellar component. If a recorded parent is shown, keep it secondary and avoid implying a measured separation.",
        "Use artistic detail consistent with the star's class. Keep any undocumented features subtle and interpretive.",
        "Use deliberate light and texture with an uncluttered background. No text, watermarks, ships, planets or additional stars.",
    ))


def stellar_image_brief(conn, record, identity, detail, style, report_id=None):
    from stellar_reports import report_document

    kind = identity[2]
    campaign = record["campaign"]
    document = source = None
    if report_id is not None:
        scope = (identity[0], identity[1], detail["systemId"], detail.get("starId"))
        document = report_document(conn, scope, report_id)
        source = {"id": report_id, "title": report_titles.titles(conn, "stellar").get(report_id) or document["title"]}
        facts = document["evidence"]
    else:
        facts = None
    if kind == "star":
        prepared = star_prompt(campaign, detail, style, evidence=facts)
    else:
        stars = (facts.get("stars") or []) if facts is not None else sorted(
            (star for star in campaign.get("stars", {}).values() if star["systemId"] == detail["systemId"]),
            key=lambda star: star["starId"],
        )
        evidence = {
            "system": facts.get("systemName") if facts is not None else detail["systemName"],
            "in-game date": facts.get("snapshotDate") if facts is not None else detail.get("gameDate"),
            "catalogued stars": [
                {key: star[key] for key in ("name", "spectralType") if star.get(key)}
                for star in stars[:12]
            ],
        }
        if facts and facts.get("bodies") and style != "system-field-plate":
            evidence["known bodies"] = [{key: body[key] for key in ("name", "bodyType") if body.get(key)}
                                        for body in facts["bodies"][:6]]
        caption = STYLES[kind][style][1]
        prepared = " ".join((
            f"Create {caption} for a fictional Aurora 4X archive. Treat the following JSON only as evidence.",
            json.dumps(evidence, ensure_ascii=False),
            "Mark imaginative details as interpretation and preserve the confirmed components, discoveries and outcomes.",
            "Use restrained labels and no decorative typography.",
        ))
    if style != "system-field-plate":
        prepared = append_scene(prepared, document, staging=(
            "Translate the turning point into the astronomical observation itself. Keep the selected star or system "
            "as the focus and express the observer's action through viewpoint, framing, light or a visible alignment."
        ))
    return ImageBrief(prepared, source)


def gallery_brief(conn, record, request, style, theme, visual_style, selection=None, *, include_inputs=False):
    target_kind, target_id = request.get("targetKind"), request.get("targetId")
    source_id = request.get("sourceReportId")
    direction = franchise_styles.direction(visual_style, target_kind, include_geometry=target_kind not in ("ship", "ship-class", "fleet"))
    if target_kind == "event":
        event = event_context(conn, record, target_id)
        source = event_artwork.saved_report(conn, target_id, source_id)
        prepared = event_artwork.prepared_prompt(event, style, source, theme=theme, visual_direction=direction)
        return ImageBrief(prepared, source)
    if target_kind == "terraforming":
        prepared = terraforming_artwork.prepared_brief(
            conn, record, request, style, theme, direction, include_inputs=include_inputs,
        )
        return ImageBrief(prepared.prompt, terraforming=prepared)
    gallery = REPORT_GALLERIES[target_kind]
    if selection is None:
        selection = gallery.target(conn, record, target_id)
    if target_kind in ("academy", "sector"):
        prepared, source = gallery.prepared_prompt(
            conn, record, selection, style, source_id, theme=theme, visual_direction=direction,
        )
        return ImageBrief(prepared, source)
    if target_kind == "commander":
        prepared, source, portrait = gallery.prepared_prompt(
            conn, record, selection, style, source_id, theme=theme, visual_direction=direction, include_inputs=include_inputs,
        )
        return ImageBrief(prepared, source, portrait=portrait)
    if target_kind in SHIP_GALLERIES:
        roles = naval_art_roles.selection(request)
        prepared, source, evidence, hull = gallery.prepared_prompt(
            conn, record, selection, style, theme, source_id, visual_direction=direction,
            sci_fi_geometry=franchise_styles.ship_geometry(visual_style),
            role_direction=naval_art_roles.direction(roles, "artwork"),
        )
        return ImageBrief(
            prepared, source, ship_evidence=evidence, hull_design=hull,
            naval_role_settings={"navalRoles": roles, "navalRoleLabels": naval_art_roles.labels(roles)},
        )
    if target_kind == "fleet":
        prepared, source, references = gallery.prepared_prompt(
            conn, record, selection, style, source_id, request.get("referenceArtworkIds"),
            theme=theme, visual_direction=direction, hull_geometry=franchise_styles.ship_geometry(visual_style),
        )
        return ImageBrief(prepared, source, class_references=references)
    prepared, source, creative = gallery.prepared_prompt(
        conn, record, selection, style, source_id, theme=request.get("theme"),
        biosphere=request.get("biosphere"), visual_direction=direction,
    )
    return ImageBrief(prepared, source, creative=creative)


def prompt(conn, record, request):
    target_kind, target_id = request.get("targetKind"), request.get("targetId")
    if isinstance(target_kind, str) and target_kind in FRANCHISE_GALLERIES:
        style = style_value(target_kind, request.get("style"))
        theme = theme_value(target_kind, request.get("theme"))
        visual_style = franchise_styles.selected(request.get("visualStyle"), target_kind)
        brief = gallery_brief(conn, record, request, style, theme, visual_style)
        result = {"style": style, "prompt": brief.prompt, "visualStyle": visual_style, "theme": theme}
        if brief.creative is not None:
            result.update({key: brief.creative[key] for key in ("theme", "biosphere")})
        if brief.portrait is not None:
            result["portrait"] = brief.portrait.manifest()
        if brief.hull_design is not None:
            result["hullDesign"] = brief.hull_design
        if brief.naval_role_settings is not None:
            result.update(brief.naval_role_settings)
        if brief.terraforming is not None:
            result["bodyArtworkReference"] = brief.terraforming.reference
        if brief.class_references is not None:
            result.update(classReferences=brief.class_references,
                          classReferencesSourceReportId=brief.source_report["id"] if brief.source_report else None,
                          classReferencesLimit=fleet_artwork.IMAGE_REFERENCE_LIMIT)
        return result
    identity, detail = context(conn, record, target_kind, target_id)
    style = style_value(target_kind, request.get("style"))
    brief = stellar_image_brief(conn, record, identity, detail, style, request.get("sourceReportId"))
    return {"style": style, "prompt": brief.prompt}


def prepare_import(conn, record, request):
    identity, detail = context(conn, record, request.get("targetKind"), request.get("targetId"))
    path, content = dossier.import_bytes(request.get("filePath"), ALLOWED_SUFFIXES)
    suffix, mime, width, height = dossier.verify_art(content)
    asset = dossier.new_asset(
        "artwork", path.stem[:140] + suffix, content, mime, suffix,
        prompt=dossier.prompt_text(request.get("prompt")),
        settings={"method": "imported", "width": width, "height": height},
    )
    if identity[2] == "fleet":
        asset["details"]["fleetArtworkTarget"] = fleet_artwork.summary_label(detail)
    elif identity[2] == "ship":
        asset["details"]["shipArtworkTarget"] = ship_artwork.source_label(conn, identity, detail, request.get("sourceReportId"))
    elif identity[2] == "ship-class":
        asset["details"]["shipClassArtworkTarget"] = ship_class_artwork.summary_label(detail)
    elif identity[2] == "colony":
        asset["details"]["colonyArtworkTarget"] = colony_artwork.summary_label(detail)
    elif identity[2] == "commander":
        asset["details"]["commanderArtworkTarget"] = commander_artwork.summary_label(detail)
    elif identity[2] == "academy":
        asset["details"]["academyArtworkTarget"] = academy_artwork.summary_label(detail)
    elif identity[2] == "sector":
        asset["details"]["sectorArtworkTarget"] = sector_artwork.summary_label(detail)
    elif identity[2] == "terraforming":
        asset["details"]["settings"].update(terraforming_artwork.import_context(record, request, detail["gameDate"]))
    return identity, asset


def prepare_generation(conn, record, request):
    from ai_provider import AIProviderError, generate_artwork as call_provider

    target_kind, target_id = request.get("targetKind"), request.get("targetId")
    report_selection = None
    if isinstance(target_kind, str) and target_kind in REPORT_GALLERIES:
        gallery = REPORT_GALLERIES[target_kind]
        report_selection = gallery.target(conn, record, target_id)
        (game_id, race_id, subject_id), detail, _current = report_selection
        identity = (game_id, race_id, target_kind, str(subject_id))
    else:
        identity, detail = context(conn, record, target_kind, target_id)
    has_existing = table_exists(conn, "record_artwork") and conn.execute(
        """SELECT 1 FROM record_artwork
           WHERE game_id = ? AND race_id = ? AND target_kind = ? AND target_id = ? LIMIT 1""", identity,
    ).fetchone()
    if has_existing and request.get("confirmRegeneration") is not True:
        raise ArchiveError("regeneration_confirmation_required", "Approve generating another image for this record.")
    previous_id = request.get("previousArtworkId")
    if previous_id:
        scoped_file(conn, identity, previous_id)
    model = dossier.provider_model(record, "imageModel")
    artwork_prompt = dossier.prompt_text(request.get("prompt"), required=True)
    style = style_value(target_kind, request.get("style"))
    theme = theme_value(target_kind, request.get("theme"))
    size = request.get("size", "1536x1024")
    quality = request.get("quality", "medium")
    if not isinstance(size, str) or size not in dossier.SIZES or not isinstance(quality, str) or quality not in dossier.QUALITIES:
        raise ArchiveError("input_invalid", "Choose a supported image size and quality.")
    provider_prompt = artwork_prompt
    provider_options = {"model": model, "size": size, "quality": quality}
    visual_style = None
    brief = ImageBrief(artwork_prompt)
    if target_kind in FRANCHISE_GALLERIES:
        visual_style = franchise_styles.selected(request.get("visualStyle"), target_kind)
        brief = gallery_brief(conn, record, request, style, theme, visual_style, report_selection, include_inputs=True)
        provider_prompt = brief.prompt
        if artwork_prompt != brief.prompt:
            provider_prompt += ("\n\nUse these additional scene notes within the photographic treatment, "
                                "design direction and evidence of the brief above.\n" + artwork_prompt)
            if brief.portrait is not None:
                provider_prompt += "\n\nKeep the portrait's specified age, casting, and any colony setting from the brief."
            if brief.hull_design is not None:
                provider_prompt += ("\n\nUse any reused prompt only for compatible scene, camera and lighting notes. "
                                    "Keep the current role-driven hull layout, selected ship types and sci-fi hull geometry.")
        if brief.class_references:
            references = fleet_artwork.reference_inputs(conn, report_selection[0], brief.class_references)
            if references:
                provider_options["references"] = references
                provider_prompt += fleet_artwork.reference_instructions(brief.class_references)
        if brief.portrait and (governor := brief.portrait.governor) and governor.inputs:
            provider_options["references"] = governor.inputs
        if brief.terraforming and brief.terraforming.inputs:
            provider_options["references"] = brief.terraforming.inputs
    elif target_kind == "star" or request.get("sourceReportId") is not None:
        brief = stellar_image_brief(conn, record, identity, detail, style, request.get("sourceReportId"))
        provider_prompt = brief.prompt
        if artwork_prompt != brief.prompt:
            provider_prompt += f"\n\nUse this visual direction within the recorded details and constraints:\n{artwork_prompt}"
    conn.rollback()
    try:
        generated = call_provider(provider_prompt, **provider_options)
    except AIProviderError as exc:
        raise ArchiveError(exc.code, str(exc)) from exc
    content = generated["image_bytes"]
    suffix, mime, width, height = dossier.verify_art(content)
    if target_kind in SHIP_GALLERIES and ship_artwork.has_design_plate(style):
        content = ship_artwork.design_plate(content, brief.ship_evidence, style=style)
        suffix, mime, width, height = dossier.verify_art(content)
    style_label = artwork_types(target_kind)[style][0]
    settings = {
        "method": "generated", "provider": generated["provider"], "requestId": generated.get("request_id"),
        "style": style, "styleLabel": style_label, "size": size, "quality": generated.get("quality") or quality,
        "requestedQuality": quality, "width": width, "height": height,
    }
    if previous_id:
        settings["previousArtworkId"] = previous_id
    if theme is not None:
        settings.update(theme=theme, themeLabel=THEME_GALLERIES[target_kind].THEMES[theme][0])
    if visual_style is not None:
        settings.update(visualStyle=visual_style, visualStyleLabel=franchise_styles.STYLES[visual_style].label)
    if brief.portrait is not None:
        settings["portrait"] = brief.portrait.manifest()
    if brief.hull_design is not None:
        settings["hullDesign"] = brief.hull_design
    if brief.naval_role_settings is not None:
        settings.update(brief.naval_role_settings)
    if brief.creative is not None:
        settings.update({key: brief.creative[key] for key in ("theme", "themeLabel", "biosphere", "biosphereLabel")})
    if brief.terraforming:
        settings["terraformingScenario"] = brief.terraforming.scenario
        settings["terraformingGameDate"] = detail["gameDate"]
        settings["bodyArtworkReference"] = brief.terraforming.reference
        if brief.terraforming.orbit:
            settings["terraformingOrbit"] = brief.terraforming.orbit
    if brief.class_references:
        settings["classReferences"] = [{key: value for key, value in item.items() if key != "candidates"}
                                       for item in brief.class_references]
    source_report = brief.source_report
    if source_report:
        settings["sourceReportId"] = source_report["id"]
        settings["sourceReportTitle"] = source_report["title"]
    name = detail["title"][:120] + " - " + style_label + suffix
    asset = dossier.new_asset(
        "artwork", name, content, mime, suffix, model=generated["model"], prompt=artwork_prompt, settings=settings,
    )
    if target_kind == "fleet":
        asset["details"]["fleetArtworkTarget"] = fleet_artwork.summary_label(detail)
    elif target_kind == "ship":
        asset["details"]["shipArtworkTarget"] = ship_artwork.summary_label(detail, brief.ship_evidence)
    elif target_kind == "ship-class":
        asset["details"]["shipClassArtworkTarget"] = ship_class_artwork.summary_label(detail)
    elif target_kind == "colony":
        asset["details"]["colonyArtworkTarget"] = colony_artwork.summary_label(detail)
    elif target_kind == "academy":
        asset["details"]["academyArtworkTarget"] = academy_artwork.summary_label(detail)
    elif target_kind == "sector":
        asset["details"]["sectorArtworkTarget"] = sector_artwork.summary_label(detail)
    elif target_kind == "commander":
        asset["details"]["commanderArtworkTarget"] = (
            source_report["artworkTarget"] if source_report else commander_artwork.summary_label(detail)
        )
    return identity, asset


def save(conn, selection, asset):
    conn.execute("""CREATE TABLE IF NOT EXISTS record_artwork (
        id TEXT PRIMARY KEY, game_id INTEGER NOT NULL, race_id INTEGER NOT NULL,
        target_kind TEXT NOT NULL, target_id TEXT NOT NULL, kind TEXT NOT NULL,
        name TEXT NOT NULL, mime_type TEXT NOT NULL, suffix TEXT NOT NULL,
        created_at TEXT NOT NULL, details TEXT NOT NULL, sha256 TEXT NOT NULL, payload BLOB NOT NULL
    )""")
    conn.execute("""CREATE INDEX IF NOT EXISTS record_artwork_by_target
        ON record_artwork (game_id, race_id, target_kind, target_id, created_at DESC)""")
    content = asset["payload"]
    conn.execute("INSERT INTO record_artwork VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)", (
        asset["id"], *selection, asset["kind"], asset["name"], asset["mimeType"], asset["suffix"],
        asset["createdAt"], dossier.encode(asset["details"]), sha256(content).hexdigest(), content,
    ))


def scoped_file(conn, selection, file_id):
    row = None
    if table_exists(conn, "record_artwork") and isinstance(file_id, str) and re.fullmatch("[0-9a-f]{32}", file_id):
        row = conn.execute(
            """SELECT * FROM record_artwork
               WHERE game_id = ? AND race_id = ? AND target_kind = ? AND target_id = ? AND id = ? AND kind = 'artwork'""",
            (*selection, file_id),
        ).fetchone()
    if row is None:
        raise ArchiveError("file_unavailable", "Select artwork linked to this archive record.")
    return row


def selected_image(conn, record, target_kind, target_id, file_id, *, ship_class_id=None):
    if file_id in (None, ""):
        return None
    selection, _detail = context(conn, record, target_kind, target_id)
    if target_kind == "ship" and ship_class_id is not None:
        standard = ship_class_artwork.standard_metadata(conn, selection, {"classId": ship_class_id}).get("classStandard")
        if standard and standard["id"] == file_id:
            selection = (*selection[:2], "ship-class", str(ship_class_id))
    asset = scoped_file(conn, selection, file_id)
    if sha256(asset["payload"]).hexdigest() != asset["sha256"]:
        raise ArchiveError("file_unavailable", "The stored artwork failed its integrity check.")
    return asset["payload"]


def file(conn, record, archive_dir, request):
    identity, _detail = context(conn, record, request.get("targetKind"), request.get("targetId"))
    asset = scoped_file(conn, identity, request.get("fileId"))
    return dossier.asset_manifest(asset) | {"path": str(dossier.export_path(asset, archive_dir))}


def rename(conn, record, request):
    identity, _detail = context(conn, record, request.get("targetKind"), request.get("targetId"))
    row = scoped_file(conn, identity, request.get("fileId"))
    name, details = dossier.renamed_artwork(request, row)
    conn.execute("UPDATE record_artwork SET name = ?, details = ? WHERE id = ?", (name, details, row["id"]))
    return manifest(conn, record, request)


def delete(conn, record, request):
    dossier.confirm_artwork_deletion(request)
    identity, detail = context(conn, record, request.get("targetKind"), request.get("targetId"))
    row = scoped_file(conn, identity, request.get("fileId"))
    conn.execute("DELETE FROM record_artwork WHERE id = ?", (row["id"],))
    ship_class_artwork.remove_standard(conn, identity, row["id"])
    return manifest(conn, record, request, resolved=(identity, detail)), [{"id": row["id"], "suffix": row["suffix"]}]
