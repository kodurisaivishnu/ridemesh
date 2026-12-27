from trips.roads import ROADS, directions


def test_road_snapshot() -> None:
    stops = {
        (78.4747, 17.3616),
        (78.4738, 17.4239),
        (78.3772, 17.4435),
        (78.3489, 17.4401),
        (78.5011, 17.4345),
    }
    assert len(ROADS) == 20
    for a in stops:
        for b in stops - {a}:
            route = directions({"lon": a[0], "lat": a[1]}, {"lon": b[0], "lat": b[1]})
            assert route["meters"] > 0 and route["seconds"] > 0
            assert len(route["line"]) >= 2


def test_no_road_estimate_for_unknown_points() -> None:
    route = directions({"lat": 17.0, "lon": 78.0}, {"lat": 17.1, "lon": 78.1})
    assert route["meters"] > 0 and route["line"] == [] and route["seconds"] is None


def test_ordered_route() -> None:
    from trips.roads import itinerary

    a = {"lat": 17.3616, "lon": 78.4747}
    b = {"lat": 17.4239, "lon": 78.4738}
    c = {"lat": 17.4435, "lon": 78.3772}
    route = itinerary(a, c, [b])
    for field in ("seconds", "meters"):
        assert route[field] == directions(a, b)[field] + directions(b, c)[field]
    assert route["stops"] == [b]
