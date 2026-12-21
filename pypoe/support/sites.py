"""Fixed English MediaWiki endpoints. Never accept a credential destination from a file."""

from dataclasses import dataclass, field
from types import MappingProxyType
lazy from collections.abc import Mapping
lazy from pathlib import Path

from pypoe.support.paths import DEFAULT_CACHE_POE2

DEFAULT_WIKI_CACHE = DEFAULT_CACHE_POE2 / "wiki-pages.sqlite3"
POE2_GAME = 2

_COMMON = {
    0: "",
    10: "Template",
    828: "Module",
    10002: "Passive Skill",
    10004: "Modifier",
    10006: "Monster",
    10008: "Stat",
    10010: "Skill",
    10012: "Area",
    10014: "Guide",
    10016: "Map",
    14: "Category",
    12: "Help",
    8: "MediaWiki",
    274: "Widget",
    6: "File",
}


@dataclass(frozen=True, slots=True)
class Site:
    game: int
    domain: str
    project: str
    extra: str
    namespaces: Mapping[int, str] = field(init=False, compare=False)
    prefixes: Mapping[str, int] = field(init=False, compare=False)

    def __post_init__(self) -> None:
        names = {**_COMMON, 4: self.project, 10000: self.extra}
        object.__setattr__(self, "namespaces", MappingProxyType(names))
        object.__setattr__(
            self,
            "prefixes",
            MappingProxyType({name.casefold(): ns for ns, name in names.items() if bool(name)}),
        )

    @property
    def label(self) -> str:
        return "PoE2Wiki" if self.game == POE2_GAME else "PoEWiki"

    @property
    def live(self) -> str:
        return "Live " + self.label

    def owns_report(self, report: Mapping[str, object]) -> bool:
        """Only legacy PoE 2 previews can lack a game and an endpoint.

        Returns:
            The computed value."""
        if "game" not in report and "site" not in report:
            return self.game == POE2_GAME and report.get("mode") == "preview"
        game = report.get("game")
        return isinstance(game, int) and game == self.game and report.get("site") == self.api

    @property
    def origin(self) -> str:
        return "https://www." + self.domain

    @property
    def api(self) -> str:
        return self.origin + "/api.php"

    @property
    def env(self) -> str:
        return "PYPOE" if self.game == POE2_GAME else "PYPOE1"

    def state(self, root: Path) -> Path:
        # Keep existing PoE 2 history and caches in place.
        return root if self.game == POE2_GAME else root / self.domain

    def cache_path(self, cache: Path) -> Path:
        """Keep an explicit cache path; namespace only the shared default cache for PoE 1.

        Returns:
            The computed value."""
        cache = cache.expanduser()
        if self.game == 1 and cache.absolute() == DEFAULT_WIKI_CACHE.expanduser().absolute():
            return self.state(cache.parent) / cache.name
        return cache

    def normalize(self, name: str) -> tuple[str, int]:
        """Match namespaces and first letters without folding the whole article name.

        Returns:
            The computed value."""
        name = " ".join(name.replace("_", " ").strip().lstrip(":").split())
        prefix, sep, rest = name.partition(":")
        ns = self.prefixes.get(prefix.casefold(), 0) if bool(sep) else 0
        if bool(ns):
            name = rest.strip()
        name = name[:1].upper() + name[1:]
        return (f"{self.namespaces[ns]}:{name}" if bool(ns) else name), ns


POE1 = Site(1, "poewiki.net", "Path of Exile Wiki", "Mastery")
POE2 = Site(2, "poe2wiki.net", "Path of Exile 2 Wiki", "Buff")
SITES = {1: POE1, 2: POE2}
normalize_title = POE2.normalize
