"""Findings: the surviving mutants on lines that the tests run.

Order: the lines with most missed changes come first, then path and line. There is no score.
"""

import hashlib
from collections import Counter
from dataclasses import dataclass

from mutov.merge import MergedFile, Result
from mutov.model import Mutant, Status
from mutov.render.change import Change, describe, in_words


@dataclass(frozen=True)
class Finding:
    path: str
    line: int
    end_line: int
    mutator: str
    sentence: str
    """What the tests did not notice, in plain words."""
    description: str
    """The mutation tool's own text, or an empty string."""
    id: str
    """Stays the same when other lines of the file move."""


def findings(
    result: Result, sources: dict[str, str], *, with_code: bool = True
) -> list[Finding]:
    """One finding for each surviving mutant on a covered line.

    sources: the text of each file, by its path in the result. A path may be missing.
    with_code: False keeps code out of the sentences and descriptions.
    """
    found = [
        finding for file in result.files
        for finding in _in_file(file, sources.get(file.path, ""), with_code)
    ]
    missed = Counter((finding.path, finding.line) for finding in found)
    # The sort is stable, so the mutants of one line keep the order of the result.
    return sorted(found, key=lambda f: (-missed[f.path, f.line], f.path, f.line))


def _in_file(file: MergedFile, source: str, with_code: bool) -> list[Finding]:
    covered = {line.number for line in file.lines if line.hits}
    text = source.split("\n") if source else []
    seen: Counter[str] = Counter()
    found = []
    for mutant in file.mutants:
        if mutant.status is not Status.SURVIVED or mutant.start_line not in covered:
            continue
        fingerprint = _fingerprint(file.path, mutant, text)
        seen[fingerprint] += 1
        found.append(
            Finding(
                path=file.path,
                line=mutant.start_line,
                end_line=mutant.end_line,
                mutator=mutant.mutator,
                sentence=_sentence(mutant, text, with_code),
                description=(mutant.description or "") if with_code else "",
                id=_number(fingerprint, seen[fingerprint]),
            )
        )
    return found


def _fingerprint(path: str, mutant: Mutant, text: list[str]) -> str:
    """Leaves out the line number, so that code added above does not make a finding new."""
    line = text[mutant.start_line - 1] if mutant.start_line <= len(text) else ""
    change = mutant.replacement if mutant.replacement is not None else mutant.description
    parts = (path, " ".join(line.split()), mutant.mutator, change or "")
    return hashlib.sha256("\0".join(parts).encode("utf-8", "replace")).hexdigest()[:32]


def _number(fingerprint: str, occurrence: int) -> str:
    """The same change on two equal lines is two findings, and an id must be unique."""
    if occurrence == 1:
        return fingerprint
    return hashlib.sha256(f"{fingerprint}\0{occurrence}".encode()).hexdigest()[:32]


def _sentence(mutant: Mutant, text: list[str], with_code: bool) -> str:
    change = describe(mutant, text) if with_code else None
    if change is not None:
        return f"Tests still pass {_shown(change)}"
    if with_code and mutant.description:
        return f"Tests still pass {in_words(mutant.description)}"
    return f"Tests still pass with this change: {' '.join(mutant.mutator.split())}"


def _shown(change: Change) -> str:
    if change.unknown_part:
        return f"without {change.unknown_part}"
    before = _code(change, "del")
    after = _code(change, "ins")
    if change.is_removal:
        return f"without `{before}`"
    return f"with `{after}` instead of `{before}`" if before else f"with `{after}`"


def _code(change: Change, kind: str) -> str:
    return " ".join("".join(code for k, code in change.parts if k in ("same", kind)).split())
