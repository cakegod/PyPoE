"""Parsers for incursion related things."""

from __future__ import annotations

from typing import TYPE_CHECKING, ClassVar

from typing_extensions import override

from PyPoE.export.render import ExporterResult
from PyPoE.support.diagnostics import Msg, console
from PyPoE.wiki.columns import Column, ColumnMap, joined_ids, present, project
from PyPoE.wiki.game_id import game_id
from PyPoE.wiki.images import crop_icon, decode_dds
from PyPoE.wiki.model import Record
from PyPoE.wiki.parser_base import get_language
from PyPoE.wiki.poe1 import parser
from PyPoE.wiki.poe1.parser import as_row, row_field, row_text
from PyPoE.wiki.selection import TableSelection

if TYPE_CHECKING:
    from collections.abc import Sequence

    from PIL.Image import Image as PILImage

    from PyPoE.export.options import BuilderOptions
    from PyPoE.game.formats.idl import IDLRecord
    from PyPoE.wiki.selection import Row

__all__ = []


def _html_breaks(value: object) -> object:
    if isinstance(value, str):
        return value.replace("\n", "<br />")
    return value


def _nonzero(value: object) -> bool:
    return value != 0


def room_icon(path: object) -> object:
    if isinstance(path, str):
        return path.removeprefix("Art/2DArt/UIImages/InGame/Incursion/Rooms/")
    return path


def room_image(image: PILImage, record: IDLRecord) -> PILImage:
    return crop_icon(image, record.x1, record.y1, record.w, record.h)


class IncursionRoomParser(TableSelection, parser.BaseParser):
    table_name: ClassVar[str] = "IncursionRooms.dat64"

    _NAME_APPENDIX_BY_ID: ClassVar[dict[str, dict[str, str]]] = {
        "English": {
            "QueensChambersI": " (tier 1)",
            "QueensChambersII": " (tier 2)",
            "QueensChambersIII": " (tier 3)",
        },
    }

    _COPY_KEYS: ColumnMap = (
        Column("Id", "id", when=present),
        Column("Name", "name", when=present),
        Column(
            "Description",
            "description",
            _html_breaks,
            when=present,
        ),
        Column(
            "FlavourText",
            "flavour_text",
            _html_breaks,
            when=present,
        ),
        Column("Tier", "tier", when=present),
        Column(
            "RoomUpgrade_IncursionRoomsKey",
            "upgrade_room_id",
            game_id,
            when=present,
        ),
        Column("UIIcon", "icon", room_icon, when=present),
        Column("MinLevel", "min_level", when=_nonzero),
        Column("ModsKey", "modifier_ids", joined_ids, when=present),
    )

    _incursion_room_page_name: ClassVar[dict[str, str]] = {
        "English": "incursion room",
    }

    @override
    def export(
        self, parsed_args: BuilderOptions, incursion_rooms: Sequence[Row], /
    ) -> ExporterResult:
        r = ExporterResult()

        if not incursion_rooms:
            console(
                "No incursion rooms  found for the specified parameters. Quitting.",
                msg=Msg.warning,
            )
            return r
        console(f"Found {len(incursion_rooms)} rooms...")

        console("Additional files may be loaded. Processing information - this may take a while...")
        self._image_init(parsed_args)
        atlases: dict[str, PILImage] = {}

        console("Parsing data into templates...")
        for incursion_room in incursion_rooms:
            key = game_id(incursion_room)
            if "TEMPLATE" in key:
                console(f'Skipping template room "{key}"', msg=Msg.warning)
                continue
            name = row_text(incursion_room, "Name")
            if not name:
                console(
                    f'Skipping incursion room "{key}" without a name',
                    msg=Msg.warning,
                )
                continue
            data = project(incursion_room, self._COPY_KEYS, required=True)

            architect = as_row(row_field(incursion_room, "IncursionArchitectKey"))
            if architect is not None:
                mv = as_row(row_field(architect, "MonsterVarietiesKey"))
                if mv is not None:
                    data["architect_metadata_id"] = game_id(mv)
                    data["architect_name"] = row_field(mv, "Name")

            icon_path = row_text(incursion_room, "UIIcon")
            if parsed_args.store_images and icon_path:
                record = self.data_context.ui_images[icon_path]
                if record.source not in atlases:
                    raw = self.file_system.get_file(record.source)
                    atlases[record.source] = decode_dds(self.file_system.extract_dds(raw))
                icon = room_image(atlases[record.source], record)
                icon.save(self._img_path / f"{data['icon']} incursion room icon.png")

            language = get_language()
            room_id = data["id"]
            appendix = self._NAME_APPENDIX_BY_ID.get(language, {}).get(
                room_id if isinstance(room_id, str) else ""
            )
            page_type = self._incursion_room_page_name.get(language, "incursion room")
            Record(
                "incursion",
                key,
                data,
                title=f"{name}{appendix or ''}",
                alternatives=(f"{name} ({page_type})",),
            ).emit(r, self.schema, parsed_args)

        return r
