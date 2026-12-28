"""The output formats. Each one has a module mutov.render.<module> with a render function."""

from importlib import import_module
from typing import cast

from mutov.findings import Finding
from mutov.merge import Result
from mutov.paths import Matches

# Format: (module, file name).
FILES = {
    "html": ("html", "mutov.html"),
    "json": ("json", "mutov.json"),
    "md": ("markdown", "mutov.md"),
    "sarif": ("sarif", "mutov.sarif"),
    "gitlab": ("gitlab", "mutov-codequality.json"),
    "sonar": ("sonar", "mutov-sonar.json"),
    "tasks": ("tasks", "mutov-tasks.md"),
}
# These go to standard output.
SCREEN = ("github", "text")
# Their readers know files by the path from the top of the git repository, not from --root.
FROM_TOP = ("github", "gitlab", "md", "sarif")


def render(
    name: str,
    result: Result,
    matches: Matches,
    found: list[Finding],
    sources: dict[str, str],
    with_source: bool,
    folder: str = "",
    from_here: str = "",
) -> str:
    """folder: the path from the top of the git repository to the root. Ends with a slash.
    from_here: the same from the working folder, so that a click in a terminal opens the file."""
    # Imported here, so that one report does not load the code of the others.
    module = import_module(f"mutov.render.{FILES[name][0] if name in FILES else name}")
    if name == "json":
        return cast(str, module.render(result, matches))
    if name == "html":
        return cast(str, module.render(result, matches, sources, with_source=with_source))
    if name in FROM_TOP:
        return cast(str, module.render(result, matches, found, folder))
    if name == "text":
        return cast(str, module.render(result, matches, found, from_here))
    return cast(str, module.render(result, matches, found))
