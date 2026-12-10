"""Scalar and markup conversion used by the wiki Lua exporters."""

import re


def lua_format_value(key, value):
    if isinstance(value, int):
        f = "\t\t%s=%s,\n"
    else:
        f = '\t\t%s="%s",\n'
    return f % (key, value)


def markup_to_wiki(text: str):
    return re.sub(
        r"<([^>]+)>{([^}]+)}",
        lambda match: "\n".join(
            "{{c|%s|%s}}" % (match.group(1).lower(), line) for line in match.group(2).splitlines()
        ),
        text,
    )
