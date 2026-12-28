"""Source files that somebody edited after a report was written.

Some reports hold no source, so an edit that moves no line leaves no sign in them, and only the time
of the file is left. A checkout sets new times too, while a download can keep the time of the
report. So where git knows the project, the edit must also be one that git shows: not committed yet,
or committed after the report. This can only be a warning.
"""

from collections.abc import Mapping
from pathlib import Path

from mutov.diff import names_edited_since
from mutov.paths import is_too_long, on_disk

SLACK = 2.0
"""Seconds. Unpacking or copying a project writes its sources and reports in any order."""


def edited_after(root: Path, written: Mapping[str, float]) -> list[str]:
    """written: when the report about each file was written."""
    newer = {
        path: when for path, when in written.items()
        if (modified := time_of(root, path)) is not None and modified > when + SLACK
    }
    if not newer or not _is_in_git(root):
        return sorted(newer)
    return sorted(names_edited_since(root, newer))


def time_of(root: Path, path: str) -> float | None:
    if is_too_long(path):
        return None
    try:
        return on_disk(root, path).stat().st_mtime
    except (OSError, ValueError):
        return None


def _is_in_git(root: Path) -> bool:
    """Also if git itself is missing, or refuses the repository of another user."""
    folder = root.resolve()
    return any((place / ".git").exists() for place in (folder, *folder.parents))
