"""Parse tags embedded in game descriptions."""

import re
from collections.abc import Mapping
from typing import Protocol

from PyPoE.support.mixins import ReprMixin

__all__ = ["Tag", "parse_description_tags"]


class TagHandler(Protocol):
    """
    Callable turning the contents of a single tag into text.

    Both arguments are passed as keyword arguments and the returned string
    replaces the tag (including its children) in the flattened text.
    """

    def __call__(self, *, hstr: str, parameter: str | None) -> str: ...


class Tag(ReprMixin):
    """
    Represents a tag in PoE texts.

    For example:
        <size:45>{I have <item>{My item} for sale}

        tag.id = 'size'
        tag.parent = None
        tag.children = ['I have ', <Tag object>, ' for sale']
        tag.parameter = '45'

    Parameters
    ----------
    id
        identifier string of the tag
    parent
        parent Tag instance if any
    children
        list of child strings or tag instances
    parameter
        parameter specified in the text to this tag if any

    """

    __slots__ = ["id", "parent", "parameter", "children"]

    _REPR_ARGUMENTS_IGNORE = {"parent"}

    id: str | None
    parent: "Tag | None"
    parameter: str | None
    children: list["str | Tag"]

    def __init__(
        self,
        id: str | None = None,
        parent: "Tag | None" = None,
        children: list["str | Tag"] | None = None,
        parameter: str | None = None,
    ) -> None:
        """
        Parameters
        ----------
        id
            identifier string of the tag
        parent
            parent Tag instance if any
        children
            list of child strings or tag instances
        parameter
            parameter specified in the text to this tag if any
        """
        self.id: str | None = id
        self.parent: Tag | None = parent
        self.parameter: str | None = parameter
        self.children: list[str | Tag] = [] if children is None else children

    def append_to_children(self, text: str) -> None:
        """
        Appends a given text to the children attribute

        Parameters
        ----------
        text
            Text to append to the children
        """
        if not self.children or isinstance(self.children[-1], Tag):
            self.children.append(text)
        else:
            self.children[-1] += text

    def root(self) -> "Tag":
        """
        Returns the root Tag node

        Returns
        -------
        Tag
            root node
        """
        node = self
        while node.parent is not None:
            node = node.parent

        return node

    def handle_tags(self, handlers: Mapping[str, TagHandler]) -> str:
        """
        Handle this and child tags with the handlers passed to this function.

        Parameters
        ----------
        handlers
            Mapping containing a mapping of handler ids to callables that
            handle them.

            The callable will be passed two keyword parameters:
                hstr - the current contained string for the parameter to handle
                parameter - any parameters passed to the tag (may be None)

        Returns
        -------
            The handled string

        Raises
        ------
        KeyError
            if a id is not present in the handlers parameter
        """
        out_str = "".join(
            [
                item.handle_tags(handlers=handlers) if isinstance(item, Tag) else item
                for item in self.children
            ]
        )
        if self.id is None:
            return out_str
        else:
            return handlers[self.id](hstr=out_str, parameter=self.parameter)


# Single brackets delimit tags, while Harbinger <<words>> stay literal.
_TOKEN = re.compile(r"(?<!<)<(?!<)|(?<!>)>(?!>)|[{}:]|[^<>{}:]+|<<[^<>{}:]+>>")
_TOKEN_KINDS = {"<": "lt", ">": "gt", "{": "lbrace", "}": "rbrace", ":": "colon"}


def _tokenise(text: str) -> list[tuple[str, str]]:
    """Stop at the first unrecognized character, without skipping ahead."""
    tokens = []
    position = 0
    while position < len(text):
        match = _TOKEN.match(text, position)
        if match is None:
            break
        token = match[0]
        tokens.append((_TOKEN_KINDS.get(token, "text"), token))
        position = match.end()
    return tokens


def parse_description_tags(text: str) -> Tag:
    """
    Parses a text containing description tags into Tag classes which
    can be used for further handling.

    Parameters
    ----------
    text
        The text to parse

    Returns
    -------
        the parsed text as Tag class (with no id)
    """

    # Keep one mode per open tag. The root is always body text, where
    # braces (including format placeholders) are literal.
    modes = ["body"]
    out = last = Tag()
    for kind, token_text in _tokenise(text):
        if kind == "lt":
            modes.append("id")
        elif kind == "gt":
            modes[-1] = "body"
        elif kind == "lbrace" and len(modes) > 1:
            continue
        elif kind == "rbrace" and len(modes) > 1:
            modes.pop()
            if last.parent is None:
                raise ValueError(f"Unbalanced closing brace in description text: {text!r}")
            last = last.parent
        elif modes[-1] == "body":
            last.append_to_children(token_text)
        elif kind == "colon":
            modes[-1] = "parameter"
        elif modes[-1] == "parameter":
            last.parameter = token_text
        else:
            tag = Tag(id=token_text, parent=last)
            last.children.append(tag)
            last = tag
    return out
