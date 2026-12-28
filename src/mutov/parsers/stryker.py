"""Mutation reports in the mutation-testing-elements JSON format, which StrykerJS, Stryker.NET,
Stryker4s and Infection use. The HTML report of these tools has the same JSON inside."""

import json
import re
from collections import Counter
from typing import Any

from mutov.evidence import made_from
from mutov.model import FileMutation, InputError, Mutant, MutationReport, Status
from mutov.parsers import numbers
from mutov.parsers.statuses import unknown_statuses


STATUSES = {status.value: status for status in Status} | {
    # Names that Stryker.NET used before 2019, 2020 and 2023, when it took those of the schema.
    "BuildError": Status.COMPILE_ERROR,
    "Skipped": Status.IGNORED,
    "NotRun": Status.PENDING,
}
NOT_UTF16 = ("Infection", "cargo-mutants")
EMBEDDED = re.compile(r"\.report\s*=\s*(?=\{)")


def parse(text: str) -> MutationReport:
    try:
        document = _embedded(text) if text.lstrip().startswith("<") else json.loads(text)
    except (ValueError, RecursionError) as error:
        raise InputError(
            f"The mutation report is not valid JSON: {error}. It may be cut off."
        ) from error
    if not isinstance(document, dict) or not isinstance(document.get("files"), dict):
        raise InputError(
            'The mutation report has no "files" object. mutov reads the JSON format of '
            "Stryker (mutation-testing-report-schema)."
        )
    # Infection locates whole statements, and its end column is wrong when they span lines.
    framework = document.get("framework")
    tool = framework.get("name") if isinstance(framework, dict) else None
    folder = document.get("projectRoot")
    report = MutationReport(folder=folder if isinstance(folder, str) and folder else None)
    unknown: Counter[str] = Counter()
    for path, about in document["files"].items():
        report.files[path] = _file(path, about, tool, unknown)
    report.warnings += unknown_statuses(unknown)
    return report


def _embedded(text: str) -> Any:
    start = EMBEDDED.search(text)
    if not start:
        raise InputError(
            "This HTML file has no mutation report inside. mutov reads the HTML report of "
            "Stryker and Infection; for other tools, use their JSON or XML report."
        )
    # Stryker writes "<" as "<"+", so that the browser does not see a tag in the script.
    script = text[start.end():].replace('<"+"', "<")
    return json.JSONDecoder().raw_decode(script)[0]


def _file(path: str, about: Any, tool: Any, unknown: Counter[str]) -> FileMutation:
    if not isinstance(about, dict) or not isinstance(about.get("mutants"), list):
        raise InputError(f'{path!r} has no "mutants" list.')
    source = about.get("source")
    mutants = []
    for index, mutant in enumerate(about["mutants"]):
        status = mutant.get("status") if isinstance(mutant, dict) else None
        if isinstance(status, str) and status not in STATUSES:
            unknown[status] += 1
        else:
            mutants.append(_mutant(path, index, mutant, tool))
    # A file with mutants cannot be empty, so an empty source is a missing one.
    if not isinstance(source, str) or not source:
        return FileMutation(mutants)
    return FileMutation(mutants, source, [made_from(source)], is_comparable=True)


def _mutant(path: str, index: int, about: Any, tool: Any) -> Mutant:
    try:
        start = _whole(about["location"]["start"], "line")
        return Mutant(
            id=str(about["id"]),
            file=path,
            start_line=start,
            end_line=max(start, _whole(about["location"]["end"], "line")),
            mutator=str(about["mutatorName"]),
            replacement=_optional(about, "replacement"),
            status=STATUSES[_text(about["status"])],
            description=_optional(about, "description"),
            start_column=_whole(about["location"]["start"], "column"),
            end_column=_whole(about["location"]["end"], "column"),
            is_whole_lines=tool == "Infection",
            has_utf16_columns=tool not in NOT_UTF16,
        )
    except KeyError as error:
        raise InputError(f"{path!r}, mutant {index}: {error} is missing.") from error
    except (TypeError, ValueError) as error:
        raise InputError(f"{path!r}, mutant {index}: {error}") from error


def _text(value: Any) -> str:
    if not isinstance(value, str):
        raise ValueError(f"{value!r} is not a status")
    return value


def _whole(position: Any, key: str) -> int:
    number = position[key]
    if type(number) is not int or not 1 <= number <= numbers.LAST_LINE:
        raise ValueError(f"{number!r} is not a {key} number")
    return number


def _optional(about: dict[str, Any], key: str) -> str | None:
    return None if about.get(key) is None else str(about[key])
