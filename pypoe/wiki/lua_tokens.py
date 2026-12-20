"""Scalar and markup conversion used by the wiki Lua exporters."""

import re
lazy from collections.abc import Mapping

_LUA_KEYWORDS = frozenset(
    [
        "and",
        "break",
        "do",
        "else",
        "elseif",
        "end",
        "false",
        "for",
        "function",
        "goto",
        "if",
        "in",
        "local",
        "nil",
        "not",
        "or",
        "repeat",
        "return",
        "then",
        "true",
        "until",
        "while",
    ]
)


def _quoted(text: str, quote: str) -> str:
    text = text.replace("\\", "\\\\").replace(quote, "\\" + quote)
    return quote + text.replace("\n", r"\n").replace("\r", r"\r") + quote


def module_key(key: object, quote: str) -> str:
    """Only portable Lua identifiers can be used as bare table keys.

    Returns:
        The computed value."""
    text = str(key)
    if text.isascii() and text.isidentifier() and text not in _LUA_KEYWORDS:
        return text
    return f"[{_quoted(text, quote)}]"


def module_string(text: str, quote: str, *, br: bool) -> str:
    """Apply wiki line breaks to display values, never to lookup keys.

    Returns:
        The computed value."""
    if br:
        text = text.replace("\n", "<br>")
    return _quoted(text.replace("\r", ""), quote)


def format_template_module(fields: Mapping[str, object]) -> str:
    """Export template arguments as strings in a loadable Lua 5.1 data module.

    Returns:
        The computed value."""

    def quote(text: str) -> str:
        return (
            '"'
            + re.sub(
                r'[\x00-\x1f\x7f"\\]',
                lambda match: "\\" + f"{ord(match[0]):03d}",
                text,
            )
            + '"'
        )

    out = ["return {\n"]
    out.extend(
        f"    [{quote(key)}] = {quote(str(value))},\n"
        for key, value in fields.items()
        if value is not None
    )
    out.append("}")
    return "".join(out)


def markup_to_wiki(text: str) -> str:
    return re.sub(
        r"<([^>]+)>{([^}]+)}",
        lambda match: "\n".join(
            f"{{{{c|{match.group(1).lower()}|{line}}}}}" for line in match.group(2).splitlines()
        ),
        text,
    )
