"""The mutov command. Exit codes: 0 ok, 1 a threshold failed, 2 bad input or usage."""

import io
import os
import re
import secrets
import sys
import traceback
from collections.abc import Callable, Collection, Sequence
from dataclasses import replace
from functools import cache, partial
from pathlib import Path
from typing import TextIO

from mutov import gate, options, outputs, places
from mutov.diff import changed_lines, names_in_git
from mutov.findings import findings
from mutov.inputs import Reader
from mutov.merge import Result, merge, names
from mutov.model import FileMutation, FileStatus, InputError, Mutant, Status
from mutov.paths import Matches, read_inside
from mutov.render import percent
from mutov.safe import safe_line, safe_lines

Say = Callable[[str], None]


def main(argv: Sequence[str] | None = None) -> int:
    for stream in (sys.stdout, sys.stderr):
        if isinstance(stream, io.TextIOWrapper):
            stream.reconfigure(errors="backslashreplace")
    try:
        return _run(options.read(argv))
    except InputError as error:
        _print(safe_lines(f"mutov: {error}"), sys.stderr)
    except (MemoryError, RecursionError):
        _print("mutov: A report is too large or too deeply nested to read.", sys.stderr)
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
    try:
        matches = reader.match(coverage, mutation)
    except InputError:
        # They can say why nothing fits.
        _print_warnings(reader.warnings)
        raise
    sources, stale = _sources(root, mutation, matches)
    warnings = reader.warnings + stale

    changed = None
    if chosen.diff_base is not None:
        changed = changed_lines(root, chosen.diff_base)
        in_git = names_in_git(root, names(matches))
        warnings += _check_places(root, names(matches), in_git)
        changed |= {
            path: changed[name] for path, name in in_git.items() if path != name and name in changed
        }
        inside = sum(1 for path in names(matches) if path in changed)
        say(f"Changed since {chosen.diff_base}: {len(changed)} files, {inside} of them in the reports")
    result = merge(
        coverage, mutation, matches, base=chosen.diff_base, changed=changed,
        is_ignored=_ignored_by(chosen.ignore, sources) if chosen.ignore else None,
    )
    if chosen.ignore:
        warnings += _not_ignorable(result, sources)
    result.warnings[:0] = warnings

    for text in _write_reports(chosen, result, matches, sources):
        _print(text, sys.stdout, end="")
    _summarise(result, matches, bool(chosen.ignore), say)
    failed = gate.failures(result.totals, chosen.limits)
    for problem in failed:
        _print(f"mutov: Threshold failed. {problem}", sys.stderr)
    return 1 if failed else 0


def _say(text: str, to_errors: bool) -> None:
    _print(safe_line(text), sys.stderr if to_errors else sys.stdout)


def _print(text: str, stream: TextIO, end: str = "\n") -> None:
    try:
        print(text, file=stream, end=end, flush=True)
    except BrokenPipeError:
        # The reader, such as head, has seen enough. The exit code must still be right.
        os.dup2(os.open(os.devnull, os.O_WRONLY), stream.fileno())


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


def _check_places(
    root: Path, paths: Collection[str], in_git: Collection[str]
) -> list[str]:
    """A path that git does not know would look like a file without changes."""
    lost = sorted(path for path in paths if path not in in_git)
    if not lost:
        return []
    problem = (
        f"git does not track {len(lost)} files of the reports below --root, for example "
        f"{lost[0]!r}, so their changed lines are unknown and not in the results. They are "
        "missing, ignored, in a submodule, or marked as unchanged."
    )
    if len(lost) == len(paths):
        if any((root / path).is_file() for path in lost):
            raise InputError(
                f"{problem} Run mutov without --diff-base, or set --root to the folder of the "
                "submodule."
            )
        raise InputError(f"{problem} Set --root to your project folder.")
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
) -> list[str]:
    """Returns the texts for the screen, so that all files are there before anything is printed."""
    found = findings(result, sources, with_code=chosen.with_source)
    shown = sources
    if not chosen.with_source:
        result, shown = _without_code(result), {}
    _check_folder(chosen.root, chosen.out_dir)
    on_screen = []
    for form in chosen.formats:
        text = outputs.render(form, result, matches, found, shown, chosen.with_source)
        if form in outputs.SCREEN:
            on_screen.append(text)
        else:
            _write(chosen.out_dir / outputs.FILES[form][1], text)
    return on_screen


def _without_code(result: Result) -> Result:
    """For --no-source. The code is taken out here, so that no output format can show it."""
    return replace(result, files=[
        replace(file, source=None, mutants=[
            replace(mutant, replacement=None, description=None) for mutant in file.mutants
        ])
        for file in result.files
    ])


def _check_folder(root: Path, folder: Path) -> None:
    """Security: a repository can contain a link in place of the output folder."""
    try:
        is_in_project = folder.absolute().is_relative_to(root.absolute())
        leaves = is_in_project and not folder.resolve().is_relative_to(root.resolve())
    except (OSError, RuntimeError) as error:
        raise InputError(f"Cannot write to {str(folder)!r}: {error}") from error
    if leaves:
        raise InputError(
            f"{str(folder)!r} is a link to a folder outside --root. Use --out-dir to name the "
            "real folder."
        )


def _write(file: Path, text: str) -> None:
    # Security: a new file takes the place of a link, instead of writing to where it points.
    new = file.with_name(f".{file.name}-{secrets.token_hex(8)}")
    try:
        file.parent.mkdir(parents=True, exist_ok=True)
        try:
            with new.open("x", encoding="utf-8", errors="replace", newline="\n") as stream:
                stream.write(text)
            new.replace(file)
        finally:
            new.unlink(missing_ok=True)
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
    if result.changed is not None:
        say(
            f"Not in these results: {result.missed_on_unchanged} missed changes that reach into "
            "changed lines but start on an unchanged line."
        )
    _print_warnings(result.warnings)


def _print_warnings(warnings: Sequence[str]) -> None:
    for warning in warnings:
        _print(safe_line(f"warning: {warning}"), sys.stderr)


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
