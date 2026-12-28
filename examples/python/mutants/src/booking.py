from dataclasses import dataclass
from mutmut.mutation.trampoline import wrap_in_trampoline as _mutmut_mutated, MutantDict


from mutmut.mutation.trampoline import get_class_attribute as _mutmut_get_class_attribute


@dataclass
class Show:
    capacity: int
    sold: int = 0
mutants_x_book__mutmut: MutantDict = {}  # type: ignore # mutmut generated


@_mutmut_mutated(mutants_x_book__mutmut)
def book(show: Show, seats: int) -> int:
    if seats > show.capacity - show.sold:
        raise ValueError("Not enough seats")
    show.sold += seats
    return show.sold


def x_book__mutmut_orig(show: Show, seats: int) -> int:
    if seats > show.capacity - show.sold:
        raise ValueError("Not enough seats")
    show.sold += seats
    return show.sold


def x_book__mutmut_1(show: Show, seats: int) -> int:
    if seats >= show.capacity - show.sold:
        raise ValueError("Not enough seats")
    show.sold += seats
    return show.sold


def x_book__mutmut_2(show: Show, seats: int) -> int:
    if seats > show.capacity + show.sold:
        raise ValueError("Not enough seats")
    show.sold += seats
    return show.sold


def x_book__mutmut_3(show: Show, seats: int) -> int:
    if seats > show.capacity - show.sold:
        raise ValueError(None)
    show.sold += seats
    return show.sold


def x_book__mutmut_4(show: Show, seats: int) -> int:
    if seats > show.capacity - show.sold:
        raise ValueError("XXNot enough seatsXX")
    show.sold += seats
    return show.sold


def x_book__mutmut_5(show: Show, seats: int) -> int:
    if seats > show.capacity - show.sold:
        raise ValueError("not enough seats")
    show.sold += seats
    return show.sold


def x_book__mutmut_6(show: Show, seats: int) -> int:
    if seats > show.capacity - show.sold:
        raise ValueError("NOT ENOUGH SEATS")
    show.sold += seats
    return show.sold


def x_book__mutmut_7(show: Show, seats: int) -> int:
    if seats > show.capacity - show.sold:
        raise ValueError("Not enough seats")
    show.sold = seats
    return show.sold


def x_book__mutmut_8(show: Show, seats: int) -> int:
    if seats > show.capacity - show.sold:
        raise ValueError("Not enough seats")
    show.sold -= seats
    return show.sold

mutants_x_book__mutmut['_mutmut_orig'] = x_book__mutmut_orig # type: ignore # mutmut generated
mutants_x_book__mutmut['x_book__mutmut_1'] = x_book__mutmut_1 # type: ignore # mutmut generated
mutants_x_book__mutmut['x_book__mutmut_2'] = x_book__mutmut_2 # type: ignore # mutmut generated
mutants_x_book__mutmut['x_book__mutmut_3'] = x_book__mutmut_3 # type: ignore # mutmut generated
mutants_x_book__mutmut['x_book__mutmut_4'] = x_book__mutmut_4 # type: ignore # mutmut generated
mutants_x_book__mutmut['x_book__mutmut_5'] = x_book__mutmut_5 # type: ignore # mutmut generated
mutants_x_book__mutmut['x_book__mutmut_6'] = x_book__mutmut_6 # type: ignore # mutmut generated
mutants_x_book__mutmut['x_book__mutmut_7'] = x_book__mutmut_7 # type: ignore # mutmut generated
mutants_x_book__mutmut['x_book__mutmut_8'] = x_book__mutmut_8 # type: ignore # mutmut generated
