"""The findings as the outputs list them."""

import hashlib
from collections import Counter
from collections.abc import Sequence
from dataclasses import replace

from mutov.findings import Finding
from mutov.merge import MergedFile, Result
from mutov.model import LineState, Mutant, Status


def listed(result: Result, found: Sequence[Finding], folder: str = "") -> list[Finding]:
    """With an entry for each weak line that has no finding: a test runs the line, but none reaches
    some change on it. The limit for weak lines counts these lines, so they must have a name.

    folder: goes in front of the paths, for readers that start at another folder. Ends with "/".
    """
    named = {(finding.path, finding.line) for finding in found}
    unreached = [
        entry for file in result.files for entry in _unreached(file) if (entry.path, entry.line) not in named
    ]
    # In the order of the findings, those on lines without coverage data stay last.
    every = [
        *(finding for finding in found if finding.has_coverage_data),
        *unreached,
        *(finding for finding in found if not finding.has_coverage_data),
    ]
    return [_moved(finding, folder) for finding in every] if folder else every


def _unreached(file: MergedFile) -> list[Finding]:
    on_line: dict[int, list[Mutant]] = {}
    for mutant in file.mutants:
        if mutant.status is Status.NO_COVERAGE:
            on_line.setdefault(mutant.start_line, []).append(mutant)
    code = (file.source or "").splitlines()
    seen: Counter[str] = Counter()
    entries = []
    for line in file.lines:
        if line.state is LineState.WEAK and line.number in on_line:
            # The code and not its number, so that lines added above do not make an entry new.
            text = " ".join(code[line.number - 1].split()) if line.number <= len(code) else ""
            text = text or str(line.number)
            seen[text] += 1
            identity = "\0".join(("unreached", file.path, text, str(seen[text])))
            entries.append(_entry(file.path, line.number, on_line[line.number], identity))
    return entries


def _entry(path: str, line: int, mutants: list[Mutant], identity: str) -> Finding:
    changes = "1 change" if len(mutants) == 1 else f"{len(mutants)} changes"
    return Finding(
        path=path,
        line=line,
        end_line=max(mutant.end_line for mutant in mutants),
        mutator=mutants[0].mutator,
        sentence=f"Tests still pass, because none of them reaches {changes} on this line",
        description="",
        id=hashlib.sha256(identity.encode("utf-8", "replace")).hexdigest()[:32],
    )


def _moved(finding: Finding, folder: str) -> Finding:
    if finding.path.startswith("/"):
        return finding
    return replace(finding, path=folder + finding.path.removeprefix("./"))
