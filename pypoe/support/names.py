"""Case-insensitive discovery without guessing which record to export."""

import re
from difflib import get_close_matches
from functools import lru_cache
from typing import TYPE_CHECKING
from unicodedata import category, combining, normalize

if TYPE_CHECKING:
    from collections.abc import Iterable, Mapping, Sequence
    from collections.abc import Set as AbstractSet


class NoNameMatchesError(ValueError):
    """A search completed on a populated source but found no matching names."""


NoNameMatches = NoNameMatchesError


def is_local_literal(value: str) -> bool:
    """Allow French nonbreaking spaces in local labels and paths, without changing either.

    Returns:
        The computed value.
    """
    return value.isprintable() or all(c.isprintable() or c in "\u00a0\u202f" for c in value)


def is_local_label(value: str) -> bool:
    """A selectable name needs a base character, not just spaces and combining marks.

    Returns:
        The computed value.
    """
    return is_local_literal(value) and any(
        not char.isspace() and not category(char).startswith("M") for char in value
    )


def checked_local_name(name: str) -> str:
    """Check a selectable game name before normalization or newline serialization.

    Returns:
        The computed value.

    Raises:
        ValueError: Raised when the operation cannot complete.
    """
    if not is_local_label(name):
        msg = (
            "A local item or gem name is blank or contains unsafe characters.\n"
            "Check the selected game files, patch and language."
        )
        raise ValueError(msg)
    return name


def id_words(identifier: str) -> str:
    """Turn the last part of a client ID into a readable label.

    Returns:
        The computed value.
    """
    stem = identifier.rsplit("/", 1)[-1]
    return re.sub(r"(?<=[a-z])(?=[A-Z0-9])", " ", stem).replace("_", " ")


def suggestion(query: str, names: Iterable[str]) -> str:
    canonical = {name.casefold(): name for name in sorted(names)}
    matches = get_close_matches(query.casefold(), canonical, n=1, cutoff=0.67)
    return f" Did you mean {canonical[matches[0]]}?" if bool(matches) else ""


@lru_cache(maxsize=16384)
def _search_key(value: str) -> tuple[str, str]:
    # The browser searches the same labels on every keystroke. Keep original
    # spelling and punctuation for display and exact export.
    folded = "".join(c for c in normalize("NFD", value.casefold()) if not bool(combining(c)))
    return folded, re.sub(r"[\W_]", "", folded)


def search_ranks(
    names: Iterable[str],
    query: str,
    *,
    table: bool = False,
    aliases: Mapping[str, str] | None = None,
) -> dict[str, int]:
    """Rank current names once, including any hits via an old name.

    Returns:
        The computed value.
    """
    needle, plain = _search_key(query.strip())
    if not bool(needle):
        return dict.fromkeys(names, 0)
    words = needle.split()
    literal: dict[str, int] = {}
    compact: dict[str, int] = {}
    full: dict[str, int] = {}
    terms: dict[str, int] = {}
    for name in names:
        text, key = _search_key(name)
        if needle in text:
            exact = text == needle or (table and text.removesuffix(".dat") == needle)
            literal[name] = 0 if exact else 1
        elif bool(plain) and plain in key:
            compact[name] = 1
            if plain == key:
                full[name] = 0
        elif len(words) > 1 and all(word in text for word in words):
            terms[name] = 1
    # BleedI should still find Bleed I alongside Bleeding Concoction. An
    # exact match already present takes precedence over alternate spellings,
    # and punctuation-insensitive exact matches outrank substring hits.
    if bool(literal) and 0 not in literal.values():
        literal.update(full)
    matches: dict[str, int] = literal or compact or terms
    if bool(aliases):
        _merge_aliases(matches, aliases, query, needle, plain)
    return matches


def _merge_aliases(
    matches: dict[str, int],
    aliases: Mapping[str, str],
    query: str,
    needle: str,
    plain: str,
) -> None:
    # A partial compact alias is a fallback. It must not crowd out
    # direct hits for the current names.
    direct = bool(matches)
    for alias, score in search_ranks(aliases, query).items():
        text, key = _search_key(alias)
        if direct and needle not in text and plain != key:
            continue
        target = aliases[alias]
        rank = 0 if (score == 0 or (bool(plain) and plain == key)) else 2
        matches[target] = min(matches.get(target, rank), rank)


def matching_names(
    names: Iterable[str], query: str | None, label: str, *, aliases: Mapping[str, str] | None = None
) -> list[str]:
    def order(name: str) -> tuple[list[object], str]:
        # Show level 2 before level 10.
        return [
            int(part) if bool(i % 2) else part.casefold()
            for i, part in enumerate(re.split(r"(\d+)", name))
        ], name

    choices = set(names)
    matches = search_ranks(choices, query or "", table=label == "table", aliases=aliases)
    if not bool(matches):
        if not bool(choices):
            raise ValueError(f"No {label} names available.")
        hint = suggestion(query or "", choices) or " Try a shorter search or omit it."
        raise NoNameMatchesError(f"No {label} names match {query!r}.{hint}")
    return sorted(matches, key=lambda name: (matches[name], order(name)))


def exact_names(terms: Sequence[str], available: AbstractSet[str], help_text: str) -> list[str]:
    """Match each operand independently, allowing unambiguous capitalization.

    Returns:
        The computed value.

    Raises:
        ValueError: Raised when the operation cannot complete.
    """
    folded: dict[str, list[str]] = {term.casefold(): [] for term in terms if term not in available}
    if not bool(folded):
        return list(terms)
    for name in available:
        if (bucket := folded.get(name.casefold())) is not None:
            bucket.append(name)

    names: list[str] = []
    for term in terms:
        choices = (term,) if term in available else folded[term.casefold()]
        if len(choices) > 1:
            raise ValueError(f"Use the exact spelling for {term!r}: {', '.join(sorted(choices))}")
        if bool(bool(choices) and choices[0]):
            names.append(choices[0])
            continue
        prefix = term.casefold() + " ("
        variants = sorted(n for n in available if n.casefold().startswith(prefix))
        if bool(variants):
            options = "\n  ".join(variants)
            raise ValueError(f"Choose a version of {term!r}.\n  {options}")
        raise ValueError(
            f"No matching export for {term!r}.{suggestion(term, available)}\n{help_text}"
        )
    return names
