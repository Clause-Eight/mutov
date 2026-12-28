import json
from types import SimpleNamespace

import pytest

from mutov.cli import main


def lcov(files):
    """files: {path: {line: hits}}"""
    out = []
    for path, lines in files.items():
        out.append(f"SF:{path}")
        out += [f"DA:{line},{hits}" for line, hits in lines.items()]
        out.append("end_of_record")
    return "\n".join(out) + "\n"


def stryker(files):
    """files: {path: [(line, status), ...]}"""
    return json.dumps(
        {
            "schemaVersion": "2",
            "files": {
                path: {
                    "language": "js",
                    "source": "",
                    "mutants": [
                        {
                            "id": str(number),
                            "mutatorName": "Any",
                            "location": {
                                "start": {"line": line, "column": 1},
                                "end": {"line": line, "column": 2},
                            },
                            "status": status,
                        }
                        for number, (line, status) in enumerate(mutants)
                    ],
                }
                for path, mutants in files.items()
            },
        }
    )


@pytest.fixture
def run(tmp_path, capsys):
    """Runs mutov on report texts and returns exit code, printed text and the JSON report."""

    def go(coverage, mutation, *extra):
        (tmp_path / "c.lcov").write_text(coverage)
        (tmp_path / "m.json").write_text(mutation)
        root = tmp_path / "root"
        root.mkdir(exist_ok=True)
        out = tmp_path / "out"
        code = main(
            ["--coverage", str(tmp_path / "c.lcov"), "--mutation", str(tmp_path / "m.json"),
             "--root", str(root), "--out-dir", str(out), *extra]
        )
        printed = capsys.readouterr()
        report = out / "mutov.json"
        return SimpleNamespace(
            code=code,
            out=printed.out,
            err=printed.err,
            text=report.read_text() if report.exists() else None,
            html=(out / "mutov.html").read_text() if (out / "mutov.html").exists() else None,
            md=(out / "mutov.md").read_text() if (out / "mutov.md").exists() else None,
            report=json.loads(report.read_text()) if report.exists() else None,
        )

    return go
