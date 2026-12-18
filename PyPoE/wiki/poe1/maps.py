"""Build map items, map series and atlas nodes for the PoE Wiki."""

import os
import re
import warnings
from collections.abc import Callable
from typing import ClassVar, Literal

from PIL import Image
from PIL.Image import Image as PILImage

from PyPoE.export.context import DataContext
from PyPoE.export.render import ExporterResult
from PyPoE.game.constants import poe1 as constants
from PyPoE.game.formats.dat import DatRecord
from PyPoE.game.formats.identity import Language
from PyPoE.support.diagnostics import Msg, console
from PyPoE.wiki.columns import Column, ColumnMap, positive, present, project
from PyPoE.wiki.game_id import game_id
from PyPoE.wiki.images import _shade_sigil as _shade_map_sigil
from PyPoE.wiki.images import decode_dds
from PyPoE.wiki.items import poe1_component
from PyPoE.wiki.model import Record
from PyPoE.wiki.poe1.items import ItemsParser
from PyPoE.wiki.selection import ItemExclusions, Row


def crop_map_icon(image: PILImage) -> PILImage:
    return image.crop((0, 0, 78, 78))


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

    _exclusions: ClassVar[ItemExclusions] = ItemExclusions(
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

    _type_map = poe1_component(
        "Maps",
        Column("Tier", "map_tier"),
        Column("Regular_WorldAreasKey", "map_area_id", game_id),
        Column("Regular_WorldAreasKey", "map_area_level", lambda v: v["AreaLevel"]),
        Column("Unique_WorldAreasKey", "unique_map_area_id", game_id, when=present),
        Column(
            "Unique_WorldAreasKey",
            "unique_map_area_level",
            lambda v: v["AreaLevel"],
            when=present,
        ),
        Column("Shaped_AreaLevel", "map_area_level", when=positive),
    )

    def _disambiguate(self, kind, fields, item, reader):
        if kind != "Map":
            return None
        # Legacy titles use the generation, which can span many selected series.
        base_id = game_id(item).removeprefix("Metadata/Items/Maps/")
        generation = max(
            (key for key in constants.MAP_SERIES_GENERATION_MAP if base_id.startswith(key)),
            key=len,
            default="",
        )
        series = self._index_for(self._MAPSERIES_FILE_NAME, "Id").get(generation, ())
        return self._format_map_name(item, series[0] if len(series) == 1 else None)

    def _map_key_extra(self, infobox, base_item_type, map_key):
        tier = map_key["MapTier"]
        infobox["map_area_level"] = self._index_for("MapTiers.dat64", "Tier")[tier][0]["Level"]

    _type_map_key = poe1_component(
        "MapKeys", Column("MapTier", "map_tier"), key="BaseItemType", extra=_map_key_extra
    )

    def _format_map_name(self, base_item_type, map_series=None, language=None):
        if language is None:
            language = self.lang
        if "Harbinger" in game_id(base_item_type):
            # Resolve name conflicts between Harbinger maps
            key = re.sub(r"^.*Harbinger", "", game_id(base_item_type))
            labels = self._LANG.get(language, self._LANG["English"])
            name = f"{base_item_type['Name']} ({labels[key]})"
        else:
            name = base_item_type["Name"]
        if map_series:
            name = f"{name} ({map_series['Name']})"
        return name

    @classmethod
    def series_options(cls, root: str, *, atlas: bool) -> list[tuple[str, str]]:
        """Expose exact IDs, excluding generations that have no atlas data."""
        source = cls(root, context=DataContext(root, Language("English"), game=1))
        options = {}
        for row in source.rr[cls._MAPSERIES_FILE_NAME]:
            key = game_id(row)
            if not key or key in options:
                msg = f"Missing or duplicate map series ID {key!r}."
                raise ValueError(msg)
            if not atlas or not source._is_legacy_series(key, warn=False):
                options[key] = row["Name"]
        if not options:
            msg = "No matching map series in this build."
            raise ValueError(msg)
        return list(options.items())

    def _get_map_series(self) -> Row:
        args = self.parsed_args
        if args.map_series_id is not None:
            column, value, label = "Id", args.map_series_id, "ID"
        elif args.map_series is not None:
            column, value, label = "Name", args.map_series, "name"
        else:
            map_series = self.rr[self._MAPSERIES_FILE_NAME][-1]
            console(
                'No map series specified. Using latest series "%s".' % (map_series["Name"],),
                msg=Msg.warning,
            )
            return map_series

        matches = self._index_for(self._MAPSERIES_FILE_NAME, column).get(value)
        if not matches:
            msg = f"Unknown map series {label} {value!r}. List series with 'pypoe map export --kind series'."
            raise ValueError(msg)
        if len(matches) > 1:
            if column == "Id":
                msg = f"Duplicate map series ID {value!r} in MapSeries."
                raise ValueError(msg)
            ids = ", ".join(game_id(row) for row in matches)
            msg = f"Ambiguous map series {value!r}. Choose a --series-id: {ids}"
            raise ValueError(msg)
        return matches[0]

    def _get_map_generation(self, series_id: str) -> int:
        return constants.MAP_SERIES_GENERATION_MAP.get(
            series_id, constants.MAP_GENERATION.WAR_FOR_THE_ATLAS
        )

    def _is_legacy_series(self, series_id: str, *, warn: bool = True) -> bool:
        if f"{series_id}Tier" not in self.rr["MapSeriesTiers.dat64"].specification.columns_all:
            # If series is missing tier data, it's probably a legacy map series.
            # Otherwise, there's a problem with the dat spec.
            generation = self._get_map_generation(series_id)
            if generation < constants.MAP_GENERATION.WAR_FOR_THE_ATLAS:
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

    def _series_uses_map_keys(self, map_series: Row, table=None) -> bool:
        table = table if table is not None else self.rr[self._MAPSERIES_FILE_NAME]
        boundary = next(
            (
                row.rowid
                for row in table
                if self._series_tier_column(game_id(row)) == self._MAP_KEYS_TIER_COLUMN
            ),
            None,
        )
        return boundary is not None and map_series.rowid >= boundary

    def _get_maps_in_series(self, map_series: Row) -> list[DatRecord]:
        parsed_args = self.parsed_args
        series_id = game_id(map_series)
        generation = self._get_map_generation(series_id)
        legacy = self._is_legacy_series(series_id)
        names = set(parsed_args.name) if getattr(parsed_args, "name", None) else None
        maps = []
        for map_data in self.rr["Maps.dat64"]:
            if map_data["MapGeneration"] != generation:
                continue
            item = map_data["BaseItemTypesKey"]
            if self._in_skip_list(item):
                continue
            # Only include named maps, if filtering by name
            if names and item["Name"] not in names:
                continue
            if legacy or self._get_map_series_tier(map_data, map_series) > 0:
                maps.append(map_data)
        return maps

    def _get_map_series_tier(self, map_data: DatRecord, map_series: Row) -> int:
        tiers = self._index_for("MapSeriesTiers.dat64", "MapsKey").get(map_data.rowid)
        if tiers is None:
            return 0
        column = self._series_tier_column(game_id(map_series))
        tier = tiers[column]
        if tier:
            return tier
        item = map_data.get("BaseItemTypesKey")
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
            if earlier_tier := tiers.get(earlier, 0):
                return earlier_tier
        return 0

    _PLATES = {
        "Base": "BaseIcon_DDSFile",
        "Shaper": "Shaper_DDSFile",
        "Nightmare": "Purple_DDSFile",
        "UberMemory": "UberMemory_DDSFile",
    }

    def _get_map_tablet_images(self, map_series: Row) -> dict[str, PILImage | None]:
        parsed_args = self.parsed_args
        images = {}
        for name, column in self._PLATES.items():
            file = map_series[column]
            if file:
                raw = self.file_system.get_file(file)
                image = crop_map_icon(decode_dds(self.file_system.extract_dds(raw)))
                self._write_dds(
                    data=raw,
                    out_path=os.path.join(self._img_path, f"{name}.dds"),
                    parsed_args=parsed_args,
                    process=crop_map_icon,
                    image=image,
                )
                images[name] = image
            else:
                images[name] = None
        return images

    def _plate(self, item, plates):
        key = game_id(item)
        if key in self._MAPS_NIGHTMARE and plates["Nightmare"]:
            return "Nightmare"
        if key in self._MAPS_UBER_MEMORY and plates["UberMemory"]:
            return "UberMemory"
        if plates["Shaper"] and any(
            game_id(mod) == "MapShaperInfluence" for mod in item["Implicit_ModsKeys"]
        ):
            return "Shaper"
        return "Base"

    def _icon_options(self, item, mode):
        key = game_id(item)
        return (
            mode == "series" and key not in self._MAPS_TO_SKIP_COLORING,
            mode != "legacy" and key not in self._MAPS_TO_SKIP_COMPOSITING,
        )

    def _get_map_icon_process(
        self,
        map_tier: int,
        base_item_type: DatRecord,
        do_coloring: bool = False,
        do_compositing: bool = False,
        tablet_images: dict[str, PILImage | None] | None = None,
    ) -> Callable[[PILImage], PILImage]:
        if tablet_images is None:
            tablet_images = {}

        def process(img: PILImage) -> PILImage:
            # Recolor the map icon if appropriate and layer the map icon with the base icon.
            if do_coloring and map_tier > 5:
                shade = "mid tier" if map_tier <= 10 else "high tier"
                if map_tier > 16:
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

    _shade_sigil = _shade_map_sigil

    def _map_icon_name(self, infobox, item, series, name, series_name):
        """Use the local filename even when the wiki links to the English series icon."""
        infobox["map_series"] = series["Name"]
        if game_id(item) in self._MAPS_TO_SKIP_COMPOSITING:
            icon_name = infobox["inventory_icon"] = name
        else:
            icon_name = infobox["map_series_icon"] = series_name

        if self.lang != "English" and self.parsed_args.english_file_link:
            english = self.english_reader
            infobox["map_series_icon"] = self._format_map_name(
                english[self._BASEITEMTYPES_FILE_NAME][item.rowid],
                english[self._MAPSERIES_FILE_NAME][series.rowid],
                "English",
            )
        return icon_name

    def icon_series(self, item, fields):
        """Disambiguate recurring series labels using the actual map generation."""
        table = self.rr["MapSeries.dat64"]
        table.ensure_index("Name")
        keys = game_id(item["ItemClassesKey"]) == "MapKey"
        generation = (
            None
            if keys
            else self.rr["Maps.dat64"].one("BaseItemTypesKey", item.rowid)["MapGeneration"]
        )
        matches = [
            row
            for row in table.index["Name"].get(fields.get("map_series"), ())
            if self._series_uses_map_keys(row, table) == keys
            and (keys or self._get_map_generation(game_id(row)) == generation)
        ]
        if len(matches) != 1:
            msg = "No unique map series for this generation"
            raise ValueError(msg)
        series = matches[0]
        names = {}
        stem = self._map_icon_name(
            names, item, series, self._format_map_name(item), self._format_map_name(item, series)
        )
        if any(fields.get(k) != v for k, v in names.items()):
            msg = "Map icon differs from the client"
            raise ValueError(msg)
        return series, stem

    def render_icon(self, item, series, image, load):
        """Load only the one plate needed by this missing file."""
        if game_id(item["ItemClassesKey"]) == "MapKey":
            mode = "map_key"
            tier = self.rr["MapKeys.dat64"].one("BaseItemType", item.rowid)["MapTier"]
        else:
            mode = "legacy" if self._is_legacy_series(game_id(series)) else "series"
            row = self.rr["Maps.dat64"].one("BaseItemTypesKey", item.rowid)
            tier = row["Tier"] if mode == "legacy" else self._get_map_series_tier(row, series)
        color, composite = self._icon_options(item, mode)
        tablets: dict[str, PILImage | None] = dict.fromkeys(self._PLATES)
        if composite:
            paths = {key: series[field] for key, field in self._PLATES.items()}
            key = self._plate(item, paths)
            if not paths[key]:
                msg = "Missing map plate"
                raise ValueError(msg)
            tablets[key] = crop_map_icon(load(paths[key]))
        return self._get_map_icon_process(tier, item, color, composite, tablets)(image)

    def _export_map_items(
        self,
        maps: list[DatRecord],
        map_series: Row,
        *,
        mode: Literal["map_key", "legacy", "series"],
    ) -> ExporterResult:
        parsed_args = self.parsed_args
        r = ExporterResult()
        map_keys = mode == "map_key"
        item_column = "BaseItemType" if map_keys else "BaseItemTypesKey"

        # Check the series-filtered rows before writing any icons or partial drafts.
        if requested := getattr(parsed_args, "name", None):
            missing = set(requested).difference(row[item_column]["Name"] for row in maps)
            if missing:
                names = ", ".join(sorted(map(repr, missing)))
                msg = f"No matching map in series {map_series['Name']!r}: {names}"
                raise ValueError(msg)

        if parsed_args.store_images:
            self._image_init(parsed_args)
            tablet_images = None if mode == "legacy" else self._get_map_tablet_images(map_series)

        for map_data in maps:
            base_item_type = map_data[item_column]
            name = self._format_map_name(base_item_type)
            name_series = self._format_map_name(base_item_type, map_series)
            # Map keys only need a separate tier read when writing the icon.
            tier = 0 if map_keys else map_data["Tier"]
            if mode == "series":
                tier = self._get_map_series_tier(map_data, map_series)

            infobox = {}
            self._process_base_item_type(base_item_type, infobox)
            alternatives = ()
            if map_keys:
                self._type_map_key(infobox, base_item_type)
                title = name
            else:
                self._type_map(infobox, base_item_type)
                page = self._process_name_conflicts(infobox, base_item_type, self.lang)
                if page is None:
                    continue

                infobox["map_tier"] = tier
                infobox["map_area_level"] = 67 + tier
                if map_data["Unique_WorldAreasKey"]:
                    infobox["unique_map_area_level"] = 67 + tier
                # Maps drop at one tier lower, except tier 1 maps can drop early.
                infobox["drop_level"] = 66 + tier if tier > 1 else 58
                title = f"Map:{name_series}"
                if page != name_series:
                    alternatives = (f"Map:{page}",)

            icon_name = self._map_icon_name(infobox, base_item_type, map_series, name, name_series)
            Record(
                "map",
                f"{game_id(base_item_type)}#{game_id(map_series)}",
                infobox,
                title=title,
                file_label=name,
                alternatives=alternatives,
            ).emit(r, self.schema, parsed_args)

            if parsed_args.store_images:
                dds_file_path = base_item_type["ItemVisualIdentity"]["DDSFile"]
                if not dds_file_path:
                    warnings.warn(
                        f'Missing inventory icon for "{base_item_type["Name"]}"', stacklevel=2
                    )
                    continue

                map_ico = os.path.join(self._img_path, f"{icon_name} inventory icon.dds")
                do_coloring, do_compositing = self._icon_options(base_item_type, mode)
                self._write_dds(
                    data=self.file_system.get_file(dds_file_path),
                    out_path=map_ico,
                    parsed_args=parsed_args,
                    process=self._get_map_icon_process(
                        map_data["MapTier"] if map_keys else tier,
                        base_item_type,
                        do_coloring,
                        do_compositing,
                        tablet_images,
                    ),
                )
        return r

    def _export_legacy_maps(self, map_series: Row) -> ExporterResult:
        legacy = self._is_legacy_series(game_id(map_series))
        maps = self._get_maps_in_series(map_series)
        console(f"Processing {len(maps)} maps in {map_series['Name']} series...")
        return self._export_map_items(maps, map_series, mode="legacy" if legacy else "series")

    def _export_map_keys(self, map_series: Row) -> ExporterResult:
        parsed_args = self.parsed_args
        names = set(parsed_args.name) if getattr(parsed_args, "name", None) else None
        maps = []
        for map_data in self.rr["MapKeys.dat64"]:
            item = map_data["BaseItemType"]
            if self._in_skip_list(item):
                continue
            # Only include named maps, if filtering by name
            if names and item["Name"] not in names:
                continue
            maps.append(map_data)
        console(f"Processing {len(maps)} maps...")
        return self._export_map_items(maps, map_series, mode="map_key")

    def export_maps(self, parsed_args):
        self._parsed_args = parsed_args
        map_series = self._get_map_series()
        if self._series_uses_map_keys(map_series):
            return self._export_map_keys(map_series)
        return self._export_legacy_maps(map_series)

    def export_map_series(self, parsed_args):
        tiers = [
            {"ordinal": i, "id": game_id(tier), "name": tier["Name"]}
            for i, tier in enumerate(self.rr[self._MAPSERIES_FILE_NAME], 1)
        ]
        return ExporterResult(
            [self.schema.lua.module("map_series", "Atlas/map series", tiers, topic="map-series")]
        )

    def _process_atlas_nodes_old(self, map_series: Row) -> list[dict[str, object]]:
        console(
            f"{map_series['Name']} is not the current map series. "
            "The export will not be able to include all Atlas node data.",
            msg=Msg.warning,
        )
        maps = self._get_maps_in_series(map_series)
        console(f"Processing Atlas nodes for {len(maps)} maps in {map_series['Name']} series...")

        atlas_data: list[dict[str, object]] = []
        for map_data in maps:
            for world_area in (
                map_data["Regular_WorldAreasKey"],
                map_data["Unique_WorldAreasKey"],
            ):
                if not world_area:
                    continue
                node_data: dict[str, object] = {
                    "series_id": game_id(map_series),
                    "area_id": game_id(world_area),
                    "tier_0": self._get_map_series_tier(map_data, map_series),
                }
                atlas_data.append(node_data)
        atlas_data = sorted(atlas_data, key=lambda x: str(x["area_id"]))
        return atlas_data

    def _process_atlas_nodes_current(
        self, map_series: Row, files: list[tuple[str, str]]
    ) -> list[dict[str, object]]:
        parsed_args = self.parsed_args

        column_map: ColumnMap = (
            Column("Id", "id"),
            Column("Area2", "area_id", game_id, when=bool),
            Column("Tier", "tier_0", when=positive),
            Column(
                "Connections", "connections", lambda v: [game_id(node) for node in v], when=bool
            ),
            Column("NotOnAtlas", "is_off_atlas", when=bool),
            Column("DivCards", "div_cards", lambda v: [game_id(card) for card in v], when=bool),
            Column("Region", "region_id", game_id, when=bool),
        )

        nodes = list(self.rr["AtlasNode.dat64"])
        console(f"Found {len(nodes)} Atlas nodes in {map_series['Name']} series. Processing...")

        if parsed_args.store_images:
            self._image_init(parsed_args)

        atlas_data: list[dict[str, object]] = []
        for node in nodes:
            node_data: dict[str, object] = {}

            # Copy over simple fields from the .dat64
            node_data.update(project(node, column_map))

            node_data["series_id"] = game_id(map_series)

            atlas_data.append(node_data)

            path = node["Node_DDSFile"]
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
                warnings.warn(f'Missing Atlas node icon for "{name}"')
        return atlas_data

    def export_atlas_nodes(self, parsed_args):
        self._parsed_args = parsed_args
        r = ExporterResult()

        map_series = self._get_map_series()
        if self._is_legacy_series(game_id(map_series)):
            msg = f"No Atlas node data for legacy map series {map_series['Name']}."
            raise ValueError(msg)

        files = []
        if map_series.rowid == self.rr[self._MAPSERIES_FILE_NAME][-1].rowid:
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
