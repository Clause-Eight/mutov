import pytest

from booking import Show, book


def test_books_seats():
    show = Show(capacity=100)
    assert book(show, 2) == 2
    assert book(show, 3) == 5
    assert show.sold == 5


def test_refuses_more_seats_than_the_hall_has():
    show = Show(capacity=100)
    with pytest.raises(ValueError, match="^Not enough seats$"):
        book(show, 101)
    assert show.sold == 0
