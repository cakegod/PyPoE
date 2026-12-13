"""Case-insensitive discovery without guessing which record to export."""

import re
from collections.abc import Iterable, Sequence
from difflib import get_close_matches


class NoNameMatches(ValueError):
    """A search completed on a populated source but found no matching names."""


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


def exact_names(
    terms: Sequence[str], available: set[str], help_text: str, *, join_words: bool = True
) -> list[str]:
    """Match unambiguous capitalization; only legacy callers join bare words."""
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
            if join_words and len(terms) > 1 and all(" " not in word for word in terms):
                phrase = " ".join(terms)
                if combined := match(phrase):
                    return [combined]
                if not any(word.casefold() in folded for word in terms):
                    term = phrase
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
