import re

from conftest import lcov, stryker
from mutov.words import count


def test_count():
    assert [count(n, "file is", "files are") for n in (0, 1, 2)] == ["0 files are", "1 file is", "2 files are"]


def test_messages_about_one_thing(run):
    """A lone file, mutant and line, with as many messages as one run can give."""
    result = run(
        lcov({"src/a.js": {1: 1, 2: 0}}),
        stryker({"src/a.js": [(1, "Survived"), (2, "Killed"), (3, "Pending"), (4, "Strange")]}),
        "--max-weak-lines", "0", "--ignore", "x",
    )
    assert result.code == 1 and "1 mutant is still Pending" in result.err
    wrong = re.findall(r"\b1 (?:\w+ )?(?:lines|files|mutants|paths|changes)\b", result.err + result.out)
    assert not wrong, result.err
