"""A green result that nothing justifies: the tests did not run, or nobody tried to break the code."""

import pytest

from conftest import lcov, stryker
from test_added_files import LONG, jacoco, pit, project, results  # noqa: F401  (fixture)

LIMITS = ["--max-weak-lines=0", "--min-coverage=1", "--min-mutation=1", "--min-covered-mutation=1"]
NOT_TRIED = "without a mutation result"


def start(project, new, mutants=None, hits=1):  # noqa: F811
    """The branch adds a file that the tests run. new: its mutants, or None if no report has it."""
    lines = {name: {n: hits for n in range(1, 11)} for name in ("src/old.js", "src/new.js")}
    found = {"src/old.js": [(n, "Killed") for n in range(1, 11)]}
    if new is not None:
        found["src/new.js"] = new
    project.start({"src/old.js": LONG}, {"c.info": lcov(lines), "m.json": stryker(found)}, "src/old.js")
    project.write({"src/new.js": LONG})


@pytest.mark.parametrize("new", [
    None, [(2, "RuntimeError")], [(2, "CompileError"), (3, "CompileError")], [(2, "Ignored")], [(2, "Pending")],
])
def test_a_changed_file_that_nobody_mutated_is_named(project, new):  # noqa: F811
    start(project, new)
    code, files, errors = project.run("--max-weak-lines=0")
    assert code == 0 and NOT_TRIED in errors and "'src/new.js'" in errors
    assert "'src/old.js'" not in errors and "src/new.js" in files
    assert NOT_TRIED in project.run()[2]
    assert NOT_TRIED not in project.run(base=False)[2]  # "only in coverage" says it for all files.


@pytest.mark.parametrize("new, hits", [
    ([(2, "Killed")], 1),
    ([(2, "Survived")], 1),
    ([], 1),  # The tool looked at it, and found nothing to change.
    (None, 0),  # No test runs it. The line states and the line coverage say so.
])
def test_other_files_are_not_named(project, new, hits):  # noqa: F811
    start(project, new, hits=hits)
    assert NOT_TRIED not in project.run()[2]


def test_a_changed_line_without_mutants_in_a_mutated_file_is_normal(project):  # noqa: F811
    lines, _ = results(["a.js"], "")
    project.start({"a.js": LONG}, {"c.info": lcov(lines), "m.json": stryker({"a.js": [(9, "Killed")]})}, "a.js")
    assert NOT_TRIED not in project.run()[2]


@pytest.mark.parametrize("names, is_said", [
    (["src/more.js"], True),
    (["test/more.js", "src/more.test.js", "src/__tests__/a.js", "src/more.spec.ts", "tests/test_a.py",
      "a_test.py", "conftest.py", "src/test/java/x/FooTest.java", "tests/FooTest.php"], False),
])
def test_a_changed_file_in_no_report_beside_measured_ones(project, names, is_said):  # noqa: F811
    start(project, [(2, "Killed")])
    project.write(dict.fromkeys(names, LONG))
    code, _, errors = project.run("--max-weak-lines=0")
    assert code == 0 and ("in neither report" in errors) == is_said


@pytest.mark.parametrize("limit", LIMITS)
@pytest.mark.parametrize("base", [False, True])
def test_a_coverage_run_without_tests_fails(project, limit, base):  # noqa: F811
    start(project, [(2, "Survived")], hits=0)
    code, _, errors = project.run(limit, base=base)
    assert code == 1 and "has no line that a test ran" in errors and "c.info" in errors


def test_without_a_threshold_it_is_no_failure(project):  # noqa: F811
    start(project, [(2, "Survived")], hits=0)
    code, _, errors = project.run()
    assert code == 0 and "has no line that a test ran" in errors


def test_documentation_does_not_excuse_it(project):  # noqa: F811
    project.start({"a.js": LONG, "README.md": "x"}, {
        "c.info": lcov({"a.js": {1: 0}}), "m.json": stryker({"a.js": [(1, "Killed")]}),
    }, "README.md")
    code, _, errors = project.run("--max-weak-lines=0")
    assert code == 1 and "not applied" not in errors


def test_one_package_without_tests_beside_others_is_a_warning(project):  # noqa: F811
    project.start({"a.js": LONG, "b.js": LONG}, {
        "c1.info": lcov({"a.js": {1: 1, 2: 1}}), "c2.info": lcov({"b.js": {1: 0}}),
        "m.json": stryker({"a.js": [(1, "Killed"), (2, "Killed")]}),
    }, "a.js")
    code, _, errors = project.run("--max-weak-lines=0")
    assert code == 0 and "c2.info' has no line that a test ran" in errors and "c1.info'" not in errors


@pytest.mark.parametrize("copy", ["examples/basic/src/a.js", "docs/src/a.js", "a/tests/fixtures/src/a.js"])
def test_the_advice_does_not_name_an_example(project, copy):  # noqa: F811
    lines, mutants = results(["/app/src/a.js"], "/app/src/a.js")
    project.start({"web/js/src/a.js": LONG, copy: LONG}, {"c.info": lcov(lines), "m.json": stryker(mutants)},
                  "web/js/src/a.js")
    code, _, errors = project.run("--max-weak-lines=0")
    assert code == 2 and "=web/js/src/a.js" in errors and f"={copy}" not in errors


@pytest.mark.parametrize("ending", ["java", "kt"])
def test_a_renamed_file_and_old_reports(project, ending):  # noqa: F811
    old, new = (f"src/main/java/x/{name}.{ending}" for name in ("Old", "New"))
    lines, mutants = results([f"x/Old.{ending}"], "")
    project.start({old: LONG, "README.md": "x"}, {"c.xml": jacoco(lines), "m.xml": pit(mutants)}, "README.md")
    project.git("mv", old, new)
    code, _, errors = project.run("--max-weak-lines=0")
    assert code == 1 and "out of date" in errors and repr(old) in errors and "Set --root" not in errors
    code, _, errors = project.run()
    assert code == 0 and "out of date" in errors
