"""Offline unique item page builder.

The client data has no unique-to-base, unique-to-mod or flavour link. The
committed poe2db snapshot supplies those fields, so this builder does not need
the game data. It never contacts the wiki.
"""

from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING, TypeGuard

import msgspec

from pypoe import DATA_DIR
from pypoe.export.render import ExporterResult
from pypoe.support.diagnostics import Msg, console
from pypoe.support.names import exact_names, matching_names
from pypoe.wiki.model import POE2, Record

if TYPE_CHECKING:
    from collections.abc import KeysView

    from pypoe.export.options import BuilderOptions

DATA_FILE = Path(DATA_DIR) / "poe2" / "poe2db_uniques.json"


class UniqueRow(msgspec.Struct):
    name: str
    base_item: str
    class_id: str
    implicit_mods: list[str] = []
    explicit_mods: list[str] = []
    is_corrupted: bool = False
    jewel_limit: int = 1
    flavour_text: str = ""
    drop_info: str = ""
    review_note: str = ""


def _object_dict(value: object) -> TypeGuard[dict[str, object]]:
    return isinstance(value, dict)


def _is_list(value: object) -> TypeGuard[list[object]]:
    return isinstance(value, list)


def _is_names(value: object) -> TypeGuard[list[object] | tuple[object, ...]]:
    return isinstance(value, (list, tuple))


def _string_list(value: object) -> bool:
    return _is_list(value) and all(isinstance(item, str) and item.strip() for item in value)


def _unique_path(parsed_args: BuilderOptions | None) -> Path:
    raw_path = getattr(parsed_args, "unique_file", None)
    path = raw_path if isinstance(raw_path, (str, Path)) else DATA_FILE
    return Path(path).expanduser()


def _load_unique_data(path: Path) -> tuple[dict[str, object], list[object]]:
    try:
        raw = path.read_bytes()
    except FileNotFoundError as exc:
        raise FileNotFoundError(
            f"Unique data file not found: {path}. Check the path to your JSON snapshot."
        ) from exc
    try:
        data = msgspec.json.decode(raw, type=dict[str, object] | list[object])
    except ValueError as exc:
        raise ValueError(f'Unique data file "{path}" is not valid JSON: {exc}') from exc
    if not isinstance(data, dict):
        raise TypeError(f'Unique data file "{path}" has no uniques list')
    raw_uniques = data.get("uniques")
    if not _is_list(raw_uniques):
        raise ValueError(f'Unique data file "{path}" has no uniques list')
    return data, raw_uniques


def _unique_metadata(data: dict[str, object]) -> tuple[str, str]:
    fetched_at = data.get("fetched_at", "")
    source = data.get("source", "")
    return (
        fetched_at if isinstance(fetched_at, str) else "",
        source if isinstance(source, str) else "",
    )


def _parse_unique_row(path: Path, index: int, raw_row: object) -> UniqueRow:
    if not _object_dict(raw_row):
        raise ValueError(f"{path}: unique item {index} needs a name, base_item and class_id.")
    row = raw_row
    name, base_item, class_id = (
        row.get("name"),
        row.get("base_item"),
        row.get("class_id"),
    )
    if not (
        isinstance(name, str)
        and name.strip()
        and isinstance(base_item, str)
        and base_item.strip()
        and isinstance(class_id, str)
        and class_id.strip()
    ):
        raise ValueError(f"{path}: unique item {index} needs a name, base_item and class_id.")
    if type(row.get("is_corrupted", False)) is not bool:
        raise ValueError(f"{path}: unique item {index} needs a boolean is_corrupted.")
    jewel_limit = row.get("jewel_limit", 1)
    if type(jewel_limit) is not int or jewel_limit < 1:
        raise ValueError(f"{path}: unique item {index} needs a positive jewel_limit.")
    for key in ("flavour_text", "drop_info", "review_note"):
        if not isinstance(row.get(key, ""), str):
            raise TypeError(f"{path}: unique item {index} needs a string for {key}.")
    for key in ("implicit_mods", "explicit_mods"):
        if not _string_list(row.get(key, [])):
            raise ValueError(
                f"{path}: unique item {index} needs a list of non-blank strings for {key}."
            )
    return msgspec.convert(row, type=UniqueRow)


def _parse_aliases(path: Path, raw_aliases: object, names: KeysView[str]) -> dict[str, str]:
    if not _object_dict(raw_aliases):
        return {}
    aliases: dict[str, str] = {}
    for alias, target in raw_aliases.items():
        if not alias.strip() or not isinstance(target, str) or target not in names:
            raise ValueError(f"{path}: invalid unique aliases or unknown targets.")
        aliases[alias] = target
    return aliases


class UniquesParser:
    """Read the committed poe2db JSON and render one ``{{Item}}`` page each."""

    DATA_FILE: Path = DATA_FILE
    parsed_args: BuilderOptions | None
    path: Path
    names: KeysView[str]
    fetched_at: str
    source: str
    uniques: list[UniqueRow]
    aliases: dict[str, str]
    _choices: set[str]

    def __init__(
        self,
        base_path: object,
        parsed_args: BuilderOptions | None = None,
        *,
        context: object | None = None,
    ) -> None:
        del base_path, context
        self.parsed_args = parsed_args
        self.path = _unique_path(parsed_args)
        data, raw_uniques = _load_unique_data(self.path)
        self.fetched_at, self.source = _unique_metadata(data)
        self.uniques = [
            _parse_unique_row(self.path, index, raw_row)
            for index, raw_row in enumerate(raw_uniques, 1)
        ]
        self._position: dict[str, int] = {row.name: i for i, row in enumerate(self.uniques)}
        self.names = self._position.keys()
        self.aliases = _parse_aliases(self.path, data.get("aliases", {}), self.names)
        self._choices = self.names | self.aliases.keys()
        if len({choice.casefold() for choice in self._choices}) != len(self.uniques) + len(
            self.aliases
        ):
            raise ValueError(f"{self.path}: duplicate unique name or alias.")

    def search(self, query: str | None) -> list[str]:
        """Aliases are lookup keys, not separate drafts or additional search results.

        Returns:
            Matching canonical unique names.
        """
        return matching_names(self.names, query, "unique item", aliases=self.aliases)

    def _rows(self, parsed_args: BuilderOptions) -> list[UniqueRow]:
        raw_names: object = getattr(parsed_args, "name", None)
        if not _is_names(raw_names):
            return self.uniques
        names = [name for name in raw_names if isinstance(name, str)]
        if not names:
            return self.uniques
        raw_hint: object = getattr(
            parsed_args, "find_hint", "Check the name in your unique snapshot."
        )
        hint = raw_hint if isinstance(raw_hint, str) else "Check the name in your unique snapshot."
        matches = exact_names(names, self._choices, hint)
        # Preserve snapshot order and collapse aliases without rescanning every preview.
        positions = {self._position[self.aliases.get(name, name)] for name in matches}
        return [self.uniques[i] for i in sorted(positions)]

    @staticmethod
    def _infobox(row: UniqueRow) -> dict[str, object]:
        # The Item template derives unadjusted stats and requirements from the base item.
        infobox: dict[str, object] = {
            "rarity_id": "unique",
            "name": row.name,
            "class_id": row.class_id,
            "base_item": row.base_item,
        }
        for kind, texts in (("implicit", row.implicit_mods), ("explicit", row.explicit_mods)):
            for index, text in enumerate(texts, 1):
                infobox[f"{kind}{index}_text"] = text.replace("—", "-")

        if row.is_corrupted:
            infobox["is_corrupted"] = "true"
        if row.jewel_limit:
            infobox["jewel_limit"] = row.jewel_limit
        if row.flavour_text:
            infobox["flavour_text"] = row.flavour_text.replace("\n", "<br>")
        if row.drop_info == "Drop disabled":
            infobox["drop_enabled"] = "false"
        elif row.drop_info:
            infobox["drop_text"] = row.drop_info
        return infobox

    def all(self, parsed_args: BuilderOptions) -> ExporterResult:
        result = ExporterResult()
        rows = self._rows(parsed_args)
        if not rows:
            console(f"No unique items found in {self.path}", msg=Msg.warning)
            return result
        for row in rows:
            Record(
                "unique",
                row.name,
                self._infobox(row),
                [row.review_note.strip()],
                title=row.name,
            ).emit(result, POE2, parsed_args)
        return result
