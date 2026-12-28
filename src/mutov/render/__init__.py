"""Report formats, and the few things they share."""


def percent(ratio: float | None) -> str:
    """Never rounds up to 100% or down to 0%: both would claim something untrue."""
    if ratio is None:
        return "n/a"
    shown = round(ratio * 100, 2)
    if ratio < 1:
        shown = min(shown, 99.99)
    if ratio > 0:
        shown = max(shown, 0.01)
    return f"{shown:.2f}%"
