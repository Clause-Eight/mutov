"""The messages in docs/troubleshooting.md are the ones that mutov prints."""

import ast
import re
from pathlib import Path

HOME = Path(__file__).parents[1]
# A message starts a bold line or a table row. "..." stands for a part that changes.
HEADINGS = re.compile(r"^(?:\*\*`.*`\*\*.*|\| (`[^|]*`) \|.*)$", re.M)


def _quoted() -> list[str]:
    text = (HOME / "docs/troubleshooting.md").read_text(encoding="utf-8")
    rows = [found[1] or found[0] for found in HEADINGS.finditer(text)]
    return [message for row in rows for message in re.findall(r"`([^`]+)`", row)]


def _printed() -> str:
    """All texts in the code, with "..." for each value in an f-string."""
    texts = []
    for file in sorted((HOME / "src/mutov").rglob("*.py")):
        for node in ast.walk(ast.parse(file.read_text(encoding="utf-8"))):
            if isinstance(node, ast.JoinedStr):
                texts.append("".join(
                    str(part.value) if isinstance(part, ast.Constant) else "..."
                    for part in node.values
                ))
            elif isinstance(node, ast.Constant) and isinstance(node.value, str):
                texts.append(node.value)
    return "\n".join(texts)


def test_every_message_in_troubleshooting_exists():
    printed = _printed()
    quoted = _quoted()
    assert len(quoted) > 25
    assert [
        # In a message that begins with a number, the words come from count().
        message for message in quoted if message.removeprefix("... ") not in printed
    ] == []
