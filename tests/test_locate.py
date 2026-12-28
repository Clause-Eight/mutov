import pytest

from mutov.locate import Locator, Meanings, Origin


@pytest.fixture
def places(tmp_path):
    def go(files, paths):
        for name in files:
            (tmp_path / name).parent.mkdir(parents=True, exist_ok=True)
            (tmp_path / name).write_text("")
        return Locator(tmp_path)(paths).found

    return go


def test_prefix_of_another_machine(places):
    files = ["src/a.js", "index.js"]
    assert places(files, ["/app/src/a.js", "/app/vendor/x/index.js", "C:/other/a.js"]) == {
        "/app/src/a.js": "src/a.js", "/app/vendor/x/index.js": "vendor/x/index.js",
    }


def test_source_folder(places):
    files = ["src/main/java/p/A.java", "src/main/java/p/B.java"]
    assert places(files, ["p/A.java", "p/B.java"]) == {
        "p/A.java": "src/main/java/p/A.java", "p/B.java": "src/main/java/p/B.java",
    }


def test_no_guess_between_modules(places):
    assert places(["one/p/A.java", "two/p/A.java"], ["p/A.java"]) == {}


def test_a_place_that_is_taken_is_not_used(places):
    found = places(["lib/index.js"], ["lib/index.js", "index.js"])
    assert found == {"lib/index.js": "lib/index.js"}


def test_installed_packages_and_hidden_folders_do_not_count(places):
    assert places(["node_modules/p/a.js", ".cache/a.js"], ["a.js"]) == {}


def test_paths_that_leave_the_root(places, tmp_path):
    (tmp_path.parent / "outside.js").write_text("")
    assert places([], ["../outside.js", "x\0y", "/" + "a/" * 3000 + "b"]) == {}


@pytest.fixture
def means(tmp_path):
    """Finds the places for a report in a folder. added, deleted: by the change."""
    def go(files, paths, report="c.info", added=(), deleted=(), modules=None):
        for name in {*files, *added}:
            (tmp_path / name).parent.mkdir(parents=True, exist_ok=True)
            (tmp_path / name).write_text("")
        meanings = Meanings(tmp_path, added, deleted)
        file = tmp_path / report
        origin = Origin(meanings.now.homes(file), meanings.now.is_from_root(file), modules or {})
        return meanings(paths, origin)

    return go


INDEX = "src/index.js"
A, C = f"packages/a/{INDEX}", f"packages/c/{INDEX}"
IN_C = "packages/c/coverage/c.info"


def test_a_new_package_is_what_its_report_is_about(means):
    manifest = "packages/c/package.json"
    assert means([A], [INDEX], IN_C).found == {INDEX: A}
    assert means([A], [INDEX], IN_C, added=[C]).unclear == {INDEX: [A, C]}
    assert means([A], [INDEX], IN_C, added=[C, manifest]).found == {INDEX: C}


def test_a_package_that_had_other_files(means):
    assert means([A, "packages/c/package.json"], [INDEX], IN_C, added=[C]).found == {INDEX: C}


def test_a_new_package_beside_a_root_with_the_same_file(means):
    manifest = "packages/c/package.json"
    assert means([INDEX], [INDEX], IN_C, added=[C, manifest]).found == {INDEX: C}


def test_a_copy_in_a_package_whose_reports_start_at_the_root(means):
    """Before, the path was right as it is."""
    path = "packages/b/x.js"
    files = [path, "packages/c/package.json"]
    copy = f"packages/c/{path}"
    assert means(files, [path], IN_C, added=[copy]).unclear == {path: [path, copy]}
    own = "packages/c/x.js"
    copy = f"packages/c/{own}"
    assert means([*files, own], [own], IN_C, added=[copy]).unclear == {own: sorted([own, copy])}


def test_a_copy_outside_of_the_package_of_the_report(means):
    """The report is about c, but its file is gone. The copy that the change adds is no answer."""
    files = ["packages/c/package.json", "lib/x/F.java"]
    modules = {"x/F.java": ("x/F.java", "")}
    found = means(files, ["x/F.java"], IN_C, added=["docs/x/F.java"], modules=modules)
    assert found.unclear == {"x/F.java": ["docs/x/F.java", "lib/x/F.java"]}


def test_a_moved_and_a_deleted_file(means):
    moved = means([], ["x/F.js"], added=["b/x/F.js"], deleted=["a/x/F.js"])
    assert moved.found == {"x/F.js": "b/x/F.js"}
    assert means(["b/x/F.js"], ["x/F.js"], deleted=["a/x/F.js"]).unclear == {
        "x/F.js": ["a/x/F.js", "b/x/F.js"]
    }


@pytest.mark.parametrize("style", ["", "/app/"])
def test_a_report_that_fits_the_root_and_a_package(means, style):
    paths = [f"{style}{INDEX}"]
    in_root = means([INDEX, A], paths, "coverage/c.info")
    assert in_root.found == {paths[0]: INDEX} and in_root.doubtful == {paths[0]: [A, INDEX]}
    assert means([INDEX, A], paths, "in/c.info").unclear == {paths[0]: [A, INDEX]}
    alone = means([INDEX, "lib/x.js"], paths, "lib/c.info")
    assert alone.unclear == {paths[0]: [A, INDEX]}


@pytest.mark.parametrize("style", ["", "/app/"])
def test_a_file_that_is_gone_or_somewhere_else(means, style):
    paths = [f"{style}{name}" for name in ("src/a.js", "src/b.js", "src/c.js")]
    places = means(["src/a.js", "x/src/b.js"], paths)
    assert places.found == {paths[0]: "src/a.js", paths[2]: "src/c.js"} and not places.doubtful
    assert places.unclear[paths[1]][-1] == "x/src/b.js"


def test_a_path_that_two_starts_could_explain(means):
    """/app/ fits one path and /app/web/ the other, so the third can be in two places."""
    paths = ["/app/api/x/a.js", "/app/web/y/b.js", "/app/web/y/c.js"]
    places = means(["api/x/a.js", "y/b.js"], paths)
    assert places.found == {paths[0]: "api/x/a.js"}
    assert places.unclear[paths[2]] == ["web/y/c.js", "y/c.js"]


def test_a_module_whose_folder_has_another_name(means):
    modules = {"p/A.java": ("p/A.java", "shop-core"), "two/p/B.java": ("p/B.java", "two")}
    places = means(["core/p/A.java", "one/p/B.java", "two/p/B.java"], modules, modules=modules)
    assert places.found == {"p/A.java": "core/p/A.java", "two/p/B.java": "two/p/B.java"}
