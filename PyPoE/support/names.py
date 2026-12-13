"""Case-insensitive discovery without guessing which record to export."""

import re
from collections.abc import Iterable, Sequence
from difflib import get_close_matches
from unicodedata import category


class NoNameMatches(ValueError):
    """A search completed on a populated source but found no matching names."""


def is_local_literal(value: str) -> bool:
    """Allow French nonbreaking spaces in local labels and paths, without changing either."""
    return value.isprintable() or all(c.isprintable() or c in "\u00a0\u202f" for c in value)


def is_local_label(value: str) -> bool:
    """A selectable name needs a base character, not just spaces and combining marks."""
    return is_local_literal(value) and any(
        not char.isspace() and not category(char).startswith("M") for char in value
    )


def checked_local_name(name: str) -> str:
    """Check a selectable game name before normalization or newline serialization."""
    if not is_local_label(name):
        raise ValueError(
            "A local item or gem name is blank or contains unsafe characters.\n"
            "Check the selected game files, patch and language."
        )
    return name


def id_words(identifier: str) -> str:
    """Turn the last part of a client ID into a readable label."""
    stem = identifier.rsplit("/", 1)[-1]
    return re.sub(r"(?<=[a-z])(?=[A-Z0-9])", " ", stem).replace("_", " ")


def suggestion(query: str, names: Iterable[str]) -> str:
    canonical = {name.casefold(): name for name in sorted(names)}
    matches = get_close_matches(query.casefold(), canonical, n=1, cutoff=0.67)
    return f" Did you mean {canonical[matches[0]]}?" if matches else ""


def matching_names(names: Iterable[str], query: str | None, label: str) -> list[str]:
    def order(name: str):
        # Show level 2 before level 10.
        return [
            int(part) if i % 2 else part.casefold()
            for i, part in enumerate(re.split(r"(\d+)", name))
        ], name

    def compact(name: str) -> str:
        return re.sub(r"[\W_]", "", name.casefold())

    choices = set(names)
    needle = (query or "").casefold()
    matches = {name for name in choices if needle in name.casefold()}
    if plain := compact(needle):
        if matches:
            # Don't let an unrelated substring hide the full name, e.g. Bleed I.
            matches.update(name for name in choices if compact(name) == plain)
        else:
            matches = {name for name in choices if plain in compact(name)}
    if not matches:
        if not choices:
            raise ValueError(f"No {label} names available.")
        hint = suggestion(needle, choices) or " Try a shorter search or omit it."
        raise NoNameMatches(f"No {label} names match {query!r}.{hint}")
    return sorted(matches, key=order)


def exact_names(terms: Sequence[str], available: set[str], help_text: str) -> list[str]:
    """Match each operand independently, allowing unambiguous capitalization."""
    if all(term in available for term in terms):
        return list(terms)
    folded: dict[str, list[str]] = {}
    for name in available:
        folded.setdefault(name.casefold(), []).append(name)

    def match(term: str) -> str | None:
        if term in available:
            return term
        choices = folded.get(term.casefold(), [])
        if len(choices) > 1:
            raise ValueError(f"Use the exact spelling for {term!r}: {', '.join(sorted(choices))}")
        return choices[0] if choices else None

    names = []
    for term in terms:
        name = match(term)
        if not name:
            variants = sorted(
                n for n in available if n.casefold().startswith(term.casefold() + " (")
            )
            if variants:
                options = "\n  ".join(variants)
                raise ValueError(f"Choose a version of {term!r}.\n  {options}")
            raise ValueError(
                f"No matching export for {term!r}.{suggestion(term, available)}\n{help_text}"
            )
        names.append(name)
    return names
