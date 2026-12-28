"""A small shopping cart."""

import logging
from dataclasses import dataclass

log = logging.getLogger(__name__)
from mutmut.mutation.trampoline import wrap_in_trampoline as _mutmut_mutated, MutantDict


from mutmut.mutation.trampoline import get_class_attribute as _mutmut_get_class_attribute
mutants_xǁItemǁtotal__mutmut: MutantDict = {}  # type: ignore # mutmut generated


@dataclass
class Item:
    name: str
    price: int
    count: int = 1

    @_mutmut_mutated(mutants_xǁItemǁtotal__mutmut)
    def total(self) -> int:
        return self.price * self.count

    def xǁItemǁtotal__mutmut_orig(self) -> int:
        return self.price * self.count

    def xǁItemǁtotal__mutmut_1(self) -> int:
        return self.price / self.count

mutants_xǁItemǁtotal__mutmut['_mutmut_orig'] = _mutmut_get_class_attribute(Item, 'xǁItemǁtotal__mutmut_orig') # type: ignore # mutmut generated
mutants_xǁItemǁtotal__mutmut['xǁItemǁtotal__mutmut_1'] = _mutmut_get_class_attribute(Item, 'xǁItemǁtotal__mutmut_1') # type: ignore # mutmut generated
mutants_xǁCartǁ__init____mutmut: MutantDict = {}  # type: ignore # mutmut generated
mutants_xǁCartǁadd__mutmut: MutantDict = {}  # type: ignore # mutmut generated
mutants_xǁCartǁtotal__mutmut: MutantDict = {}  # type: ignore # mutmut generated


class Cart:
    @_mutmut_mutated(mutants_xǁCartǁ__init____mutmut)
    def __init__(self, currency: str = "EUR") -> None:
        self.items: list[Item] = []
        self.currency = currency
    def xǁCartǁ__init____mutmut_orig(self, currency: str = "EUR") -> None:
        self.items: list[Item] = []
        self.currency = currency
    def xǁCartǁ__init____mutmut_1(self, currency: str = "XXEURXX") -> None:
        self.items: list[Item] = []
        self.currency = currency
    def xǁCartǁ__init____mutmut_2(self, currency: str = "eur") -> None:
        self.items: list[Item] = []
        self.currency = currency
    def xǁCartǁ__init____mutmut_3(self, currency: str = "EUR") -> None:
        self.items: list[Item] = None
        self.currency = currency
    def xǁCartǁ__init____mutmut_4(self, currency: str = "EUR") -> None:
        self.items: list[Item] = []
        self.currency = None

    @_mutmut_mutated(mutants_xǁCartǁadd__mutmut)
    def add(self, item: Item) -> None:
        if item.count < 1:
            raise ValueError("count must be at least 1")
        log.info("added %s", item.name)
        self.items.append(item)

    def xǁCartǁadd__mutmut_orig(self, item: Item) -> None:
        if item.count < 1:
            raise ValueError("count must be at least 1")
        log.info("added %s", item.name)
        self.items.append(item)

    def xǁCartǁadd__mutmut_1(self, item: Item) -> None:
        if item.count <= 1:
            raise ValueError("count must be at least 1")
        log.info("added %s", item.name)
        self.items.append(item)

    def xǁCartǁadd__mutmut_2(self, item: Item) -> None:
        if item.count < 2:
            raise ValueError("count must be at least 1")
        log.info("added %s", item.name)
        self.items.append(item)

    def xǁCartǁadd__mutmut_3(self, item: Item) -> None:
        if item.count < 1:
            raise ValueError(None)
        log.info("added %s", item.name)
        self.items.append(item)

    def xǁCartǁadd__mutmut_4(self, item: Item) -> None:
        if item.count < 1:
            raise ValueError("XXcount must be at least 1XX")
        log.info("added %s", item.name)
        self.items.append(item)

    def xǁCartǁadd__mutmut_5(self, item: Item) -> None:
        if item.count < 1:
            raise ValueError("COUNT MUST BE AT LEAST 1")
        log.info("added %s", item.name)
        self.items.append(item)

    def xǁCartǁadd__mutmut_6(self, item: Item) -> None:
        if item.count < 1:
            raise ValueError("count must be at least 1")
        log.info(None, item.name)
        self.items.append(item)

    def xǁCartǁadd__mutmut_7(self, item: Item) -> None:
        if item.count < 1:
            raise ValueError("count must be at least 1")
        log.info("added %s", None)
        self.items.append(item)

    def xǁCartǁadd__mutmut_8(self, item: Item) -> None:
        if item.count < 1:
            raise ValueError("count must be at least 1")
        log.info(item.name)
        self.items.append(item)

    def xǁCartǁadd__mutmut_9(self, item: Item) -> None:
        if item.count < 1:
            raise ValueError("count must be at least 1")
        log.info("added %s", )
        self.items.append(item)

    def xǁCartǁadd__mutmut_10(self, item: Item) -> None:
        if item.count < 1:
            raise ValueError("count must be at least 1")
        log.info("XXadded %sXX", item.name)
        self.items.append(item)

    def xǁCartǁadd__mutmut_11(self, item: Item) -> None:
        if item.count < 1:
            raise ValueError("count must be at least 1")
        log.info("ADDED %S", item.name)
        self.items.append(item)

    def xǁCartǁadd__mutmut_12(self, item: Item) -> None:
        if item.count < 1:
            raise ValueError("count must be at least 1")
        log.info("added %s", item.name)
        self.items.append(None)

    @_mutmut_mutated(mutants_xǁCartǁtotal__mutmut)
    def total(self) -> int:
        return sum(item.total() for item in self.items)

    def xǁCartǁtotal__mutmut_orig(self) -> int:
        return sum(item.total() for item in self.items)

    def xǁCartǁtotal__mutmut_1(self) -> int:
        return sum(None)

mutants_xǁCartǁ__init____mutmut['_mutmut_orig'] = _mutmut_get_class_attribute(Cart, 'xǁCartǁ__init____mutmut_orig') # type: ignore # mutmut generated
mutants_xǁCartǁ__init____mutmut['xǁCartǁ__init____mutmut_1'] = _mutmut_get_class_attribute(Cart, 'xǁCartǁ__init____mutmut_1') # type: ignore # mutmut generated
mutants_xǁCartǁ__init____mutmut['xǁCartǁ__init____mutmut_2'] = _mutmut_get_class_attribute(Cart, 'xǁCartǁ__init____mutmut_2') # type: ignore # mutmut generated
mutants_xǁCartǁ__init____mutmut['xǁCartǁ__init____mutmut_3'] = _mutmut_get_class_attribute(Cart, 'xǁCartǁ__init____mutmut_3') # type: ignore # mutmut generated
mutants_xǁCartǁ__init____mutmut['xǁCartǁ__init____mutmut_4'] = _mutmut_get_class_attribute(Cart, 'xǁCartǁ__init____mutmut_4') # type: ignore # mutmut generated

mutants_xǁCartǁadd__mutmut['_mutmut_orig'] = _mutmut_get_class_attribute(Cart, 'xǁCartǁadd__mutmut_orig') # type: ignore # mutmut generated
mutants_xǁCartǁadd__mutmut['xǁCartǁadd__mutmut_1'] = _mutmut_get_class_attribute(Cart, 'xǁCartǁadd__mutmut_1') # type: ignore # mutmut generated
mutants_xǁCartǁadd__mutmut['xǁCartǁadd__mutmut_2'] = _mutmut_get_class_attribute(Cart, 'xǁCartǁadd__mutmut_2') # type: ignore # mutmut generated
mutants_xǁCartǁadd__mutmut['xǁCartǁadd__mutmut_3'] = _mutmut_get_class_attribute(Cart, 'xǁCartǁadd__mutmut_3') # type: ignore # mutmut generated
mutants_xǁCartǁadd__mutmut['xǁCartǁadd__mutmut_4'] = _mutmut_get_class_attribute(Cart, 'xǁCartǁadd__mutmut_4') # type: ignore # mutmut generated
mutants_xǁCartǁadd__mutmut['xǁCartǁadd__mutmut_5'] = _mutmut_get_class_attribute(Cart, 'xǁCartǁadd__mutmut_5') # type: ignore # mutmut generated
mutants_xǁCartǁadd__mutmut['xǁCartǁadd__mutmut_6'] = _mutmut_get_class_attribute(Cart, 'xǁCartǁadd__mutmut_6') # type: ignore # mutmut generated
mutants_xǁCartǁadd__mutmut['xǁCartǁadd__mutmut_7'] = _mutmut_get_class_attribute(Cart, 'xǁCartǁadd__mutmut_7') # type: ignore # mutmut generated
mutants_xǁCartǁadd__mutmut['xǁCartǁadd__mutmut_8'] = _mutmut_get_class_attribute(Cart, 'xǁCartǁadd__mutmut_8') # type: ignore # mutmut generated
mutants_xǁCartǁadd__mutmut['xǁCartǁadd__mutmut_9'] = _mutmut_get_class_attribute(Cart, 'xǁCartǁadd__mutmut_9') # type: ignore # mutmut generated
mutants_xǁCartǁadd__mutmut['xǁCartǁadd__mutmut_10'] = _mutmut_get_class_attribute(Cart, 'xǁCartǁadd__mutmut_10') # type: ignore # mutmut generated
mutants_xǁCartǁadd__mutmut['xǁCartǁadd__mutmut_11'] = _mutmut_get_class_attribute(Cart, 'xǁCartǁadd__mutmut_11') # type: ignore # mutmut generated
mutants_xǁCartǁadd__mutmut['xǁCartǁadd__mutmut_12'] = _mutmut_get_class_attribute(Cart, 'xǁCartǁadd__mutmut_12') # type: ignore # mutmut generated

mutants_xǁCartǁtotal__mutmut['_mutmut_orig'] = _mutmut_get_class_attribute(Cart, 'xǁCartǁtotal__mutmut_orig') # type: ignore # mutmut generated
mutants_xǁCartǁtotal__mutmut['xǁCartǁtotal__mutmut_1'] = _mutmut_get_class_attribute(Cart, 'xǁCartǁtotal__mutmut_1') # type: ignore # mutmut generated
mutants_x_discount__mutmut: MutantDict = {}  # type: ignore # mutmut generated


@_mutmut_mutated(mutants_x_discount__mutmut)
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


def x_discount__mutmut_orig(
    total: int,
    is_member: bool,
) -> int:
    if is_member and total >= 100:
        return total - max(
            5,
            total // 10,
        )
    return total


def x_discount__mutmut_1(
    total: int,
    is_member: bool,
) -> int:
    if is_member or total >= 100:
        return total - max(
            5,
            total // 10,
        )
    return total


def x_discount__mutmut_2(
    total: int,
    is_member: bool,
) -> int:
    if is_member and total > 100:
        return total - max(
            5,
            total // 10,
        )
    return total


def x_discount__mutmut_3(
    total: int,
    is_member: bool,
) -> int:
    if is_member and total >= 101:
        return total - max(
            5,
            total // 10,
        )
    return total


def x_discount__mutmut_4(
    total: int,
    is_member: bool,
) -> int:
    if is_member and total >= 100:
        return total + max(
            5,
            total // 10,
        )
    return total


def x_discount__mutmut_5(
    total: int,
    is_member: bool,
) -> int:
    if is_member and total >= 100:
        return total - max(
            None,
            total // 10,
        )
    return total


def x_discount__mutmut_6(
    total: int,
    is_member: bool,
) -> int:
    if is_member and total >= 100:
        return total - max(
            5,
            None,
        )
    return total


def x_discount__mutmut_7(
    total: int,
    is_member: bool,
) -> int:
    if is_member and total >= 100:
        return total - max(
            total // 10,
        )
    return total


def x_discount__mutmut_8(
    total: int,
    is_member: bool,
) -> int:
    if is_member and total >= 100:
        return total - max(
            5,
            )
    return total


def x_discount__mutmut_9(
    total: int,
    is_member: bool,
) -> int:
    if is_member and total >= 100:
        return total - max(
            6,
            total // 10,
        )
    return total


def x_discount__mutmut_10(
    total: int,
    is_member: bool,
) -> int:
    if is_member and total >= 100:
        return total - max(
            5,
            total / 10,
        )
    return total


def x_discount__mutmut_11(
    total: int,
    is_member: bool,
) -> int:
    if is_member and total >= 100:
        return total - max(
            5,
            total // 11,
        )
    return total

mutants_x_discount__mutmut['_mutmut_orig'] = x_discount__mutmut_orig # type: ignore # mutmut generated
mutants_x_discount__mutmut['x_discount__mutmut_1'] = x_discount__mutmut_1 # type: ignore # mutmut generated
mutants_x_discount__mutmut['x_discount__mutmut_2'] = x_discount__mutmut_2 # type: ignore # mutmut generated
mutants_x_discount__mutmut['x_discount__mutmut_3'] = x_discount__mutmut_3 # type: ignore # mutmut generated
mutants_x_discount__mutmut['x_discount__mutmut_4'] = x_discount__mutmut_4 # type: ignore # mutmut generated
mutants_x_discount__mutmut['x_discount__mutmut_5'] = x_discount__mutmut_5 # type: ignore # mutmut generated
mutants_x_discount__mutmut['x_discount__mutmut_6'] = x_discount__mutmut_6 # type: ignore # mutmut generated
mutants_x_discount__mutmut['x_discount__mutmut_7'] = x_discount__mutmut_7 # type: ignore # mutmut generated
mutants_x_discount__mutmut['x_discount__mutmut_8'] = x_discount__mutmut_8 # type: ignore # mutmut generated
mutants_x_discount__mutmut['x_discount__mutmut_9'] = x_discount__mutmut_9 # type: ignore # mutmut generated
mutants_x_discount__mutmut['x_discount__mutmut_10'] = x_discount__mutmut_10 # type: ignore # mutmut generated
mutants_x_discount__mutmut['x_discount__mutmut_11'] = x_discount__mutmut_11 # type: ignore # mutmut generated


def label(cart: Cart) -> str:
    return f"{cart.total()} {cart.currency}"
mutants_x_never_called__mutmut: MutantDict = {}  # type: ignore # mutmut generated


@_mutmut_mutated(mutants_x_never_called__mutmut)
def never_called(x: int) -> int:
    return x + 1


def x_never_called__mutmut_orig(x: int) -> int:
    return x + 1


def x_never_called__mutmut_1(x: int) -> int:
    return x - 1


def x_never_called__mutmut_2(x: int) -> int:
    return x + 2

mutants_x_never_called__mutmut['_mutmut_orig'] = x_never_called__mutmut_orig # type: ignore # mutmut generated
mutants_x_never_called__mutmut['x_never_called__mutmut_1'] = x_never_called__mutmut_1 # type: ignore # mutmut generated
mutants_x_never_called__mutmut['x_never_called__mutmut_2'] = x_never_called__mutmut_2 # type: ignore # mutmut generated
