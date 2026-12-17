"""Parse tags embedded in game descriptions."""

import re
from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Protocol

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


# Single brackets delimit tags, while Harbinger <<words>> stay literal.
_TOKEN = re.compile(r"(?<!<)<(?!<)|(?<!>)>(?!>)|[{}:]|[^<>{}:]+|<<[^<>{}:]+>>")


def parse_description_tags(text: str) -> Tag:
    """Parse one part at a time, stopping at the first malformed delimiter."""
    root = node = Tag()
    if "<" not in text and ">" not in text:
        if text:
            root.children.append(text)
        return root

    # A nested tag can occur inside its parent's parameter. Only braces
    # inside a tag delimit its body; top-level placeholders stay literal.
    modes = ["body"]
    pos = 0
    while match := _TOKEN.match(text, pos):
        part = match[0]
        pos = match.end()
        if part == "<":
            modes.append("id")
        elif part == ">":
            modes[-1] = "body"
        elif part == "{" and len(modes) > 1:
            continue
        elif part == "}" and len(modes) > 1:
            modes.pop()
            if node.parent is None:
                raise ValueError(f"Unbalanced closing brace in description text: {text!r}")
            node = node.parent
        elif modes[-1] == "body":
            node.append_to_children(part)
        elif part == ":":
            modes[-1] = "parameter"
        elif modes[-1] == "parameter":
            node.parameter = part
        else:
            tag = Tag(part, node)
            node.children.append(tag)
            node = tag
    return root
