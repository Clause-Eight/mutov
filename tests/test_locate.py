import pytest

from mutov.locate import Locator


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
    files = ["src/main/java/p/A.java", "src/main/java/p/B.java", "src/test/java/p/B.java"]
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
