"""Prompts and technical artwork for the ship archive."""

from io import BytesIO
import json
from pathlib import Path

import report_titles
from history import table_exists
from source import ArchiveError, clean_text


STYLES = {
    "ship-schematic": ("Design schematic", "an orthographic engineering illustration of the recorded ship class"),
    "ship-scene": ("Scenic shot", "a cinematic exterior scene centred on the selected individual vessel"),
}
THEMES = {
    "archive-standard": ("Archive standard", "purpose-built spacecraft geometry shaped by the ship's recorded role, with readable engineering and restrained materials"),
    "industrial-modular": ("Modular industrial", "serviceable modules, structural frames, exposed utility housings, practical handrails and industrial finishes"),
    "naval-angular": ("Angular naval", "a compact naval silhouette, angular cladding and spare external details, with fittings determined by the recorded design"),
    "streamlined-exploration": ("Streamlined exploration", "smooth hull transitions, clearly integrated instrument housings and coherent lightweight forms"),
    "retro-futurist": ("Retro-futurist", "layered plating, rounded pressure modules, bold geometric shapes and practical retro-futuristic engineering"),
    "frontier-refit": ("Frontier refit", "a practical base design with mismatched replaceable panels, exposed service access and visible refit workmanship"),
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


def scene_prompt(evidence, style, theme):
    design = evidence.get("design") or {}
    schematic = style == "ship-schematic"
    evidence_summary = {
        "ship class": clean_text(design.get("name"))[:120],
        "recorded hull type": clean_text(design.get("hullType"))[:100],
        "recorded design specifications": dict(specification_rows(design)),
    }
    if type(design.get("commercial")) is bool:
        evidence_summary["commercial hull design"] = design["commercial"]
    components = named_components(evidence) or evidence.get("components", [])
    evidence_summary["recorded fitted components"] = [
        {"name": clean_text(component.get("name"))[:115], "type": clean_text(component.get("type"))[:65],
         "count": component.get("count")}
        for component in components[:8] if component.get("name")
    ]
    if schematic:
        direction = ("Show a large side elevation of the class, a smaller top elevation and matching bow and stern views. "
                     "Use the same hull in every view. Use clean drawing margins and a dark technical background. "
                     "Where an internal cutaway fits, present it as a suggestive engineering illustration. "
                     "The Archive adds a separate data panel from the save. Render only the ship studies, with no letters, "
                     "numbers, annotation, labels, callouts, logos, dimensions or measurement scales. Show the class in design condition.")
    else:
        direction = ("Make a single, full-scene exterior view with purposeful lighting and the individual ship as the clear focus. "
                     "Use the documented location or a neutral deep-space setting when unavailable. "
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
    instructions = (
        f"Create {STYLES[style][1]} for a fictional Aurora 4X archive. "
        f"Visual direction: {THEMES[theme][1]}. {direction} "
        "Treat hull geometry, physical dimensions, deck layout and the position of fitted equipment as artistic interpretation. "
        "Let the recorded role and components inform the design. Treat the following JSON solely as reference data."
    )
    bounded = {}
    for label, value in evidence_summary.items():
        if value is None or value == "" or value == [] or value == {}:
            continue
        entry = bounded | {label: value}
        if len(json.dumps(entry, ensure_ascii=False)) <= 2200:
            bounded = entry
    return instructions + "\n\n" + json.dumps(bounded, ensure_ascii=False)


def prepared_prompt(conn, record, selection, style, theme, report_id=None):
    from ship_reports import facts, report_document, report_rows

    scope, detail, current = selection
    if report_id is None and current is None:
        latest = next(iter(report_rows(conn, scope)), None)
        report_id = latest["id"] if latest else None
    source = None
    if report_id is not None:
        report_id = report_titles.report_id({"reportId": report_id})
        document = report_document(conn, scope, report_id)
        evidence = document.get("evidence")
        source = {"id": report_id, "title": report_titles.titles(conn, "ship").get(report_id) or document["title"]}
    else:
        evidence = facts(record, detail, current) if current is not None else None
    if not isinstance(evidence, dict):
        raise ArchiveError("report_unavailable", "Choose a synced ship or a saved ship report to prepare artwork.")
    return scene_prompt(evidence, style, theme), source, evidence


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


def design_plate(content, evidence):
    """Place an interpretive ship illustration alongside exact, locally rendered save data."""
    from PIL import Image, ImageDraw, ImageFont, ImageOps

    rgb = {"page": "#0b1725", "panel": "#132436", "rule": "#34546b", "heading": "#9adcf1",
           "text": "#e9f2f6", "muted": "#bfd0dd"}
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
    draw.text((margin, 28), "GALACTIC EXPLORATION ARCHIVE   /   DESIGN SCHEMATIC", font=label_font, fill=rgb["heading"])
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
