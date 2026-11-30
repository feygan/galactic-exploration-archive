"""Read the Archive's player-visible design catalogue."""

from collections import defaultdict

import directory_visibility
from source import ArchiveError


def metadata(record):
    campaign = record["campaign"]
    snapshot = campaign.get("shipDetails") or {}
    coverage = snapshot.get("coverage", {})
    status = "syncRequired"
    if snapshot.get("catalogueComplete"):
        status = "ready" if coverage.get("classDesign") else "unavailable"
    return {
        "status": status, "gameDate": campaign.get("gameDate"),
        "syncedAt": record.get("latestSummary", {}).get("syncedAt"), "coverage": coverage,
    }


def include_shipping_lines(record):
    return record["settings"].get("naval", {}).get("showCivilianShipping") is True


def checked_id(class_id):
    if type(class_id) is not int or not 0 < class_id <= 2**53 - 1:
        raise ArchiveError("selection_invalid", "Choose a ship class from the design catalogue.")
    return class_id


def visible_hulls(record):
    campaign = record["campaign"]
    naval = campaign.get("naval") or {}
    source = campaign["shipDetails"]["ships"]
    show_shipping = include_shipping_lines(record)
    grouped = defaultdict(list)
    for fleet_id, fleet in naval.get("fleets", {}).items():
        if fleet.get("fleetKind") != "fleet" or not (show_shipping or fleet.get("civilianShipping") is False):
            continue
        detail = naval["details"][fleet_id]
        selected = (detail.get("playerView") or detail) if not show_shipping else detail
        for item in selected["roster"]:
            hull = source.get(str(item["shipId"]))
            if hull:
                grouped[hull["classId"]].append({key: hull.get(key) for key in (
                    "shipId", "name", "hullNumber", "fleetId", "fleetName", "systemId", "systemName",
                )})
    for entries in grouped.values():
        entries.sort(key=lambda hull: (hull["name"].casefold(), hull["shipId"]))
    return grouped


def directory(record, request):
    stamp = metadata(record)
    if stamp["status"] != "ready":
        return stamp | {"classes": [], "hasRemoved": False}
    grouped = visible_hulls(record)
    coverage = stamp["coverage"]
    include_civilian = include_shipping_lines(record)
    removed = directory_visibility.removed_ids(record, "ship-class")
    summary_fields = ("classId", "name", "hullType", "hullAbbreviation", "tonnage", "commercial", "obsolete")
    classes = [
        {key: design.get(key) for key in summary_fields} | {
            "activeHullCount": len(grouped[design["classId"]]) if coverage.get("hulls") else None,
            "civilianShipping": bool(design.get("shippingLineId")),
            "removed": design["classId"] in removed,
        }
        for design in record["campaign"]["shipDetails"]["classes"].values()
        if include_civilian or not design.get("shippingLineId")
    ]
    classes.sort(key=lambda design: (design["name"].casefold(), design["classId"]))
    show_removed = request.get("showRemoved") is True
    return stamp | {
        "classes": classes if show_removed else [design for design in classes if not design["removed"]],
        "hasRemoved": any(design["removed"] for design in classes),
    }


def detail(conn, record, request):
    from ship_class_artwork import standard_metadata

    class_id = checked_id(request.get("classId"))
    stamp = metadata(record)
    if stamp["status"] != "ready":
        return stamp
    snapshot = record["campaign"]["shipDetails"]
    design = snapshot["classes"].get(str(class_id))
    if not design or (design.get("shippingLineId") and not include_shipping_lines(record)):
        raise ArchiveError("selection_invalid", "This class is unavailable in the current design catalogue.")
    identity = (record["campaign"]["gameId"], record["settings"]["raceId"], "ship-class", str(class_id))
    return stamp | {
        "classId": class_id, "design": design, "components": snapshot["components"].get(str(class_id), []),
        "hulls": visible_hulls(record)[class_id],
        "removed": class_id in directory_visibility.removed_ids(record, "ship-class"),
    } | standard_metadata(conn, identity, {"classId": class_id})


def set_removed(conn, record, request):
    current = detail(conn, record, request)
    if current["status"] != "ready":
        raise ArchiveError("selection_invalid", "Sync the save before changing the ship class directory.")
    removed = request.get("removed")
    directory_visibility.set_removed(record, "ship-class", current["classId"], removed)
    return current | {"removed": removed}
