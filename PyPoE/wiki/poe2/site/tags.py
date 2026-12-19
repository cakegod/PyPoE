"""Add new client tags to a literal Module:Game/tags without executing wiki Lua."""

import re

TITLE = "Module:Game/tags"
_HEADER = "local data = {\n"
_FOOTER = "}\nreturn data"
_ENTRY = re.compile(
    r"\t(?:([a-zA-Z_]\w*)|\['(\w+)'\]) = \{(?:\n\t\tname = '(?:[^'\\\n]|\\.)*',\n\t)?\},[ \t]*\n",
    re.ASCII,
)


def tag_rows(text: str) -> dict[str, str]:
    text = text.replace("\r\n", "\n").rstrip()
    if not text.startswith(_HEADER) or not text.endswith(_FOOTER):
        msg = f"{TITLE} needs a manual merge. Expected a literal tag table."
        raise ValueError(msg)
    rows: dict[str, str] = {}
    pos = len(_HEADER)
    while pos < len(text) - len(_FOOTER):
        entry = _ENTRY.match(text, pos)
        if not entry:
            msg = f"{TITLE} needs a manual merge. Unrecognised tag definition."
            raise ValueError(msg)
        key = entry[1] or entry[2]
        if key in rows:
            msg = f"{TITLE} contains duplicate tag {key}."
            raise ValueError(msg)
        rows[key] = entry[0]
        pos = entry.end()
    return rows


def merge_tags(existing: str, generated: str) -> str:
    """
    Older pages still depend on retired keys and wiki-maintained labels.

    Returns:
        The computed value.
    """
    known = tag_rows(existing)
    added = "".join(row for key, row in tag_rows(generated).items() if key not in known)
    if not added:
        return existing
    end = existing.rindex("}")
    if "\r\n" in existing:
        added = added.replace("\n", "\r\n")
    return existing[:end] + added + existing[end:]
