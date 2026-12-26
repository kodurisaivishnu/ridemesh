"""Distance and demand tariff, in paise."""


def tariff(meters: int, waiting: int, available: int) -> tuple[int, int]:
    # ₹40 plus ₹12/km, rounded to the nearest paisa. 10% per excess request.
    base = 4000 + (meters * 12 + 5) // 10
    percent = 100 + min(50, 10 * max(0, waiting - available))
    return (base * percent + 50) // 100, percent


def discount(price: int, promo: str) -> int:
    """RIDE20 takes one fifth of the quoted fare, capped at fifty rupees."""
    if promo == "RIDE20":
        return min(5000, (price + 2) // 5)
    return 0
