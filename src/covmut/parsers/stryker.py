"""Mutation reports in the mutation-testing-elements JSON format."""

import json
from typing import Any

from covmut.model import FileMutation, InputError, Mutant, MutationReport, Status


def looks_like(text: str) -> bool:
    return text.lstrip().startswith("{")


def parse(text: str) -> MutationReport:
    try:
        document = json.loads(text)
    except (ValueError, RecursionError) as error:
        raise InputError(f"The mutation report is not valid JSON: {error}") from error
    if not isinstance(document, dict) or not isinstance(document.get("files"), dict):
        raise InputError('The mutation report has no "files" object.')
    # Infection locates whole statements, and its end column is wrong when they span lines.
    framework = document.get("framework")
    whole_lines = isinstance(framework, dict) and framework.get("name") == "Infection"
    return MutationReport(
        {path: _file(path, about, whole_lines) for path, about in document["files"].items()}
    )


def _file(path: str, about: Any, whole_lines: bool) -> FileMutation:
    if not isinstance(about, dict) or not isinstance(about.get("mutants"), list):
        raise InputError(f'{path!r} has no "mutants" list.')
    source = about.get("source")
    mutants = [
        _mutant(path, index, mutant, whole_lines) for index, mutant in enumerate(about["mutants"])
    ]
    return FileMutation(mutants, source if isinstance(source, str) else None)


def _mutant(path: str, index: int, about: Any, whole_lines: bool) -> Mutant:
    try:
        start = _whole(about["location"]["start"], "line")
        return Mutant(
            id=str(about["id"]),
            file=path,
            start_line=start,
            end_line=max(start, _whole(about["location"]["end"], "line")),
            mutator=str(about["mutatorName"]),
            replacement=_optional(about, "replacement"),
            status=Status(about["status"]),
            description=_optional(about, "description"),
            start_column=_whole(about["location"]["start"], "column"),
            end_column=_whole(about["location"]["end"], "column"),
            is_whole_lines=whole_lines,
        )
    except KeyError as error:
        raise InputError(f"{path!r}, mutant {index}: {error} is missing.") from error
    except (TypeError, ValueError) as error:
        raise InputError(f"{path!r}, mutant {index}: {error}") from error


def _whole(position: Any, key: str) -> int:
    number = position[key]
    if not isinstance(number, int) or isinstance(number, bool) or number < 1:
        raise ValueError(f"{number!r} is not a {key} number")
    return number


def _optional(about: dict[str, Any], key: str) -> str | None:
    return None if about.get(key) is None else str(about[key])
