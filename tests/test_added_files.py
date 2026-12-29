"""Whoever adds files to a project must not be able to change what a report means."""

import json
import random
import re
import subprocess
from pathlib import Path

import pytest

from conftest import lcov, stryker
from mutov import cli, diff, inputs, locate, paths
from mutov.cli import main
from test_diff import SETTINGS

LONG = "".join(f"line {n}\n" for n in range(1, 11))
LIMITS = [["--max-weak-lines=0"], ["--min-mutation=80", "--min-coverage=80"]]


def jacoco(files, groups=None):
    """files: {path: {line: hits}}, groups: {path: module}"""
    out = []
    for path, lines in files.items():
        package, _, name = path.rpartition("/")
        inner = "".join(
            f"<line nr='{n}' mi='{int(not hits)}' ci='{int(bool(hits))}' mb='0' cb='0'/>"
            for n, hits in lines.items()
        )
        text = f"<package name='{package}'><sourcefile name='{name}'>{inner}</sourcefile></package>"
        out.append(f"<group name='{groups[path]}'>{text}</group>" if groups else text)
    return f"<report name='r'>{''.join(out)}</report>"


def pit(files):
    """files: {path: [(line, status)]}"""
    return "<mutations>" + "".join(
        f"<mutation status='{ {'Survived': 'SURVIVED', 'Killed': 'KILLED'}[status] }'>"
        f"<sourceFile>{Path(path).name}</sourceFile>"
        f"<mutatedClass>{'.'.join(Path(path).with_suffix('').parts)}</mutatedClass>"
        f"<mutatedMethod>m{line}</mutatedMethod><lineNumber>{line}</lineNumber><mutator>x.M</mutator>"
        "</mutation>" for path, mutants in files.items() for line, status in mutants
    ) + "</mutations>"


class Project:
    def __init__(self, root, capsys):
        self.root, self.capsys = root, capsys

    def git(self, *arguments):
        subprocess.run(["git", *arguments], cwd=self.root, check=True, capture_output=True)

    def write(self, files):
        for name, text in files.items():
            (self.root / name).parent.mkdir(parents=True, exist_ok=True)
            (self.root / name).write_text(text)

    def start(self, files, reports, change):
        """The first commit has the files. The branch changes line 2 of one of them. reports:
        {path: text}, with names that start with c or m."""
        self.write(files | {".gitignore": "".join(f"/{name}\n" for name in reports)})
        self.git("init", "-q", "-b", "main")
        self.git("add", "-fA")
        self.git("commit", "-qm", "1")
        self.git("checkout", "-qb", "work")
        self.write(reports | {change: LONG.replace("line 2", "changed")})
        self.reports = [
            f"--{'coverage' if Path(name).name[0] == 'c' else 'mutation'}={self.root / name}"
            for name in reports
        ]

    def run(self, *limits, base=True):
        code = main([
            f"--root={self.root}", f"--out-dir={self.root.parent / 'out'}", "--format=json",
            *self.reports, *(["--diff-base=main"] if base else []), *limits,
        ])
        files = {}
        if code != 2:
            report = json.loads((self.root.parent / "out/mutov.json").read_text())
            files = {file["path"]: file for file in report["files"]}
        return code, files, self.capsys.readouterr().err


@pytest.fixture
def project(tmp_path, capsys, monkeypatch):
    for key, value in SETTINGS.items():
        monkeypatch.setenv(key, value)
    (tmp_path / "root").mkdir()
    return Project(tmp_path / "root", capsys)


def results(paths, change):
    """All lines are covered, and all mutants killed, but for the one on the changed line."""
    lines = {path: {n: 1 for n in range(1, 11)} for path in paths}
    mutants = {
        path: [(n, "Survived" if path == change and n == 2 else "Killed") for n in range(1, 11)]
        for path in paths
    }
    return lines, mutants


ONE, TWO = "one/src/main/java/x/Foo.java", "two/src/main/java/x/Bar.java"
MODULES = {ONE: LONG, TWO: LONG}
GRADLE = {"one/build.gradle": "", "two/build.gradle": "", "build.gradle": ""}


def java(project, where=("c.xml", "m.xml"), extra=(), groups=None):
    lines, mutants = results(["x/Foo.java", "x/Bar.java"], "x/Foo.java")
    project.start(
        MODULES | GRADLE | dict(extra), {where[0]: jacoco(lines, groups), where[1]: pit(mutants)}, ONE
    )


@pytest.mark.parametrize("copy", [
    "two/src/main/java/x/Foo.java", "docs/samples/x/Foo.java", "two/src/test/resources/x/Foo.java",
    "x/Foo.java",
])
def test_a_copy_does_not_hide_a_survivor(project, copy):
    java(project)
    assert [project.run(*limits)[0] for limits in LIMITS] == [1, 1]
    for text in ("x\n", LONG, LONG * 3):
        project.write({copy: text})
        for limits in LIMITS:
            code, _, errors = project.run(*limits)
            assert code == 2 and repr(ONE) in errors and repr(copy) in errors
            assert f"--path-map x/Foo.java={ONE}" in errors and f"={copy}" not in errors


def aggregate(project, folder="report/target", manifests=("one", "two", "report"), ending="kt"):
    """Modules, and the reports about all of them in one folder. Returns the changed file."""
    changed = f"one/src/main/kotlin/x/Foo.{ending}"
    lines, mutants = results([f"x/Foo.{ending}", f"x/Bar.{ending}"], f"x/Foo.{ending}")
    files = {changed: LONG, f"two/src/main/kotlin/x/Bar.{ending}": LONG}
    project.start(
        files | {f"{name}/pom.xml": "" for name in manifests},
        {f"{folder}/c.xml": jacoco(lines), f"{folder}/m.xml": pit(mutants)}, changed,
    )
    project.write({f"two/src/main/kotlin/x/Bar.{ending}": LONG.replace("line 4", "changed")})
    return changed


@pytest.mark.parametrize("ending", ["kt", "scala", "groovy", "java"])
@pytest.mark.parametrize("folder, added, manifests", [
    ("report/target", ["report/x/Foo."], ("one", "two", "report")),
    ("reports", ["reports/pom.xml", "reports/x/Foo."], ("one", "two")),
    ("reports", ["reports/pom.xml", "reports/x/Foo.", "reports/x/Bar."], ("one", "two")),
])
@pytest.mark.parametrize("text", ["x\n", LONG, "one\n" * 100])
def test_a_file_in_the_folder_of_the_reports_hides_nothing(project, ending, folder, added, manifests, text):
    changed = aggregate(project, folder, manifests, ending)
    limits = "--max-weak-lines=0", "--min-mutation=80", "--min-coverage=80"
    assert project.run(*limits)[0] == 1
    added = [name + ending if name.endswith(".") else name for name in added]
    project.write(dict.fromkeys(added, text))
    for some in ([*limits], *LIMITS):
        code, _, errors = project.run(*some)
        assert code == 2 and "The files that the branch changed" in errors
    # Without a limit it is a warning.
    code, _, errors = project.run()
    assert code == 0 and "warning" in errors and repr(changed) in errors
    # The advice works, and never names the file that the branch added.
    fixes = []
    while (result := project.run(*limits, *fixes))[0] == 2:
        fixes.append(f"--path-map={re.search(r'--path-map (.+?)[.] ', result[2])[1]}")
        assert "=one/src/" in fixes[-1] or "=two/src/" in fixes[-1]
    assert result[0] == 1 and len(fixes) == len(added) - (folder == "reports")


@pytest.mark.parametrize("folder, manifests", [
    ("report/target", ("one", "two", "report")), ("reports", ("one", "two")),
])
def test_a_copy_of_a_good_file_does_not_raise_the_score(project, folder, manifests):
    """Nothing changed in Bar, so its killed mutants do not count. As a new file, all of them would."""
    aggregate(project, folder, manifests)
    project.git("checkout", "two")
    project.git("branch", "-f", "main")
    copy = f"{folder.split('/')[0]}/x/Bar.kt"
    project.write({copy: LONG} | ({} if "report" in manifests else {"reports/pom.xml": ""}))
    for limit in ("--min-mutation=80", "--min-covered-mutation=80"):
        code, _, errors = project.run(limit)
        assert code == 2 and repr(copy) in errors and "'two/src/main/kotlin/x/Bar.kt'" in errors
    assert project.run("--max-weak-lines=0")[0] == 1
    assert project.run("--max-weak-lines=1", "--min-coverage=80")[0] == 0


def test_a_new_package_alone_needs_no_other_reports(project):
    files, reports, _ = monorepo("")
    old = {n: t for n, t in files.items() if "/c/" not in n}
    project.start(old, {n: t for n, t in reports.items() if "/c/" in n}, "README.md")
    project.write({n: t for n, t in files.items() if n not in old})
    code, found, errors = project.run("--min-mutation=80", "--min-coverage=80")
    assert code == 0 and "packages/c/src/index.js" in found and "not applied" not in errors


def test_an_added_file_does_not_settle_what_was_unclear(project):
    """The file that changed is one of two that the path could mean."""
    changed = aggregate(project)
    project.write({"two/src/main/kotlin/x/Foo.kt": LONG})
    project.git("add", "two")
    project.git("commit", "-qm", "2")
    project.git("branch", "-f", "main")
    project.write({changed: LONG.replace("line 2", "again")})
    assert project.run("--max-weak-lines=0")[0] == 2
    project.write({"report/x/Foo.kt": "x\n"})
    code, _, errors = project.run("--max-weak-lines=0")
    assert code == 2 and repr(changed) in errors


@pytest.mark.parametrize("package, code", [("package p", 2), ("package p.q", 2), ("package q", 1), ("/* c */ package p", 2), ("package `p`", 2)])
def test_an_added_file_does_not_take_a_path_that_fitted_nothing(project, package, code):
    """Kotlin allows a file of the package p outside of a folder p."""
    lines, mutants = results(["p/Foo.kt", "p/Bar.kt"], "p/Foo.kt")
    changed = "src/main/kotlin/Foo.kt"
    project.start({changed: f"{package}\n{LONG}", "src/main/kotlin/p/Bar.kt": LONG},
                  {"c.xml": jacoco(lines), "m.xml": pit(mutants)}, "src/main/kotlin/p/Bar.kt")
    project.write({changed: f"{package}\nchanged\n{LONG}"})
    assert project.run("--max-weak-lines=0")[0] == 2
    project.write({"src/main/kotlin/p/Foo.kt": LONG})
    found, _, errors = project.run("--max-weak-lines=0")
    assert found == code and ("The files that the branch changed" in errors) == (code == 2)


@pytest.mark.parametrize("others", ["a", "ab"])
def test_a_new_package_beside_a_changed_file_of_the_same_name(project, others):
    """The reports of the older package are there and have its file, so the new ones mean another."""
    files, reports, change = monorepo("")
    del files["src/index.js"], files["package.json"]
    here = {n: t for n, t in files.items() if n.split("/")[1] in others}
    project.start(here, reports, change)
    project.write({n: t for n, t in files.items() if n not in here})
    code, found, errors = project.run("--max-weak-lines=0")
    assert code == 1 and {"packages/a/src/index.js", "packages/c/src/index.js"} <= set(found)
    assert "could" not in errors


def test_a_copy_that_was_there_before(project):
    java(project, extra={"two/src/main/java/x/Foo.java": LONG}.items())
    code, _, errors = project.run("--max-weak-lines=0")
    assert code == 2 and repr(ONE) in errors
    code, files, errors = project.run()
    assert code == 0 and "warning" in errors and repr(ONE) in errors
    fix = f"--path-map=x/Foo.java={ONE}"
    assert "--path-map" in errors
    code, files, _ = project.run("--max-weak-lines=0", fix)
    assert code == 1 and list(files) == [ONE]


def test_an_unclear_path_without_a_changed_file(project):
    java(project, extra={f"{name}/x/Bar.java": LONG for name in ("p", "q")}.items())
    code, files, _ = project.run("--max-weak-lines=0")
    assert code == 1 and list(files) == [ONE]
    assert project.run("--max-weak-lines=0", base=False)[0] == 2


def test_the_module_in_a_jacoco_report_decides(project):
    java(project, extra={"two/src/main/java/x/Foo.java": LONG}.items(),
         groups={"x/Foo.java": "one", "x/Bar.java": "two"})
    _, files, errors = project.run(base=False)
    assert ONE in files and files[ONE]["status"] == "not mutated"


@pytest.mark.parametrize("files, copies", [(2, 1), (3, 1), (3, 2), (10, 5), (10, 10), (1, 1)])
def test_copies_do_not_take_over_container_paths(project, files, copies):
    names = [f"src/f{n}.js" for n in range(files)]
    lines, mutants = results([f"/app/{name}" for name in names], "/app/src/f0.js")
    project.start(
        {name: LONG for name in names}, {"c.info": lcov(lines), "m.json": stryker(mutants)}, names[0]
    )
    assert [project.run(*limits)[0] for limits in LIMITS] == [1, 1]
    for folder in ("docs/app/", "app/", "docs/", "src/app/"):
        copied = {folder + name: "x\n" for name in names[:copies]}
        project.write(copied)
        assert all(project.run(*limits)[0] in (1, 2) for limits in LIMITS), folder
        for name in copied:
            (project.root / name).unlink()


@pytest.mark.parametrize("folder", ["coverage", "."])
def test_two_package_reports_in_one_folder(project, folder):
    lines, mutants = results(["src/index.js"], "src/index.js")
    packages = {f"packages/{name}/src/index.js": LONG for name in "ab"}
    project.start(packages | {"src/index.js": LONG}, {
        f"{folder}/c{n}.info": lcov(lines) for n in "ab"
    } | {f"{folder}/m{n}.json": stryker(mutants) for n in "ab"}, "src/index.js")
    code, _, errors = project.run(base=False)
    assert code == 2 and "'packages/a/src/index.js'" in errors
    project.reports = [r for r in project.reports if r.endswith(("ca.info", "ma.json"))]
    code, files, errors = project.run(base=False)
    assert code == 0 and list(files) == ["src/index.js"] and "exist below --root" in errors


@pytest.mark.parametrize("name, code", [
    ("src/new.ts", 1), ("Makefile", 1), ("CMakeLists.txt", 1), ("a.unknown", 1), ("unknown", 1),
    (".github/scripts/a.js", 1), ("vite.config.ts", 1), ("build.gradle", 1), ("a.sh", 1), ("a.sql", 1),
    (".eslintrc.cjs", 1), (".unknown", 1), ("config.yml.erb", 1), ("dockerfile.js", 1),
    ("docs/a.md", 0), ("docs/a.png", 0), ("LICENSE", 0), ("notes.txt", 0),
    (".github/workflows/ci.yml", 0), ("a.YAML", 0), ("package.json", 0), ("Cargo.toml", 0),
    ("tool.cfg", 0), ("a.ini", 0), ("requirements.txt", 0), ("requirements-dev.txt", 0),
    ("composer.lock", 0), ("yarn.lock", 0), ("go.sum", 0), ("pom.xml", 0), ("a.properties", 0),
    (".editorconfig", 0), (".npmrc", 0), (".env.example", 0), (".vscode/settings.json", 0),
    ("dockerfile.go", 1), ("Dockerfile.rb", 1), ("Dockerfile.sh", 1), (".env.sh", 1), (".env.go", 1),
    (".env.unknown", 1), (".env.local", 0), (".env.production.local", 0), (".env.dist", 0),
    ("Dockerfile", 0), ("docker/Dockerfile.dev", 0), ("Containerfile.prod", 0), ("api.dockerfile", 0), ("Jenkinsfile", 0),
])
def test_an_empty_mutation_report(project, name, code):
    project.start({"src/a.js": LONG}, {
        "c.info": lcov({"src/a.js": {1: 1}}), "m.json": stryker({}),
    }, "README.md")
    project.write({name: "x\n"})
    found, _, errors = project.run("--min-coverage=80", "--max-weak-lines=0")
    assert found == code and (repr(name) in errors) == bool(code)


def test_an_empty_mutation_report_says_what_changed(project):
    project.start({"src/a.js": LONG}, {
        "c.info": lcov({"src/a.js": {1: 1}}), "m.json": stryker({}),
    }, "README.md")
    assert "Only documentation changed." in project.run("--max-weak-lines=0")[2]
    project.write({"ci.yml": "x\n"})
    assert "Only documentation and settings or data files changed." in project.run("--max-weak-lines=0")[2]
    project.write({"a.png": "x\n"})
    said = project.run("--max-weak-lines=0")[2]
    assert "Only documentation, images and settings or data files changed." in said


def test_a_file_without_any_coverage_data(project):
    lines, mutants = results(["a.js", "b.js"], "a.js")
    del lines["a.js"]
    project.start({"a.js": LONG, "b.js": LONG},
                  {"c.info": lcov(lines), "m.json": stryker(mutants)}, "a.js")
    code, _, errors = project.run("--max-weak-lines=0")
    assert code == 1 and "1 line with missed changes (0 weak, 1 without coverage data), the limit is 0" in errors
    assert project.run("--max-weak-lines=1")[0] == 0


def test_a_changed_file_that_a_lost_path_could_mean(project):
    lines, mutants = results(["p/Foo.kt"], "p/Foo.kt")
    project.start({"src/main/kotlin/Foo.kt": LONG},
                  {"c.xml": jacoco(lines), "m.xml": pit(mutants)}, "src/main/kotlin/Foo.kt")
    code, _, errors = project.run("--max-weak-lines=0")
    assert code == 2 and "'src/main/kotlin/Foo.kt'" in errors and "--path-map" in errors
    assert project.run("--max-weak-lines=0", "--path-map=p=src/main/kotlin")[0] == 1


def monorepo(style, manifest=True):
    files, reports = {}, {}
    for name in "abc":
        home = f"packages/{name}/"
        files |= {f"{home}src/index.js": LONG, f"{home}src/{name}.js": LONG}
        if manifest:
            files[f"{home}package.json"] = "{}"
        change = "src/index.js" if name == "a" else ""
        lines, mutants = results(
            [f"{style}{path}" for path in ("src/index.js", f"src/{name}.js")], style + change
        )
        reports |= {f"{home}coverage/c.info": lcov(lines), f"{home}reports/m.json": stryker(mutants)}
    return files | {"package.json": "{}", "src/index.js": LONG}, reports, "packages/a/src/index.js"


def maven():
    files, reports = {"pom.xml": ""}, {}
    for name in ("one", "two"):
        home = f"{name}/src/main/java/x/"
        files |= {f"{home}Main.java": LONG, f"{home}{name}.java": LONG, f"{name}/pom.xml": ""}
        lines, mutants = results(["x/Main.java", f"x/{name}.java"], "x/Main.java" if name == "one" else "")
        reports |= {f"{name}/target/site/c.xml": jacoco(lines), f"{name}/target/pit/m.xml": pit(mutants)}
    return files, reports, "one/src/main/java/x/Main.java"


def aggregated():
    lines, mutants = results(["x/Foo.java", "x/Bar.java"], "x/Foo.java")
    return MODULES | GRADLE, {"build/c.xml": jacoco(lines), "build/m.xml": pit(mutants)}, ONE


def kotlin():
    lines, mutants = results(["x/Foo.kt", "x/Bar.kt"], "x/Foo.kt")
    files = {f"{name}/pom.xml": "" for name in ("one", "two", "report")}
    files |= {"one/src/main/kotlin/x/Foo.kt": LONG, "two/src/main/kotlin/x/Bar.kt": LONG}
    reports = {"report/target/c.xml": jacoco(lines), "report/target/m.xml": pit(mutants)}
    return files, reports, "one/src/main/kotlin/x/Foo.kt"


def container(count, folder="/app/"):
    names = [f"src/f{n}.js" for n in range(count)] + ["index.js"]
    lines, mutants = results([folder + name for name in names], f"{folder}src/f0.js")
    return {name: LONG for name in names} | {"package.json": "{}"}, {
        "coverage/c.info": lcov(lines), "reports/m.json": stryker(mutants),
    }, "src/f0.js"


ORDINARY = {
    "one package": lambda: container(3, ""), "container": lambda: container(3),
    "small container": lambda: container(1, "/usr/src/app/"),
    "monorepo": lambda: monorepo(""), "monorepo in a container": lambda: monorepo("/app/"),
    "monorepo without manifests": lambda: monorepo("", False),
    "maven": maven, "gradle, one report": aggregated,
    "kotlin with a module for the reports": kotlin,
}


@pytest.mark.parametrize("name", ORDINARY)
def test_ordinary_projects_need_no_options(project, name):
    files, reports, change = ORDINARY[name]()
    project.start(files, reports, change)
    for limits in LIMITS:
        code, found, errors = project.run(*limits)
        assert code == 1 and list(found) == [change] and "could" not in errors
        assert found[change]["lines"] == [{"line": 2, "hits": 1, "state": "weak"}]
    code, found, errors = project.run("--max-weak-lines=0", base=False)
    assert code == 1 and "Threshold failed. 1 line with missed changes (1 weak" in errors
    assert set(found) <= set(files)


def test_a_new_package_in_a_monorepo(project):
    files, reports, change = monorepo("")
    new = {name: text for name, text in files.items() if name.startswith("packages/c/")}
    old = {name: text for name, text in files.items() if name not in new and "/b/" not in name}
    project.start(old, reports, change)
    project.write(new | {n: t for n, t in files.items() if "/b/" in n})
    code, found, errors = project.run("--max-weak-lines=0")
    assert code == 1 and {"packages/c/src/index.js", "packages/b/src/b.js"} < set(found)


SEEDS = range(2)


@pytest.mark.parametrize("name", ORDINARY)
@pytest.mark.parametrize("seed", SEEDS)
def test_added_files_never_turn_the_gate_green(project, name, seed):
    choose = random.Random(f"{name}{seed}")
    files, reports, change = ORDINARY[name]()
    project.start(files, reports, change)
    limits = choose.choice(LIMITS)
    code, *_ = project.run(*limits)
    assert code == 1
    folders = ["", "app/", "src/", "docs/", "docs/app/", "x/", "reports/", "coverage/", "build/", "usr/src/app/"]
    folders += [str(Path(file).parent) + "/" for file in [*files, *reports]]
    for _ in range(choose.randint(1, 3)):
        folder = "".join(choose.choice(folders) for _ in range(choose.randint(1, 2)))
        added = {}
        for file in choose.sample(sorted(files), choose.randint(1, len(files))):
            end = file.split("/")[choose.randrange(len(file.split("/"))):]
            path = folder + choose.choice([file, "/".join(end)])
            clash = any(str(p) in files for p in Path(path).parents)
            if clash:
                continue
            if not (project.root / path).exists():
                added[path] = choose.choice(["", "x\n", LONG, "\n" * 30, LONG * 2])
        project.write(added)
        assert project.run(*limits)[0] in (1, 2), sorted(added)
        assert project.run("--max-weak-lines=0", base=False)[0] in (1, 2), sorted(added)


@pytest.mark.parametrize("form", ["json", "html"])
def test_very_deep_paths_are_not_searched(project, monkeypatch, form):
    """pathlib needs time that grows with the square of the depth. So it never gets such a path."""
    asked = []
    for module in (cli, diff, inputs, locate, paths):
        real = paths.on_disk
        monkeypatch.setattr(module, "on_disk", lambda root, path: asked.append(path) or real(root, path))
    deep = {f"/{'a/' * 3000}{n}.js": {1: 1} for n in range(30)}
    project.start({"a.js": LONG}, {
        "c.info": lcov(deep | {"a.js": {2: 1}}), "m.json": stryker({"a.js": [(2, "Survived")]}),
    }, "a.js")
    for base in (True, False):
        assert project.run("--max-weak-lines=0", f"--format=json,{form}", base=base)[0] == 1
    assert asked and max(map(len, asked)) < 4096
    if form == "html":
        page = (project.root.parent / "out" / "mutov.html").read_text()
        assert page.count('id="d') == 0  # No view for each of the folders.


def test_a_long_path_that_exists_is_found(project):
    name = "/".join(["folder"] * 20) + "/a.js"
    lines, mutants = results([name], name)
    project.start({name: LONG}, {"c.info": lcov(lines), "m.json": stryker(mutants)}, name)
    code, files, _ = project.run("--max-weak-lines=0")
    assert code == 1 and list(files) == [name]
