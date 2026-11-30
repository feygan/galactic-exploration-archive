import unittest

from routing import calculate_route
from source import ArchiveError


class RouteFixture:
    def __init__(self):
        self.campaign = {
            "systems": {str(i): {"systemId": i, "name": f"System {i}", "x": 100 * i, "y": i}
                        for i in range(1, 8)},
            "bodies": {}, "stars": {}, "jumpPoints": {}, "jumps": {},
        }

    def location(self, system, position, collection="jumpPoints"):
        entries = self.campaign[collection]
        identifier = len(entries) + 1
        x, y = position if position is not None else (None, None)
        entries[str(identifier)] = {"systemId": system, "xKm": x, "yKm": y}
        return identifier

    def connect(self, origin, origin_pos, destination, destination_pos):
        start = self.location(origin, origin_pos)
        finish = self.location(destination, destination_pos)
        self.campaign["jumps"][f"{start}:{finish}"] = {
            "fromJumpPointId": start, "toJumpPointId": finish,
            "fromSystemId": origin, "toSystemId": destination,
        }
        return start, finish

    def solve(self, start, end, **locations):
        return calculate_route(self.campaign, {
            "startSystemId": start, "endSystemId": end, **locations,
        })


class PhysicalRouteTests(unittest.TestCase):
    def setUp(self):
        self.fixture = RouteFixture()

    def test_more_jumps_can_be_physically_shorter(self):
        connect = self.fixture.connect
        connect(1, (0, 0), 2, (0, 0))
        connect(2, (50_000_000_000, 0), 5, (0, 0))
        connect(1, (0, 0), 3, (0, 0))
        connect(3, (1_000, 0), 4, (0, 0))
        connect(4, (0, 3_000), 5, (0, 0))

        route = self.fixture.solve(1, 5)
        self.assertEqual(route["status"], "measured")
        self.assertEqual(route["systemIds"], [1, 3, 4, 5])
        self.assertEqual(route["jumpCount"], 3)
        self.assertEqual(route["distanceKm"], 4_000)
        self.assertEqual(route["omittedEndpoints"], ["start", "end"])

    def test_parallel_arrivals_and_directed_crossings(self):
        connect = self.fixture.connect
        connect(1, (0, 0), 2, (0, 0))
        _, closest = connect(1, (0, 0), 2, (0, 95))
        connect(2, (0, 100), 3, (0, 0))

        route = self.fixture.solve(1, 3)
        self.assertEqual(route["distanceKm"], 5)
        self.assertEqual(route["crossings"][0]["toJumpPointId"], closest)
        reversed_route = self.fixture.solve(3, 1)
        self.assertEqual(reversed_route["status"], "unreachable")
        self.assertIsNone(reversed_route["jumpCount"])

    def test_explicit_locations_and_large_coordinates(self):
        self.fixture.connect(1, (0, 0), 2, (0, 0))
        self.fixture.connect(2, (30_000_000_000_000, 40_000_000_000_000), 3, (0, 0))
        origin = {"kind": "body", "id": self.fixture.location(1, (3, 4), "bodies")}
        end = {"kind": "star", "id": self.fixture.location(3, (0, 12), "stars")}

        route = self.fixture.solve(1, 3, startLocation=origin, endLocation=end)
        self.assertEqual(route["distanceKm"], 50_000_000_000_017)
        self.assertEqual(route["omittedEndpoints"], [])
        self.assertEqual(route["legs"][0]["from"]["kind"], "body")
        self.assertEqual(route["legs"][-1]["to"]["kind"], "star")
        with self.assertRaises(ArchiveError):
            self.fixture.solve(2, 3, startLocation=origin)

    def test_unknown_competing_route_only_warns_if_its_bound_can_beat_measured(self):
        connect = self.fixture.connect
        connect(1, (0, 0), 2, (0, 0))
        connect(2, (50, 0), 5, (0, 0))
        connect(1, (0, 0), 3, None)
        connect(3, (0, 0), 4, (0, 0))
        exit_id, _ = connect(4, (0, 200), 5, (0, 0))

        measured_best = self.fixture.solve(1, 5)
        self.assertEqual(measured_best["status"], "measured")
        self.assertEqual(measured_best["systemIds"], [1, 2, 5])

        self.fixture.campaign["jumpPoints"][str(exit_id)]["yKm"] = 50
        tied_bound = self.fixture.solve(1, 5)
        self.assertEqual(tied_bound["status"], "measured")
        self.assertEqual(tied_bound["systemIds"], [1, 2, 5])

        self.fixture.campaign["jumpPoints"][str(exit_id)]["yKm"] = 25
        uncertain = self.fixture.solve(1, 5)
        self.assertEqual(uncertain["status"], "measured_with_unknown_alternatives")
        self.assertEqual(uncertain["distanceKm"], 50)
        self.assertEqual(uncertain["systemIds"], [1, 2, 5])

    def test_unmeasured_dead_end_is_not_an_alternative(self):
        connect = self.fixture.connect
        connect(1, (0, 0), 2, (0, 0))
        connect(2, (0, 50), 5, (0, 0))
        connect(2, None, 3, (0, 0))

        route = self.fixture.solve(1, 5)
        self.assertEqual(route["status"], "measured")
        self.assertEqual(route["distanceKm"], 50)

    def test_missing_geometry_keeps_route_and_known_distance_without_claiming_total(self):
        connect = self.fixture.connect
        connect(1, (0, 0), 2, None)
        connect(2, (0, 0), 3, (0, 0))
        connect(3, (0, 50), 5, (0, 0))

        route = self.fixture.solve(1, 5)
        self.assertEqual(route["status"], "distance_unavailable")
        self.assertIsNone(route["distanceKm"])
        self.assertEqual(route["measuredDistanceKm"], 50)
        self.assertEqual(route["jumpCount"], 3)
        self.assertEqual([leg["distanceKm"] for leg in route["legs"]], [0, None, 0, 50, 0])

    def test_direct_same_system_and_zero_distance(self):
        a = {"kind": "body", "id": self.fixture.location(1, (0, 0), "bodies")}
        b = {"kind": "star", "id": self.fixture.location(1, (3, 4), "stars")}
        route = self.fixture.solve(1, 1, startLocation=a, endLocation=b)
        self.assertEqual(route["distanceKm"], 5)
        self.assertEqual(route["jumpCount"], 0)
        same_location = self.fixture.solve(1, 1, startLocation=a, endLocation=a)
        self.assertEqual(same_location["distanceKm"], 0)
        same_system = self.fixture.solve(1, 1)
        self.assertEqual(same_system["distanceKm"], 0)
        self.assertEqual(same_system["jumpCount"], 0)
        self.assertEqual(same_system["omittedEndpoints"], ["start", "end"])

        self.fixture.connect(1, None, 2, None)
        endpoints_omitted = self.fixture.solve(1, 2)
        self.assertEqual(endpoints_omitted["status"], "measured")
        self.assertEqual(endpoints_omitted["distanceKm"], 0)
        self.assertEqual(endpoints_omitted["jumpCount"], 1)

    def test_returning_via_different_connections_can_shorten_same_system_travel(self):
        origin = {"kind": "body", "id": self.fixture.location(1, (0, 0), "bodies")}
        destination = {"kind": "body", "id": self.fixture.location(1, (100_000, 0), "bodies")}
        self.fixture.connect(1, (0, 0), 2, (11, 0))
        self.fixture.connect(2, (14, 4), 1, (100_000, 0))

        route = self.fixture.solve(1, 1, startLocation=origin, endLocation=destination)
        self.assertEqual(route["distanceKm"], 5)
        self.assertEqual(route["jumpCount"], 2)
        self.assertEqual(route["systemIds"], [1, 2, 1])

    def test_charted_only_point_is_an_endpoint_and_not_a_connection(self):
        self.fixture.connect(1, (15, 0), 2, (0, 0))
        charted = self.fixture.location(1, (0, 0))
        route = self.fixture.solve(1, 2, startLocation={"kind": "jumpPoint", "id": charted})
        self.assertEqual(route["distanceKm"], 15)
        self.assertEqual(route["jumpCount"], 1)
        with self.assertRaises(ArchiveError):
            self.fixture.solve(1, 2, startLocation={"kind": "jumpPoint", "id": 9999})
        with self.assertRaises(ArchiveError):
            self.fixture.solve(1, 99)


if __name__ == "__main__":
    unittest.main()
