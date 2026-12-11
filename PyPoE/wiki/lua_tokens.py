"""Scalar and markup conversion used by the wiki Lua exporters."""

import re
from collections.abc import Mapping


def lua_format_value(key, value):
    if isinstance(value, int):
        f = "\t\t%s=%s,\n"
    else:
        f = '\t\t%s="%s",\n'
    return f % (key, value)


def format_template_module(fields: Mapping[str, object]) -> str:
    """Export template arguments as strings in a loadable Lua 5.1 data module."""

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


def markup_to_wiki(text: str):
    return re.sub(
        r"<([^>]+)>{([^}]+)}",
        lambda match: "\n".join(
            "{{c|%s|%s}}" % (match.group(1).lower(), line) for line in match.group(2).splitlines()
        ),
        text,
    )
