# Python: coverage.py and mutmut

A small shop module, tested with pytest 9.2.0, coverage.py 7.18.1 and mutmut 3.10.0.

The reports are in this folder, so you can start with mutov:

```sh
mutov --root examples/python
```

It shows one weak line, `src/shop/shipping.py:7`. The tests use 80 and 20, but never exactly 50, where shipping becomes
free. So the tests still pass when `>=` becomes `>`.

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

To fix the weak line, add this check to the first test and make the reports again:

```python
assert shipping_cost(50) == 0
```

mutmut has no report file. mutov reads its `mutants` folder.
