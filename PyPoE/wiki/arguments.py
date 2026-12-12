"""Options shared by wiki builders."""

from typing import Protocol


class BuilderOptions(Protocol):
    """The options read by builders. Each command registers only the fields it needs."""

    def __contains__(self, key: str) -> bool: ...

    # Selection filters.
    id: list[str]
    name: list[str]
    re_id: str | None
    re_name: str | None
    item_class: list[str] | None
    item_class_id: list[str] | None
    start: int
    end: int | None
    skill_id: list[str]
    monster_id: list[str]
    monster_name: list[str]

    # Builder specific options.
    format: str
    store_images: bool
    convert_images: str | None
    english_file_link: bool
    map_series: str | None
    map_series_id: str | None
    domain: str | None
    generation_type: str | None
    game_mode: str | None
