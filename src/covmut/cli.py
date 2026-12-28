"""The covmut command. Exit codes: 0 ok, 2 bad input or usage."""

import argparse
import sys
from collections.abc import Callable, Sequence
from pathlib import Path

from covmut.merge import Result, merge
from covmut.model import CoverageReport, FileCoverage, FileMutation, InputError, MutationReport
from covmut.parsers import lcov, stryker
from covmut.paths import Matches, Normaliser, match, read_inside
from covmut.render import html, markdown, percent
from covmut.render import json as json_report

FORMATS = ("json", "html", "md")


def main(argv: Sequence[str] | None = None) -> int:
    options = _arguments().parse_args(argv)
    try:
        _run(options)
    except InputError as error:
        print(f"covmut: {_printable(str(error))}", file=sys.stderr)
        return 2
    return 0


def _arguments() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="covmut", description="Shows which lines run in tests but aren't really checked."
    )
    parser.add_argument("--coverage", required=True, type=Path, help="LCOV report")
    parser.add_argument("--mutation", required=True, type=Path, help="Stryker JSON report")
    parser.add_argument("--root", default=Path("."), type=Path, help="project folder")
    parser.add_argument("--out-dir", default=Path("covmut-report"), type=Path)
    parser.add_argument(
        "--format", default=FORMATS, type=_formats, help="json, html and md, separated by commas"
    )
    parser.add_argument(
        "--no-source", action="store_true", help="leave source code out of the HTML"
    )
    parser.add_argument("--coverage-format", choices=["lcov"], help="default: detect")
    parser.add_argument("--mutation-format", choices=["stryker"], help="default: detect")
    parser.add_argument(
        "--path-map", action="append", default=[], metavar="FROM=TO", type=_path_map,
        help="replace the start of report paths before matching; can be repeated",
    )
    return parser


def _formats(text: str) -> tuple[str, ...]:
    chosen = tuple(name.strip() for name in text.split(","))
    for name in chosen:
        if name not in FORMATS:
            raise argparse.ArgumentTypeError(f"{name!r} is not one of {', '.join(FORMATS)}")
    return chosen


def _path_map(text: str) -> tuple[str, str]:
    old, separator, new = text.partition("=")
    if not old or not separator:
        raise argparse.ArgumentTypeError(f"{text!r} is not FROM=TO")
    return old, new


def _run(options: argparse.Namespace) -> None:
    if not options.root.is_dir():
        raise InputError(f"--root {str(options.root)!r} is not a folder.")
    coverage_report = _read_coverage(options.coverage, options.coverage_format)
    mutation_report = _read_mutation(options.mutation, options.mutation_format)

    normalise = Normaliser(options.root, options.path_map)
    coverage: dict[str, FileCoverage] = {}
    for path, covered in coverage_report.files.items():
        coverage.setdefault(normalise(path), FileCoverage()).add(covered)
    mutation: dict[str, FileMutation] = {}
    for path, mutated in mutation_report.files.items():
        file = mutation.setdefault(normalise(path), FileMutation(source=mutated.source))
        file.mutants.extend(mutated.mutants)

    matches = match(coverage, mutation)
    result = merge(coverage, mutation, matches)
    result.warnings[:0] = coverage_report.warnings + _stale(options.root, mutation, matches)
    if "json" in options.format:
        _write(options.out_dir, "covmut.json", json_report.render(result, matches))
    if "html" in options.format:
        sources = {} if options.no_source else _sources(options.root, result)
        page = html.render(result, matches, sources, with_source=not options.no_source)
        _write(options.out_dir, "covmut.html", page)
    if "md" in options.format:
        _write(options.out_dir, "covmut.md", markdown.render(result, matches))
    _summarise(result, matches)


def _read_coverage(path: Path, chosen: str | None) -> CoverageReport:
    text = _read(path)
    if not text.strip():
        return CoverageReport(warnings=["The coverage report is empty."])
    return _parser(text, path, chosen, {"lcov": lcov})(text)


def _read_mutation(path: Path, chosen: str | None) -> MutationReport:
    text = _read(path)
    return _parser(text, path, chosen, {"stryker": stryker})(text)


def _parser(text: str, path: Path, chosen: str | None, known: dict) -> Callable:
    if chosen:
        return known[chosen].parse
    for parser in known.values():
        if parser.looks_like(text):
            return parser.parse
    raise InputError(f"{str(path)!r} is not a supported format ({', '.join(known)}).")


def _read(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8-sig")
    except (OSError, UnicodeDecodeError) as error:
        raise InputError(f"Cannot read {str(path)!r}: {error}") from error


def _stale(root: Path, mutation: dict[str, FileMutation], matches: Matches) -> list[str]:
    changed = []
    for path, file in sorted(mutation.items()):
        if file.source is None:
            continue
        current = read_inside(root, path)
        if current is None and path in matches.pairs:
            current = read_inside(root, matches.pairs[path])
        if current is not None and _lines(current) != _lines(file.source):
            changed.append(path)
    if not changed:
        return []
    return [
        f"The mutation report is stale: {len(changed)} files differ from --root, "
        f"for example {changed[0]!r}."
    ]


def _sources(root: Path, result: Result) -> dict[str, str]:
    sources = {}
    for file in result.files:
        source = file.source or read_inside(root, file.path)
        if source is not None:
            sources[file.path] = _lines(source)
    return sources


def _lines(source: str) -> str:
    return source.removeprefix("\ufeff").replace("\r\n", "\n").replace("\r", "\n")


def _write(folder: Path, name: str, text: str) -> None:
    try:
        folder.mkdir(parents=True, exist_ok=True)
        (folder / name).write_text(
            text, encoding="utf-8", errors="replace", newline="\n"
        )
    except OSError as error:
        raise InputError(f"Cannot write the report: {error}") from error


def _summarise(result: Result, matches: Matches) -> None:
    totals = result.totals
    print(
        f"Files: {len(matches.pairs)} matched, {len(matches.coverage_only)} only in coverage, "
        f"{len(matches.mutation_only)} only in mutation"
    )
    print(f"Line coverage:          {percent(totals.line_coverage)}")
    print(f"Mutation score:         {percent(totals.mutation_score)}")
    print(f"Covered mutation score: {percent(totals.covered_mutation_score)}")
    print(
        f"Lines: {totals.verified} verified, {totals.weak} weak, "
        f"{totals.unjudged} unjudged, {totals.uncovered} uncovered"
    )
    if totals.unmapped_mutants:
        print(f"Mutants on lines that are not coverable: {totals.unmapped_mutants}")
    for warning in result.warnings:
        print(f"warning: {_printable(warning)}", file=sys.stderr)


def _printable(text: str) -> str:
    """Security: report text must not send control codes to a terminal or a CI log."""
    return "".join(c if c.isprintable() or c == "\n" else "?" for c in text)
