"""A small shopping cart."""

import logging
from dataclasses import dataclass

log = logging.getLogger(__name__)


@dataclass
class Item:
    name: str
    price: int
    count: int = 1

    def total(self) -> int:
        return self.price * self.count


class Cart:
    def __init__(self, currency: str = "EUR") -> None:
        self.items: list[Item] = []
        self.currency = currency

    def add(self, item: Item) -> None:
        if item.count < 1:
            raise ValueError("count must be at least 1")
        log.info("added %s", item.name)
        self.items.append(item)

    def total(self) -> int:
        return sum(item.total() for item in self.items)


def discount(
    total: int,
    is_member: bool,
) -> int:
    if is_member and total >= 100:
        return total - max(
            5,
            total // 10,
        )
    return total


def label(cart: Cart) -> str:
    return f"{cart.total()} {cart.currency}"


def never_called(x: int) -> int:
    return x + 1
