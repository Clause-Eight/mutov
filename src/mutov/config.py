"""Settings from mutov.toml, or from [tool.mutov] in pyproject.toml. The keys are the long option
names, so this only turns them into arguments, and the command line parser checks them."""

import tomllib
from pathlib import Path
from typing import Any

from mutov.model import InputError

OWN_FILE = "mutov.toml"
SHARED_FILE = "pyproject.toml"


def load(root: Path) -> tuple[Path, dict[str, Any]] | None:
    """The file with the settings, and the settings."""
    own, shared = root / OWN_FILE, root / SHARED_FILE
    tool = _read(shared).get("tool") if shared.is_file() else None
    section = tool.get("mutov") if isinstance(tool, dict) else None
    if own.is_file():
        if section is not None:
            raise InputError(
                f"There are settings in both {OWN_FILE} and {SHARED_FILE}. Keep one of them."
            )
        return own, _read(own)
    if section is None:
        return None
    if not isinstance(section, dict):
        raise InputError(f"{SHARED_FILE}: tool.mutov is not a table.")
    return shared, section


def find_near(root: Path) -> Path | None:
    """A file with settings in the working folder, or above the root up to the top of its git
    repository."""
    here, folder = Path.cwd().resolve(), root.resolve()
    above = [folder, *folder.parents]
    top = next((place for place in above if (place / ".git").exists()), folder)
    for place in [here, *above[1 : above.index(top) + 1]]:
        if place != folder and (file := _settings_in(place)):
            return file
    return None


def _settings_in(folder: Path) -> Path | None:
    own, shared = folder / OWN_FILE, folder / SHARED_FILE
    if own.is_file():
        return own
    try:
        tool = _read(shared).get("tool") if shared.is_file() else None
    except InputError:
        return None  # Not a file that this run needs.
    return shared if isinstance(tool, dict) and "mutov" in tool else None


def _read(path: Path) -> dict[str, Any]:
    try:
        return tomllib.loads(path.read_text(encoding="utf-8-sig"))
    except (OSError, ValueError, RecursionError) as error:
        raise InputError(f"Cannot read {str(path)!r}: {error}") from error


def as_arguments(settings: dict[str, Any], flags: set[str], options: set[str]) -> list[str]:
    """flags: options without a value. options: all the others. Names are without dashes."""
    arguments = []
    for key, value in settings.items():
        if key in flags:
            if not isinstance(value, bool):
                raise InputError(f"{key} must be true or false.")
            arguments += [f"--{key}"] if value else []
        elif key in options:
            values = value if isinstance(value, list) else [value]
            for one in values:
                if isinstance(one, bool) or not isinstance(one, str | int | float):
                    raise InputError(f"{key} has a value of the wrong type: {one!r}.")
            texts = [str(one) for one in values]
            arguments += [f"--{key}={text}" for text in ([",".join(texts)] if key == "format" else texts)]
        else:
            known = ", ".join(sorted(flags | options))
            raise InputError(f"{key!r} is not a setting. The settings are: {known}.")
    return arguments
