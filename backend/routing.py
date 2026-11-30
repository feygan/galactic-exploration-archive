"""Shortest measured travel distance through the player's explored jump network."""

from collections import defaultdict
from dataclasses import dataclass
from heapq import heappop, heappush
from itertools import count
from math import hypot, isfinite

from source import ArchiveError


START = ("start", 0)
END = ("end", 0)
LOCATION_KINDS = {
    "body": ("bodies", "Body"),
    "star": ("stars", "Star"),
    "jumpPoint": ("jumpPoints", "Jump point"),
}


@dataclass(frozen=True)
class Location:
    kind: str
    id: int
    name: str
    system_id: int
    position: tuple[float, float] | None

    def reference(self):
        return {
            "kind": self.kind, "id": self.id,
            "name": self.name, "systemId": self.system_id,
        }


@dataclass(frozen=True)
class Edge:
    destination: tuple[str, int]
    distance_km: float | None
    crossing: dict | None = None


def coordinate(value):
    if type(value) not in (int, float):
        return None
    try:
        return float(value) if isfinite(value) else None
    except OverflowError:
        return None


def known_location(campaign, kind, identifier):
    collection, fallback_title = LOCATION_KINDS[kind]
    record = campaign.get(collection, {}).get(str(identifier))
    if record is None:
        return None
    x, y = coordinate(record.get("xKm")), coordinate(record.get("yKm"))
    position = None if x is None or y is None else (x, y)
    return Location(
        kind, identifier, record.get("name") or f"{fallback_title} #{identifier}",
        record["systemId"], position,
    )


def selected_location(campaign, request, field, system_id):
    reference = request.get(field)
    if reference is None:
        return None
    if not isinstance(reference, dict):
        raise ArchiveError("selection_invalid", "Select a known location in the chosen system.")
    kind, identifier = reference.get("kind"), reference.get("id")
    if not isinstance(kind, str) or kind not in LOCATION_KINDS or type(identifier) is not int:
        raise ArchiveError("selection_invalid", "Select a known location in the chosen system.")
    location = known_location(campaign, kind, identifier)
    if location is None or location.system_id != system_id:
        raise ArchiveError("selection_invalid", "Select a known location in the chosen system.")
    return location


def travel_distance(origin, destination):
    if origin is None or destination is None:
        return 0.0  # An unspecified endpoint contributes no measured distance.
    if origin.kind == destination.kind and origin.id == destination.id:
        return 0.0
    if origin.position is None or destination.position is None:
        return None
    x1, y1 = origin.position
    x2, y2 = destination.position
    distance = hypot(x2 - x1, y2 - y1)
    return distance if isfinite(distance) else None


def build_graph(campaign, start_system, end_system, departure, destination):
    systems = campaign["systems"]
    edges = defaultdict(list)
    locations = {START: departure, END: destination}
    arrivals = defaultdict(set)
    departures = defaultdict(set)
    for link in campaign["jumps"].values():
        source_id, target_id = link["fromJumpPointId"], link["toJumpPointId"]
        here, there = link["fromSystemId"], link["toSystemId"]
        if here == there or str(here) not in systems or str(there) not in systems:
            continue
        source = known_location(campaign, "jumpPoint", source_id)
        target = known_location(campaign, "jumpPoint", target_id)
        # A known connection can be recorded without its point coordinates.
        if source is None:
            source = Location("jumpPoint", source_id, f"Jump point #{source_id}", here, None)
        if target is None:
            target = Location("jumpPoint", target_id, f"Jump point #{target_id}", there, None)
        if source.system_id != here or target.system_id != there:
            continue
        exit_point, entry_point = ("departure", source_id), ("arrival", target_id)
        locations[exit_point], locations[entry_point] = source, target
        departures[here].add(exit_point)
        arrivals[there].add(entry_point)
        edges[exit_point].append(Edge(entry_point, 0.0, {
            "fromJumpPointId": source_id, "toJumpPointId": target_id,
            "fromSystemId": here, "toSystemId": there,
            "fromName": systems[str(here)]["name"], "toName": systems[str(there)]["name"],
        }))

    # Arrival and departure are distinct states. This prevents routing via an
    # unmeasured local waypoint without ever crossing its jump link.
    arrivals[start_system].add(START)
    departures[end_system].add(END)
    for system_id, entry_points in arrivals.items():
        for entry in sorted(entry_points):
            for exit_point in sorted(departures.get(system_id, ())):
                edges[entry].append(Edge(exit_point, travel_distance(locations[entry], locations[exit_point])))
    return edges, locations


def shortest_path(edges, *, use_unknown):
    sequence = count()
    origin_cost = (0.0, 0, 0)
    best = {START: origin_cost}
    previous = {}
    queue = [(origin_cost, next(sequence), START)]
    while queue:
        cost, _, origin = heappop(queue)
        if cost != best[origin]:
            continue
        if origin == END:
            path = []
            while origin != START:
                origin, edge = previous[origin]
                path.append((origin, edge))
            return path[::-1]
        for edge in edges.get(origin, ()):
            if edge.distance_km is None and not use_unknown:
                continue
            new_cost = (
                cost[0] + (edge.distance_km or 0.0),
                cost[1] + (edge.crossing is not None),
                cost[2] + 1,
            )
            target = edge.destination
            if target not in best or new_cost < best[target]:
                best[target] = new_cost
                previous[target] = (origin, edge)
                heappush(queue, (new_cost, next(sequence), target))
    return None


def path_distance(path):
    return sum((edge.distance_km or 0.0 for _, edge in path), 0.0)


def route_result(systems, locations, path, status, start_system):
    departure, destination = locations[START], locations[END]
    result = {
        "status": status,
        "distanceKm": None,
        "measuredDistanceKm": None,
        "omittedEndpoints": [
            label for label, location in (("start", departure), ("end", destination)) if location is None
        ],
        "startLocation": departure.reference() if departure else None,
        "endLocation": destination.reference() if destination else None,
        "systemIds": [], "crossings": [], "jumpCount": None, "legs": [],
    }
    if path is None:
        return result

    distance = path_distance(path)
    if isfinite(distance):
        result["measuredDistanceKm"] = distance
        if status.startswith("measured"):
            result["distanceKm"] = distance
    elif status.startswith("measured"):
        result["status"] = "distance_unavailable"

    result["systemIds"].append(start_system)
    for origin, edge in path:
        start, finish = locations[origin], locations[edge.destination]
        if start is None or finish is None:
            continue
        leg = {"distanceKm": edge.distance_km, "from": start.reference(), "to": finish.reference()}
        if edge.crossing:
            result["crossings"].append(edge.crossing)
            result["systemIds"].append(finish.system_id)
            leg["type"] = "jump"
        else:
            leg.update(type="sublight", systemId=start.system_id, systemName=systems[str(start.system_id)]["name"])
        result["legs"].append(leg)
    result["jumpCount"] = len(result["crossings"])
    return result


def calculate_route(campaign, request):
    """Return a route and the level of certainty supported by the cached cartography."""
    systems = campaign["systems"]
    start, end = request.get("startSystemId"), request.get("endSystemId")
    if any(type(identifier) is not int or str(identifier) not in systems for identifier in (start, end)):
        raise ArchiveError("selection_invalid", "Select known departure and destination systems.")
    departure = selected_location(campaign, request, "startLocation", start)
    destination = selected_location(campaign, request, "endLocation", end)
    graph, locations = build_graph(campaign, start, end, departure, destination)

    # Using zero for unmeasured edges gives a lower bound, never a distance
    # estimate. A measured result is definitive only when that bound cannot beat it.
    lower_bound = shortest_path(graph, use_unknown=True)
    if lower_bound is None:
        return route_result(systems, locations, None, "unreachable", start)
    if all(edge.distance_km is not None for _, edge in lower_bound):
        return route_result(systems, locations, lower_bound, "measured", start)
    measured = shortest_path(graph, use_unknown=False)
    if measured is None:
        return route_result(systems, locations, lower_bound, "distance_unavailable", start)
    status = (
        "measured_with_unknown_alternatives"
        if path_distance(lower_bound) < path_distance(measured)
        else "measured"
    )
    return route_result(systems, locations, measured, status, start)
