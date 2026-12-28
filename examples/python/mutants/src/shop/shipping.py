FREE_FROM = 50
from mutmut.mutation.trampoline import wrap_in_trampoline as _mutmut_mutated, MutantDict


from mutmut.mutation.trampoline import get_class_attribute as _mutmut_get_class_attribute
mutants_x_shipping_cost__mutmut: MutantDict = {}  # type: ignore # mutmut generated


@_mutmut_mutated(mutants_x_shipping_cost__mutmut)
def shipping_cost(total, express=False):
    if total < 0:
        raise ValueError("total must not be negative")
    standard = 0 if total >= FREE_FROM else 5
    return standard + 10 if express else standard


def x_shipping_cost__mutmut_orig(total, express=False):
    if total < 0:
        raise ValueError("total must not be negative")
    standard = 0 if total >= FREE_FROM else 5
    return standard + 10 if express else standard


def x_shipping_cost__mutmut_1(total, express=True):
    if total < 0:
        raise ValueError("total must not be negative")
    standard = 0 if total >= FREE_FROM else 5
    return standard + 10 if express else standard


def x_shipping_cost__mutmut_2(total, express=False):
    if total <= 0:
        raise ValueError("total must not be negative")
    standard = 0 if total >= FREE_FROM else 5
    return standard + 10 if express else standard


def x_shipping_cost__mutmut_3(total, express=False):
    if total < 1:
        raise ValueError("total must not be negative")
    standard = 0 if total >= FREE_FROM else 5
    return standard + 10 if express else standard


def x_shipping_cost__mutmut_4(total, express=False):
    if total < 0:
        raise ValueError(None)
    standard = 0 if total >= FREE_FROM else 5
    return standard + 10 if express else standard


def x_shipping_cost__mutmut_5(total, express=False):
    if total < 0:
        raise ValueError("XXtotal must not be negativeXX")
    standard = 0 if total >= FREE_FROM else 5
    return standard + 10 if express else standard


def x_shipping_cost__mutmut_6(total, express=False):
    if total < 0:
        raise ValueError("TOTAL MUST NOT BE NEGATIVE")
    standard = 0 if total >= FREE_FROM else 5
    return standard + 10 if express else standard


def x_shipping_cost__mutmut_7(total, express=False):
    if total < 0:
        raise ValueError("total must not be negative")
    standard = None
    return standard + 10 if express else standard


def x_shipping_cost__mutmut_8(total, express=False):
    if total < 0:
        raise ValueError("total must not be negative")
    standard = 0 if (total >= FREE_FROM) and False else 5
    return standard + 10 if express else standard


def x_shipping_cost__mutmut_9(total, express=False):
    if total < 0:
        raise ValueError("total must not be negative")
    standard = 0 if (total >= FREE_FROM) or True else 5
    return standard + 10 if express else standard


def x_shipping_cost__mutmut_10(total, express=False):
    if total < 0:
        raise ValueError("total must not be negative")
    standard = 1 if total >= FREE_FROM else 5
    return standard + 10 if express else standard


def x_shipping_cost__mutmut_11(total, express=False):
    if total < 0:
        raise ValueError("total must not be negative")
    standard = 0 if total > FREE_FROM else 5
    return standard + 10 if express else standard


def x_shipping_cost__mutmut_12(total, express=False):
    if total < 0:
        raise ValueError("total must not be negative")
    standard = 0 if total >= FREE_FROM else 6
    return standard + 10 if express else standard


def x_shipping_cost__mutmut_13(total, express=False):
    if total < 0:
        raise ValueError("total must not be negative")
    standard = 0 if total >= FREE_FROM else 5
    return standard + 10 if (express) and False else standard


def x_shipping_cost__mutmut_14(total, express=False):
    if total < 0:
        raise ValueError("total must not be negative")
    standard = 0 if total >= FREE_FROM else 5
    return standard + 10 if (express) or True else standard


def x_shipping_cost__mutmut_15(total, express=False):
    if total < 0:
        raise ValueError("total must not be negative")
    standard = 0 if total >= FREE_FROM else 5
    return standard - 10 if express else standard


def x_shipping_cost__mutmut_16(total, express=False):
    if total < 0:
        raise ValueError("total must not be negative")
    standard = 0 if total >= FREE_FROM else 5
    return standard + 11 if express else standard

mutants_x_shipping_cost__mutmut['_mutmut_orig'] = x_shipping_cost__mutmut_orig # type: ignore # mutmut generated
mutants_x_shipping_cost__mutmut['x_shipping_cost__mutmut_1'] = x_shipping_cost__mutmut_1 # type: ignore # mutmut generated
mutants_x_shipping_cost__mutmut['x_shipping_cost__mutmut_2'] = x_shipping_cost__mutmut_2 # type: ignore # mutmut generated
mutants_x_shipping_cost__mutmut['x_shipping_cost__mutmut_3'] = x_shipping_cost__mutmut_3 # type: ignore # mutmut generated
mutants_x_shipping_cost__mutmut['x_shipping_cost__mutmut_4'] = x_shipping_cost__mutmut_4 # type: ignore # mutmut generated
mutants_x_shipping_cost__mutmut['x_shipping_cost__mutmut_5'] = x_shipping_cost__mutmut_5 # type: ignore # mutmut generated
mutants_x_shipping_cost__mutmut['x_shipping_cost__mutmut_6'] = x_shipping_cost__mutmut_6 # type: ignore # mutmut generated
mutants_x_shipping_cost__mutmut['x_shipping_cost__mutmut_7'] = x_shipping_cost__mutmut_7 # type: ignore # mutmut generated
mutants_x_shipping_cost__mutmut['x_shipping_cost__mutmut_8'] = x_shipping_cost__mutmut_8 # type: ignore # mutmut generated
mutants_x_shipping_cost__mutmut['x_shipping_cost__mutmut_9'] = x_shipping_cost__mutmut_9 # type: ignore # mutmut generated
mutants_x_shipping_cost__mutmut['x_shipping_cost__mutmut_10'] = x_shipping_cost__mutmut_10 # type: ignore # mutmut generated
mutants_x_shipping_cost__mutmut['x_shipping_cost__mutmut_11'] = x_shipping_cost__mutmut_11 # type: ignore # mutmut generated
mutants_x_shipping_cost__mutmut['x_shipping_cost__mutmut_12'] = x_shipping_cost__mutmut_12 # type: ignore # mutmut generated
mutants_x_shipping_cost__mutmut['x_shipping_cost__mutmut_13'] = x_shipping_cost__mutmut_13 # type: ignore # mutmut generated
mutants_x_shipping_cost__mutmut['x_shipping_cost__mutmut_14'] = x_shipping_cost__mutmut_14 # type: ignore # mutmut generated
mutants_x_shipping_cost__mutmut['x_shipping_cost__mutmut_15'] = x_shipping_cost__mutmut_15 # type: ignore # mutmut generated
mutants_x_shipping_cost__mutmut['x_shipping_cost__mutmut_16'] = x_shipping_cost__mutmut_16 # type: ignore # mutmut generated
