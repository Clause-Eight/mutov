"""Numbers and commands in sentences."""

import re
import shlex

# In double quotes these mean something in sh, in PowerShell or in cmd.exe.
SPECIAL = re.compile(r"[\"$`!%\u201c-\u201f\x00-\x1f\x7f]|\\\\|\\$")
PLAIN = re.compile(r"[\w@+=:,./-]+", re.ASCII)


def quoted(text: str) -> str:
    """One argument of a command that somebody can copy. cmd.exe knows only double quotes. Names
    that are not safe in those get the quotes of sh."""
    if PLAIN.fullmatch(text):
        return text
    return shlex.quote(text) if SPECIAL.search(text) else f'"{text}"'


def count(number: int, one: str, many: str) -> str:
    """The number with the words that fit it: "1 file is", "2 files are"."""
    return f"{number} {one if number == 1 else many}"
