from trips.forecast import forecast


def test_recent_windows_without_history() -> None:
    assert forecast(8, 4, []) == 7
    assert forecast(0, 0, []) == 0


def test_comparable_windows() -> None:
    assert forecast(6, 6, [2, 2]) == 4.2
    assert forecast(6, 6, [0, 2, 2, 2, 700]) == 4.2
