"""Stable game identities and generated content. No wiki or CLI dependencies."""

from collections.abc import Mapping
from dataclasses import dataclass, field


def item_identity(fields: Mapping[str, str]) -> str:
    identities = [fields[key] for key in ("metadata_id", "base_item_id") if key in fields]
    if len(identities) != 1 or not identities[0].startswith("Metadata/"):
        raise ValueError("Item identity does not match an explicit game metadata ID")
    return identities[0]


@dataclass(frozen=True, slots=True)
class ItemKey:
    metadata: str
    skill: str = ""
    variant: str = ""

    @classmethod
    def from_fields(cls, fields: dict[str, str]) -> "ItemKey":
        return cls(
            item_identity(fields), fields.get("skill_id", ""), fields.get("gem_effect_id", "")
        )

    @property
    def legacy(self) -> tuple[str, str]:
        return self.metadata, self.skill

    @property
    def lookup(self) -> "ItemKey":
        # A patch can replace a variant's skill. Find the existing article so
        # merge_gem can flag that change before anyone proposes a second page.
        return ItemKey(self.metadata, variant=self.variant) if self.variant else self


@dataclass(frozen=True, slots=True)
class Draft:
    """One local result. Alternate destinations are candidates, never extra edits."""

    topic: str
    title: str
    text: str
    key: ItemKey | None = None
    internal_name: str | None = None
    hold: str = ""
    match_only: bool = False
    cleared: frozenset[str] = frozenset()
    local_only: str = ""
    game: int = 2
    out_file: str | None = None
    alternatives: tuple[str, ...] = ()
    related: tuple[str, ...] = ()
    files: tuple[tuple[str, str], ...] = ()
    fields: Mapping[str, object] | None = field(default=None, compare=False, repr=False)

    @property
    def titles(self) -> tuple[str, ...]:
        return (
            ()
            if self.match_only or self.local_only or not self.title
            else (self.title, *self.alternatives)
        )

    @property
    def identity(self) -> tuple[str, str]:
        """Stable across display-name changes and DAT row reordering."""
        if self.key:
            variant = self.key.variant or (
                self.key.skill if self.game == 1 and self.topic == "gems" else ""
            )
            return self.topic, self.key.metadata + ("#" + variant if variant else "")
        return self.topic, self.internal_name or self.title
