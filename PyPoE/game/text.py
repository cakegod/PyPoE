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


def parse_description_tags(text: str) -> Tag:
    """Parse description text, preserving literals and rejecting malformed markup.

    Returns:
        The computed value.
    """
    root = Tag()
    if not text:
        return root

    def fail(message: str) -> NoReturn:
        msg = f"{message} in description text: {text!r}"
        raise ValueError(msg)

    frames = [_Frame(root, root=True)]
    pos = 0
    while pos < len(text):
        match = _TOKEN.match(text, pos)
        if match is None:
            fail("Could not parse description text")
        part = match[0]
        pos = match.end()
        frame = frames[-1]
        if part == "<<":
            fail("Unclosed literal double-angle tag")
        if part == ">>":
            fail("Unmatched closing double angle")
        if part.startswith("<<"):
            token = part
        elif part == "<":
            if frame.mode == "id":
                fail("Malformed nested description tag")
            tag = Tag(parent=frame.tag)
            frame.tag.children.append(tag)
            frames.append(_Frame(tag=tag, mode="id"))
            continue
        elif part == ">":
            if frame.mode == "body":
                frame.tag.append_to_children(">")
                continue
            if frame.mode == "id" and frame.tag.id is None:
                fail("Empty description tag")
            frame.mode = "body"
            frame.body_pending = True
            continue
        elif part == ":":
            if frame.mode == "body":
                frame.tag.append_to_children(":")
            elif frame.mode == "id":
                if frame.tag.id is None:
                    fail("Description tag is missing a name")
                frame.mode = "parameter"
            continue
        elif part == "{":
            if frame.mode != "body":
                fail("Unexpected opening brace in description tag")
            if frame.root:
                frame.tag.append_to_children("{")
            elif frame.body_pending:
                frame.body_pending = False
            else:
                frame.tag.append_to_children("{")
                frame.brace_depth += 1
            continue
        elif part == "}":
            if frame.mode != "body":
                fail("Unexpected closing brace in description tag")
            if frame.root:
                frame.tag.append_to_children("}")
            elif frame.body_pending:
                closed = frames.pop()
                if closed.root:
                    fail("Unexpected root frame close")
            elif frame.brace_depth:
                frame.tag.append_to_children("}")
                frame.brace_depth -= 1
            else:
                closed = frames.pop()
                if closed.root:
                    fail("Unexpected root frame close")
            continue
        else:
            token = part

        if frame.mode == "body":
            frame.body_pending = False
            frame.tag.append_to_children(token)
        elif frame.mode == "id":
            if frame.tag.id is None:
                frame.tag.id = token
            else:
                fail("Malformed description tag name")
        else:
            frame.tag.parameter = token

    if any(frame.mode != "body" for frame in frames):
        fail("Unclosed description tag")
    if any(frame.brace_depth for frame in frames):
        fail("Unbalanced opening brace")
    return root
