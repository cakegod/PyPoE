"""Discover wiki pages and editor maintenance tasks in wikitext."""

import re
from typing import TYPE_CHECKING, Protocol

from pypoe.support.invalid import invalid

if TYPE_CHECKING:
    from collections.abc import Iterable, Iterator


class _ListingAPI(Protocol):
    def listings(self, kind: str, **values: str | int) -> Iterable[dict[str, object]]: ...


_TASK = re.compile(
    r"\{\{\s*(?:Template:)?(?:todo|stub|needs? (?:update|verification|image|cleanup)|outdated|update|fix|verify|fact|citation needed|better source needed|math rework needed|merge(?: portions)?(?: from| to)?|incomplete|cleanup|missing (?:information|data))\s*(?=[|}])(?:[^{}]|\{\{[^{}]*\}\})*\}\}|<!--\s*(?:TODO|FIXME)\b.*?-->|^[ \t]*--[ \t]*(?:TODO|FIXME)\b[^\n]*",
    re.IGNORECASE | re.DOTALL | re.MULTILINE,
)


def tasks(text: str) -> Iterator[tuple[int, str]]:
    for match in _TASK.finditer(text):
        yield text.count("\n", 0, match.start()) + 1, " ".join(match[0].split())[:500]


def page_title(page: dict[str, object]) -> str:
    value = page.get("title")
    if not isinstance(value, str):
        invalid("Invalid wiki listing page title")
    return value


def discover(api: _ListingAPI, namespaces: Iterable[int]) -> Iterator[str]:
    for namespace in namespaces:
        for page in api.listings(
            "allpages", apnamespace=namespace, apfilterredir="nonredirects", aplimit=500
        ):
            yield page_title(page)
