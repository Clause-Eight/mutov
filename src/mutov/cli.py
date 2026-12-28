"""The mutov command. Exit codes: 0 ok, 1 a threshold failed, 2 bad input or usage."""

import io
import os
import re
import sys
import traceback
from collections.abc import Callable, Collection, Sequence
from dataclasses import replace
from functools import cache, partial
from pathlib import Path

from mutov import gate, options, outputs, places
from mutov.diff import changed_lines
from mutov.findings import findings
from mutov.inputs import Reader
from mutov.locate import Locator
from mutov.merge import Result, merge, names
from mutov.model import FileMutation, FileStatus, InputError, Mutant, Status
from mutov.paths import Matches, match, read_inside
from mutov.render import percent

Say = Callable[[str], None]


def main(argv: Sequence[str] | None = None) -> int:
    for stream in (sys.stdout, sys.stderr):
        if isinstance(stream, io.TextIOWrapper):
            stream.reconfigure(errors="backslashreplace")
    try:
        return _run(options.read(argv))
    except InputError as error:
        print(f"mutov: {_printable(str(error))}", file=sys.stderr)
    except (MemoryError, RecursionError):
        print("mutov: A report is too large or too deeply nested to read.", file=sys.stderr)
    except BrokenPipeError:
        # The reader of the output, such as head, has seen enough.
        os.dup2(os.open(os.devnull, os.O_WRONLY), sys.stdout.fileno())
        return 0
    except Exception:
        # Python would exit with 1, which means here that a threshold failed.
        traceback.print_exc()
        print(
            "mutov: This is a bug in mutov. Please report it with the text above: "
            "https://github.com/Clause-Eight/mutov/issues",
            file=sys.stderr,
        )
    return 2


def _run(chosen: options.Options) -> int:
    root = chosen.root
    if not root.is_dir():
        raise InputError(f"--root {str(root)!r} is not a folder.")
    # Rows for other programs go to standard output, and must not have a summary between them.
    is_for_programs = any(form in outputs.SCREEN for form in chosen.formats)
    say = partial(_say, to_errors=is_for_programs)
    if chosen.config_file:
        say(f"Settings: {chosen.config_file}")

    reader = Reader(root, chosen.path_map)
    coverage = reader.coverage(
        _reports("coverage", chosen.coverage, root, say), chosen.coverage_format
    )
    mutation = reader.mutation(
        _reports("mutation", chosen.mutation, root, say), chosen.mutation_format
    )
    matches = match(coverage, mutation)
    sources, stale = _sources(root, mutation, matches)
    warnings = reader.warnings + stale

    changed = None
    if chosen.diff_base is not None:
        changed = changed_lines(root, chosen.diff_base)
        warnings += _check_places(root, names(matches))
        inside = sum(1 for path in names(matches) if path in changed)
        say(f"Changed since {chosen.diff_base}: {len(changed)} files, {inside} of them in the reports")
    result = merge(
        coverage, mutation, matches, base=chosen.diff_base, changed=changed,
        is_ignored=_ignored_by(chosen.ignore, sources) if chosen.ignore else None,
    )
    if chosen.ignore:
        warnings += _not_ignorable(result, sources)
    result.warnings[:0] = warnings

    _write_reports(chosen, result, matches, sources)
    _summarise(result, matches, bool(chosen.ignore), say)
    failed = gate.failures(result.totals, chosen.limits)
    for problem in failed:
        print(f"mutov: Threshold failed. {problem}", file=sys.stderr)
    return 1 if failed else 0


def _say(text: str, to_errors: bool) -> None:
    print(_printable(text), file=sys.stderr if to_errors else sys.stdout)


def _reports(kind: str, given: Sequence[Path], root: Path, say: Say) -> Sequence[Path]:
    if given:
        return given
    place = places.find(root, kind)
    say(f"Found the {kind} report: {place}")
    return [place]


def _sources(
    root: Path, mutation: dict[str, FileMutation], matches: Matches
) -> tuple[dict[str, str], list[str]]:
    """The source of each file by its path in the result, and a warning if it has changed. The
    source in the mutation report comes first, because the mutants' lines fit it."""
    sources = {}
    changed = []
    for path, (_, mutated) in sorted(names(matches).items()):
        reported = mutation[mutated].source if mutated else None
        current = read_inside(root, path)
        source = reported or current
        if source is not None:
            sources[path] = _lines(source)
        if None not in (reported, current) and _lines(reported or "") != _lines(current or ""):
            changed.append(path)
    if not changed:
        return sources, []
    return sources, [
        f"The mutation report is stale: {len(changed)} files differ from those in --root, for "
        f"example {changed[0]!r}. Run the mutation tests again to get correct lines."
    ]


def _lines(source: str) -> str:
    return source.removeprefix("\ufeff").replace("\r\n", "\n").replace("\r", "\n")


def _check_places(root: Path, paths: Collection[str]) -> list[str]:
    """A path that git does not know would look like a file without changes."""
    known = Locator(root)
    lost = sorted(path for path in paths if not known.exists(path))
    if not lost:
        return []
    problem = (
        f"{len(lost)} files of the reports are not below --root, for example {lost[0]!r}, so "
        "their changed lines are unknown."
    )
    if len(lost) == len(paths):
        raise InputError(f"{problem} Use --root or --path-map FROM=TO to line the paths up.")
    return [problem]


def _ignored_by(
    patterns: Sequence[re.Pattern[str]], sources: dict[str, str]
) -> Callable[[str, Mutant], bool]:
    @cache
    def lines(path: str) -> list[str]:
        return sources.get(path, "").split("\n")

    @cache
    def is_match(path: str, line: int) -> bool:
        text = lines(path)
        return 1 <= line <= len(text) and any(p.search(text[line - 1]) for p in patterns)

    return lambda path, mutant: is_match(path, mutant.start_line)


def _not_ignorable(result: Result, sources: dict[str, str]) -> list[str]:
    lost = [f.path for f in result.files if f.path not in sources and f.counts.undetected]
    if not lost:
        return []
    return [
        f"--ignore had no effect on {len(lost)} files, because their source was not found, for "
        f"example {lost[0]!r}."
    ]


def _write_reports(
    chosen: options.Options, result: Result, matches: Matches, sources: dict[str, str]
) -> None:
    found = findings(result, sources, with_code=chosen.with_source)
    shown = sources
    if not chosen.with_source:
        result, shown = _without_code(result), {}
    for form in chosen.formats:
        text = outputs.render(form, result, matches, found, shown, chosen.with_source)
        if form in outputs.SCREEN:
            sys.stdout.write(text)
        else:
            _write(chosen.out_dir / outputs.FILES[form][1], text)


def _without_code(result: Result) -> Result:
    """For --no-source. The code is taken out here, so that no output format can show it."""
    return replace(result, files=[
        replace(file, source=None, mutants=[
            replace(mutant, replacement=None, description=None) for mutant in file.mutants
        ])
        for file in result.files
    ])


def _write(file: Path, text: str) -> None:
    try:
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_text(text, encoding="utf-8", errors="replace", newline="\n")
    except OSError as error:
        raise InputError(f"Cannot write {str(file)!r}: {error.strerror}") from error


def _summarise(result: Result, matches: Matches, has_ignore: bool, say: Say) -> None:
    totals = result.totals
    say(
        f"Files: {len(matches.pairs)} matched, {len(matches.coverage_only)} only in coverage, "
        f"{len(matches.mutation_only)} only in mutation"
    )
    say(f"Line coverage:          {percent(totals.line_coverage)}")
    say(f"Mutation score:         {percent(totals.mutation_score)}")
    say(f"Covered mutation score: {percent(totals.covered_mutation_score)}")
    say(
        f"Lines: {totals.verified} verified, {totals.weak} weak, "
        f"{totals.unjudged} unjudged, {totals.uncovered} uncovered"
    )
    if totals.unmapped_mutants:
        say(
            f"Mutants on lines that are not coverable: {totals.unmapped_mutants}, of which "
            f"{_survivors_off_the_map(result)} survived. They count in the scores, not in the findings."
        )
    if has_ignore:
        say(f"Undetected mutants left out by --ignore: {totals.ignored_mutants}")
    for warning in result.warnings:
        print(f"warning: {_printable(warning)}", file=sys.stderr)


def _survivors_off_the_map(result: Result) -> int:
    count = 0
    for file in result.files:
        if file.status is FileStatus.NO_COVERAGE_DATA:
            continue
        coverable = {line.number for line in file.lines}
        count += sum(
            1 for mutant in file.mutants
            if mutant.status is Status.SURVIVED and mutant.start_line not in coverable
        )
    return count


def _printable(text: str) -> str:
    """Security: report text must not send control codes to a terminal or a CI log."""
    return "".join(c if c.isprintable() or c == "\n" else "?" for c in text)
