"""Parse tags embedded in game descriptions.

Tags have the form ``<id>`` or ``<id:parameter>`` and contain text in braces.
Nested tags can occur in a body or in an enclosing tag's parameter. A tag body
may start with ``{``; further balanced ``{...}`` pairs in the body are kept as
literal text, while an unmatched ``}`` closes the innermost open tag. Top-level
braces and single ``>`` characters in body text are literal. Double-angle
``<<...>>`` spans without inner angle brackets are literal, including colons.

Malformed or truncated markup raises ``ValueError`` with the original text:
empty or unclosed tag headers, unmatched ``<<`` or ``>>`` delimiters, and
unbalanced braces inside a tag body. Open tags at the end of the input are
closed implicitly.
"""

import re
from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Literal, NoReturn, Protocol

__all__ = ["Tag", "parse_description_tags"]


class TagHandler(Protocol):
    def __call__(self, *, hstr: str, parameter: str | None) -> str: ...


@dataclass(slots=True, eq=False)
class Tag:
    """Nested markup such as <size:45>{I have <item>{My item} for sale}."""

    id: str | None = None
    parent: "Tag | None" = field(default=None, repr=False)
    children: list["str | Tag"] = field(default_factory=list)
    parameter: str | None = None

    def append_to_children(self, text: str) -> None:
        if self.children and isinstance(self.children[-1], str):
            self.children[-1] += text
        else:
            self.children.append(text)

    def root(self) -> "Tag":
        node = self
        while node.parent is not None:
            node = node.parent
        return node

    def handle_tags(self, handlers: Mapping[str, TagHandler]) -> str:
        text = "".join(
            child if isinstance(child, str) else child.handle_tags(handlers)
            for child in self.children
        )
        return text if self.id is None else handlers[self.id](hstr=text, parameter=self.parameter)


# Single brackets delimit tags, while Harbinger <<words>> stay literal. Every
# character matches one alternative so malformed markup cannot truncate input.
_TOKEN = re.compile(r"<<[^<>]*>>|<<|>>|<|>|[{}:]|[^<>{}:]+")


@dataclass(slots=True)
class _Frame:
    tag: Tag
    mode: Literal["body", "id", "parameter"] = "body"
    root: bool = False
    body_pending: bool = False
    brace_depth: int = 0


class _TagParser:
    """State machine for the description markup grammar."""

    text: str
    root: Tag
    frames: list[_Frame]
    pos: int

    def __init__(self, text: str) -> None:
        self.text = text
        self.root = Tag()
        self.frames = [_Frame(self.root, root=True)]
        self.pos = 0

    def fail(self, message: str) -> NoReturn:
        raise ValueError(f"{message} in description text: {self.text!r}")

    @property
    def frame(self) -> _Frame:
        return self.frames[-1]

    def parse(self) -> Tag:
        while self.pos < len(self.text):
            match = _TOKEN.match(self.text, self.pos)
            if match is None:
                self.fail("Could not parse description text")
            part = match[0]
            self.pos = match.end()
            self._consume(part)
        if any(frame.mode != "body" for frame in self.frames):
            self.fail("Unclosed description tag")
        if any(frame.brace_depth for frame in self.frames):
            self.fail("Unbalanced opening brace")
        return self.root

    def _consume(self, part: str) -> None:
        if part == "<<":
            self.fail("Unclosed literal double-angle tag")
        if part == ">>":
            self.fail("Unmatched closing double angle")
        if part.startswith("<<"):
            self._append_token(part)
            return
        handlers = {
            "<": self._open_tag,
            ">": self._close_angle,
            ":": self._colon,
            "{": self._open_brace,
            "}": self._close_brace,
        }
        handler = handlers.get(part)
        if handler is not None:
            handler()
            return
        self._append_token(part)

    def _append_token(self, token: str) -> None:
        frame = self.frame
        if frame.mode == "body":
            frame.body_pending = False
            frame.tag.append_to_children(token)
        elif frame.mode == "id":
            if frame.tag.id is None:
                frame.tag.id = token
            else:
                self.fail("Malformed description tag name")
        else:
            frame.tag.parameter = token

    def _open_tag(self) -> None:
        frame = self.frame
        if frame.mode == "id":
            self.fail("Malformed nested description tag")
        tag = Tag(parent=frame.tag)
        frame.tag.children.append(tag)
        self.frames.append(_Frame(tag=tag, mode="id"))

    def _close_angle(self) -> None:
        frame = self.frame
        if frame.mode == "body":
            frame.tag.append_to_children(">")
            return
        if frame.mode == "id" and frame.tag.id is None:
            self.fail("Empty description tag")
        frame.mode = "body"
        frame.body_pending = True

    def _colon(self) -> None:
        frame = self.frame
        if frame.mode == "body":
            frame.tag.append_to_children(":")
        elif frame.mode == "id":
            if frame.tag.id is None:
                self.fail("Description tag is missing a name")
            frame.mode = "parameter"

    def _open_brace(self) -> None:
        frame = self.frame
        if frame.mode != "body":
            self.fail("Unexpected opening brace in description tag")
        if frame.root:
            frame.tag.append_to_children("{")
        elif frame.body_pending:
            frame.body_pending = False
        else:
            frame.tag.append_to_children("{")
            frame.brace_depth += 1

    def _close_brace(self) -> None:
        frame = self.frame
        if frame.mode != "body":
            self.fail("Unexpected closing brace in description tag")
        if frame.root:
            frame.tag.append_to_children("}")
        elif frame.body_pending:
            self._close_frame()
        elif frame.brace_depth:
            frame.tag.append_to_children("}")
            frame.brace_depth -= 1
        else:
            self._close_frame()

    def _close_frame(self) -> None:
        closed = self.frames.pop()
        if closed.root:
            self.fail("Unexpected root frame close")


def parse_description_tags(text: str) -> Tag:
    """Parse description text, preserving literals and rejecting malformed markup.

    Returns:
        The computed value.
    """
    if not text:
        return Tag()
    return _TagParser(text).parse()
