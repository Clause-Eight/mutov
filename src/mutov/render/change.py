"""Works out what a mutant did to the code, short enough to read on one line."""

import hashlib
import re
from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass
from difflib import Match, SequenceMatcher
from pathlib import PurePosixPath

from mutov.model import Mutant

TOKEN = re.compile(r"\$?\w+|\s+|[-+*/%=!<>&|?.:^~]+|.", re.S)
# A quoted "." is one token, or its quotes would match those of other strings.
MARK = r"""'[^\w'\\\n]+'|"[^\w"\\\n]+\""""
TEXT = r"""'[^'\\\n]*'|"[^"\\\n]*\""""
SIMILAR, SIMILAR_LINES = 0.6, 0.75
CONTEXT, LONGEST = 40, 90
SHORT = 20

# Security: reports are untrusted, and comparing repetitive code takes cubic time. Beyond these
# limits the change is told in less detail, or not at all.
MOST_TOKENS, MOST_CODE = 600, 20_000
MOST_STEPS = 100_000
MOST_WORDS = 500
MOST_KEPT = 50_000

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

SLASHES, HASH = r"//[^\n]*(?:\n|\Z)|/\*.*?\*/", r"#(?!\[)[^\n]*(?:\n|\Z)"
COMMENTS = {".php": f"{SLASHES}|{HASH}", ".py": HASH}


@dataclass(frozen=True)
class Change:
    is_removal: bool
    parts: list[tuple[str, str]]
    """(kind, code), where kind is "same", "del" or "ins"."""
    unknown_part: str = ""
    """What was removed, when the report does not say which one."""


class _TooMuch(Exception):
    pass


class _Matcher(SequenceMatcher[str]):
    """Gives up when the comparisons take more than a fixed number of steps in all."""

    def __init__(self, new: list[str]) -> None:
        self.steps = 0
        self.old: Sequence[str] = []
        self.new = Counter(new)
        self.size = len(new)
        super().__init__(None, [], new, autojunk=False)

    def spend(self, steps: int) -> None:
        self.steps += steps
        if self.steps > MOST_STEPS:
            raise _TooMuch

    def set_seq1(self, a: Sequence[str]) -> None:
        self.old = a
        super().set_seq1(a)

    def find_longest_match(
        self, alo: int = 0, ahi: int | None = None, blo: int = 0, bhi: int | None = None
    ) -> Match:
        self.spend(sum(1 + self.new[token] for token in self.old[alo:ahi]))
        return super().find_longest_match(alo, ahi, blo, bhi)


_described: dict[tuple[Mutant, bytes], Change | None] = {}


def describe(mutant: Mutant, text: list[str]) -> Change | None:
    """None when the report does not say what changed, or not in a way that can be shown."""
    lines = text[max(mutant.start_line - 1, 0) : mutant.end_line]
    # Every output format asks for the same mutants. A digest, as the lines can be a whole file.
    digest = hashlib.sha256("\n".join(lines).encode("utf-8", "surrogatepass")).digest()
    key = (mutant, digest)
    if key not in _described:
        if len(_described) >= MOST_KEPT:
            _described.clear()
        _described[key] = _describe(mutant, text)
    return _described[key]


def _describe(mutant: Mutant, text: list[str]) -> Change | None:
    if mutant.replacement is None:
        return None
    before = _original(mutant, text)
    if before is None:
        return None
    after = mutant.replacement.strip()
    if not before.strip():
        return Change(False, [("ins", _shorten(_one_line(after)))]) if after else None
    is_lossy = mutant.is_whole_lines and "\n" in before
    before, after = _without_comments(before, after, mutant.file)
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
    comment = _comments(after, mutant.file)
    if comment == after and before.rstrip().endswith(after) and not is_lossy:
        code = before.rstrip()[: -len(after)]
        return Change(True, [("del", _shorten(_one_line(code)))]) if code.strip() else None
    if after == ";" and before.rstrip().endswith(";"):
        return Change(True, [("del", _shorten(_one_line(before)))])
    parts = _difference(before, after, is_lossy)
    if len(before) <= SHORT and len(_tokens(before)) < 3:
        parts = _surrounded(parts, mutant, text)
    marks = [(kind, code) for kind, code in parts if kind != "same"]
    if is_lossy:
        # Only a neighbour of the change: its new comma, or an addition by a mutator that removes.
        if all(not code.strip(" ,;.") for _, code in marks):
            return None
        if mutant.mutator.endswith("Removal") and all(kind == "ins" for kind, _ in marks):
            return None
    return Change(False, parts) if marks else None


def _without_comments(before: str, after: str, path: str) -> tuple[str, str]:
    """A tool can move the comments above the code into its replacement."""
    old, new = _comments(before, path), _comments(after, path)
    is_moved = not old or not new or old.split() == new.split()
    code = before.strip()[len(old) :], after.strip()[len(new) :]
    # Comments that differ, or are all there is, could be the change.
    return code if (old or new) and is_moved and all(code) else (before, after)


def _comments(code: str, path: str) -> str:
    """The comments at the start, with the space after them."""
    code = code.strip()
    pattern = re.compile(COMMENTS.get(PurePosixPath(path).suffix.lower(), SLASHES), re.S)
    end = 0
    while found := pattern.match(code, end):
        end = found.end()
        while end < len(code) and code[end].isspace():
            end += 1
    return code[:end]


def in_words(description: str) -> str:
    """How the tool's own text ends a sentence such as "Tests still pass ..."."""
    text = _one_line(description.split("```")[0])
    if len(text) > MOST_WORDS:
        text = text[:MOST_WORDS].rstrip() + "…"
    for pattern, words in TOLD:
        found = re.fullmatch(pattern, text.rstrip("."), re.I)
        if found:
            return PACKAGE.sub("", found.expand(words))
    first = re.split(r"(?<=[.;:])\s(?=[A-Z])", text, maxsplit=1)[0].rstrip(".;:")
    return f"with this change: {first}" if first else "with this change"


def _original(mutant: Mutant, text: list[str]) -> str | None:
    """The code that the mutant replaced. None when its columns do not fit the source."""
    lines = text[mutant.start_line - 1 : mutant.end_line]
    if len(lines) != mutant.end_line - mutant.start_line + 1:
        return ""
    if mutant.is_whole_lines:
        return "\n".join(lines).strip()
    start = _index(lines[0], mutant.start_column, mutant.has_utf16_columns)
    end = _index(lines[-1], mutant.end_column, mutant.has_utf16_columns)
    if start is None or end is None or (len(lines) == 1 and end < start):
        return None
    lines[-1] = lines[-1][:end]
    lines[0] = lines[0][start:]
    return "\n".join(lines)


def _index(line: str, column: int, is_utf16: bool) -> int | None:
    """None for a column beyond the line, or between the two halves of a character."""
    index = column - 1
    if is_utf16 and not line.isascii():
        units = line.encode("utf-16-le", "surrogatepass")
        if not 0 <= index <= len(units) // 2:
            return None
        before = units[: 2 * index].decode("utf-16-le", "surrogatepass")
        return len(before) if line.startswith(before) else None
    return index if 0 <= index <= len(line) else None


def _surrounded(
    parts: list[tuple[str, str]], mutant: Mutant, text: list[str]
) -> list[tuple[str, str]]:
    """Some tools locate only the operator, which can be on its line more than once."""
    if mutant.is_whole_lines or mutant.start_line != mutant.end_line:
        return parts
    line = text[mutant.start_line - 1]
    start = _index(line, mutant.start_column, mutant.has_utf16_columns)
    end = _index(line, mutant.end_column, mutant.has_utf16_columns)
    if start is None or end is None:
        return parts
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
    # Lines that fit nowhere are not worth guessing about.
    vague = [] if only_changed_lines else _replaced(before, after)
    if max(len(before), len(after)) > MOST_CODE:
        return vague
    new = _tokens(after)
    lines = [_tokens(line + "\n") for line in before.split("\n")]
    old, start, end = [token for line in lines for token in line], 0, len(lines)
    matcher = _Matcher(_words(new))
    try:
        if only_changed_lines:
            old, start, end = _closest(lines, matcher)
        if max(len(old), len(new)) > MOST_TOKENS:
            return vague
        matcher.set_seq1(_words(old))
        if matcher.ratio() < (SIMILAR_LINES if only_changed_lines else SIMILAR):
            return vague
    except _TooMuch:
        return vague
    parts = []
    for kind, a, b, c, d in _tidy(_joined(matcher.get_opcodes(), old), old):
        if kind == "equal":
            # The new code's spacing, as a formatter may have joined its lines.
            parts.append(("same", "".join(new[c:d]).rstrip()))
        else:
            parts += _marked(old, a, b, new, c, d)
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


def _marked(
    old: list[str], a: int, b: int, new: list[str], c: int, d: int
) -> list[tuple[str, str]]:
    """The change from old[a:b] to new[c:d], with the spaces that each side has beside it."""
    was, now = (_has_space(old, a), _has_space(old, b)), (_has_space(new, c), _has_space(new, d))
    # Without code there is one space, not two. It goes where the other side has one.
    if a == b:
        was = (was[0] and not (now[1] and not now[0]), was[0] and now[1] and not now[0])
    if c == d:
        now = (now[0] and not (was[1] and not was[0]), now[0] and was[1] and not was[0])
    before, after = was[0] and now[0], was[1] and now[1]

    def spaced(code: str, has: tuple[bool, bool]) -> str:
        return " " * (has[0] and not before) + code.rstrip() + " " * (has[1] and not after)

    removed, added = spaced("".join(old[a:b]), was), spaced("".join(new[c:d]), now)
    return [("same", " " * before), *_inside(removed, added), ("same", " " * after)]


def _has_space(tokens: list[str], index: int) -> bool:
    """Whether there is a space in front of a token. A line break inside brackets is none."""
    if not 0 < index < len(tokens):
        return False
    last = tokens[index - 1]
    is_break = "\n" in last and (last.rstrip()[-1:] in "([{" or tokens[index][0] in ")]}")
    return last[-1].isspace() and not is_break


def _inside(removed: str, added: str) -> list[tuple[str, str]]:
    """Marks only "XX" as added when "XXname" takes the place of "name"."""
    if removed in added and re.search(r"[^\W\d]\w", removed):
        before, _, after = added.partition(removed)
        return [("ins", before), ("same", removed), ("ins", after)]
    if removed and added and _shorten(_one_line(removed)) == _shorten(_one_line(added)):
        return _replaced(removed, added)
    return [("del", removed), ("ins", added)]


def _replaced(before: str, after: str) -> list[tuple[str, str]]:
    """All of the code, or only the part that differs if both would be cut to the same text."""
    before, after = _one_line(before), _one_line(after)
    if _shorten(before) != _shorten(after) and max(len(before), len(after)) <= MOST_CODE:
        return [("del", _shorten(before)), ("ins", _shorten(after))]
    start = _shared(before, after)
    # Whole words are easier to read.
    word = re.search(r"\w+\Z", before[max(start - CONTEXT, 0) : start])
    start -= len(word[0]) if word and len(word[0]) < CONTEXT else 0
    same, before, after = before[:start], before[start:], after[start:]
    size = _shared(before[::-1], after[::-1])
    end = len(before) - size
    parts = [
        ("same", _context(same, True, False)), ("del", _shorten(before[:end])),
        ("ins", _shorten(after[: len(after) - size])), ("same", _context(before[end:], False, True)),
    ]
    return [part for part in parts if part[1]]


def _shared(one: str, other: str) -> int:
    """The length of the common start. Halving is much faster than a loop over the characters."""
    low, high = 0, min(len(one), len(other))
    while low < high:
        middle = (low + high + 1) // 2
        if one[low:middle] == other[low:middle]:
            low = middle
        else:
            high = middle - 1
    return low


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


def _closest(lines: list[list[str]], matcher: _Matcher) -> tuple[list[str], int, int]:
    """The run of lines that is most like the replacement."""
    best, found = 0.0, (0, len(lines))
    for start in range(len(lines)):
        window: list[str] = []
        for end in range(start, len(lines)):
            window += _words(lines[end])
            matcher.spend(len(window))
            matcher.set_seq1(window)
            if matcher.real_quick_ratio() > best and matcher.quick_ratio() > best:
                ratio = matcher.ratio()
                if ratio > best:
                    best, found = ratio, (start, end + 1)
            if len(window) > 2 * matcher.size:
                break
    return [token for line in lines[found[0] : found[1]] for token in line], *found


def _tokens(code: str) -> list[str]:
    """Each token keeps the space after it, so that spacing is never a difference."""
    tokens: list[str] = []
    code = code.strip() + ("\n" if code.endswith("\n") else "")
    pieces = [
        token for piece in re.split(f"({TEXT})", code)
        for token in ([piece] if re.fullmatch(MARK, piece) else TOKEN.findall(piece))
    ]
    for token in pieces:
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
