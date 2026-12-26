from trips.tariff import tariff


def test_distance_and_rounding() -> None:
    assert tariff(0, 0, 0) == (4000, 100)
    assert tariff(1000, 0, 0) == (5200, 100)
    assert tariff(1003, 0, 0) == (5204, 100)


def test_supply_and_cap() -> None:
    assert tariff(1000, 1, 2) == (5200, 100)
    assert tariff(1000, 3, 1) == (6240, 120)
    assert tariff(1000, 500, 1) == (7800, 150)


def test_discount_rounding_and_cap() -> None:
    from trips.tariff import discount

    assert discount(4002, "RIDE20") == 800
    assert discount(4003, "RIDE20") == 801
    assert discount(50000, "RIDE20") == 5000
    assert discount(4000, "") == 0
