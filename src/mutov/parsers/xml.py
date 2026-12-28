"""Reads XML as a stream of events.

Security: reports are untrusted. Entity declarations are refused, because they can expand to
gigabytes or read files. A plain DOCTYPE is fine, as real reports have one, but the DTD that it
names is never loaded.
"""

from collections.abc import Iterator
from typing import NamedTuple
from xml.parsers import expat

from mutov.model import InputError

DEEPEST = 200
CHUNK = 1 << 16


class Event(NamedTuple):
    is_start: bool
    name: str
    attributes: dict[str, str]
    """Only at the start of an element."""
    text: str
    """Only at the end of an element. Text before a child element is left out."""


def events(data: bytes | str) -> Iterator[Event]:
    if isinstance(data, str):
        parser = expat.ParserCreate("utf-8")
        data = data.encode("utf-8", "replace")
    else:
        parser = expat.ParserCreate()
    parser.buffer_text = True
    ready: list[Event] = []
    text: list[str] = []
    depth = 0

    def start(name: str, attributes: dict[str, str]) -> None:
        nonlocal depth
        depth += 1
        if depth > DEEPEST:
            raise InputError(f"The XML is nested more than {DEEPEST} levels deep.")
        text.clear()
        ready.append(Event(True, name, attributes, ""))

    def end(name: str) -> None:
        nonlocal depth
        depth -= 1
        ready.append(Event(False, name, {}, "".join(text)))
        text.clear()

    def refuse(*_: object) -> None:
        raise InputError(
            "The XML declares entities. No supported tool writes these, and they can be used "
            "for attacks, so the report is refused."
        )

    parser.StartElementHandler = start
    parser.EndElementHandler = end
    parser.CharacterDataHandler = text.append
    parser.EntityDeclHandler = refuse
    try:
        for position in range(0, len(data) + 1, CHUNK):
            chunk = data[position : position + CHUNK]
            parser.Parse(chunk, position + CHUNK > len(data))
            yield from ready
            ready.clear()
    except (expat.ExpatError, LookupError, ValueError) as error:
        raise InputError(f"The XML is not valid: {error}. The report may be cut off.") from error
