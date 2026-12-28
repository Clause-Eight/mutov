import json

import pytest

from conftest import lcov, stryker
from mutov.model import InputError
from mutov.paths import Normaliser, match, read_inside


def test_container_prefix(run):
    result = run(lcov({"/app/src/a.js": {1: 1}}), stryker({"src/a.js": [(1, "Killed")]}))
    assert result.code == 0
    assert result.report["matching"] == {"matched": 1, "coverage_only": 0, "mutation_only": 0, "only_pending": 0}
    assert result.report["files"][0]["path"] == "src/a.js"
    assert "Files: 1 matched, 0 only in coverage, 0 only in mutation" in result.out


def test_ambiguous_paths_are_listed(run):
    result = run(lcov({"/x/src/a.js": {1: 1}, "/y/src/a.js": {1: 1}}), stryker({"src/a.js": []}))
    assert result.code == 2 and result.report is None
    assert "/x/src/a.js" in result.err and "/y/src/a.js" in result.err


def test_ambiguous_the_other_way():
    with pytest.raises(InputError, match="several files in the mutation report"):
        match(["src/a.js"], ["/x/src/a.js", "/y/src/a.js"])


def test_no_matching_paths(run):
    result = run(lcov({"src/a.js": {1: 1}}), stryker({"src/b.js": []}))
    assert result.code == 2 and "different projects" in result.err


def test_same_name_in_another_folder_is_another_file():
    found = match(["a/index.js", "x.js"], ["b/index.js", "x.js"])
    assert found.pairs == {"x.js": "x.js"}
    assert (found.coverage_only, found.mutation_only) == (["a/index.js"], ["b/index.js"])


def test_suffix_uses_whole_segments():
    assert match(["my-src/a.js", "z"], ["src/a.js", "z"]).pairs == {"z": "z"}


def test_longest_overlap_wins():
    found = match(["a.js", "src/a.js"], ["/app/src/a.js"])
    assert found.pairs == {"/app/src/a.js": "src/a.js"}
    assert found.coverage_only == ["a.js"]


def test_normaliser(tmp_path):
    normalise = Normaliser(tmp_path, [("/build", str(tmp_path)), ("old", "new")])
    assert normalise(f"{tmp_path}/src/a.js") == "src/a.js"
    assert normalise("src\\lib\\a.js") == "src/lib/a.js"
    assert normalise("./src/../src/a.js") == "src/a.js"
    assert normalise("/build/src/a.js") == "src/a.js"
    assert normalise("old/a.js") == "new/a.js"
    assert normalise("older/a.js") == "older/a.js"
    assert normalise(f"{tmp_path}-other/a.js") == f"{tmp_path}-other/a.js"


def test_path_map_in_the_command(run):
    result = run(
        lcov({"dist/a.js": {1: 1}}), stryker({"src/a.js": []}), "--path-map", "dist=src"
    )
    assert result.code == 0 and result.report["matching"]["matched"] == 1


def test_reads_only_inside_the_root(tmp_path):
    root = tmp_path / "root"
    root.mkdir()
    (tmp_path / "secret").write_text("secret")
    (root / "link").symlink_to(tmp_path / "secret")
    (root / "fine").write_text("fine")
    assert read_inside(root, "fine") == "fine"
    for path in ("../secret", "link", str(tmp_path / "secret"), "nul\0", "missing"):
        assert read_inside(root, path) is None


def test_stale_source_warns_but_line_endings_do_not(run, tmp_path):
    (tmp_path / "root").mkdir()
    (tmp_path / "root" / "a.js").write_bytes(b"one\r\ntwo\r\n")
    document = json.loads(stryker({"a.js": []}))
    document["files"]["a.js"]["source"] = "one\ntwo\n"
    assert "out of date" not in run(lcov({"a.js": {1: 1}}), json.dumps(document)).err
    document["files"]["a.js"]["source"] = "one\n"
    assert "out of date" in run(lcov({"a.js": {1: 1}}), json.dumps(document)).err


def test_a_report_that_leaves_out_a_folder(run, tmp_path):
    """Found with a real Infection report: its paths start below src/."""
    (tmp_path / "root" / "src").mkdir(parents=True)
    (tmp_path / "root" / "src" / "a.js").write_text("changed")
    mutation = stryker({"a.js": []}).replace('"source": ""', '"source": "old"')
    assert '"old"' in mutation
    result = run(
        lcov({"/app/src/a.js": {1: 1}}), mutation,
        "--path-map", f"/app={tmp_path / 'root'}",
    )
    assert result.report["files"][0]["path"] == "src/a.js"
    assert "out of date" in result.err
