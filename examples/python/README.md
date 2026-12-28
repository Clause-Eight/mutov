# Python: coverage.py and mutmut

Books seats for a show, tested with pytest 9.2.0, coverage.py 7.18.1 and mutmut 3.10.0.

The reports are in this folder, so you can start with mutov:

```sh
mutov --root examples/python
```

It shows one weak line, `src/booking.py:11`, which checks the free seats. The tests still pass when
`-` becomes `+`, because every test starts with an empty hall: minus zero is plus zero. With 60 of 100
seats sold, the changed code would sell up to 160 more. They also pass when `>` becomes `>=`, which would never
sell the last seats.

To make the reports yourself:

```sh
examples/run.sh python      # in Docker
```

or, with the tools on your machine, in this folder:

```sh
pip install -r requirements.txt
coverage run -m pytest && coverage lcov
mutmut run             # the mutants folder
```

To fix the weak line, add this test and make the reports again. It catches both changes:

```python
def test_counts_the_seats_that_are_already_sold():
    show = Show(capacity=100, sold=60)
    with pytest.raises(ValueError):
        book(show, 41)
    assert book(show, 40) == 100
```

mutmut has no report file. mutov reads its `mutants` folder.
