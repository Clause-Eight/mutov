# Python

You need a coverage report from [coverage.py](https://coverage.readthedocs.io) and the `mutants` folder that [mutmut 3](https://mutmut.readthedocs.io) writes. mutmut has no report file, so you give mutov the folder.

Tell mutmut where your code is, in `pyproject.toml`:

```toml
[tool.mutmut]
source_paths = ["src"]
```

Then:

```sh
pip install pytest pytest-cov mutmut
pytest --cov=src --cov-report=xml
mutmut run
mutov
```

| Report | Default place |
|---|---|
| Coverage | `coverage.xml` or `coverage.lcov` |
| Mutation | `mutants` |

Tested with coverage.py 7.18 and mutmut 3.10. mutov does not read mutmut 2.

Run mutov in the project folder, on the same version of the code. mutov needs the source files to show what each mutant changed.

mutmut does not name its kinds of change, so the report shows `mutmut` in that place.

## Changes inside `cast()`

The first argument of `typing.cast()` does nothing when the code runs, so no test can notice a change to it. To leave out these lines:

```sh
mutov --ignore '\bcast\('
```

This ignores every missed change that starts on such a line, also in the value that you cast. In `limit = cast(int, 50)`, a missed change from 50 to 51 is left out too. mutov prints how many it left out.

A complete sample is in [examples/python](../examples/python).
