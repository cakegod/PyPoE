"""Build map items, map series and atlas nodes for the PoE Wiki."""

from __future__ import annotations

import re
import warnings
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from typing import TYPE_CHECKING, ClassVar, Literal, TypeGuard, cast

from PIL import Image
from typing_extensions import override

from pypoe.export import context as export_context
from pypoe.export.render import ExporterResult
from pypoe.game.constants import poe1 as constants
from pypoe.game.formats.dat import DatRecord, IndexResult, Table
from pypoe.game.formats.identity import Language
from pypoe.support.diagnostics import Msg, console
from pypoe.wiki.columns import Column, ColumnMap, positive, present, project
from pypoe.wiki.game_id import game_id
from pypoe.wiki.images import decode_dds, shade_sigil
from pypoe.wiki.items import Component, Fields, poe1_component
from pypoe.wiki.model import Record
from pypoe.wiki.poe1.items import ItemsParser
from pypoe.wiki.poe1.parser import (
    RowValue,
    as_row,
    row_field,
    row_id,
    row_lookup,
    row_text,
    row_values,
)
from pypoe.wiki.selection import ItemExclusions, Row

if TYPE_CHECKING:
    from pypoe.wiki.items import ItemBuilder

if TYPE_CHECKING:
    from collections.abc import Sequence

    from PIL.Image import Image as PILImage

    from pypoe.export.options import BuilderOptions
    from pypoe.game.formats.dat import RelationalReader


def _is_sequence(value: object) -> TypeGuard[list[object] | tuple[object, ...]]:
    return isinstance(value, (list, tuple))


def _rowid_int(row: object) -> int:
    return row_id(row)


def _row_nth(values: object, index: int) -> RowValue:
    if isinstance(values, IndexResult):
        for i, item in enumerate(values):
            if i == index:
                return item
    elif _is_sequence(values) and 0 <= index < len(values):
        row = as_row(values[index])
        if row is not None:
            return row
    raise IndexError(index)


def _mapping_str(value: object) -> TypeGuard[Mapping[str, object]]:
    return isinstance(value, Mapping)


def _first(value: object) -> object:
    if isinstance(value, IndexResult):
        for item in value:
            return item
        return None
    if _is_sequence(value):
        return value[0] if value else None
    return value


def _record_value(value: object, key: str) -> object:
    if isinstance(value, DatRecord) or _mapping_str(value):
        return row_field(value, key)
    if isinstance(value, IndexResult) or _is_sequence(value):
        return _record_value(_first(value), key)
    return None


def _values(value: object) -> list[object]:
    if isinstance(value, IndexResult):
        return list(value)
    if _is_sequence(value):
        return list(value)
    return []


def _ids_of(value: object) -> object:
    return [game_id(node) for node in _values(value)]


def _area_level(value: object) -> object:
    return row_field(value, "AreaLevel")


def _int_value(value: object) -> int:
    if isinstance(value, int) and not isinstance(value, bool):
        return value
    raise TypeError(f"Expected an integer, got {type(value).__name__}")


def _str_value(value: object) -> str:
    if isinstance(value, str):
        return value
    raise TypeError(f"Expected a string, got {type(value).__name__}")


def crop_map_icon(image: PILImage) -> PILImage:
    return image.crop((0, 0, 78, 78))


@dataclass(frozen=True, slots=True)
class _MapExportRow:
    map_data: object
    base_row: Row
    infobox: dict[str, object]
    title: str
    alternatives: tuple[str, ...]
    icon_name: str
    tier: int


_MID_TIER_MAX = 5
_HIGH_TIER_MAX = 10
_UBER_TIER_MIN = 16


class MapsParser(ItemsParser):
    _BASEITEMTYPES_FILE_NAME: ClassVar[str] = "BaseItemTypes.datc64"
    _MAPSERIES_FILE_NAME: ClassVar[str] = "MapSeries.datc64"
    _LANG: ClassVar[dict[str, dict[str, str]]] = {
        "English": {
            "Low": "Low Tier",
            "Mid": "Mid Tier",
            "High": "High Tier",
            "Uber": "Max Tier",
        },
    }

    _exclusions: ItemExclusions = ItemExclusions(
        frozenset(
            {
                "Metadata/Items/Maps/MapAtlasShapersRealm",
                "Metadata/Items/Maps/MapWorldsShapersRealm",
            }
        )
    )

    _MAP_COLORS: ClassVar[dict[str, tuple[int, int, int]]] = {
        "mid tier": (252, 159, 14),
        "high tier": (235, 3, 0),
        "purple tier": (131, 54, 231),
    }

    # Keep MapWorlds IDs separate from the older MapAtlas and newer MapKey items.
    _GUARDIANS: ClassVar[tuple[str, ...]] = (
        "Metadata/Items/Maps/MapWorldsChimera",
        "Metadata/Items/Maps/MapWorldsHydra",
        "Metadata/Items/Maps/MapWorldsMinotaur",
        "Metadata/Items/Maps/MapWorldsPhoenix",
    )
    _VAAL_TEMPLE: ClassVar[str] = "Metadata/Items/Maps/MapWorldsVaalTemple"
    _HARBINGER_TIERS: ClassVar[dict[str, int]] = {
        "Metadata/Items/Maps/MapWorldsHarbingerLow": 5,
        "Metadata/Items/Maps/MapWorldsHarbingerMid": 10,
        "Metadata/Items/Maps/MapWorldsHarbingerHigh": 15,
        "Metadata/Items/Maps/MapWorldsHarbingerUber": 16,
    }
    _TRIALMASTER: ClassVar[str] = "Metadata/Items/Maps/MapWorldsTrialmaster"
    _NIGHTMARE_WORLDS: ClassVar[tuple[str, ...]] = (
        "Metadata/Items/Maps/MapWorldsSanctuary",
        "Metadata/Items/Maps/MapWorldsCitadel",
        "Metadata/Items/Maps/MapWorldsFortress",
        "Metadata/Items/Maps/MapWorldsAbomination",
        "Metadata/Items/Maps/MapWorldsZiggurat",
    )
    _MAPS_NIGHTMARE: ClassVar[set[str]] = {
        *_NIGHTMARE_WORLDS,
        "Metadata/Items/Maps/MapKeyNightmareBoss",
    }
    _MAPS_UBER_MEMORY: ClassVar[set[str]] = {
        "Metadata/Items/Maps/MapWorldsCourtyardOfWasting",
        "Metadata/Items/Maps/MapWorldsChambersOfImpurity",
        "Metadata/Items/Maps/MapWorldsTheatreOfLies",
    }

    _PRECOMPOSED_WORLDS: ClassVar[set[str]] = {
        "Metadata/Items/Maps/MapWorldsSynthesisedWorld",
        *_HARBINGER_TIERS,
        _TRIALMASTER,
    }
    _MAPS_OFF_ATLAS: ClassVar[set[str]] = {
        *_PRECOMPOSED_WORLDS,
        *_GUARDIANS,
        _VAAL_TEMPLE,
        *_NIGHTMARE_WORLDS,
        *_MAPS_UBER_MEMORY,
    }
    # Nightmare maps still receive their purple tier colour.
    _MAPS_TO_SKIP_COLORING: ClassVar[set[str]] = _MAPS_OFF_ATLAS - _MAPS_NIGHTMARE
    _MAPS_TO_SKIP_COMPOSITING: ClassVar[set[str]] = {
        *_PRECOMPOSED_WORLDS,
        "Metadata/Items/Maps/MapAtlasHarbingerLow",
        "Metadata/Items/Maps/MapAtlasHarbingerMid",
        "Metadata/Items/Maps/MapAtlasHarbingerHigh",
        "Metadata/Items/Maps/MapKeyVaalTemple",
    }

    # The Atlas moved from Maps to MapKeys when the Mirage tier column was added.
    _MAP_KEYS_TIER_COLUMN: ClassVar[str] = "MirageTier"

    _type_map: Component = poe1_component(
        "Maps",
        Column("Tier", "map_tier"),
        Column("Regular_WorldAreasKey", "map_area_id", game_id),
        Column("Regular_WorldAreasKey", "map_area_level", _area_level),
        Column("Unique_WorldAreasKey", "unique_map_area_id", game_id, when=present),
        Column(
            "Unique_WorldAreasKey",
            "unique_map_area_level",
            _area_level,
            when=present,
        ),
        Column("Shaped_AreaLevel", "map_area_level", when=positive),
    )

    @override
    def _disambiguate(
        self, kind: str, fields: Fields, item: Row, reader: RelationalReader
    ) -> str | None:
        del fields, reader
        if kind != "Map":
            return None
        # Legacy titles use the generation, which can span many selected series.
        base_id = game_id(item).removeprefix("Metadata/Items/Maps/")
        generation = max(
            (key for key in constants.MAP_SERIES_GENERATION_MAP if base_id.startswith(key)),
            key=len,
            default="",
        )
        matches = self._index_for(self._MAPSERIES_FILE_NAME, "Id").get(generation)
        series = _row_nth(matches, 0) if matches is not None and len(matches) == 1 else None
        return self._format_map_name(item, series)

    def _map_key_extra(
        self: ItemBuilder, infobox: dict[str, object], _base_item_type: Row, map_key: object
    ) -> bool | None:
        tier = _record_value(map_key, "MapTier")
        if not isinstance(tier, (int, str)):
            raise TypeError(f"Expected an integer or string map tier, got {type(tier).__name__}")
        rows = self._index_for("MapTiers.dat64", "Tier")[tier]
        infobox["map_area_level"] = row_field(_row_nth(rows, 0), "Level")
        return None

    _type_map_key: Component = poe1_component(
        "MapKeys", Column("MapTier", "map_tier"), key="BaseItemType", extra=_map_key_extra
    )

    def _format_map_name(
        self, base_item_type: object, map_series: object = None, language: str | None = None
    ) -> str:
        if language is None:
            language = self.lang
        key = game_id(base_item_type)
        if "Harbinger" in key:
            # Resolve name conflicts between Harbinger maps
            suffix = re.sub(r"^.*Harbinger", "", key)
            labels = self._LANG.get(language, self._LANG["English"])
            name = f"{row_text(base_item_type, 'Name')} ({labels[suffix]})"
        else:
            name = row_text(base_item_type, "Name")
        if map_series:
            name = f"{name} ({row_text(map_series, 'Name')})"
        return name

    _parsed_args: BuilderOptions | None = None

    @classmethod
    def series_options(cls, root: str, *, atlas: bool) -> list[tuple[str, str]]:
        """Expose exact IDs, excluding generations that have no atlas data.

        Returns:
            The matching series IDs and names.

        Raises:
            ValueError: If the series IDs are missing, duplicated, or empty.
        """
        source = cls(root, context=export_context.DataContext(root, Language("English"), game=1))
        options: dict[str, str] = {}
        for row in source.rr[cls._MAPSERIES_FILE_NAME]:
            key = game_id(row)
            if not key or key in options:
                raise ValueError(f"Missing or duplicate map series ID {key!r}.")
            if not atlas or not source._is_legacy_series(key, warn=False):
                options[key] = row_text(row, "Name")
        if not options:
            raise ValueError("No matching map series in this build.")
        return list(options.items())

    def _get_map_series(self) -> RowValue:
        args = self.parsed_args
        if args.map_series_id is not None:
            column, value, label = "Id", args.map_series_id, "ID"
        elif args.map_series is not None:
            column, value, label = "Name", args.map_series, "name"
        else:
            rows = list(self.rr[self._MAPSERIES_FILE_NAME])
            map_series = rows[-1]
            console(
                f'No map series specified. Using latest series "{row_text(map_series, "Name")}".',
                msg=Msg.warning,
            )
            return map_series

        matches = self._index_for(self._MAPSERIES_FILE_NAME, column).get(value)
        if not matches:
            raise ValueError(
                f"Unknown map series {label} {value!r}. List series with 'pypoe map export --kind series'."
            )
        if len(matches) > 1:
            if column == "Id":
                raise ValueError(f"Duplicate map series ID {value!r} in MapSeries.")
            ids = ", ".join(game_id(row) for row in matches)
            raise ValueError(f"Ambiguous map series {value!r}. Choose a --series-id: {ids}")
        return _row_nth(matches, 0)

    @staticmethod
    def _get_map_generation(series_id: str) -> int:
        return constants.MAP_SERIES_GENERATION_MAP.get(
            series_id, constants.MapGeneration.WAR_FOR_THE_ATLAS
        )

    def _is_legacy_series(self, series_id: str, *, warn: bool = True) -> bool:
        if f"{series_id}Tier" not in self.rr["MapSeriesTiers.dat64"].specification.columns_all:
            # If series is missing tier data, it's probably a legacy map series.
            # Otherwise, there's a problem with the dat spec.
            generation = self._get_map_generation(series_id)
            if generation < constants.MapGeneration.WAR_FOR_THE_ATLAS:
                return True
            if warn:
                console(
                    f'Unable to locate tier data for map series ID "{series_id}".',
                    msg=Msg.warning,
                )
        return False

    def _series_tier_columns(self) -> tuple[str, ...]:
        spec = self.rr["MapSeriesTiers.dat64"].specification
        return tuple(name for name in spec.fields if name.endswith("Tier"))

    def _series_tier_column(self, series_id: str) -> str:
        column = f"{series_id}Tier"
        spec = self.rr["MapSeriesTiers.dat64"].specification
        virtual = spec.virtual_fields.get(column)
        if virtual is not None and virtual.alias:
            return virtual.fields[0]
        return column

    def _series_uses_map_keys(self, map_series: object, table: Table | None = None) -> bool:
        rows = table if table is not None else self.rr[self._MAPSERIES_FILE_NAME]
        boundary = next(
            (
                _rowid_int(row)
                for row in rows
                if self._series_tier_column(game_id(row)) == self._MAP_KEYS_TIER_COLUMN
            ),
            None,
        )
        return boundary is not None and _rowid_int(map_series) >= boundary

    def _get_maps_in_series(self, map_series: object) -> list[DatRecord]:
        parsed_args = self.parsed_args
        series_id = game_id(map_series)
        generation = self._get_map_generation(series_id)
        legacy = self._is_legacy_series(series_id)
        names = set(parsed_args.name) if parsed_args.name else None
        maps: list[DatRecord] = []
        for map_data in self.rr["Maps.dat64"]:
            if row_field(map_data, "MapGeneration") != generation:
                continue
            item = row_field(map_data, "BaseItemTypesKey")
            if self._in_skip_list(item):
                continue
            # Only include named maps, if filtering by name
            if names and row_text(item, "Name") not in names:
                continue
            if legacy or self._get_map_series_tier(map_data, map_series) > 0:
                maps.append(map_data)
        return maps

    def _get_map_series_tier(self, map_data: object, map_series: object) -> int:
        tiers = self._index_for("MapSeriesTiers.dat64", "MapsKey").get(_rowid_int(map_data))
        if tiers is None:
            return 0
        column = self._series_tier_column(game_id(map_series))
        tier = _int_value(_record_value(tiers, column))
        if tier:
            return tier
        item = row_lookup(map_data, "BaseItemTypesKey")
        if item is None or game_id(item) not in self._MAPS_OFF_ATLAS:
            return 0
        # Off-atlas maps can lose their tier in a later column; carry the last
        # known tier forward instead of dropping the special map's colour tier.
        columns = self._series_tier_columns()
        try:
            index = columns.index(column)
        except ValueError:
            return 0
        for earlier in reversed(columns[:index]):
            earlier_tier = _record_value(tiers, earlier)
            if (
                isinstance(earlier_tier, int)
                and not isinstance(earlier_tier, bool)
                and earlier_tier
            ):
                return earlier_tier
        return 0

    _PLATES: ClassVar[dict[str, str]] = {
        "Base": "BaseIcon_DDSFile",
        "Shaper": "Shaper_DDSFile",
        "Nightmare": "Purple_DDSFile",
        "UberMemory": "UberMemory_DDSFile",
    }

    def _get_map_tablet_images(self, map_series: object) -> dict[str, PILImage | None]:
        parsed_args = self.parsed_args
        images: dict[str, PILImage | None] = {}
        for name, column in self._PLATES.items():
            file = row_text(map_series, column)
            if file:
                raw = self.file_system.get_file(file)
                image = crop_map_icon(decode_dds(self.file_system.extract_dds(raw)))
                self._write_dds(
                    data=raw,
                    out_path=str(self._img_path / f"{name}.dds"),
                    parsed_args=parsed_args,
                    process=crop_map_icon,
                    image=image,
                )
                images[name] = image
            else:
                images[name] = None
        return images

    def _plate(self, item: object, plates: Mapping[str, object]) -> str:
        key = game_id(item)
        if key in self._MAPS_NIGHTMARE and plates["Nightmare"]:
            return "Nightmare"
        if key in self._MAPS_UBER_MEMORY and plates["UberMemory"]:
            return "UberMemory"
        if plates["Shaper"] and any(
            game_id(mod) == "MapShaperInfluence" for mod in row_values(item, "Implicit_ModsKeys")
        ):
            return "Shaper"
        return "Base"

    def _icon_options(self, item: object, mode: str) -> tuple[bool, bool]:
        key = game_id(item)
        return (
            mode == "series" and key not in self._MAPS_TO_SKIP_COLORING,
            mode != "legacy" and key not in self._MAPS_TO_SKIP_COMPOSITING,
        )

    def _get_map_icon_process(
        self,
        map_tier: int,
        base_item_type: object,
        *,
        do_coloring: bool = False,
        do_compositing: bool = False,
        tablet_images: dict[str, PILImage | None] | None = None,
    ) -> Callable[[PILImage], PILImage]:
        if tablet_images is None:
            tablet_images = {}

        def process(img: PILImage) -> PILImage:
            # Recolor the map icon if appropriate and layer the map icon with the base icon.
            if do_coloring and map_tier > _MID_TIER_MAX:
                shade = "mid tier" if map_tier <= _HIGH_TIER_MAX else "high tier"
                if map_tier > _UBER_TIER_MIN:
                    shade = "purple tier"
                img = self._shade_sigil(img, self._MAP_COLORS[shade])

            if do_compositing:
                plate_img = tablet_images[self._plate(base_item_type, tablet_images)]
                if plate_img is not None:
                    canvas = Image.new(plate_img.mode, plate_img.size, (0, 0, 0, 0))
                    paste_origin = (
                        (plate_img.size[0] - img.size[0]) // 2,
                        (plate_img.size[1] - img.size[1]) // 2,
                    )
                    canvas.paste(img, paste_origin)
                    img = Image.alpha_composite(plate_img, canvas)

            return crop_map_icon(img)

        return process

    def _shade_sigil(self, img: PILImage, color: tuple[int, int, int]) -> PILImage:
        return shade_sigil(self, img, color)

    def _map_icon_name(
        self,
        infobox: dict[str, object],
        item: object,
        series: object,
        name: str,
        series_name: str,
    ) -> str:
        """Use the local filename even when the wiki links to the English series icon.

        Returns:
            The local icon filename without its extension.
        """
        infobox["map_series"] = row_text(series, "Name")
        if game_id(item) in self._MAPS_TO_SKIP_COMPOSITING:
            icon_name = infobox["inventory_icon"] = name
        else:
            icon_name = infobox["map_series_icon"] = series_name

        if self.lang != "English" and self.parsed_args.english_file_link:
            english = self.english_reader
            base_table = english[self._BASEITEMTYPES_FILE_NAME]
            series_table = english[self._MAPSERIES_FILE_NAME]
            infobox["map_series_icon"] = self._format_map_name(
                base_table[_rowid_int(item)],
                series_table[_rowid_int(series)],
                "English",
            )
        return _str_value(icon_name)

    def icon_series(self, item: object, fields: Mapping[str, object]) -> tuple[object, str]:
        """Disambiguate recurring series labels using the actual map generation.

        Returns:
            The matched series row and the local icon filename.

        Raises:
            ValueError: If the series is ambiguous or the icon fields differ.
        """
        table = self.rr["MapSeries.dat64"]
        table.ensure_index("Name")
        keys = game_id(row_field(item, "ItemClassesKey")) == "MapKey"
        if keys:
            generation: object = None
        else:
            map_row = self.rr["Maps.dat64"].one("BaseItemTypesKey", _rowid_int(item))
            generation = row_field(map_row, "MapGeneration")
        requested = fields.get("map_series")
        candidates = table.index["Name"].get(requested, ()) if isinstance(requested, str) else ()
        matches = [
            row
            for row in candidates
            if self._series_uses_map_keys(row, table) == keys
            and (keys or self._get_map_generation(game_id(row)) == generation)
        ]
        if len(matches) != 1:
            raise ValueError("No unique map series for this generation")
        series = matches[0]
        names: dict[str, object] = {}
        stem = self._map_icon_name(
            names,
            item,
            series,
            self._format_map_name(item),
            self._format_map_name(item, series),
        )
        if any(fields.get(k) != v for k, v in names.items()):
            raise ValueError("Map icon differs from the client")
        return series, stem

    def render_icon(
        self,
        item: object,
        series: object,
        image: PILImage,
        load: Callable[[str], PILImage],
    ) -> PILImage:
        """Load only the one plate needed by this missing file.

        Returns:
            The rendered icon image.

        Raises:
            ValueError: If a required plate is missing.
        """
        if game_id(row_field(item, "ItemClassesKey")) == "MapKey":
            mode = "map_key"
            map_key = self.rr["MapKeys.dat64"].one("BaseItemType", _rowid_int(item))
            tier = _int_value(row_field(map_key, "MapTier"))
        else:
            mode = "legacy" if self._is_legacy_series(game_id(series)) else "series"
            row = self.rr["Maps.dat64"].one("BaseItemTypesKey", _rowid_int(item))
            tier = (
                _int_value(row_field(row, "Tier"))
                if mode == "legacy"
                else self._get_map_series_tier(row, series)
            )
        color, composite = self._icon_options(item, mode)
        tablets: dict[str, PILImage | None] = dict.fromkeys(self._PLATES)
        if composite:
            paths: dict[str, object] = {
                key: row_field(series, field) for key, field in self._PLATES.items()
            }
            key = self._plate(item, paths)
            raw_path = paths[key]
            if not raw_path:
                raise ValueError("Missing map plate")
            tablets[key] = crop_map_icon(load(_str_value(raw_path)))
        return self._get_map_icon_process(
            tier,
            item,
            do_coloring=color,
            do_compositing=composite,
            tablet_images=tablets,
        )(image)

    def _validate_requested_maps(
        self,
        maps: Sequence[object],
        map_series: object,
        item_column: str,
    ) -> None:
        parsed_args = self.parsed_args
        if not (requested := parsed_args.name):
            return
        missing = set(requested).difference(
            row_text(row_field(row, item_column), "Name") for row in maps
        )
        if missing:
            names = ", ".join(sorted(map(repr, missing)))
            raise ValueError(f"No matching map in series {row_text(map_series, 'Name')!r}: {names}")

    @staticmethod
    def _map_base_row(map_data: object, item_column: str) -> Row:
        base_item_type = as_row(row_field(map_data, item_column))
        if base_item_type is None:
            raise ValueError("Map data has no base item type")
        return cast("Row", base_item_type)

    def _map_row_tier(
        self, map_data: object, map_series: object, *, mode: Literal["map_key", "legacy", "series"]
    ) -> int:
        if mode == "map_key":
            return 0
        if mode == "series":
            return self._get_map_series_tier(map_data, map_series)
        return _int_value(row_field(map_data, "Tier"))

    @staticmethod
    def _apply_map_component(
        component: Component, infobox: dict[str, object], base_row: Row
    ) -> None:
        applied = cast("Callable[[Fields, Row], object]", component)(infobox, base_row)
        del applied

    @staticmethod
    def _fill_map_identity(
        infobox: dict[str, object],
        map_data: object,
        tier: int,
    ) -> None:
        infobox["map_tier"] = tier
        infobox["map_area_level"] = 67 + tier
        if row_field(map_data, "Unique_WorldAreasKey"):
            infobox["unique_map_area_level"] = 67 + tier
        # Maps drop at one tier lower, except tier 1 maps can drop early.
        infobox["drop_level"] = 66 + tier if tier > 1 else 58

    def _prepare_map_row(
        self,
        map_data: object,
        map_series: object,
        *,
        mode: Literal["map_key", "legacy", "series"],
    ) -> _MapExportRow | None:
        map_keys = mode == "map_key"
        item_column = "BaseItemType" if map_keys else "BaseItemTypesKey"
        base_row = self._map_base_row(map_data, item_column)
        name = self._format_map_name(base_row)
        name_series = self._format_map_name(base_row, map_series)
        tier = self._map_row_tier(map_data, map_series, mode=mode)
        infobox: dict[str, object] = {}
        definition = self._process_base_item_type(base_row, infobox)
        del definition
        alternatives: tuple[str, ...] = ()
        if map_keys:
            self._apply_map_component(self._type_map_key, infobox, base_row)
            title = name
        else:
            self._apply_map_component(self._type_map, infobox, base_row)
            page = self._process_name_conflicts(infobox, base_row, self.lang)
            if page is None:
                return None
            self._fill_map_identity(infobox, map_data, tier)
            title = f"Map:{name_series}"
            if page != name_series:
                alternatives = (f"Map:{page}",)
        icon_name = self._map_icon_name(infobox, base_row, map_series, name, name_series)
        return _MapExportRow(
            map_data=map_data,
            base_row=base_row,
            infobox=infobox,
            title=title,
            alternatives=alternatives,
            icon_name=icon_name,
            tier=tier,
        )

    def _write_map_inventory_icon(
        self,
        row: _MapExportRow,
        *,
        mode: Literal["map_key", "legacy", "series"],
        tablet_images: dict[str, PILImage | None] | None,
    ) -> None:
        parsed_args = self.parsed_args
        if not parsed_args.store_images:
            return
        visual = as_row(row_field(row.base_row, "ItemVisualIdentity"))
        dds_file_path = row_text(visual, "DDSFile") if visual is not None else ""
        if not dds_file_path:
            warnings.warn(
                f'Missing inventory icon for "{row_text(row.base_row, "Name")}"',
                stacklevel=2,
            )
            return
        map_keys = mode == "map_key"
        do_coloring, do_compositing = self._icon_options(row.base_row, mode)
        icon_tier = _int_value(row_field(row.map_data, "MapTier")) if map_keys else row.tier
        self._write_dds(
            data=self.file_system.get_file(dds_file_path),
            out_path=str(self._img_path / f"{row.icon_name} inventory icon.dds"),
            parsed_args=parsed_args,
            process=self._get_map_icon_process(
                icon_tier,
                row.base_row,
                do_coloring=do_coloring,
                do_compositing=do_compositing,
                tablet_images=tablet_images,
            ),
        )

    def _report_map_export(
        self,
        result: ExporterResult,
        row: _MapExportRow,
        map_series: object,
        *,
        mode: Literal["map_key", "legacy", "series"],
        tablet_images: dict[str, PILImage | None] | None,
    ) -> None:
        Record(
            "map",
            f"{game_id(row.base_row)}#{game_id(map_series)}",
            row.infobox,
            title=row.title,
            file_label=self._format_map_name(row.base_row),
            alternatives=row.alternatives,
        ).emit(result, self.schema, self.parsed_args)
        self._write_map_inventory_icon(row, mode=mode, tablet_images=tablet_images)

    def _export_map_items(
        self,
        maps: Sequence[object],
        map_series: object,
        *,
        mode: Literal["map_key", "legacy", "series"],
    ) -> ExporterResult:
        parsed_args = self.parsed_args
        result = ExporterResult()
        item_column = "BaseItemType" if mode == "map_key" else "BaseItemTypesKey"
        self._validate_requested_maps(maps, map_series, item_column)
        tablet_images: dict[str, PILImage | None] | None = None
        if parsed_args.store_images:
            self._image_init(parsed_args)
            tablet_images = None if mode == "legacy" else self._get_map_tablet_images(map_series)
        for map_data in maps:
            row = self._prepare_map_row(map_data, map_series, mode=mode)
            if row is not None:
                self._report_map_export(
                    result, row, map_series, mode=mode, tablet_images=tablet_images
                )
        return result

    def _export_legacy_maps(self, map_series: object) -> ExporterResult:
        legacy = self._is_legacy_series(game_id(map_series))
        maps = self._get_maps_in_series(map_series)
        console(f"Processing {len(maps)} maps in {row_text(map_series, 'Name')} series...")
        return self._export_map_items(maps, map_series, mode="legacy" if legacy else "series")

    def _export_map_keys(self, map_series: object) -> ExporterResult:
        parsed_args = self.parsed_args
        names = set(parsed_args.name) if parsed_args.name else None
        maps: list[DatRecord] = []
        for map_data in self.rr["MapKeys.dat64"]:
            item = row_field(map_data, "BaseItemType")
            if self._in_skip_list(item):
                continue
            # Only include named maps, if filtering by name
            if names and row_text(item, "Name") not in names:
                continue
            maps.append(map_data)
        console(f"Processing {len(maps)} maps...")
        return self._export_map_items(maps, map_series, mode="map_key")

    def export_maps(self, parsed_args: BuilderOptions) -> ExporterResult:
        self._parsed_args = parsed_args
        map_series = self._get_map_series()
        if self._series_uses_map_keys(map_series):
            return self._export_map_keys(map_series)
        return self._export_legacy_maps(map_series)

    def export_map_series(self, _parsed_args: BuilderOptions) -> ExporterResult:
        tiers = [
            {"ordinal": i, "id": game_id(tier), "name": row_field(tier, "Name")}
            for i, tier in enumerate(self.rr[self._MAPSERIES_FILE_NAME], 1)
        ]
        return ExporterResult(
            [self.schema.lua.module("map_series", "Atlas/map series", tiers, topic="map-series")]
        )

    def _process_atlas_nodes_old(self, map_series: object) -> list[dict[str, object]]:
        console(
            f"{row_text(map_series, 'Name')} is not the current map series. The export will not be able to include all Atlas node data.",
            msg=Msg.warning,
        )
        maps = self._get_maps_in_series(map_series)
        console(
            f"Processing Atlas nodes for {len(maps)} maps in {row_text(map_series, 'Name')} series..."
        )

        atlas_data: list[dict[str, object]] = []
        for map_data in maps:
            for world_area in (
                row_field(map_data, "Regular_WorldAreasKey"),
                row_field(map_data, "Unique_WorldAreasKey"),
            ):
                if not world_area:
                    continue
                node_data: dict[str, object] = {
                    "series_id": game_id(map_series),
                    "area_id": game_id(world_area),
                    "tier_0": self._get_map_series_tier(map_data, map_series),
                }
                atlas_data.append(node_data)
        atlas_data.sort(key=lambda x: str(x["area_id"]))
        return atlas_data

    def _process_atlas_nodes_current(
        self, map_series: object, files: list[tuple[str, str]]
    ) -> list[dict[str, object]]:
        parsed_args = self.parsed_args

        column_map: ColumnMap = (
            Column("Id", "id"),
            Column("Area2", "area_id", game_id, when=bool),
            Column("Tier", "tier_0", when=positive),
            Column("Connections", "connections", _ids_of, when=bool),
            Column("NotOnAtlas", "is_off_atlas", when=bool),
            Column("DivCards", "div_cards", _ids_of, when=bool),
            Column("Region", "region_id", game_id, when=bool),
        )

        nodes = list(self.rr["AtlasNode.dat64"])
        console(
            f"Found {len(nodes)} Atlas nodes in {row_text(map_series, 'Name')} series. Processing..."
        )

        if parsed_args.store_images:
            self._image_init(parsed_args)

        atlas_data: list[dict[str, object]] = []
        for node in nodes:
            node_data: dict[str, object] = {}

            # Copy over simple fields from the .dat64
            node_data.update(project(node, column_map))

            node_data["series_id"] = game_id(map_series)

            atlas_data.append(node_data)

            path = row_text(node, "Node_DDSFile")
            name = game_id(node)
            if path:
                files.append((name + ".png", path))
                if parsed_args.store_images:
                    self._write_dds(
                        data=self.file_system.get_file(path),
                        out_path=self._img_path / (name + ".dds"),
                        parsed_args=parsed_args,
                        process=crop_map_icon,
                    )
            elif parsed_args.store_images:
                warnings.warn(f'Missing Atlas node icon for "{name}"', stacklevel=2)
        return atlas_data

    def export_atlas_nodes(self, parsed_args: BuilderOptions) -> ExporterResult:
        self._parsed_args = parsed_args
        r = ExporterResult()

        map_series = self._get_map_series()
        if self._is_legacy_series(game_id(map_series)):
            raise ValueError(
                f"No Atlas node data for legacy map series {row_text(map_series, 'Name')}."
            )

        files: list[tuple[str, str]] = []
        last_row = list(self.rr[self._MAPSERIES_FILE_NAME])[-1]
        if _rowid_int(map_series) == _rowid_int(last_row):
            atlas_data = self._process_atlas_nodes_current(map_series, files)
        else:
            atlas_data = self._process_atlas_nodes_old(map_series)
        console(f"Finished processing {len(atlas_data)} nodes.")

        key = game_id(map_series)
        r.append(
            self.schema.lua.module(
                f"atlas_nodes_{key}",
                f"Atlas/nodes_{key}",
                atlas_data,
                topic="atlas-nodes",
                files=files,
            )
        )
        return r
