"""The options of the command, from its arguments and the settings file."""

import argparse
import re
from collections.abc import Sequence
from dataclasses import dataclass
from fractions import Fraction
from pathlib import Path
from typing import NoReturn

from mutov import __version__, config
from mutov.formats import COVERAGE, MUTATION, MUTMUT
from mutov.gate import Limits
from mutov.model import InputError
from mutov.outputs import FILES, SCREEN

DEFAULT_FORMATS = ("html", "json", "md")
PERCENT = re.compile(r"(\d{1,3}(?:\.\d{0,20})?)%?", re.ASCII)
DEFAULT_FOLDER = Path("mutov-report")


@dataclass(frozen=True)
class Options:
    coverage: tuple[Path, ...]
    mutation: tuple[Path, ...]
    coverage_format: str | None
    mutation_format: str | None
    root: Path
    out_dir: Path
    formats: tuple[str, ...]
    path_map: tuple[tuple[str, str], ...]
    with_source: bool
    diff_base: str | None
    limits: Limits
    ignore: tuple[re.Pattern[str], ...]
    config_file: Path | None
    warnings: tuple[str, ...] = ()


def read(arguments: Sequence[str] | None) -> Options:
    """Exits with code 2 if the arguments are wrong. Raises InputError if the settings are."""
    parser = argparse.ArgumentParser(
        prog="mutov",
        description="Joins a coverage report and a mutation testing report, and shows which lines "
        "run in tests but are not really checked.",
        epilog="Without --coverage and --mutation, mutov looks in the usual places of the "
        "supported tools. Any long option can also be a setting in mutov.toml, or in [tool.mutov] "
        "in pyproject.toml. Exit codes: 0 ok, 1 a threshold failed, 2 bad input or usage.",
        allow_abbrev=False,
    )
    _add_options(parser)
    given = parser.parse_args(arguments)
    root = given.root or Path(".")
    found = config.load(root)
    file: Path | None = None
    if found:
        file, settings = found
        try:
            saved = _saved(settings, file.parent)
        except InputError as error:
            raise InputError(f"{str(file)!r}: {error}") from error
        for key, value in vars(saved).items():
            if getattr(given, key) is None:
                setattr(given, key, value)
    limits = Limits(
        given.min_coverage, given.min_mutation, given.min_covered_mutation, given.max_weak_lines
    )
    return Options(
        coverage=tuple(given.coverage or ()),
        mutation=tuple(given.mutation or ()),
        coverage_format=given.coverage_format,
        mutation_format=given.mutation_format,
        root=given.root or Path("."),
        out_dir=given.out_dir or DEFAULT_FOLDER,
        formats=given.format or DEFAULT_FORMATS,
        path_map=tuple(given.path_map or ()),
        with_source=not given.no_source,
        diff_base=given.diff_base,
        limits=limits,
        ignore=tuple(given.ignore or ()),
        config_file=file,
        # A package with settings and thresholds of its own does not miss the others.
        warnings=(*_tiny_limits(limits), *(() if file and limits.any else _unused_settings(root))),
    )


def _tiny_limits(limits: Limits) -> list[str]:
    return [
        f"{name} {float(limit):g} means {float(limit):g}%, did you mean {float(limit * 100):g}?"
        for name, limit in (
            ("min-coverage", limits.min_coverage), ("min-mutation", limits.min_mutation),
            ("min-covered-mutation", limits.min_covered_mutation),
        )
        if limit is not None and 0 < limit < 1
    ]


def _unused_settings(root: Path) -> tuple[str, ...]:
    """Somebody who runs mutov for one package can think that the settings of the whole project
    apply, such as its thresholds."""
    other = config.find_near(root)
    if other is None:
        return ()
    return (
        f"The settings in {str(other)!r} were not used, also not its thresholds, because mutov reads "
        f"them only from --root. Give them as options, or in {str(root / config.OWN_FILE)!r}.",
    )


class _SettingsParser(argparse.ArgumentParser):
    def error(self, message: str) -> NoReturn:
        raise InputError(message.replace("argument --", ""))


def _saved(settings: dict[str, object], folder: Path) -> argparse.Namespace:
    parser = _SettingsParser(allow_abbrev=False, add_help=False)
    actions = _add_options(parser)
    names = {action.option_strings[0][2:]: action.nargs == 0 for action in actions}
    flags = {name for name, is_flag in names.items() if is_flag}
    saved = parser.parse_args(config.as_arguments(settings, flags, names.keys() - flags))
    # Paths in the file start at the folder of the file, wherever the command runs.
    for key in ("coverage", "mutation"):
        if getattr(saved, key) is not None:
            setattr(saved, key, [folder / path for path in getattr(saved, key)])
    for key in ("root", "out_dir"):
        if getattr(saved, key) is not None:
            setattr(saved, key, folder / getattr(saved, key))
    return saved


def _add_options(parser: argparse.ArgumentParser) -> list[argparse.Action]:
    """No defaults here: None means that the option was not given."""
    add = parser.add_argument
    parser.add_argument("--version", action="version", version=f"mutov {__version__}")
    return [
        add("--coverage", action="append", type=_path, metavar="FILE",
            help=f"coverage report: {', '.join(COVERAGE)}. Can be repeated; hits are added up"),
        add("--mutation", action="append", type=_path, metavar="FILE",
            help="mutation report: stryker (JSON or HTML, also from Infection), pit, or the "
            "mutants folder of mutmut 3. Can be repeated"),
        add("--coverage-format", choices=[*COVERAGE], help="default: detect"),
        add("--mutation-format", choices=[*MUTATION, MUTMUT], help="default: detect"),
        add("--root", type=_path, metavar="FOLDER", help="project folder (default: .)"),
        add("--path-map", action="append", type=_path_map, metavar="FROM=TO",
            help="replace the start of report paths before matching. Can be repeated"),
        add("--out-dir", type=_path, metavar="FOLDER", help=f"default: {DEFAULT_FOLDER}"),
        add("--format", type=_formats, metavar="NAMES",
            help=f"comma separated: {', '.join(FILES)} write a file; {', '.join(SCREEN)} print to "
            f"standard output (default: {','.join(DEFAULT_FORMATS)})"),
        add("--no-source", action="store_true", default=None,
            help="leave source code out of the reports"),
        add("--diff-base", metavar="REF",
            help="only look at lines changed since the merge base with this branch or commit"),
        add("--min-coverage", type=_percent, metavar="PERCENT", help="fail below this line coverage"),
        add("--min-mutation", type=_percent, metavar="PERCENT", help="fail below this mutation score"),
        add("--min-covered-mutation", type=_percent, metavar="PERCENT",
            help="fail below this mutation score on covered lines"),
        add("--max-weak-lines", type=_count, metavar="NUMBER", help="fail above this many lines with missed changes"),
        add("--ignore", action="append", type=_pattern, metavar="PATTERN",
            help="leave surviving changes on source lines that match this regular expression out "
            "of findings and weak lines. The scores stay the same. Can be repeated"),
    ]


def _formats(text: str) -> tuple[str, ...]:
    chosen = tuple(dict.fromkeys(name.strip() for name in text.split(",")))
    for name in chosen:
        if name not in FILES and name not in SCREEN:
            raise argparse.ArgumentTypeError(
                f"{name!r} is not one of {', '.join([*FILES, *SCREEN])}"
            )
    return chosen


def _path_map(text: str) -> tuple[str, str]:
    old, separator, new = text.partition("=")
    if not old or not separator:
        raise argparse.ArgumentTypeError(f"{text!r} is not FROM=TO")
    return old, new


def _path(text: str) -> Path:
    if "\0" in text:
        raise argparse.ArgumentTypeError(f"{text!r} is not a path")
    return Path(text)


def _percent(text: str) -> Fraction:
    # No exponents: Fraction would need years for 1e-99999999999.
    number = PERCENT.fullmatch(text.strip())
    if not number or (percent := Fraction(number[1])) > 100:
        raise argparse.ArgumentTypeError(f"{text!r} is not a percentage from 0 to 100")
    return percent


def _count(text: str) -> int:
    if not text.isascii() or not text.isdigit() or len(text) > 9:
        raise argparse.ArgumentTypeError(f"{text!r} is not a whole number from 0")
    return int(text)


def _pattern(text: str) -> re.Pattern[str]:
    if not text:
        raise argparse.ArgumentTypeError("an empty pattern would match every line")
    try:
        return re.compile(text)
    except (re.error, RecursionError, OverflowError) as error:
        raise argparse.ArgumentTypeError(f"{text!r} is not a regular expression: {error}") from error
