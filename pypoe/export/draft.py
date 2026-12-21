"""Stable game identities and generated content. No wiki or CLI dependencies."""

import re
from dataclasses import dataclass, field
from typing import Literal
lazy from collections.abc import Mapping

_METADATA = re.compile(r"Metadata/(?:[\w-]+/)*[\w-]+")
_EFFECT = re.compile(r"[\w-]+")


@dataclass(frozen=True, slots=True)
class ItemKey:
    """One stable identity, independent of which Cargo column stores the base ID."""

    metadata: str
    skill: str = ""
    variant: str = ""
    column: Literal["metadata_id", "base_item_id"] = field(
        default="metadata_id", kw_only=True, compare=False
    )

    @staticmethod
    def target_metadata(identity: str) -> str:
        """Read a reviewed metadata ID, optionally followed by one skill or variant.

        Returns:
            The computed value.

        Raises:
            ValueError: Raised when the operation cannot complete.
        """
        base, sep, variant = identity.partition("#")
        if not bool(_METADATA.fullmatch(base)) or (
            bool(sep) and not bool(_EFFECT.fullmatch(variant))
        ):
            raise ValueError(f"Invalid reviewed item identity {identity!r}")
        return base

    @classmethod
    def from_fields(cls, fields: Mapping[str, object]) -> ItemKey:
        """Read a reference. Legacy articles and artwork lookups can omit an effect ID.

        Returns:
            The computed value.

        Raises:
            ValueError: Raised when the operation cannot complete.
        """
        column = "base_item_id" if "base_item_id" in fields else "metadata_id"
        metadata = fields.get(column)
        if (
            ("base_item_id" in fields and "metadata_id" in fields)
            or not isinstance(metadata, str)
            or not bool(_METADATA.fullmatch(metadata))
        ):
            raise ValueError("Item identity requires exactly one explicit game metadata ID")

        def effect(name: str) -> str:
            if name not in fields:
                return ""
            value = fields[name]
            if not isinstance(value, str) or not bool(_EFFECT.fullmatch(value)):
                raise ValueError(f"Invalid Item identity field {name}")
            return value

        return cls(metadata, effect("skill_id"), effect("gem_effect_id"), column=column)

    @classmethod
    def from_export(cls, fields: Mapping[str, object], metadata: str) -> ItemKey:
        """An exported variant must also identify its granted skill.

        Returns:
            The computed value.

        Raises:
            ValueError: Raised when the operation cannot complete.
        """
        try:
            key = cls.from_fields(fields)
        except ValueError as exc:
            raise ValueError(f"Item fields do not identify {metadata!r}") from exc
        if key.metadata != metadata:
            raise ValueError(f"Item fields do not identify {metadata!r}")
        if bool(key.variant) and not bool(key.skill):
            raise ValueError("A gem variant requires an explicit skill_id")
        return key

    @property
    def legacy(self) -> tuple[str, str, str]:
        return self.metadata, self.skill, ""

    @property
    def lookup(self) -> tuple[str, str, str]:
        # A patch can replace a variant's skill. Find the existing article so
        # merge_gem can flag that change before anyone proposes a second page.
        return (self.metadata, "", self.variant) if bool(self.variant) else self.legacy


@dataclass(frozen=True, slots=True)
class ItemHelp:
    """Verified alternatives to the help line in the rendered infobox."""

    expanded: str = ""
    inherited: str = ""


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
    item_help: ItemHelp = field(default_factory=ItemHelp)
    item_class: str = ""

    @property
    def titles(self) -> tuple[str, ...]:
        return (
            ()
            if (self.match_only or bool(self.local_only) or not bool(self.title))
            else (self.title, *self.alternatives)
        )

    @property
    def identity(self) -> tuple[str, str]:
        """Stable across display-name changes and DAT row reordering."""
        if bool(self.key):
            variant = self.key.variant or (
                self.key.skill if self.game == 1 and self.topic == "gems" else ""
            )
            return self.topic, self.key.metadata + ("#" + variant if bool(variant) else "")
        return self.topic, self.internal_name or self.title
