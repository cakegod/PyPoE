"""Offline unique item page builder.

The client data has no unique-to-base, unique-to-mod or flavour link. The
committed poe2db snapshot supplies those fields, so this builder does not need
the game data. It never contacts the wiki.
"""

from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING, Annotated

import msgspec

from pypoe import DATA_DIR
from pypoe.export.render import ExporterResult
from pypoe.support import strict_json
from pypoe.support.diagnostics import Msg, console
from pypoe.support.names import exact_names, matching_names
from pypoe.wiki.model import POE2, Record

if TYPE_CHECKING:
    from collections.abc import KeysView

    from pypoe.export.options import BuilderOptions

DATA_FILE = Path(DATA_DIR) / "poe2" / "poe2db_uniques.json"


_NonBlank = Annotated[str, msgspec.Meta(pattern=r"\S")]


class UniqueRow(msgspec.Struct):
    name: _NonBlank
    base_item: _NonBlank
    class_id: _NonBlank
    implicit_mods: list[_NonBlank] = []
    explicit_mods: list[_NonBlank] = []
    is_corrupted: bool = False
    jewel_limit: Annotated[int, msgspec.Meta(ge=1)] | msgspec.UnsetType = msgspec.UNSET
    flavour_text: str = ""
    drop_info: str = ""
    review_note: str = ""


class _Snapshot(msgspec.Struct):
    # Decode rows separately so errors identify the item by its one-based position.
    uniques: list[object]
    aliases: dict[_NonBlank, str] = {}
    fetched_at: str = ""
    source: str = ""


def _load_snapshot(path: Path) -> _Snapshot:
    try:
        return msgspec.convert(strict_json.loads(path.read_bytes()), type=_Snapshot)
    except FileNotFoundError as exc:
        raise FileNotFoundError(
            f"Unique data file not found: {path}. Check the path to your JSON snapshot."
        ) from exc
    except TypeError as exc:
        raise ValueError(
            f'Unique data file "{path}" has no uniques list. Use a JSON object with a "uniques" array.'
        ) from exc
    except ValueError as exc:
        raise ValueError(f'Invalid unique data file "{path}": {exc}') from exc


def _unique_row(path: Path, index: int, value: object) -> UniqueRow:
    try:
        return msgspec.convert(value, type=UniqueRow)
    except msgspec.ValidationError as exc:
        raise ValueError(f"{path}: unique item {index}: {exc}") from exc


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
        source = parsed_args.unique_file if parsed_args else None
        self.path = (source or self.DATA_FILE).expanduser()
        snapshot = _load_snapshot(self.path)
        self.fetched_at = snapshot.fetched_at
        self.source = snapshot.source
        self.uniques = [_unique_row(self.path, i, row) for i, row in enumerate(snapshot.uniques, 1)]
        self._position: dict[str, int] = {row.name: i for i, row in enumerate(self.uniques)}
        self.names = self._position.keys()
        self.aliases = snapshot.aliases
        if any(target not in self.names for target in self.aliases.values()):
            raise ValueError(f"{self.path}: unknown unique alias target.")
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
        if not parsed_args.name:
            return self.uniques
        matches = exact_names(parsed_args.name, self._choices, parsed_args.find_hint)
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
        if row.jewel_limit is not msgspec.UNSET:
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
