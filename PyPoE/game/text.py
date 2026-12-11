"""Utilities for dealing with certain text/string related tasks in regards to PoE.

Documentation
===============================================================================

.. autoclass:: Tag

.. autoclass:: TagHandler

.. autofunction:: parse_description_tags
"""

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
        if self.children:
            if isinstance(self.children[-1], Tag):
                self.children.append(text)
            else:
                self.children[-1] += text
        else:
            self.children.append(text)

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


# Token kinds mapped to the pattern matching them. Patterns are tried in
# order at every position, i.e. the first pattern that matches wins.
_TOKEN_PATTERNS: tuple[tuple[str, str], ...] = (
    (r"(?<!<)<(?!<)", "lt"),
    (r"(?<!>)>(?!>)", "gt"),
    (r"\{", "lbrace"),
    (r"\}", "rbrace"),
    (r":", "colon"),
    (r"[^<>\{\}:]+", "text"),
    # Harbinger stuff
    (r"<<[^<>\{\}:]+>>", "text"),
)

_COMPILED_TOKEN_PATTERNS: tuple[tuple[re.Pattern[str], str], ...] = tuple(
    (re.compile(pattern, re.UNICODE | re.MULTILINE), kind) for pattern, kind in _TOKEN_PATTERNS
)


def _tokenise(text: str) -> list[tuple[str, str]]:
    """
    Splits the given text into (token kind, matched text) pairs.

    This replaces the ``re.Scanner`` setup used previously (``re.Scanner`` is
    not part of the standard library typeshed stubs). Scanning stops at the
    first character no pattern matches, like ``re.Scanner`` does.

    Parameters
    ----------
    text
        The text to tokenise

    Returns
    -------
        list of (token kind, matched text) pairs
    """
    tokens: list[tuple[str, str]] = []
    position = 0
    while position < len(text):
        for pattern, kind in _COMPILED_TOKEN_PATTERNS:
            match = pattern.match(text, position)
            if match is not None:
                tokens.append((kind, match.group(0)))
                position = match.end()
                break
        else:
            break

    return tokens


def parse_description_tags(text: str) -> Tag:
    """
    Parses a text containing description tags into :class:`Tag` classes which
    can be used for further handling.

    Parameters
    ----------
    text
        The text to parse

    Returns
    -------
        the parsed text as Tag class (with no id)
    """

    has_tag = [False]
    parameter = [False]
    in_tag = [False]
    depth = 0
    out = Tag(id=None)
    last: Tag = out

    for kind, token_text in _tokenise(text):
        if kind == "lt":
            depth += 1
            in_tag.append(True)
            has_tag.append(True)
            parameter.append(False)
        elif kind == "gt":
            in_tag[depth] = False
            parameter[depth] = False
        elif kind == "lbrace":
            # Inside a tag the brace starts the tag contents
            if not has_tag[depth]:
                last.append_to_children(token_text)
        elif kind == "rbrace":
            if has_tag[depth]:
                del in_tag[depth]
                del parameter[depth]
                del has_tag[depth]
                parent = last.parent
                if parent is None:
                    raise ValueError(f"Unbalanced closing brace in description text: {text!r}")
                last = parent
                depth -= 1
            else:
                last.append_to_children(token_text)
        elif kind == "colon":
            if in_tag[depth]:
                parameter[depth] = True
            elif last.children and isinstance(last.children[-1], str):
                last.children[-1] += token_text
            else:
                last.append_to_children(token_text)
        elif kind == "text":
            if in_tag[depth]:
                if parameter[depth]:
                    last.parameter = token_text
                else:
                    tag = Tag(id=token_text, parent=last)
                    last.children.append(tag)
                    last = tag
            else:
                last.append_to_children(token_text)

    return out
