"""Exact item exceptions shared by selection, page naming and inventory art."""

from dataclasses import dataclass
from typing import TYPE_CHECKING

from pypoe.wiki.selection import ItemExclusions

if TYPE_CHECKING:
    from collections.abc import Collection, Iterable, Iterator, Mapping


@dataclass(frozen=True, slots=True)
class ItemRule:
    """English title decisions are independent of shared icons and visibility.

    A missing qualifier uses normal disambiguation. An empty one chooses the base name.
    """

    qualifier: str | None = None
    icon: str | None = None
    name: str | None = None
    page: str | None = None
    exclude: bool = False

    @property
    def suffix(self) -> str | None:
        return f" ({self.qualifier})" if bool(self.qualifier) else self.qualifier


DEFAULT = ItemRule()


def family(
    prefix: str, members: str | Iterable[str | int], *, tiers: Collection[int | str] = ("",)
) -> Iterator[str]:
    """Expand only the listed members and tiers, preserving the client's case.

    Yields:
        The generated values."""
    for member in members.split() if isinstance(members, str) else members:
        for tier in tiers:
            yield f"{prefix}{member}{tier}"


def item_rules(
    overrides: Mapping[str, ItemRule],
    *,
    excluded: Iterable[str],
    classes: Collection[str],
    patterns: Mapping[str, Collection[str]],
) -> tuple[dict[str, ItemRule], ItemExclusions]:
    """Paths are relative to Metadata/Items unless the client spells the root differently.

    Returns:
        The computed value."""

    def path(key: str) -> str:
        return key if key.startswith("Metadata/") else "Metadata/Items/" + key

    rules = {path(key): value for key, value in overrides.items()}
    ids = {path(key) for key in excluded}
    ids.update(key for key, rule in rules.items() if rule.exclude)
    return rules, ItemExclusions.compile(frozenset(ids), classes, patterns)


# Both games retain legacy fragments and unfinished Heist equipment.
LEGACY_ITEMS = (
    *family("Heist/HeistEquipment", "ToolTest WeaponTest UtilityTest RewardTest"),
    *family(
        "MapFragments/",
        "VaalFragment1_ VaalFragment2_ ProphecyFragment ShaperFragment",
        tiers=range(1, 5),
    ),
    "MapFragments/FragmentPantheonFlask",
    *family("MapFragments/BreachFragment", "Fire Cold Lightning Physical Chaos"),
    "Labyrinth/OfferingToTheGoddess",
)
