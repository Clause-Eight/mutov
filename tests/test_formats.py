"""Parsing details and hostile input. Totals of real reports are in test_real_reports.py."""

import json
import socket

import pytest

from conftest import lcov, stryker
from mutov.formats import COVERAGE, MUTATION, choose, detect
from mutov.model import InputError, Status
from mutov.parsers import clover, cobertura, jacoco, mutmut, pit
from mutov.parsers.xml import events

COBERTURA = """<?xml version="1.0"?>
<!DOCTYPE coverage SYSTEM "http://cobertura.sourceforge.net/xml/coverage-04.dtd">
<coverage line-rate="1"><sources>{sources}</sources><packages><package><classes>{classes}
</classes></package></packages></coverage>"""


def class_(path, *lines, methods=()):
    def rows(numbers):
        return "".join(f'<line number="{n}" hits="{h}"/>' for n, h in numbers)

    return (
        f'<class filename="{path}"><methods><method><lines>{rows(methods)}</lines></method>'
        f"</methods><lines>{rows(lines)}</lines></class>"
    )


def cobertura_xml(*classes, sources=()):
    return COBERTURA.format(
        sources="".join(f"<source>{s}</source>" for s in sources), classes="".join(classes)
    )


BOMB = """<?xml version="1.0"?><!DOCTYPE coverage [<!ENTITY a "aaaa"><!ENTITY b "&a;&a;">]>
<coverage line-rate="1"><packages/><x>&b;</x></coverage>"""
EXTERNAL = """<?xml version="1.0"?><!DOCTYPE coverage [<!ENTITY a SYSTEM "file:///etc/passwd">]>
<coverage line-rate="1"><packages/><x>&a;</x></coverage>"""
PARAMETER = """<?xml version="1.0"?><!DOCTYPE c [<!ENTITY % a SYSTEM "http://127.0.0.1/a"> %a;]>
<coverage line-rate="1"/>"""


@pytest.mark.parametrize("text", [BOMB, EXTERNAL, PARAMETER])
def test_entity_declarations_are_refused(run, text):
    result = run(text, stryker({"a": []}))
    assert result.code == 2 and "declares entities" in result.err


def test_a_plain_doctype_is_read_and_nothing_is_fetched(monkeypatch):
    monkeypatch.setattr(socket, "socket", None)
    report = cobertura.parse(cobertura_xml(class_("a.js", (1, 2))))
    assert report.files["a.js"].lines == {1: 2}


@pytest.mark.parametrize("text", [
    "<coverage", "<coverage line-rate='1'><a></coverage>", "<coverage line-rate='1'>",
    "<coverage>" * 5000, "<?xml version='1.0' encoding='nonsense'?><coverage/>", "<coverage/>",
    cobertura_xml("<class/>"),
    cobertura_xml('<class filename="a"><lines><line number="0" hits="1"/></lines></class>'),
    cobertura_xml('<class filename="a"><lines><line number="1"/></lines></class>'),
    cobertura_xml(class_("a", (10**30, 1))),
    cobertura_xml('<class filename="a"><lines><line number="1" hits="1" '
                  'condition-coverage="1% (1/999999999)"/></lines></class>'),
    '<report name="x"><package name="p"><sourcefile name="A"><line nr="1" ci="1" cb="99999999" mb="1"/>'
    "</sourcefile></package></report>",
    '<report name="x"><package name="p"><sourcefile name="A"><line nr="x" ci="1"/></sourcefile></package></report>',
    '<coverage><project name="x"><file><line/></file></project></coverage>',
    '<coverage><project name="x"><file name="a"><line num="1" count="-1"/></file></project></coverage>',
])
def test_broken_xml_coverage_is_an_error_without_a_traceback(run, text):
    result = run(text, stryker({"a": []}))
    assert result.code == 2 and result.err.startswith("mutov: ") and "Traceback" not in result.err


@pytest.mark.parametrize("text", [
    "<mutations><mutation status='KILLED'/></mutations>",
    "<mutations>" + "<a>" * 100_000, "<!DOCTYPE html><html><body>nothing</body></html>",
    "<html><mutation-test-report-app></mutation-test-report-app></html>",
    '<html><mutation-test-report-app></mutation-test-report-app><script>x.report = {"files": ',
    '{"files": {"a": {"mutants": ' + "[" * 200_000,
    '{"files": {"a": {"mutants": [{"id": 1, "mutatorName": "x", "status": "Killed", "location": '
    '{"start": {"line": 99999999999, "column": 1}, "end": {"line": 1, "column": 1}}}]}}}',
])
def test_broken_mutation_report_is_an_error_without_a_traceback(run, text):
    result = run(lcov({"a": {1: 1}}), text)
    assert result.code == 2 and result.err.startswith("mutov: ") and "Traceback" not in result.err


def test_xml_can_have_another_encoding():
    text = '<?xml version="1.0" encoding="ISO-8859-1"?><a b="é"/>'
    assert next(events(text.encode("latin-1"))).attributes == {"b": "é"}


def test_cobertura_counts_a_line_once():
    report = cobertura.parse(cobertura_xml(
        class_("a", (1, 4), (2, 0), methods=[(1, 123), (9, 1)]), class_("a", (2, 3), (3, 0)),
        class_("b", methods=[(5, 1)]),
    ))
    assert report.files["a"].lines == {1: 4, 2: 3, 3: 0}
    assert report.files["b"].lines == {5: 1}


def test_cobertura_folders(run, tmp_path):
    root = tmp_path / "root"
    (root / "one").mkdir(parents=True)
    (root / "two").mkdir()
    (root / "one" / "a.js").write_text("")
    (root / "two" / "b.js").write_text("")
    text = cobertura_xml(
        class_("a.js", (1, 1)), class_("b.js", (1, 1)), sources=[f"{root}/one", "/app/two"]
    )
    result = run(text, stryker({"one/a.js": [], "two/b.js": []}))
    assert [file["path"] for file in result.report["files"]] == ["one/a.js", "two/b.js"]


def test_lcov_and_cobertura_give_identical_json(run):
    mutation = stryker({"src/a.js": [(1, "Survived"), (2, "Killed")]})
    one = run("SF:src/a.js\nDA:1,3\nDA:2,1\nBRDA:1,0,0,1\nBRDA:1,0,1,-\nend_of_record\n", mutation)
    line = '<line number="1" hits="3" branch="true" condition-coverage="50% (1/2)"/>'
    classes = f'<class filename="a.js"><lines>{line}<line number="2" hits="1"/></lines></class>'
    two = run(cobertura_xml(classes, sources=["src"]), mutation)
    assert one.code == two.code == 0 and one.text == two.text


def test_jacoco_modules_with_the_same_file():
    def module(name, ci):
        return (f'<group name="{name}"><package name="p"><sourcefile name="A.java">'
                f'<line nr="1" mi="1" ci="{ci}" mb="1" cb="1"/></sourcefile></package></group>')

    report = jacoco.parse(f'<report name="x">{module("one", 5)}{module("two", 0)}</report>')
    assert {path: file.lines for path, file in report.files.items()} == {
        "one/p/A.java": {1: 1}, "two/p/A.java": {1: 0},
    }


def test_phpunit_lines_are_put_back_only_if_the_totals_fit():
    def lines(statements, covered):
        return clover.parse(
            '<coverage><project name="Clover Coverage"><file name="a">'
            '<line num="1" type="method" count="3"/><line num="2" type="method" count="0"/>'
            '<line num="3" type="stmt" count="0"/>'
            f'<metrics statements="{statements}" coveredstatements="{covered}"/></file></project></coverage>'
        )

    assert lines(2, 1).files["a"].lines == {1: 3, 3: 0}
    assert lines(2, 0).files["a"].lines == {3: 0} and lines(2, 0).warnings
    assert lines(1, 0).files["a"].lines == {3: 0} and not lines(1, 0).warnings


def test_pit_statuses_and_lines_without_a_number():
    def mutation(status, line=3):
        return (f"<mutation status='{status}'><sourceFile>A.java</sourceFile><mutatedClass>A$B</mutatedClass>"
                f"<lineNumber>{line}</lineNumber><mutator>o.p.MathMutator</mutator></mutation>")

    names = ["KILLED", "TIMED_OUT", "MEMORY_ERROR", "RUN_ERROR", "NON_VIABLE", "NOT_STARTED"]
    mutants = pit.parse(f"<mutations>{''.join(map(mutation, names))}{mutation('SURVIVED', 0)}</mutations>")
    found = mutants.files["A.java"].mutants
    assert [m.status for m in found] == [
        Status.KILLED, Status.TIMEOUT, Status.TIMEOUT, Status.RUNTIME_ERROR, Status.COMPILE_ERROR,
        Status.PENDING, Status.SURVIVED,
    ]
    assert found[0].mutator == "MathMutator" and found[-1].start_line == 0


def test_stryker_html_with_escaped_tags(run):
    document = json.loads(stryker({"a.js": [(1, "Survived")]}))
    document["files"]["a.js"]["source"] = "x = '</script>';"
    script = json.dumps(document).replace("<", '<"+"')
    page = f"<!DOCTYPE html><html><mutation-test-report-app/><script>app.report = {script};\nmore();</script></html>"
    result = run(lcov({"a.js": {1: 1}}), page)
    assert result.code == 0 and result.report == run(lcov({"a.js": {1: 1}}), json.dumps(document)).report


@pytest.mark.parametrize("coverage, mutation, words", [
    (stryker({"a": [(1, "Killed")]}), stryker({"a": []}), "use it with --mutation"),
    (lcov({"a": {1: 1}}), lcov({"a": {1: 1}}), "use it with --coverage"),
    ("mode: set\na.go:1.1,2.2 1 1\n", "", "gcov2lcov"),
    ('{"/a.js": {"statementMap": {}}}', "", "lcov reporter"),
    ("SQLite format 3\0", "", "coverage lcov"),
    (lcov({"a": {1: 1}}), "", "Did the mutation run fail?"),
    (lcov({"a": {1: 1}}), '{"stats": {}, "escaped": []}', "infection.json5"),
    (lcov({"a": {1: 1}}), '<testsuites><testsuite name="mutmut"/></testsuites>', "mutmut 3"),
    ("<!DOCTYPE html><html></html>", "", "HTML page"),
])
def test_the_wrong_file_gets_a_hint(run, coverage, mutation, words):
    result = run(coverage, mutation)
    assert result.code == 2 and words in result.err


def test_a_missing_file_and_a_folder(run, tmp_path):
    assert "no such file" in run(lcov({"a": {1: 1}}), stryker({"a": []}), "--mutation", "nowhere").err
    assert "is a folder" in run(lcov({"a": {1: 1}}), stryker({}), "--coverage", str(tmp_path)).err
    assert "without mutmut 3" in run(lcov({"a": {1: 1}}), stryker({}), "--mutation", str(tmp_path)).err


def test_binary_input(run):
    assert run(lcov({"a": {1: 1}}), stryker({}), "--coverage", "/usr/bin/true").code == 2
    assert detect(b"\x00\x01") is None


def test_format_can_be_forced():
    assert choose("coverage", b"DA:1,1", "lcov", COVERAGE)[0] == "lcov"
    with pytest.raises(InputError, match="folder"):
        choose("mutation", b"{}", "mutmut", MUTATION)


def test_mutmut_folder_with_bad_content(tmp_path):
    def parse():
        return mutmut.parse(tmp_path, lambda name: (tmp_path / name).read_text(), lambda _: None)

    meta, copy = tmp_path / "a.py.meta", tmp_path / "a.py"
    copy.write_text("(" * 10_000)
    for text in ("", "[]", "{}", '{"exit_code_by_key": 1}', '{"exit_code_by_key": {"a": "x"}}'):
        meta.write_text(text)
        with pytest.raises(InputError):
            parse()
    meta.write_text(json.dumps({
        "exit_code_by_key": {"a.x_f__mutmut_1": 0, "odd": -6},
        "source_span_by_key": {"a.x_f__mutmut_1": [3, 1, 2, 9], "odd": "x"},
    }))
    mutants = parse().files["a.py"].mutants
    assert [(m.status, m.start_line) for m in mutants] == [
        (Status.SURVIVED, 0), (Status.RUNTIME_ERROR, 0)
    ]


def test_a_status_that_is_not_known(run):
    result = run(
        lcov({"a": {1: 1}}), stryker({"a": [(1, "Killed"), (1, "New"), (1, "New"), (1, "x" * 99)]})
    )
    assert result.report["totals"]["mutation_score"] == 1
    assert "3 mutants have a status that mutov does not know" in result.err
    assert "'New' (2)" in result.err and "x" * 41 not in result.err
    text = "<mutations><mutation status='ODD'/><mutation status='ODD'/></mutations>"
    assert "'ODD' (2)" in pit.parse(text).warnings[0]


def test_a_small_report_of_coverage_py_is_not_one_of_stryker():
    data = b'{"meta": {"format": 3}, "files": {"a.py": {"executed_lines": [1]}}, "totals": {}}'
    assert detect(data) is None
    with pytest.raises(InputError, match="coverage lcov"):
        choose("coverage", data, None, COVERAGE)
