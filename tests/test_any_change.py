"""The rule: whatever files a branch adds, moves or deletes, a missed change never disappears.

Each random project has reports that are right, and a missed change on a line that the branch
changed. So the gate must be red, and stay red with any other file in the branch."""

import json
import os
import random

import pytest

from conftest import lcov, stryker
from mutov.doubt import _is_nearer
from test_added_files import LONG, jacoco, pit, project, results  # noqa: F401

JVM = {"java": "java", "kt": "kotlin", "scala": "scala", "groovy": "groovy"}
LANGUAGES = [*JVM, "js", "py", "php", "ts"]
TEXTS = ["", "x\n", LONG, "one\n" * 100, "package p\n" + LONG]
SEEDS = [int(seed) for seed in os.environ.get("MUTOV_SEEDS", "").split()] or range(12)


def layout(choose, ending):
    """{file: its path in the reports}, in several modules, and the folders of the modules."""
    modules = choose.sample(["one/", "two/", "libs/three/", ""], choose.randint(1, 3))
    files = {}
    for module in modules:
        for name in choose.sample(["Foo", "Bar", "index", "util"], choose.randint(1, 3)):
            folder = choose.choice(["p/", "p/q/", ""])
            if ending in JVM:
                written = folder if ending == "java" else choose.choice([folder, ""])
                file = f"{module}src/main/{JVM[ending]}/{written}{name}.{ending}"
            else:
                file = f"{module}src/{folder}{name}.{ending}"
            files[file] = f"{folder}{name}.{ending}"
    if ending in JVM:  # One report cannot tell two files with the same package and name apart.
        files = {file: path for path, file in {path: file for file, path in files.items()}.items()}
    return files, modules


def content(file, path, ending):
    package = path.rpartition("/")[0].replace("/", ".")
    if ending == "scala" and "." in package:
        package = package.replace(".", "\npackage ")
    is_needed = ending in JVM and package and (not file.endswith(f"/{path}") or len(file) % 2)
    header = f"/* c */ package {package}\n" if is_needed else ""
    return f"{header}// {file}\n{LONG}"


def reports_of(choose, files, modules, ending, bad, line):
    """Reports of all files in one place, or for each module in its own folder."""
    def write(paths):
        lines = {path: {n: 1 for n in range(line - 1, line + 6)} for path in paths.values()}
        mutants = {
            path: [(n, "Survived" if file == bad and n == line else "Killed") for n in lines[path]]
            for file, path in paths.items()
        }
        if ending in JVM:
            return jacoco(lines), pit(mutants)
        return lcov(lines), stryker(mutants)

    if ending in JVM:
        folder = choose.choice(["report/target/", "reports/", "build/", "", "one/target/"])
        names = f"{folder}c.xml", f"{folder}m.xml"
        return dict(zip(names, write(files)))
    style = choose.choice(["", "", "/app/"])
    if choose.random() < 0.5:
        folder = choose.choice(["", "reports/", "coverage/", "out/x/"])
        return dict(zip((f"{folder}c.info", f"{folder}m.json"), write({f: style + f for f in files})))
    reports = {}
    for module in modules:
        mine = {f: style + f.removeprefix(module) for f in files if _owner(f, modules) == module}
        if mine:
            reports |= dict(zip((f"{module}coverage/c.info", f"{module}reports/m.json"), write(mine)))
    return reports


def _owner(file, modules):
    return max((module for module in modules if file.startswith(module)), key=len)


def extra_files(choose, files, paths, reports):
    """Copies of all kinds, most of them where the search looks."""
    folders = ["", "app/", "src/", "docs/", "report/", "reports/", "x/", "one/", "two/src/", "build/"]
    folders += [name.rpartition("/")[0] + "/" for name in [*files, *reports] if "/" in name]
    # The folders around a report come first in the search.
    around = ["/".join(name.split("/")[:end]) + "/" for name in reports for end in range(1, name.count("/") + 1)]
    added = {choose.choice([*around, ""]) + choose.choice(paths).lstrip("/"): choose.choice(TEXTS)}
    for _ in range(choose.randint(0, 4)):
        path = choose.choice([*files, *paths, *paths]).lstrip("/")
        parts = path.split("/")
        path = choose.choice(folders) + "/".join(parts[choose.randrange(len(parts)):])
        added[path] = choose.choice(TEXTS)
    if choose.random() < 0.3:
        added[choose.choice(folders) + choose.choice(["pom.xml", "package.json"])] = "{}"
    return added


@pytest.mark.parametrize("ending", LANGUAGES)
@pytest.mark.parametrize("seed", SEEDS)
def test_a_missed_change_never_disappears(project, ending, seed):  # noqa: F811
    choose = random.Random(f"{ending}{seed}")
    files, modules = layout(choose, ending)
    bad = choose.choice(sorted(files))
    texts = {file: content(file, path, ending) for file, path in files.items()}
    line = texts[bad].split("\n").index("line 2") + 1
    reports = reports_of(choose, files, modules, ending, bad, line)
    manifest = "pom.xml" if ending in JVM else "package.json"
    before = {f"{module}{manifest}": "{}" for module in [*modules, *choose.sample(["report/"], choose.randint(0, 1))]}
    kinds = {}
    for file, text in texts.items():
        kind = kinds[file] = choose.choice(["edited", "added", "moved"] + ["same"] * (file != bad))
        if kind == "moved":
            before[choose.choice(["old/", "one/", "x/", "report/"]) + file.rpartition("/")[2]] = text
        elif kind != "added":
            before[file] = text
    before |= {"old/gone." + ending: LONG, "README.md": ""}
    project.start(before, reports, "README.md")
    gone = {name for name in before if name not in texts and name.endswith("." + ending)}
    for name in gone:
        (project.root / name).unlink()
    project.write({
        file: text if kinds[file] == "same" else text.replace("line 2", "changed")
        for file, text in texts.items()
    })
    limits = choose.choice([["--max-weak-lines=0"], ["--max-weak-lines=0", "--min-mutation=10"]])
    about = json.dumps([bad, kinds, sorted(reports), sorted(before)], indent=1)
    assert project.run(*limits)[0] in (1, 2), about
    paths = [path for path in files.values()] + list(files)
    for _ in range(3):
        added = {
            name: text for name, text in extra_files(choose, files, paths, reports).items()
            if name not in reports and not (project.root / name).exists()
        }
        if gone and choose.random() < 0.3:  # Something is left where a file was.
            added[choose.choice(sorted(gone))] = choose.choice(TEXTS)
        for name, text in added.items():
            if not any((project.root / name).is_relative_to(project.root / f) for f in files):
                project.write({name: text})
        assert project.run(*limits)[0] in (1, 2), (about, sorted(added))


def test_the_closer_folder():
    homes = ["a/b/", "a/", ""]
    assert _is_nearer("a/b/x.js", "a/x.js", homes) and _is_nearer("a/x.js", "x.js", homes)
    assert not _is_nearer("a/x.js", "a/b/x.js", homes) and not _is_nearer("c/x.js", "x.js", homes)


@pytest.mark.parametrize("ending", ["kt", "scala", "groovy", "java"])
@pytest.mark.parametrize("change", ["edit", "add", "move"])
def test_a_copy_beside_a_file_that_is_new_or_moved(project, ending, change):  # noqa: F811
    real, other = f"two/src/main/kotlin/x/Foo.{ending}", f"one/src/main/kotlin/x/Bar.{ending}"
    lines, mutants = results([f"x/Foo.{ending}", f"x/Bar.{ending}"], f"x/Foo.{ending}")
    old = {"edit": {real: LONG}, "add": {}, "move": {f"one/src/main/kotlin/x/Foo.{ending}": LONG}}[change]
    project.start(
        {other: LONG, **old} | {f"{name}/pom.xml": "" for name in ("one", "two", "report")},
        {"report/target/c.xml": jacoco(lines), "report/target/m.xml": pit(mutants)}, other,
    )
    for name in old:
        (project.root / name).unlink()
    project.write({real: LONG.replace("line 2", "changed")})
    limits = ["--max-weak-lines=0"]
    assert project.run(*limits)[0] == 1
    project.write({f"report/x/Foo.{ending}": "x\n"})
    code, _, errors = project.run(*limits)
    assert code == 2 and repr(real) in errors
    assert project.run(*limits, f"--path-map=x/Foo.{ending}={real}")[0] == 1


@pytest.mark.parametrize("header", [
    "package com.acme\npackage x\n", "/* c */ package com.acme.x\n",
    '@file:JvmName("Q") package com.acme.x\n', "package com.`acme`.x\n",
])
def test_a_file_outside_of_the_folder_of_its_package(project, header):  # noqa: F811
    lines, mutants = results(["com/acme/x/Foo.scala"], "com/acme/x/Foo.scala")
    real, copy = "src/main/scala/Foo.scala", "docs/com/acme/x/Foo.scala"
    project.start({real: header + LONG}, {"c.xml": jacoco(lines), "m.xml": pit(mutants)}, "README.md")
    project.write({real: header + LONG.replace("line 1\n", "changed\n"), copy: "x\n"})
    code, _, errors = project.run("--max-weak-lines=0")
    assert code == 2 and f"={real}" in errors and f"={copy}" not in errors


def stryker_project(project, extra, code=LONG):  # noqa: F811
    """A package with the reports of StrykerJS and Istanbul in their default places."""
    lines, mutants = results(["src/index.js"], "")
    report = json.loads(stryker(mutants))
    for file in report["files"].values():
        file["source"] = code
    project.start({"package.json": "{}", "src/index.js": LONG} | extra, {
        "coverage/lcov.info": lcov(lines), "reports/mutation/mutation.json": json.dumps(report),
    }, "README.md")
    project.reports = [
        f"--coverage={project.root}/coverage/lcov.info",
        f"--mutation={project.root}/reports/mutation/mutation.json",
    ]


COPY = "examples/basic/src/index.js"
NEW = LONG.replace("line 2", "changed")


@pytest.mark.parametrize("before, after", [
    ({COPY: "x\n"}, {"src/index.js": NEW}), ({COPY: NEW}, {"src/index.js": NEW}),
    ({}, {COPY: "x\n", "src/index.js": NEW}),
])
def test_a_second_file_of_the_same_name_needs_no_options(project, before, after):  # noqa: F811
    stryker_project(project, before, NEW)
    project.write(after)
    code, files, _ = project.run("--max-weak-lines=0")
    assert code == 0 and "src/index.js" in files


def test_only_an_example_is_new(project):  # noqa: F811
    stryker_project(project, {})
    project.write({COPY: LONG})
    assert project.run("--max-weak-lines=0")[0] == 0


def test_a_report_with_other_code_was_put_there(project):  # noqa: F811
    """The code in the report is that of the other package, so its place proves nothing."""
    stryker_project(project, {"lib/src/index.js": "other\n" * 10}, "other\n" * 10)
    project.write({"src/index.js": NEW})
    code, _, errors = project.run("--max-weak-lines=0")
    assert code == 2 and "--path-map src/index.js=src/index.js" in errors


@pytest.mark.parametrize("header, code", [("package p.q\n", 0), ("package p\npackage q\n", 0), ("package p\n", 2)])
def test_a_file_that_is_surely_in_another_package(project, header, code):  # noqa: F811
    """Its folder and its text say the same, so a path of the package p cannot mean it."""
    lines, mutants = results(["p/Foo.kt"], "")
    project.start({"README.md": ""}, {"c.xml": jacoco(lines), "m.xml": pit(mutants)}, "README.md")
    project.write({"a/p/Foo.kt": "package p\n" + LONG, "b/p/q/Foo.kt": header + LONG})
    assert project.run("--max-weak-lines=0")[0] == code
