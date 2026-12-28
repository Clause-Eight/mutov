"""Works out what a mutant did to the code, short enough to read on one line."""

import re
from collections.abc import Sequence
from dataclasses import dataclass
from difflib import SequenceMatcher

from mutov.model import Mutant

TOKEN = re.compile(r"\$?\w+|\s+|[-+*/%=!<>&|?.:^~]+|.", re.S)
SIMILAR, SIMILAR_LINES = 0.6, 0.75
CONTEXT, LONGEST = 40, 90
SHORT = 20
MOST_TOKENS = 600

Step = tuple[str, int, int, int, int]
"""As from SequenceMatcher: a kind, a range in the old tokens and one in the new tokens."""

# For a statement spread over lines, Infection names all of it as replaced but gives only the lines
# that changed. For these mutators that is often nothing, or a neighbour of the removed part.
PARTS = {
    "ArrayItemRemoval": "one array item",
    "MatchArmRemoval": "one match arm",
    "CatchBlockRemoval": "one catch block",
}

# PIT works on bytecode, so it has no replacement, only these texts. They come from its source,
# pitest 1.31. The last one also fits most of its arithmetic, call and constant mutators.
TOLD = (
    (r"negated conditional", "with the condition negated"),
    (r"changed conditional boundary", "with the condition's boundary moved, as in < to <="),
    (r"removed conditional - replaced (.+) with (true|false)", r"with the \1 always \2"),
    (r"removed call to (.+)::<init>", r"without creating \1"),
    (r"removed call to (.+)", r"without the call to \1"),
    (r"removed negation", "without the negation"),
    (r"removed increment (\S+)", r"without the increment by \1"),
    (r"removed assignment to member variable (.+)", r"without the assignment to \1"),
    (r"changed increment from (\S+) to (\S+)", r"with an increment by \2 instead of \1"),
    (r"replaced (?:\w+ )?return(?: value)? with (.+?) for \S+", r"with \1 as the return value"),
    (r"(?:replaced|substituted) (.+?) with (.+)", r"with \2 instead of \1"),
)
PACKAGE = re.compile(r"\b(?:[\w$]+/)+(?=[\w$]+(?:::|$))")


@dataclass(frozen=True)
class Change:
    is_removal: bool
    parts: list[tuple[str, str]]
    """(kind, code), where kind is "same", "del" or "ins"."""
    unknown_part: str = ""
    """What was removed, when the report does not say which one."""


def describe(mutant: Mutant, text: list[str]) -> Change | None:
    """None when the report does not say what changed."""
    if mutant.replacement is None:
        return None
    before = _original(mutant, text)
    after = mutant.replacement.strip()
    if not before.strip():
        return Change(False, [("ins", _shorten(_one_line(after)))]) if after else None
    is_lossy = mutant.is_whole_lines and "\n" in before
    if is_lossy and mutant.mutator in PARTS:
        parts = _difference(before, after, True) if after else []
        kinds = {kind for kind, _ in parts}
        if "del" in kinds and "ins" not in kinds:
            return Change(False, parts)
        return Change(True, [], PARTS[mutant.mutator])
    if not after:
        return Change(True, [("del", _shorten(_one_line(before)))])
    if re.fullmatch(r"\{\s*\S.*\}", before, re.S) and re.fullmatch(r"\{\s*\}", after):
        # "without go();" reads better than "with {} instead of { go(); }".
        return Change(True, [("del", _shorten(_one_line(before.strip()[1:-1])))])
    if after == ";" and before.rstrip().endswith(";"):
        return Change(True, [("del", _shorten(_one_line(before)))])
    parts = _difference(before, after, is_lossy)
    if len(_tokens(before)) < 3 and len(before) <= SHORT:
        parts = _surrounded(parts, mutant, text)
    marks = [(kind, code) for kind, code in parts if kind != "same"]
    if is_lossy:
        # Only a neighbour of the change: its new comma, or an addition by a mutator that removes.
        if all(not code.strip(" ,;.") for _, code in marks):
            return None
        if mutant.mutator.endswith("Removal") and all(kind == "ins" for kind, _ in marks):
            return None
    return Change(False, parts) if marks else None


def in_words(description: str) -> str:
    """How the tool's own text ends a sentence such as "Tests still pass ..."."""
    text = _one_line(description.split("```")[0])
    for pattern, words in TOLD:
        found = re.fullmatch(pattern, text.rstrip("."), re.I)
        if found:
            return PACKAGE.sub("", found.expand(words))
    first = re.split(r"(?<=[.;:])\s(?=[A-Z])", text, maxsplit=1)[0].rstrip(".;:")
    return f"with this change: {first}" if first else "with this change"


def _original(mutant: Mutant, text: list[str]) -> str:
    """The code that the mutant replaced."""
    lines = text[mutant.start_line - 1 : mutant.end_line]
    if len(lines) != mutant.end_line - mutant.start_line + 1:
        return ""
    if mutant.is_whole_lines:
        return "\n".join(lines).strip()
    lines[-1] = lines[-1][: mutant.end_column - 1]
    lines[0] = lines[0][mutant.start_column - 1 :]
    return "\n".join(lines)


def _surrounded(
    parts: list[tuple[str, str]], mutant: Mutant, text: list[str]
) -> list[tuple[str, str]]:
    """Some tools locate only the operator, which can be on its line more than once."""
    if mutant.is_whole_lines or mutant.start_line != mutant.end_line:
        return parts
    line = text[mutant.start_line - 1]
    start, end = mutant.start_column - 1, mutant.end_column - 1
    code = line[start:end]
    start += len(code) - len(code.lstrip())
    end -= len(code) - len(code.rstrip())
    if parts and parts[-1] == ("same", " "):
        parts = parts[:-1]
    around = [
        ("same", _context(line[:start].lstrip(), True, False)), *parts,
        ("same", _context(line[end:].rstrip(), False, True)),
    ]
    return [part for part in around if part[1]]


def _difference(before: str, after: str, only_changed_lines: bool) -> list[tuple[str, str]]:
    new = _tokens(after)
    lines = [_tokens(line + "\n") for line in before.split("\n")]
    old, start, end = [token for line in lines for token in line], 0, len(lines)
    if only_changed_lines and len(old) <= 20 * MOST_TOKENS:
        old, start, end = _closest(lines, new)
    matcher = SequenceMatcher(None, _words(old), _words(new), autojunk=False)
    needed = SIMILAR_LINES if only_changed_lines else SIMILAR
    if len(old) > MOST_TOKENS or len(new) > MOST_TOKENS or matcher.ratio() < needed:
        # Lines that fit nowhere are not worth guessing about.
        return [] if only_changed_lines else [
            ("del", _shorten(_one_line(before))), ("ins", _shorten(_one_line(after)))
        ]
    parts = []
    for kind, a, b, c, d in _tidy(_joined(matcher.get_opcodes(), old), old):
        if kind == "equal":
            # The new code's spacing, as a formatter may have joined its lines.
            parts.append(("same", "".join(new[c:d])))
        else:
            removed, added = "".join(old[a:b]), "".join(new[c:d])
            space = " " if (added or removed)[-1].isspace() else ""
            parts += [*_inside(removed.rstrip(), added.rstrip()), ("same", space)]
    parts = [(kind, re.sub(r"\s+", " ", code)) for kind, code in parts if code]
    shown = []
    for index, (kind, code) in enumerate(parts):
        if kind != "same":
            code = _shorten(code)
        else:
            code = _context(code, index == 0, index == len(parts) - 1)
        shown.append((kind, code))
    if start > 0:
        shown.insert(0, ("same", "… "))
    if end < len(lines):
        shown.append(("same", " …"))
    return shown


def _inside(removed: str, added: str) -> list[tuple[str, str]]:
    """Marks only "XX" as added when "XXname" takes the place of "name"."""
    if removed in added and re.search(r"[^\W\d]\w", removed):
        before, _, after = added.partition(removed)
        return [("ins", before), ("same", removed), ("ins", after)]
    return [("del", removed), ("ins", added)]


def _joined(steps: Sequence[Step], old: list[str]) -> list[Step]:
    """Marks "(a, b)" as removed from "f((a, b))", not "(a, b" and the ")" after the next one."""
    words = _words(old)
    joined: list[Step] = list(steps)
    for index in range(len(joined) - 3, -1, -1):
        (kind, a, b, c, d), same, (last, e, f, _, h) = joined[index : index + 3]
        size = same[2] - same[1]
        if kind == "equal" or last != "delete" or size > 2 or size > f - e:
            continue
        if words[b:e] == words[f - size : f]:
            joined[index : index + 3] = [
                (kind, a, f - size, c, d), ("equal", f - size, f, d, h)
            ]
    return joined


def _tidy(steps: list[Step], old: list[str]) -> list[Step]:
    """Marks "trim(" as removed from "f(trim($a))", not "(trim", which is just as short."""
    moved = list(steps)
    for index in range(len(moved) - 1):
        (kind, a, b, c, _), (next_kind, start, end, _, last) = moved[index : index + 2]
        if kind != "delete" or next_kind != "equal" or end - start < 2:
            continue
        if old[a].rstrip() == old[b].rstrip() == "(":
            moved[index] = (kind, a + 1, b + 1, c + 1, c + 1)
            moved[index + 1] = (next_kind, b + 1, end, c + 1, last)
            if index:
                before, first, _, new, _ = moved[index - 1]
                moved[index - 1] = (before, first, a + 1, new, c + 1)
    return moved


def _closest(lines: list[list[str]], new: list[str]) -> tuple[list[str], int, int]:
    """The run of lines that is most like the replacement."""
    words = _words(new)
    best, found = 0.0, (0, len(lines))
    for start in range(len(lines)):
        window: list[str] = []
        for end in range(start, len(lines)):
            window += _words(lines[end])
            matcher = SequenceMatcher(None, window, words, autojunk=False)
            if matcher.real_quick_ratio() > best and matcher.quick_ratio() > best:
                ratio = matcher.ratio()
                if ratio > best:
                    best, found = ratio, (start, end + 1)
            if len(window) > 2 * len(words):
                break
    return [token for line in lines[found[0] : found[1]] for token in line], *found


def _tokens(code: str) -> list[str]:
    """Each token keeps the space after it, so that spacing is never a difference."""
    tokens: list[str] = []
    for token in TOKEN.findall(code.strip() + ("\n" if code.endswith("\n") else "")):
        if token.isspace() and tokens:
            tokens[-1] += token
        elif not token.isspace():
            tokens.append(token)
    return tokens


def _words(tokens: list[str]) -> list[str]:
    return [token.rstrip() for token in tokens]


def _one_line(code: str) -> str:
    return " ".join(code.split())


def _shorten(code: str) -> str:
    return code if len(code) <= LONGEST else code[: LONGEST - 1].rstrip() + "…"


def _context(code: str, is_first: bool, is_last: bool) -> str:
    if is_first:
        return code if len(code) <= CONTEXT else "…" + code[-CONTEXT:]
    if is_last:
        return code if len(code) <= CONTEXT else code[:CONTEXT] + "…"
    return code if len(code) <= 2 * CONTEXT else f"{code[:CONTEXT]} … {code[-CONTEXT:]}"
