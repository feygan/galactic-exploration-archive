"""Prompts and technical artwork for the ship archive."""

from io import BytesIO
import json
from pathlib import Path

import report_titles
from report_art_scene import scene_direction
from history import table_exists
from ship_hull_roles import hull_design
from source import ArchiveError, clean_text


ARTWORK_TYPES = {
    "ship-schematic": ("Design schematic", "photoreal orthographic engineering views of the recorded ship class"),
    "ship-scene": ("Scenic shot", "a cinematic exterior scene centred on the selected hull"),
    "engineering-cutaway": ("Engineering cutaway", "a longitudinal hull cutaway, with a readable exterior silhouette and selected installed systems visible inside"),
    "exploded-assembly": ("Exploded assembly", "a restrained isometric exploded assembly with major hull modules aligned along a single assembly axis"),
    "recognition-plate": ("Recognition plate", "a high-contrast naval recognition study with a full side silhouette and a smaller matching oblique view"),
    "orbital-approach": ("Orbital approach", "a wide exterior approach view with realistic perspective and the ship's forward silhouette clearly visible"),
    "yard-documentary": ("Shipyard documentary", "a close documentary-style image emphasising construction details, hull joins and the scale of the vessel"),
    "stern-study": ("Stern and drive study", "a three-quarter stern study with a clear view of the recorded propulsion arrangement"),
    "museum-model": ("Museum model", "a finely made miniature of the ship photographed against a simple archive display backdrop"),
    "hull-profile": ("Hull profile", "a full side-on photograph of the ship in clear diffuse light, showing surface materials and hull geometry end to end"),
    "low-light-transit": ("Low-light transit", "a low-light exterior photograph with the vessel revealed by a thin rim of illumination"),
    "close-escort-view": ("Close escort view", "an exterior view framed from nearby, with the selected ship filling the frame and a strong sense of depth"),
}
LEGACY_TYPES = {"ink-rendering": "hull-profile"}
STYLES = ARTWORK_TYPES | {"ink-rendering": ("Pen-and-ink study", "")}
THEMES = {
    "archive-standard": ("Archive standard", "restrained service materials, readable seams and finishes suited to the recorded role"),
    "industrial-modular": ("Modular industrial", "replaceable surface panels, bolted maintenance covers and practical industrial finishes"),
    "naval-angular": ("Angular naval", "faceted local cladding, subdued naval coatings and sparse surface details"),
    "streamlined-exploration": ("Streamlined exploration", "smooth surface transitions, flush access panels and clean lightweight finishes"),
    "retro-futurist": ("Retro-futurist", "layered plating seams, enamel finishes and bold bands of accent colour"),
    "frontier-refit": ("Frontier refit", "mismatched replaceable panels, visible repairs and scuffed access covers appropriate to the recorded condition"),
    "hard-science": ("Hard-science utility", "heat-resistant finishes, understated markings and visible seams at service access points"),
    "heavy-freight": ("Heavy freight", "hard-wearing cargo-area finishes, practical grip textures and impact-resistant surface cladding"),
    "orbital-workboat": ("Orbital workboat", "hazard-colour accents, durable service finishes and well-marked access points"),
    "ceremonial-fleet": ("Ceremonial fleet", "an elegant service finish with disciplined markings and restrained metallic accents"),
    "sculptural-composite": ("Sculptural composite", "light-catching composite surfaces and precise inset panels"),
    "monolithic-armor": ("Monolithic plating", "broad lapped and stepped surface panels consistent with recorded protection"),
    "pioneer-age": ("Early space age", "visible rivets and welds, painted metal and simple insulating treatments"),
    "deepspace-survey": ("Deep-space survey", "quiet scientific finishes and subtle contrast around recorded instruments"),
    "civil-service": ("Civil service", "subdued public-service livery and easily readable painted accents at access points"),
    "stealth-industrial": ("Low-visibility industrial", "soft graphite surfaces and muted illumination consistent with recorded equipment"),
    "express-line": ("Express liner", "clean service finish and restrained high-contrast colour bands suited to the role"),
    "polar-utility": ("Polar utility", "pale ceramic finishes, insulated-looking surfaces and colour-coded access panels"),
}
PLATE_LAYOUTS = {
    "ship-schematic": ("Design schematic", "Show a large side elevation, a smaller top elevation, and matching bow and stern views. "
                       "Use the same hull in every view. Use clean drawing margins and a dark technical background. "
                       "Use physically rendered surfaces and lighting. Where an internal cutaway fits, use the same materials inside the hull."),
    "engineering-cutaway": ("Engineering cutaway", "Open a single longitudinal section of the hull selected for its visual clarity. "
                              "Keep removed plating legible and interior placements suggestive. Use a dark graphite backdrop."),
    "exploded-assembly": ("Exploded assembly", "Show fitted modules gently separated along one consistent axis. Leave space "
                          "between groups and maintain their relative orientation. Use muted slate behind the drawing."),
    "recognition-plate": ("Recognition plate", "Use strongly readable silhouettes and leave broad negative space between views. "
                          "Show the same serviceable hull from side and three-quarter perspectives against a neutral field."),
}
PLATE_COLOURS = {
    "ship-schematic": ("#0b1725", "#132436", "#34546b", "#9adcf1", "#e9f2f6", "#bfd0dd"),
    "engineering-cutaway": ("#191b1e", "#272b2f", "#675549", "#ffc28b", "#f7eee7", "#dfc7b5"),
    "exploded-assembly": ("#252239", "#302d46", "#645d87", "#d2c2ff", "#f1eeff", "#d7cceb"),
    "recognition-plate": ("#e5ebe6", "#f4f6ef", "#839b8f", "#144a3e", "#172c28", "#344d45"),
}
SPECIFICATIONS = (
    ("tonnage", "Displacement", " t"),
    ("designCrew", "Design crew", ""),
    ("speedKmS", "Design speed", " km/s"),
    ("fuelCapacityLitres", "Fuel capacity", " L"),
    ("cargoCapacityTons", "Cargo capacity", " t"),
    ("enginePower", "Engine power", " EP"),
    ("buildCost", "Build cost", " BP"),
    ("plannedDeploymentMonths", "Planned deployment", " months"),
    ("maintenanceCapacity", "Maintenance supplies", " MSP"),
    ("jumpDistanceKm", "Jump distance", " km"),
    ("armourThickness", "Armour layers", ""),
    ("thermalSignature", "Thermal signature", ""),
)
FONT_DIRECTORY = Path(__file__).with_name("report_assets") / "fonts"


def theme_value(value):
    if value is None:
        return next(iter(THEMES))
    if not isinstance(value, str) or value not in THEMES:
        raise ArchiveError("input_invalid", "Choose a supported visual theme for this ship.")
    return value


def has_design_plate(style):
    return style in PLATE_LAYOUTS


def target(conn, record, ship_id):
    from ship_reports import report_scope, target as report_target

    request = {"shipId": ship_id}
    try:
        return report_target(conn, record, request)
    except ArchiveError as exc:
        if exc.code != "selection_invalid":
            raise
        scope = report_scope(record, request)
        label = saved_target(conn, scope)
        if label is None:
            raise
        return scope, label, None


def saved_target(conn, scope):
    if not table_exists(conn, "record_artwork"):
        return None
    row = conn.execute("""SELECT details FROM record_artwork
        WHERE game_id = ? AND race_id = ? AND target_id = ? AND target_kind = 'ship'
        ORDER BY created_at DESC, rowid DESC LIMIT 1""", scope).fetchone()
    if row is None:
        return None
    label = json.loads(row["details"]).get("shipArtworkTarget", {})
    name = label.get("shipName") or "Archived ship"
    return label | {"shipId": scope[2], "shipName": name, "title": name, "systemId": None}


def summary_label(detail, evidence=None):
    if evidence is not None:
        return {"shipName": evidence.get("name"), "classId": evidence.get("classId"),
                "className": evidence.get("className"), "systemName": evidence.get("systemName"),
                "gameDate": evidence.get("snapshotDate")}
    return {key: detail.get(key) for key in ("shipName", "classId", "className", "systemName", "gameDate")}


def source_label(conn, identity, detail, source_report_id):
    if source_report_id is None:
        return summary_label(detail)
    from ship_reports import report_document

    source = report_document(conn, (identity[0], identity[1], int(identity[3])), source_report_id)
    return summary_label(detail, source["evidence"])


def report_options(conn, scope):
    from ship_reports import report_rows

    titles = report_titles.titles(conn, "ship")
    return [{"id": row["id"], "title": titles.get(row["id"]) or json.loads(row["document"])["title"]}
            for row in report_rows(conn, scope)]


def number(value):
    if type(value) is int:
        return f"{value:,}"
    if type(value) is float:
        return f"{value:,.3f}".rstrip("0").rstrip(".")
    return ""


def named_components(evidence):
    return evidence.get("majorComponents") or [component for component in evidence.get("components", [])
                                                if component.get("custom") is True]


def specification_rows(design):
    rows = []
    for key, label, unit in SPECIFICATIONS:
        if text := number(design.get(key)):
            rows.append((label, text + unit))
    return rows


def scene_prompt(evidence, style, theme, *, visual_direction=None, sci_fi_geometry=None, role_direction=None,
                 hull=None, representative=False, document=None):
    style = LEGACY_TYPES.get(style, style)
    design = evidence.get("design") or {}
    hull = hull if hull is not None else hull_design(evidence)
    schematic = has_design_plate(style)
    evidence_summary = {
        "ship class": clean_text(design.get("name") or evidence.get("className"))[:120],
        "recorded hull type": clean_text(design.get("hullType"))[:100],
        "in-game date": clean_text(evidence.get("snapshotDate"))[:32],
        "recorded fitted components": hull["fittings"],
        "recorded design specifications": dict(specification_rows(design)),
    }
    if type(design.get("commercial")) is bool:
        evidence_summary["commercial hull design"] = design["commercial"]
    if schematic:
        direction = (f"{PLATE_LAYOUTS[style][1]} The Archive adds a separate data panel from the save. "
                     "Render only the ship studies, with no letters, "
                     "numbers, annotation, labels, callouts, logos, dimensions or measurement scales. Show the class in design condition.")
    else:
        setting = ("The model is an archival presentation independent of its recorded operational location."
                   if style == "museum-model" else "Use the documented location or a neutral deep-space setting when unavailable.")
        direction = ("Make a single composition with purposeful lighting and the individual ship as the clear focus. "
                     f"{setting} "
                     "Show wear or an exterior damage effect only when the recorded condition supports it. "
                     "Avoid readable text, diagrams, panels and watermarks.")
        condition = evidence.get("condition") or {}
        damage = condition.get("damage") or evidence.get("damage") or {}
        evidence_summary |= {
            "ship": clean_text(evidence.get("name"))[:120],
            "recorded system": clean_text(evidence.get("systemName"))[:100],
            "recorded location": clean_text(evidence.get("locationName"))[:100],
            "reported armour damage": damage.get("armourDamage"),
        }
    parts = [
        "Design one original photorealistic Aurora 4X spacecraft. Resolve its main volumes, proportions, silhouette, "
        "open spaces, and drive placement before adding any surface detail. The fitted equipment and role determine the "
        "functional layout. Use the selected sci-fi design language to shape that layout. Both should read as a plain silhouette. "
        "Do not fall back to a generic long cylindrical or rectangular spine with interchangeable modules.",
        f"Role-driven hull layout — {hull['roleName']}: {hull['geometry']} {hull['classVariation']}",
    ]
    if role_direction:
        parts.append(f"Selected ship types for the artwork brief. Combine compatible emphases on one hull.\n{role_direction}")
    if sci_fi_geometry:
        parts.append(f"Sci-fi hull geometry: {sci_fi_geometry} Apply it to the large shapes and their arrangement while keeping the role-defining volumes legible.")
    if visual_direction:
        parts.append(visual_direction)
    if theme is not None:
        parts.append(f"Finish theme: {THEMES[theme][1]}. Apply it to surfaces and trim after the hull layout is fixed.")
    parts.extend((
        f"Create {ARTWORK_TYPES[style][1]}. {direction}",
        "Keep the same silhouette, primary volumes, and equipment locations in all views. Keep visible equipment consistent "
        "with recorded fittings and counts. Leave unsupported weapons, solar wings and decorative machinery off the hull. "
        "Hull dimensions, layout and equipment positions are artistic interpretations. The following JSON is reference data.",
    ))
    if representative:
        parts.append("This is the standard design of a ship class. Depict a representative serviceable vessel with the recorded class fittings.")
    instructions = "\n\n".join(parts)
    scene = scene_direction(document, limit=max(0, min(430, 3900 - len(instructions) - 950)), staging=(
        "Keep the selected hull in view. Translate crew decisions into compatible exterior motion, spacing, signalling, "
        "lighting or visible handling of recorded equipment."
    )) if not schematic and style != "museum-model" else ""
    excerpt = "\n\n" + scene if scene else ""
    budget = min(2200, 3900 - len(instructions) - len(excerpt) - 2)
    bounded = {}
    for label, value in evidence_summary.items():
        if value is None or value == "" or value == [] or value == {}:
            continue
        entry = bounded | {label: value}
        if len(json.dumps(entry, ensure_ascii=False)) <= budget:
            bounded = entry
    return instructions + "\n\n" + json.dumps(bounded, ensure_ascii=False) + excerpt


def prepared_prompt(conn, record, selection, style, theme, report_id=None, *, visual_direction=None,
                    sci_fi_geometry=None, role_direction=None):
    from ship_reports import facts, report_document, report_rows

    scope, detail, current = selection
    if report_id is None and current is None:
        latest = next(iter(report_rows(conn, scope)), None)
        report_id = latest["id"] if latest else None
    source = document = None
    if report_id is not None:
        report_id = report_titles.report_id({"reportId": report_id})
        document = report_document(conn, scope, report_id)
        evidence = document.get("evidence")
        source = {"id": report_id, "title": report_titles.titles(conn, "ship").get(report_id) or document["title"]}
    else:
        evidence = facts(record, detail, current) if current is not None else None
    if not isinstance(evidence, dict):
        raise ArchiveError("report_unavailable", "Choose a synced ship or a saved ship report to prepare artwork.")
    hull = hull_design(evidence)
    prompt = scene_prompt(evidence, style, theme, visual_direction=visual_direction, sci_fi_geometry=sci_fi_geometry,
                          role_direction=role_direction, hull=hull, document=document)
    return prompt, source, evidence, hull


def lines_for(value, width, draw, font, limit=2):
    """Wrap display text to a fixed panel width, including unspaced ship names."""
    remainder = clean_text(value)
    result = []
    for index in range(limit):
        if draw.textlength(remainder, font=font) <= width:
            result.append(remainder)
            break
        end = len(remainder)
        suffix = "…" if index == limit - 1 else ""
        while end > 1 and draw.textlength(remainder[:end] + suffix, font=font) > width:
            end -= 1
        if (space := remainder.rfind(" ", 0, end)) > end // 2:
            end = space
        result.append(remainder[:end].rstrip() + suffix)
        remainder = remainder[end:].lstrip()
    return result


def design_plate(content, evidence, *, style="ship-schematic"):
    """Place an interpretive ship illustration alongside exact, locally rendered save data."""
    from PIL import Image, ImageDraw, ImageFont, ImageOps

    rgb = dict(zip(("page", "panel", "rule", "heading", "text", "muted"), PLATE_COLOURS[style]))
    with Image.open(BytesIO(content)) as loaded:
        loaded = ImageOps.exif_transpose(loaded).convert("RGBA")
        loaded.thumbnail((1520, 1200), Image.Resampling.LANCZOS)
    layout_width = min(1600, max(1200, loaded.width + 80))
    margin, gap, padding = 40, 24, 24
    panel_width = (layout_width - 2 * margin - gap) // 2
    title_font = ImageFont.truetype(str(FONT_DIRECTORY / "Barlow-SemiBold.ttf"), 52)
    label_font = ImageFont.truetype(str(FONT_DIRECTORY / "Barlow-SemiBold.ttf"), 23)
    body_font = ImageFont.truetype(str(FONT_DIRECTORY / "Barlow-Regular.ttf"), 23)
    foot_font = ImageFont.truetype(str(FONT_DIRECTORY / "Barlow-Regular.ttf"), 18)
    metrics = ImageDraw.Draw(Image.new("RGB", (1, 1)))
    design = evidence.get("design") or {}
    title = clean_text(design.get("name") or evidence.get("name"))[:240] or "Ship design"
    title_lines = lines_for(title, layout_width - 2 * margin, metrics, title_font)
    specifications = specification_rows(design) or [("Design measurements", "Unavailable")]
    components = named_components(evidence)
    component_lines = []
    for component in components[:9]:
        count = number(component.get("count"))
        component_name = clean_text(component.get("name"))[:200]
        label = f"{count} × {component_name}" if count else component_name
        rating = number(component.get("rating"))
        rating_label = clean_text(component.get("ratingLabel"))[:45]
        if rating_label and rating:
            label += f"  ·  {rating_label} {rating}"
        component_lines.extend(lines_for(label, panel_width - 2 * padding, metrics, body_font))
    if len(components) > 9:
        component_lines.append(f"{len(components) - 9} additional designs in the ship record")
    if not component_lines:
        component_lines = ["Campaign-designed equipment unavailable in this record."]
    first_panel_y = 88 + len(title_lines) * 55
    illustration_y = first_panel_y + 24
    lower_panel_y = illustration_y + loaded.height + 24
    panel_height = 85 + max(len(specifications), len(component_lines)) * 32
    sheet = Image.new("RGB", (layout_width, lower_panel_y + panel_height + 58), rgb["page"])
    draw = ImageDraw.Draw(sheet)
    label = PLATE_LAYOUTS[style][0].upper()
    draw.text((margin, 28), f"GALACTIC EXPLORATION ARCHIVE   /   {label}", font=label_font, fill=rgb["heading"])
    for index, title_line in enumerate(title_lines):
        draw.text((margin, 57 + index * 55), title_line, font=title_font, fill=rgb["text"])
    subtitle = [clean_text(design.get("hullType")), clean_text(evidence.get("snapshotDate"))]
    if display := "   /   ".join(part for part in subtitle if part):
        draw.text((margin, first_panel_y - 27), lines_for(display, layout_width - 2 * margin, draw, label_font, limit=1)[0],
                  font=label_font, fill=rgb["muted"])
    draw.rounded_rectangle((margin, first_panel_y + 12, layout_width - margin, lower_panel_y - 12), 12,
                           fill=rgb["panel"], outline=rgb["rule"], width=2)
    sheet.paste(loaded, ((layout_width - loaded.width) // 2, illustration_y), loaded)
    right_panel_x = margin + panel_width + gap
    for x, heading in ((margin, "CLASS SPECIFICATIONS"), (right_panel_x, "CAMPAIGN-DESIGNED COMPONENTS")):
        draw.rounded_rectangle((x, lower_panel_y, x + panel_width, lower_panel_y + panel_height), 12,
                               fill=rgb["panel"], outline=rgb["rule"], width=2)
        draw.text((x + padding, lower_panel_y + 19), heading, font=label_font, fill=rgb["heading"])
        draw.line((x + padding, lower_panel_y + 53, x + panel_width - padding, lower_panel_y + 53), fill=rgb["rule"], width=2)
    for index, (label, value) in enumerate(specifications):
        row_y = lower_panel_y + 64 + index * 32
        draw.text((margin + padding, row_y), label, font=body_font, fill=rgb["muted"])
        draw.text((margin + panel_width - padding, row_y), value, anchor="ra", font=body_font, fill=rgb["text"])
    for index, line in enumerate(component_lines):
        draw.text((right_panel_x + padding, lower_panel_y + 64 + index * 32), line, font=body_font, fill=rgb["text"])
    draw.text((margin, lower_panel_y + panel_height + 17),
              "Specifications and component quantities from the Aurora 4X save. Hull appearance and layout are artistic interpretations.",
              font=foot_font, fill=rgb["muted"])
    output = BytesIO()
    sheet.save(output, format="PNG")
    return output.getvalue()
