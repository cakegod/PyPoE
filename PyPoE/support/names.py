"""Case-insensitive discovery without guessing which record to export."""

from collections.abc import Iterable
from difflib import get_close_matches


def suggestion(query: str, names: Iterable[str]) -> str:
    canonical = {name.casefold(): name for name in sorted(names)}
    matches = get_close_matches(query.casefold(), canonical, n=1, cutoff=0.67)
    return f" Did you mean {canonical[matches[0]]}?" if matches else ""


def matching_names(names: Iterable[str], query: str | None, label: str) -> list[str]:
    choices = sorted(set(names))
    needle = (query or "").casefold()
    matches = [name for name in choices if needle in name.casefold()]
    if not matches:
        if not choices:
            raise ValueError(f"No {label} names available.")
        hint = suggestion(needle, choices) or " Try a shorter search or omit it."
        raise ValueError(f"No {label} names match {query!r}.{hint}")
    return matches
