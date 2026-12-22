"""One immutable selection for a builder. An audit collects evidence separately."""

from dataclasses import dataclass, field
from typing import Literal
lazy from collections import Counter
lazy from collections.abc import Mapping
lazy from pathlib import Path

lazy from pypoe.game.formats.identity import Language
lazy from pypoe.game.source.builds import PatchVersion


@dataclass(frozen=True, slots=True, kw_only=True)
class BuilderOptions:
    game: int = 2
    patch: PatchVersion | None = None
    language: Language | None = None
    data_dir: str | None = None
    unique_file: Path | None = None
    find_hint: str = "Check the name in your unique snapshot."
    debug: bool = False
    name: tuple[str, ...] = ()
    id: tuple[str, ...] = ()
    start: int = 0
    end: int | None = None
    re_id: str | None = None
    re_name: str | None = None
    item_class: tuple[str, ...] = ()
    item_class_id: tuple[str, ...] = ()
    map_series: str | None = None
    map_series_id: str | None = None
    domain: str | None = None
    generation_type: str | None = None
    game_mode: str | None = None
    format: str = "template"
    store_images: bool = False
    convert_images: str | None = None
    english_file_link: bool = True
    # Unrestricted item exports include gems in PoE 1. PoE 2 exports them separately.
    item_scope: Literal["items", "gems"] | None = None
    gem: str = ""
    effect: str | None = None
    section_sources: Mapping[str, object] | None = field(default=None, compare=False)
    skill_diagnostics: Counter[str] | None = field(default=None, compare=False)
