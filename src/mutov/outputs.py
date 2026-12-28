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


def render(
    name: str,
    result: Result,
    matches: Matches,
    found: list[Finding],
    sources: dict[str, str],
    with_source: bool,
) -> str:
    # Imported here, so that one report does not load the code of the others.
    module = import_module(f"mutov.render.{FILES[name][0] if name in FILES else name}")
    if name == "json":
        return cast(str, module.render(result, matches))
    if name == "html":
        return cast(str, module.render(result, matches, sources, with_source=with_source))
    return cast(str, module.render(result, matches, found))
