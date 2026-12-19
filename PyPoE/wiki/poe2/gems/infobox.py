"""Compatibility imports for the shared gem infobox format."""

from PyPoE.wiki.gem_constants import GEM_CLASSES, GEM_ITEM_CLASSES, UNCUT_GEM_CLASSES, gem_name
from PyPoE.wiki.gem_format import (
    ATTRIBUTE_FLOOR,
    GEM_FORMAT,
    GEM_TABLES,
    HEADERS,
    SUPPORT_ATTRIBUTE_BONUS,
    CompactGem,
    compact_gem,
    decode_gem,
    flat_gem,
    gem_key,
    gem_table_rows,
    progression_field,
    support_item_level,
)

__all__ = [
    "ATTRIBUTE_FLOOR",
    "GEM_CLASSES",
    "GEM_FORMAT",
    "GEM_ITEM_CLASSES",
    "GEM_TABLES",
    "HEADERS",
    "SUPPORT_ATTRIBUTE_BONUS",
    "UNCUT_GEM_CLASSES",
    "CompactGem",
    "compact_gem",
    "decode_gem",
    "flat_gem",
    "gem_key",
    "gem_name",
    "gem_table_rows",
    "progression_field",
    "support_item_level",
]
