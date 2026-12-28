from dataclasses import dataclass


@dataclass
class Show:
    capacity: int
    sold: int = 0


def book(show: Show, seats: int) -> int:
    if seats > show.capacity - show.sold:
        raise ValueError("Not enough seats")
    show.sold += seats
    return show.sold
