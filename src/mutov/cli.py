"""The mutov command. Exit codes: 0 ok, 1 a threshold failed, 2 bad input or usage."""

import io
import os
import re
import secrets
import sys
import traceback
from collections import Counter
from collections.abc import Callable, Collection, Iterable, Mapping, Sequence
from dataclasses import replace
from functools import cache, partial
from pathlib import Path, PurePosixPath
from typing import TextIO

from mutov import gate, options, outputs, places
from mutov.diff import (
    added_files, changed_lines, changed_submodules, folder_in_git, hidden_changes, names_in_git, names_of_changed,
)
from mutov.evidence import can_have_lines, normal
from mutov.findings import findings
from mutov.inputs import NO_MUTANTS, Reader
from mutov.kinds import CODE, is_test, kind_of, said
from mutov.merge import Result, merge, names
from mutov.model import FileCoverage, FileMutation, FileStatus, InputError, Mutant, Status
from mutov.paths import Matches, is_too_long, on_disk, read_inside
from mutov.render import percent
from mutov.safe import safe_line, safe_lines
from mutov.times import edited_after
from mutov.words import count

Say = Callable[[str], None]
SHOWN = 3
RUN_AGAIN = "Run your tests and the mutation tool again."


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

    base = chosen.diff_base
    lines = changed_lines(root, base) if base is not None else None
    added = added_files(root, base) if base is not None else set()
    touched = {*lines, *names_of_changed(root, base)} if lines is not None and base else None
    deleted = {path for path in touched or () if not os.path.lexists(on_disk(root, path))}
    reader = Reader(root, chosen.path_map, added, deleted)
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
    sources, old = _sources(root, coverage, mutation, matches)
    known = {path for path in names(matches) if path not in reader.unclear}
    gone = sorted({*(known & deleted), *reader.lost_among(deleted)})
    warnings = [*chosen.warnings, *reader.warnings]
    if old:
        warnings.append(
            f"The reports are out of date: the source code of {_some(old)} is not the one that the "
            f"tools saw. {RUN_AGAIN}"
        )
    if gone:
        warnings.append(
            f"The reports are out of date: they have {_some(gone)}, which the change deletes or "
            f"renames. {RUN_AGAIN}"
        )

    changed = None
    in_git: dict[str, str] = {}
    inside: list[str] = []
    if chosen.limits.any:
        reader.refuse_unclear(touched)
        if touched is not None:
            reader.refuse_lost(touched - deleted, known)
            reader.refuse_taken(touched - deleted)
    elif touched is not None:
        warnings += reader.taken(touched - deleted)
    if lines is not None:
        changed = lines
        in_git = names_in_git(root, known)
        warnings += _check_places(root, known - deleted - reader.explained_by(deleted), in_git)
        changed |= {
            path: changed[name] for path, name in in_git.items() if path != name and name in changed
        }
        inside = sorted(path for path in names(matches) if path in changed)
        say(
            f"Changed since {chosen.diff_base}: {count(len(changed), 'file', 'files')}, {len(inside)} of them in the "
            "reports"
        )
    result = merge(
        coverage, mutation, matches, base=chosen.diff_base, changed=changed,
        is_ignored=_ignored_by(chosen.ignore, sources) if chosen.ignore else None,
    )
    if chosen.ignore:
        warnings += _not_ignorable(result, sources)
    warnings += _without_hits(reader)
    if changed is not None:
        warnings += _warn_about_unreported(changed, names(matches))
        warnings += _warn_about_untried(result, {
            path: mutation[mutated].mutants for path, (_, mutated) in names(matches).items() if mutated
        })
    limits = chosen.limits
    failed = _empty_reports(reader, mutation) if limits.any else []
    if limits.any and _has_no_hits(reader):
        failed += _without_hits(reader)
    if limits.any:
        problems, notes = _without_result(reader.without_result, mutation, base is not None)
        failed += problems
        warnings += notes
    if limits.any and (
        counting := [path for path in old if changed is None or path in changed] + gone
    ):
        failed.append(f"The reports are out of date for {_some(counting)}. {RUN_AGAIN}")
    warnings += _edited(root, {
        path: time for path, both in names(matches).items()
        if (changed is None or path in changed) and path not in old
        and (time := reader.written(*both)) is not None
    })
    if changed is not None and not gate.has_measured_lines(result):
        base = base or ""
        # Someone who mutates only changed files gets an empty report from a branch without code.
        is_empty = not any(file.mutants for file in mutation.values())
        unknown = known - in_git.keys()
        code = [repr(path) for path in sorted(touched or ()) if kind_of(path) is None]
        if is_empty and limits.any:
            code += [f"{path!r} (a submodule)" for path in sorted(changed_submodules(root, base))]
        passes = (
            not failed or is_empty and not code and failed == _empty_reports(reader, mutation)
        ) and not reader.empty_coverage and not _has_no_hits(reader) and not (unknown and hidden_changes(root, base, unknown))
        if is_empty and code and failed:
            failed.append(
                f"The mutation report can only be empty if no code changed, "
                f"but these files can be code: {_listed(code)}."
            )
        skipped = limits.any and passes
        if inside := [path for path in inside if path not in old]:
            warnings.append(
                f"Files in the reports changed, but not on a measured line: {_some(inside)}. "
                + ("The thresholds were not applied. " if skipped else "")
                + "This is normal for comments and declarations. Otherwise the reports are old: "
                "run your tests and the mutation tool again."
            )
        elif skipped:
            warnings.append(
                "No changed line is in the reports, so the thresholds were not applied."
            )
        if skipped:
            limits, failed = gate.Limits(), []
            if is_empty:
                warnings[-1] += " The mutation report held no mutants."
                if touched:
                    warnings[-1] += f" Only {said(touched)} changed."
    failed += gate.failures(result.totals, limits)
    raising = reader.raising()
    if raising and not failed and gate.depends_on(result, limits, raising):
        raise InputError(
            "The percentages are reached only with a file that the branch adds, and the reports can "
            f"mean another file. {raising[min(raising)]}"
        )
    matches.only_pending = sum(
        1 for path in matches.pairs if (mutants := mutation[path].mutants)
        and all(mutant.status is Status.PENDING for mutant in mutants)
    )
    result.warnings[:0] = warnings

    for text in _write_reports(chosen, result, matches, sources):
        _print(text, sys.stdout, end="")
    _summarise(result, matches, bool(chosen.ignore), say)
    for problem in failed:
        _print(f"mutov: Threshold failed. {problem}", sys.stderr)
    if "html" in chosen.formats:
        say(f"Report: {_from_here(chosen.out_dir / outputs.FILES['html'][1])}")
    return 1 if failed else 0


def _from_here(path: Path) -> str:
    try:
        return os.path.relpath(path)
    except ValueError:  # Windows: on another drive.
        return str(path)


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
    root: Path,
    coverage: dict[str, FileCoverage],
    mutation: dict[str, FileMutation],
    matches: Matches,
) -> tuple[dict[str, str], list[str]]:
    """The source of each file by its path in the result, and the files that changed since the
    reports. The source in the mutation report comes first, because the mutants' lines fit it."""
    sources = {}
    old = []
    for path, (covered, mutated) in sorted(names(matches).items()):
        reported = mutation[mutated].source if mutated else None
        current = read_inside(root, path)
        source = reported or current
        if source is not None:
            sources[path] = normal(source)
        if current is None:
            continue
        measured = set(coverage[covered].lines) if covered else set()
        if mutated:
            measured |= {m.start_line for m in mutation[mutated].mutants if m.start_line}
        if not can_have_lines(path, measured, current) or mutated and not all(
            fits(current) for fits in mutation[mutated].fits
        ):
            old.append(path)
    return sources, old


def _edited(root: Path, written: Mapping[str, float]) -> list[str]:
    if not (files := edited_after(root, written)):
        return []
    return [
        f"{count(len(files), 'file was', 'files were')} modified after the reports were written: "
        f"{_some(files)}. These reports hold no source code, so mutov cannot tell whether they still "
        f"fit. {RUN_AGAIN} If only git wrote the code again, for example in a rebase, they still do."
    ]


def _some(files: Sequence[str]) -> str:
    return _listed([repr(file) for file in files])


def _listed(names: Sequence[str]) -> str:
    more = f" and {len(names) - SHOWN} more" if len(names) > SHOWN else ""
    return ", ".join(names[:SHOWN]) + more


def _warn_about_unreported(changed: Mapping[str, set[int]], reported: Collection[str]) -> list[str]:
    """The reports can lack a file that they should have, such as one without any test."""
    kinds = _kinds(reported) - {""} | CODE
    lost = sorted(
        path for path, lines in changed.items()
        if lines and path not in reported and PurePosixPath(path).suffix.lower() in kinds
        and not is_test(path)
    )
    if not lost:
        return []
    return [
        count(
            len(lost), "changed file looks like source code but is in neither report",
            "changed files look like source code but are in neither report",
        )
        + f": {_some(lost)}. The reports may be incomplete."
    ]


def _warn_about_untried(result: Result, mutants: Mapping[str, Sequence[Mutant]]) -> list[str]:
    """Nothing is weak where nothing was tried. No failure, as teams leave out files on purpose, and
    some files have nothing to change. mutants: all of each file that the mutation reports have."""
    untried = [
        file.path for file in result.files if file.counts.covered_lines
        and (file.path not in mutants or mutants[file.path])
        and not any(mutant.status.counts for mutant in mutants.get(file.path, ()))
    ]
    if not untried:
        return []
    return [
        count(len(untried), "changed file is", "changed files are")
        + f" without a mutation result: {_some(untried)}. The tests run the changed lines, but nothing "
        "shows whether they would notice a mistake. If the code should be mutated, check the "
        "settings and the log of the mutation tool."
    ]


def _has_no_hits(reader: Reader) -> bool:
    return bool(reader.unhit_coverage) and not reader.has_hits


def _without_hits(reader: Reader) -> list[str]:
    return [
        f"The coverage report {str(path)!r} has no line that a test ran. Did the tests run?"
        for path in reader.unhit_coverage
    ]


def _kinds(paths: Iterable[str]) -> set[str]:
    return {PurePosixPath(path).suffix.lower() for path in paths}


def _empty_reports(reader: Reader, mutation: dict[str, FileMutation]) -> list[str]:
    """Nothing is weak in a report without content, so a limit would pass by mistake."""
    problems = [
        f"The coverage report {str(path)!r} has no measured lines. Did the tests run, and does the "
        "coverage tool know the source folder?"
        for path in reader.empty_coverage
    ]
    if not any(file.mutants for file in mutation.values()):
        problems += [
            f"The mutation report {str(path)!r} has no mutants. {NO_MUTANTS}"
            for path in reader.empty_mutation
        ]
    return problems


def _without_result(
    reports: Mapping[Path, Counter[Status]], mutation: dict[str, FileMutation], has_base: bool
) -> tuple[list[str], list[str]]:
    """Problems and warnings. Nothing is weak either if no mutant ran to its end. Ignored is set on
    purpose, so it is no problem beside results, or in a small change."""
    has_result = any(m.status.counts for file in mutation.values() for m in file.mutants)
    problems, warnings = [], []
    for path, statuses in reports.items():
        said = ", ".join(f"{number} {status.value}" for status, number in statuses.most_common())
        if len(statuses) == 1:
            total, status = sum(statuses.values()), next(iter(statuses)).value
            said = f"{'its only mutant' if total == 1 else f'all {total} mutants'} ended with {status}"
        text = f"No mutant in the mutation report {str(path)!r} has a result that counts: {said}."
        if statuses.keys() != {Status.IGNORED}:
            problems.append(f"{text} Look at the log of the mutation tool.")
        elif has_base:
            warnings.append(text)
        elif not has_result:
            problems.append(text)
    return problems, warnings


def _check_places(
    root: Path, paths: Collection[str], in_git: Collection[str]
) -> list[str]:
    """A path that git does not know would look like a file without changes."""
    lost = sorted(path for path in paths if path not in in_git)
    if not lost:
        return []
    problem = (
        f"git does not track {count(len(lost), 'file', 'files')} of the reports below --root, for "
        f"example {lost[0]!r}, so changed lines there are unknown and not in the results. Such files "
        "are missing, ignored, in a submodule, or marked as unchanged."
    )
    if len(lost) == len(paths):
        if any(not is_too_long(path) and on_disk(root, path).is_file() for path in lost):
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
        f"--ignore had no effect on {count(len(lost), 'file', 'files')}, because the source was not found, for "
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
    from_top = any(form in outputs.FROM_TOP for form in chosen.formats)
    folder = folder_in_git(chosen.root) if from_top else ""
    here = _from_here(chosen.root)
    on_screen = []
    for form in chosen.formats:
        text = outputs.render(
            form, result, matches, found, shown, chosen.with_source, folder,
            "" if here == "." else here.replace(os.sep, "/") + "/",
        )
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
        # Not Path.absolute(), which keeps "..".
        is_in_project = Path(os.path.abspath(folder)).is_relative_to(os.path.abspath(root))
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
    pending = f"{matches.only_pending} of them with only Pending mutants, " if matches.only_pending else ""
    say(
        f"Files: {len(matches.pairs)} matched, {pending}{len(matches.coverage_only)} only in coverage, "
        f"{len(matches.mutation_only)} only in mutation"
    )
    say(f"Line coverage:          {percent(totals.line_coverage)}")
    say(f"Mutation score:         {percent(totals.mutation_score)}")
    say(f"Covered mutation score: {percent(totals.covered_mutation_score)}")
    if totals.timeouts:
        say(f"Timeouts: {totals.timeouts}, counted as detected")
    say(
        f"Lines: {totals.verified} verified, {totals.weak} weak, "
        f"{totals.unjudged} unjudged, {totals.uncovered} uncovered"
    )
    if totals.unmeasured_lines:
        say(
            f"Lines without coverage data: {totals.unmeasured_lines} with missed changes "
            f"({count(totals.unmeasured_survivors, 'change', 'changes')} in total)"
        )
    if has_ignore:
        say(f"Undetected mutants left out by --ignore: {totals.ignored_mutants}")
    if result.changed is not None:
        say(
            "Not in these results: " + count(
                result.missed_on_unchanged,
                "missed change that reaches into changed lines but starts on an unchanged line.",
                "missed changes that reach into changed lines but start on an unchanged line.",
            )
        )
    _print_warnings(result.warnings)


def _print_warnings(warnings: Sequence[str]) -> None:
    for warning in warnings:
        _print(safe_line(f"warning: {warning}"), sys.stderr)
