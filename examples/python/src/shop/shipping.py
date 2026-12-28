FREE_FROM = 50


def shipping_cost(total, express=False):
    if total < 0:
        raise ValueError("total must not be negative")
    standard = 0 if total >= FREE_FROM else 5
    return standard + 10 if express else standard
