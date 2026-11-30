"""Expose exploration views and user map settings from the approved archive cache."""

from math import isfinite

from source import ArchiveError, EXPLORATION_VERSION, MINERAL_NAMES


LAYERS = ("colonies", "survey", "minerals", "markers", "annotations")


def needs_sync(campaign):
    return campaign.get("explorationVersion") != EXPLORATION_VERSION


def map_defaults():
    return {
        "positions": [], "layers": {layer: True for layer in LAYERS},
        "markers": [], "annotations": [], "bodyNotes": [],
    }


def map_settings(record):
    stored = map_defaults() | record.get("mapSettings", {})
    campaign = record["campaign"]
    visible = stored.copy()
    for key in ("positions", "markers", "annotations"):
        visible[key] = [item for item in stored[key] if str(item["systemId"]) in campaign["systems"]]
    visible["bodyNotes"] = [note for note in stored["bodyNotes"] if str(note["bodyId"]) in campaign["bodies"]]
    return visible


def ensure_visible(records, item_id, label):
    if type(item_id) is not int or str(item_id) not in records:
        raise ArchiveError("selection_invalid", f"Select a known {label} in the current archive.")
    return records[str(item_id)]


def upsert(items, field, item_id, item):
    entries = {value[field]: value for value in items}
    if item is None:
        entries.pop(item_id, None)
    else:
        entries[item_id] = item
    return list(entries.values())


def validated_coordinate(value):
    if type(value) not in (int, float) or abs(value) > 10 ** 9 or not isfinite(value):
        raise ArchiveError("input_invalid", "Map positions require finite coordinates within the supported range.")
    return value


def validated_text(value, limit):
    if not isinstance(value, str) or len(value) > limit or "\0" in value:
        raise ArchiveError("input_invalid", f"Use text up to {limit} characters.")
    return value.strip()


def update_map_settings(record, request):
    settings = map_defaults() | record.get("mapSettings", {})
    campaign = record["campaign"]
    systems, bodies = campaign["systems"], campaign["bodies"]

    if "resetPositions" in request:
        if type(request["resetPositions"]) is not bool:
            raise ArchiveError("input_invalid", "The layout reset flag needs a true or false value.")
        if request["resetPositions"]:
            settings["positions"] = []

    if "positions" in request:
        updates = request["positions"]
        if not isinstance(updates, list) or len(updates) > len(systems):
            raise ArchiveError("input_invalid", "Provide a list of coordinates for known map systems.")
        positions = {item["systemId"]: item for item in settings["positions"]}
        for item in updates:
            if not isinstance(item, dict):
                raise ArchiveError("input_invalid", "Each map position needs a system and coordinates.")
            system_id = item.get("systemId")
            ensure_visible(systems, system_id, "system")
            positions[system_id] = {
                "systemId": system_id,
                "x": validated_coordinate(item.get("x")),
                "y": validated_coordinate(item.get("y")),
            }
        settings["positions"] = list(positions.values())

    if "layers" in request:
        layers = request["layers"]
        if not isinstance(layers, dict) or any(key not in LAYERS or type(value) is not bool for key, value in layers.items()):
            raise ArchiveError("input_invalid", "Map layers need known identifiers and true or false values.")
        settings["layers"] = settings["layers"] | layers

    if "marker" in request:
        marker = request["marker"]
        if not isinstance(marker, dict):
            raise ArchiveError("input_invalid", "A map marker needs a known system and a label.")
        system_id = marker.get("systemId")
        ensure_visible(systems, system_id, "system")
        label = validated_text(marker.get("label"), 80)
        kind = validated_text(marker.get("kind", "custom"), 32) or "custom"
        entry = {"systemId": system_id, "label": label, "kind": kind} if label else None
        settings["markers"] = upsert(settings["markers"], "systemId", system_id, entry)

    for name, stored, id_field, records, item_label in (
        ("annotation", "annotations", "systemId", systems, "system"),
        ("bodyNote", "bodyNotes", "bodyId", bodies, "body"),
    ):
        if name not in request:
            continue
        annotation = request[name]
        if not isinstance(annotation, dict):
            raise ArchiveError("input_invalid", "An annotation needs a known archive record and note text.")
        item_id = annotation.get(id_field)
        ensure_visible(records, item_id, item_label)
        note = validated_text(annotation.get("note"), 4000)
        entry = {id_field: item_id, "note": note} if note else None
        settings[stored] = upsert(settings[stored], id_field, item_id, entry)

    record["mapSettings"] = settings
    return map_settings(record)


def system_summaries(campaign):
    coverage = campaign["coverage"]
    summaries = {
        system["systemId"]: system | {
            "knownPlanets": 0,
            "knownMoons": 0,
            "surveyedBodies": 0 if coverage["bodySurveys"] else None,
            "totalBodies": 0,
            "colonyCount": 0 if coverage["colonies"] else None,
            "mineralIds": set(),
        }
        for system in campaign["systems"].values()
    }
    for body in campaign["bodies"].values():
        summary = summaries[body["systemId"]]
        summary["knownPlanets"] += body["bodyClass"] == 1
        summary["knownMoons"] += body["bodyClass"] == 2
        summary["totalBodies"] += 1
        if summary["surveyedBodies"] is not None and body["surveyed"] is True:
            summary["surveyedBodies"] += 1
        for mineral in body["minerals"] or []:
            if type(mineral["materialId"]) is int and (mineral["amount"] or 0) > 0:
                summary["mineralIds"].add(mineral["materialId"])
    for colony in campaign["colonies"].values():
        summary = summaries[colony["systemId"]]
        if summary["colonyCount"] is not None:
            summary["colonyCount"] += 1
    for summary in summaries.values():
        summary["mineralIds"] = sorted(summary["mineralIds"])
    return summaries


def galaxy(record):
    campaign = record["campaign"]
    summaries = sorted(system_summaries(campaign).values(), key=lambda system: (system["name"].casefold(), system["systemId"]))
    minerals = sorted({value for summary in summaries for value in summary["mineralIds"]})
    body_index = [
        {
            "systemId": body["systemId"], "bodyId": body["bodyId"], "name": body["name"], "bodyClass": body["bodyClass"],
            "hasCoordinates": body["xKm"] is not None and body["yKm"] is not None,
        }
        for body in campaign["bodies"].values() if body["name"]
    ]
    return {
        "needsSync": needs_sync(campaign),
        "gameDate": campaign["gameDate"],
        "systems": summaries,
        "connections": list(campaign["jumps"].values()),
        "minerals": [{"materialId": value, "name": MINERAL_NAMES.get(value) or f"Mineral #{value}"} for value in minerals],
        "bodies": body_index,
        "mapSettings": map_settings(record),
    }


def system_detail(record, system_id):
    campaign = record["campaign"]
    ensure_visible(campaign["systems"], system_id, "system")
    preferences = map_settings(record)
    marker = next((value for value in preferences["markers"] if value["systemId"] == system_id), None)
    note = next((value["note"] for value in preferences["annotations"] if value["systemId"] == system_id), "")
    notes = {value["bodyId"]: value["note"] for value in preferences["bodyNotes"]}
    bodies = [
        body | {"name": body["name"] or f"Body #{body['bodyId']}", "note": notes.get(body["bodyId"], "")}
        for body in campaign["bodies"].values() if body["systemId"] == system_id
    ]
    stars = [star for star in campaign.get("stars", {}).values() if star["systemId"] == system_id]
    stars.sort(key=lambda star: (star["componentNumber"] or 0, star["starId"]))
    points = [
        point | {"name": point.get("name", f"Jump point #{point['jumpPointId']}")}
        for point in campaign["jumpPoints"].values() if point["systemId"] == system_id
    ]
    return {
        "needsSync": needs_sync(campaign),
        "gameDate": campaign["gameDate"],
        "system": system_summaries(campaign)[system_id],
        "stars": stars,
        "bodies": bodies,
        "jumpPoints": points,
        "connections": [link for link in campaign["jumps"].values() if link["fromSystemId"] == system_id],
        "colonies": [colony for colony in campaign["colonies"].values() if colony["systemId"] == system_id],
        "marker": marker,
        "note": note,
    }
