"""Reports that were made before the code changed must not pass a threshold."""

import json
import os
import random
import shutil
import subprocess
from pathlib import Path

import pytest

from conftest import lcov, stryker
from mutov.cli import main
from test_examples import EXAMPLES, WEAK

REAL = Path(__file__).parent / "fixtures" / "real"
FAILED = "Threshold failed. The reports are out of date"
AGAIN = "Run your tests and the mutation tool again"


def git(folder, *arguments):
    subprocess.run(
        ["git", "-c", "user.name=a", "-c", "user.email=a@example.com", *arguments],
        cwd=folder, check=True, capture_output=True,
        env=os.environ | {"GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_SYSTEM": os.devnull},
    )


@pytest.fixture
def example(tmp_path, capsys):
    """An example in a repository of its own. Returns its weak file and a function to run mutov."""
    def go(name):
        root = tmp_path / name
        shutil.copytree(EXAMPLES / name, root)
        git(root, "init", "-q", "-b", "main")
        git(root, "add", "-fA")
        git(root, "commit", "-qm", "x")

        def run(*arguments):
            code = main([f"--root={root}", f"--out-dir={tmp_path / 'out'}", *arguments])
            return code, capsys.readouterr().err

        return root / WEAK[name], run

    return go


def change_condition(file):
    text = file.read_text()
    assert " > " in text
    file.write_text(text.replace(" > ", " != ", 1))


def comment(name):
    return "# new\n" if name == "python" else "// new\n"


def add_lines(file, name):
    text = file.read_text()
    first = "<?php\n" if name == "php" else ""
    file.write_text(first + comment(name) * 2 + text.removeprefix(first))


LIMITS = "--max-weak-lines=0", "--min-coverage=1", "--min-mutation=1", "--min-covered-mutation=1"


@pytest.mark.parametrize("name", WEAK)
def test_code_that_changed_after_the_reports(example, name):
    file, run = example(name)
    add_lines(file, name)
    change_condition(file)
    for base in (["--diff-base=main"], []):
        for limit in LIMITS:
            code, errors = run(limit, *base)
            assert code == 1 and FAILED in errors and AGAIN in errors and WEAK[name] in errors
            assert "not applied" not in errors
        code, errors = run(*base)
        assert code == 0 and "warning: The reports are out of date" in errors


@pytest.mark.parametrize("name", WEAK)
@pytest.mark.parametrize("change", [
    lambda data: data.replace(b"\n", b"\r\n"),
    lambda data: b"\xef\xbb\xbf" + data,
    lambda data: data + b"\n\n",
    lambda data: data.rstrip(b"\n"),
    lambda data: data,
])
def test_the_same_code_in_another_form_is_not_out_of_date(example, name, change):
    file, run = example(name)
    file.write_bytes(change(file.read_bytes()))
    code, errors = run("--max-weak-lines=1")
    assert code == 0 and "out of date" not in errors


@pytest.mark.parametrize("name", ["python", "javascript", "php"])
def test_a_change_of_one_line_only(example, name):
    file, run = example(name)
    change_condition(file)
    code, errors = run("--min-coverage=1", "--diff-base=main")
    assert code == 1 and FAILED in errors


def test_with_a_base_only_changed_files_count(example):
    file, run = example("javascript")
    add_lines(file, "javascript")
    git(file.parent, "commit", "-qam", "2")
    git(file.parent, "checkout", "-qb", "work")
    (file.parents[1] / "README.md").write_text("new")
    code, errors = run("--max-weak-lines=0", "--diff-base=main")
    assert code == 0 and "warning: The reports are out of date" in errors and "not applied" in errors
    assert run("--max-weak-lines=9")[0] == 1


def single(run, coverage, mutation, source, name, *extra):
    (run.root / name).parent.mkdir(parents=True, exist_ok=True)
    (run.root / name).write_text(source)
    return run(coverage, mutation, "--min-coverage", "1", *extra)


@pytest.fixture
def at_root(run, tmp_path):
    run.root = tmp_path / "root"
    return run


@pytest.mark.parametrize("name, source, line, is_old", [
    ("a.js", "x\ny\n", 3, False),  # Some tools count the end of the file as a line.
    ("a.js", "x\ny\n", 4, True),
    ("a.js", "x\n\ny\n", 2, False),  # V8 measures every line.
    ("a.kt", "x\n", 90, False),  # Kotlin gives inlined code lines after the end.
    ("a.py", "x\n\ny\n", 2, True),
    ("a.py", "x\n  # y\nz\n", 2, True),
    ("a.py", 'x = """\n\n# a\n"""\n', 1, False),
    ("a.java", "x\n\ny\n", 2, True),
    ("a.java", "x\n // y\nz\n", 2, True),
    ("a.java", "x\n * y\nz\n", 2, False),  # It could be a product.
    ("a.java", "x\n/* y */ z();\n", 2, False),
])
def test_lines_that_cannot_be_measured(at_root, name, source, line, is_old):
    result = single(at_root, lcov({name: {line: 1}}), stryker({name: [(1, "Killed")]}), source, name)
    assert ("out of date" in result.err) == is_old and result.code == int(is_old)


def pit(method, line, owner="p.A"):
    return (
        f"<mutations><mutation status='KILLED'><sourceFile>A.java</sourceFile><mutatedClass>{owner}"
        f"</mutatedClass><mutatedMethod>{method}</mutatedMethod><lineNumber>{line}</lineNumber>"
        "<mutator>x.M</mutator></mutation></mutations>"
    )


JAVA = "class A {\n  int a;\n  public int half(int x) {\n    return x / 2;\n  }\n  int b;\n}\n"


@pytest.mark.parametrize("method, line, is_old", [
    ("half", 4, False), ("half", 3, False), ("half", 2, True),
    ("&lt;init&gt;", 1, False), ("lambda$half$0", 2, False),
    ("getA", 2, False),  # Made by an annotation processor: it is not in the source.
])
def test_a_java_mutant_above_its_method(at_root, method, line, is_old):
    result = single(at_root, lcov({"p/A.java": {4: 1}}), pit(method, line), JAVA, "p/A.java")
    assert ("out of date" in result.err) == is_old


def test_an_old_report_does_not_hide_behind_a_new_one(at_root, tmp_path):
    def report(source):
        document = json.loads(stryker({"a.js": [(1, "Killed")]}))
        document["files"]["a.js"]["source"] = source
        return json.dumps(document)

    (tmp_path / "old.json").write_text(report("old\n"))
    result = single(
        at_root, lcov({"a.js": {1: 1}}), report("new\n"), "new\n", "a.js",
        "--mutation", str(tmp_path / "old.json"),
    )
    assert result.code == 1 and FAILED in result.err


@pytest.mark.parametrize("root, coverage, mutation", [
    ("php", "clover.xml", "infection.html"), ("php", "cobertura.xml", "infection.html"),
    ("java", "jacoco.xml", "mutations.xml"), ("js", "lcov.info", "mutation.json"),
    ("dotnet", "coverage.cobertura.xml", "mutation-report.json"),
    ("python", "coverage.lcov", "mutants-3.10.0"), ("python", "cobertura.xml", "mutants-3.5.0"),
])
def test_real_reports_with_their_source_are_not_out_of_date(root, coverage, mutation, tmp_path, capsys):
    main([f"--root={REAL / root}", f"--coverage={REAL / root / coverage}",
          f"--mutation={REAL / root / mutation}", f"--out-dir={tmp_path}"])
    assert "out of date" not in capsys.readouterr().err


CHANGES = [
    lambda text: text.replace("price: int", "price: float"),
    lambda text: text + "\nLIMIT = 3\n",
    lambda text: text.replace("return ", "return not ", 1),
    lambda text: "\n" + text,
    lambda text: text.replace("def ", "def new():\n    pass\n\n\ndef ", 1),
    lambda text: text.replace("def ", "def x", 1),
    lambda text: text.replace("\n    ", "\n    # why\n    ", 1),
]


@pytest.mark.parametrize("change", CHANGES)
@pytest.mark.parametrize("version", ["mutants-3.10.0", "mutants-3.5.0"])
def test_mutmut_with_another_source(tmp_path, capsys, version, change):
    root = tmp_path / "root"
    shutil.copytree(REAL / "python", root)
    file = root / "src/shop/cart.py"
    old = file.read_text()
    file.write_text(change(old))
    assert file.read_text() != old
    code = main([f"--root={root}", f"--coverage={root}/coverage.lcov", f"--mutation={root}/{version}",
                 f"--out-dir={tmp_path}/out", "--min-coverage=1"])
    assert code == 1 and FAILED in capsys.readouterr().err


@pytest.mark.parametrize("seed", range(30))
def test_random_changes(tmp_path, capsys, seed):
    """Some files change after the run. The threshold fails exactly if one of them is reported."""
    choose = random.Random(seed)
    files = {f"src/{n}.js": "".join(f"{n} {k}\n" for k in range(choose.randint(1, 9))) for n in range(6)}
    listed = choose.sample(sorted(files), 4)
    document = json.loads(stryker({name: [(1, "Killed")] for name in listed}))
    for name in listed:
        document["files"][name]["source"] = files[name]
    touched = set(choose.sample(sorted(files), choose.randint(0, 3)))
    (tmp_path / "src").mkdir()
    for name, text in files.items():
        lines = text.split("\n")
        if name in touched:
            at = choose.randrange(len(lines) - 1)
            lines[at : at + choose.randint(0, 1)] = ["other"]
        text = choose.choice(["\n", "\r\n"]).join(lines)
        (tmp_path / name).write_bytes(choose.choice([b"", b"\xef\xbb\xbf"]) + text.encode())
    (tmp_path / "c").write_text(lcov({name: {1: 1} for name in listed}))
    (tmp_path / "m").write_text(json.dumps(document))
    code = main([f"--root={tmp_path}", f"--coverage={tmp_path / 'c'}", f"--mutation={tmp_path / 'm'}",
                 f"--out-dir={tmp_path / 'out'}", "--max-weak-lines=0"])
    errors = capsys.readouterr().err
    old = touched & set(listed)
    assert code == int(bool(old))
    assert all((repr(name) in errors) == (name in old) for name in files)
