"""A small shopping cart."""

import logging
from dataclasses import dataclass

log = logging.getLogger(__name__)
from typing import Annotated
from typing import Callable
from typing import ClassVar

MutantDict = Annotated[dict[str, Callable], "Mutant"] # type: ignore


def _mutmut_trampoline(orig, mutants, call_args, call_kwargs, self_arg = None): # type: ignore
    """Forward call to original or mutated function, depending on the environment"""
    import os # type: ignore
    mutant_under_test = os.environ['MUTANT_UNDER_TEST'] # type: ignore
    if mutant_under_test == 'fail': # type: ignore
        from mutmut.__main__ import MutmutProgrammaticFailException # type: ignore
        raise MutmutProgrammaticFailException('Failed programmatically')       # type: ignore
    elif mutant_under_test == 'stats': # type: ignore
        from mutmut.__main__ import record_trampoline_hit # type: ignore
        record_trampoline_hit(orig.__module__ + '.' + orig.__name__) # type: ignore
        # (for class methods, orig is bound and thus does not need the explicit self argument)
        result = orig(*call_args, **call_kwargs) # type: ignore
        return result # type: ignore
    prefix = orig.__module__ + '.' + orig.__name__ + '__mutmut_' # type: ignore
    if not mutant_under_test.startswith(prefix): # type: ignore
        result = orig(*call_args, **call_kwargs) # type: ignore
        return result # type: ignore
    mutant_name = mutant_under_test.rpartition('.')[-1] # type: ignore
    if self_arg is not None: # type: ignore
        # call to a class method where self is not bound
        result = mutants[mutant_name](self_arg, *call_args, **call_kwargs) # type: ignore
    else:
        result = mutants[mutant_name](*call_args, **call_kwargs) # type: ignore
    return result # type: ignore


@dataclass
class Item:
    name: str
    price: int
    count: int = 1

    def total(self) -> int:
        return self.price * self.count


class Cart:
    def __init__(self, currency: str = "EUR") -> None:
        args = [currency]# type: ignore
        kwargs = {}# type: ignore
        return _mutmut_trampoline(object.__getattribute__(self, 'xǁCartǁ__init____mutmut_orig'), object.__getattribute__(self, 'xǁCartǁ__init____mutmut_mutants'), args, kwargs, self)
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
    
    xǁCartǁ__init____mutmut_mutants : ClassVar[MutantDict] = { # type: ignore
    'xǁCartǁ__init____mutmut_1': xǁCartǁ__init____mutmut_1, 
        'xǁCartǁ__init____mutmut_2': xǁCartǁ__init____mutmut_2, 
        'xǁCartǁ__init____mutmut_3': xǁCartǁ__init____mutmut_3, 
        'xǁCartǁ__init____mutmut_4': xǁCartǁ__init____mutmut_4
    }
    xǁCartǁ__init____mutmut_orig.__name__ = 'xǁCartǁ__init__'

    def add(self, item: Item) -> None:
        args = [item]# type: ignore
        kwargs = {}# type: ignore
        return _mutmut_trampoline(object.__getattribute__(self, 'xǁCartǁadd__mutmut_orig'), object.__getattribute__(self, 'xǁCartǁadd__mutmut_mutants'), args, kwargs, self)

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
    
    xǁCartǁadd__mutmut_mutants : ClassVar[MutantDict] = { # type: ignore
    'xǁCartǁadd__mutmut_1': xǁCartǁadd__mutmut_1, 
        'xǁCartǁadd__mutmut_2': xǁCartǁadd__mutmut_2, 
        'xǁCartǁadd__mutmut_3': xǁCartǁadd__mutmut_3, 
        'xǁCartǁadd__mutmut_4': xǁCartǁadd__mutmut_4, 
        'xǁCartǁadd__mutmut_5': xǁCartǁadd__mutmut_5, 
        'xǁCartǁadd__mutmut_6': xǁCartǁadd__mutmut_6, 
        'xǁCartǁadd__mutmut_7': xǁCartǁadd__mutmut_7, 
        'xǁCartǁadd__mutmut_8': xǁCartǁadd__mutmut_8, 
        'xǁCartǁadd__mutmut_9': xǁCartǁadd__mutmut_9, 
        'xǁCartǁadd__mutmut_10': xǁCartǁadd__mutmut_10, 
        'xǁCartǁadd__mutmut_11': xǁCartǁadd__mutmut_11, 
        'xǁCartǁadd__mutmut_12': xǁCartǁadd__mutmut_12
    }
    xǁCartǁadd__mutmut_orig.__name__ = 'xǁCartǁadd'

    def total(self) -> int:
        args = []# type: ignore
        kwargs = {}# type: ignore
        return _mutmut_trampoline(object.__getattribute__(self, 'xǁCartǁtotal__mutmut_orig'), object.__getattribute__(self, 'xǁCartǁtotal__mutmut_mutants'), args, kwargs, self)

    def xǁCartǁtotal__mutmut_orig(self) -> int:
        return sum(item.total() for item in self.items)

    def xǁCartǁtotal__mutmut_1(self) -> int:
        return sum(None)
    
    xǁCartǁtotal__mutmut_mutants : ClassVar[MutantDict] = { # type: ignore
    'xǁCartǁtotal__mutmut_1': xǁCartǁtotal__mutmut_1
    }
    xǁCartǁtotal__mutmut_orig.__name__ = 'xǁCartǁtotal'


def discount(
    total: int,
    is_member: bool,
) -> int:
    args = [total, is_member]# type: ignore
    kwargs = {}# type: ignore
    return _mutmut_trampoline(x_discount__mutmut_orig, x_discount__mutmut_mutants, args, kwargs, None)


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

x_discount__mutmut_mutants : ClassVar[MutantDict] = { # type: ignore
'x_discount__mutmut_1': x_discount__mutmut_1, 
    'x_discount__mutmut_2': x_discount__mutmut_2, 
    'x_discount__mutmut_3': x_discount__mutmut_3, 
    'x_discount__mutmut_4': x_discount__mutmut_4, 
    'x_discount__mutmut_5': x_discount__mutmut_5, 
    'x_discount__mutmut_6': x_discount__mutmut_6, 
    'x_discount__mutmut_7': x_discount__mutmut_7, 
    'x_discount__mutmut_8': x_discount__mutmut_8, 
    'x_discount__mutmut_9': x_discount__mutmut_9, 
    'x_discount__mutmut_10': x_discount__mutmut_10, 
    'x_discount__mutmut_11': x_discount__mutmut_11
}
x_discount__mutmut_orig.__name__ = 'x_discount'


def label(cart: Cart) -> str:
    return f"{cart.total()} {cart.currency}"


def never_called(x: int) -> int:
    args = [x]# type: ignore
    kwargs = {}# type: ignore
    return _mutmut_trampoline(x_never_called__mutmut_orig, x_never_called__mutmut_mutants, args, kwargs, None)


def x_never_called__mutmut_orig(x: int) -> int:
    return x + 1


def x_never_called__mutmut_1(x: int) -> int:
    return x - 1


def x_never_called__mutmut_2(x: int) -> int:
    return x + 2

x_never_called__mutmut_mutants : ClassVar[MutantDict] = { # type: ignore
'x_never_called__mutmut_1': x_never_called__mutmut_1, 
    'x_never_called__mutmut_2': x_never_called__mutmut_2
}
x_never_called__mutmut_orig.__name__ = 'x_never_called'
