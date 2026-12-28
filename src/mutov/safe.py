"""Security: makes untrusted text safe for a terminal and for the log of a CI job."""

import re

# GitHub and Azure obey "##[command]", "##vso[command]" and the like anywhere in a line.
ANYWHERE = re.compile(r"##(?=[\w.-]*\[)")
# GitHub obeys "::command::" at the start of a line.
AT_START = re.compile(r"^(\s*):(?=:)")


def safe_line(text: str) -> str:
    """One line, without control or direction characters and without log commands."""
    text = "".join(c if c.isprintable() else " " if c.isspace() else "?" for c in text)
    return AT_START.sub(r"\1: ", ANYWHERE.sub("## ", text))


def safe_lines(text: str) -> str:
    """For messages with line breaks of our own. Values in them need {value!r}."""
    return "\n".join(safe_line(line) for line in text.split("\n"))
