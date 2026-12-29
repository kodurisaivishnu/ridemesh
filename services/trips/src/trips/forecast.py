"""Estimate requests in the next thirty minutes from recent and historical windows."""


def forecast(recent: int, previous: int, history: list[int]) -> float:
    # Dampen spikes, then blend recent momentum with same-time historical counts.
    trend = recent * 0.75 + previous * 0.25
    if not history:
        return round(trend, 1)
    ordered = sorted(history)
    if len(ordered) >= 5:
        ordered = ordered[1:-1]
    return round(0.55 * trend + 0.45 * sum(ordered) / len(ordered), 1)
