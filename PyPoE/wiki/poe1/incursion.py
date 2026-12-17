"""Parsers for incursion related things."""

from PyPoE.export.render import ExporterResult
from PyPoE.support.diagnostics import Msg, console
from PyPoE.wiki.columns import Column, joined_ids, present, project
from PyPoE.wiki.game_id import game_id
from PyPoE.wiki.images import crop_icon, decode_dds
from PyPoE.wiki.model import Record
from PyPoE.wiki.parser_base import get_language
from PyPoE.wiki.poe1 import parser
from PyPoE.wiki.selection import TableSelection

__all__ = []


def room_icon(path):
    return path.removeprefix("Art/2DArt/UIImages/InGame/Incursion/Rooms/")


def room_image(image, record):
    return crop_icon(image, record.x1, record.y1, record.w, record.h)


class IncursionRoomParser(TableSelection, parser.BaseParser):
    table_name = "IncursionRooms.dat64"

    _NAME_APPENDIX_BY_ID = {
        "English": {
            "QueensChambersI": " (tier 1)",
            "QueensChambersII": " (tier 2)",
            "QueensChambersIII": " (tier 3)",
        },
    }

    _COPY_KEYS = (
        Column("Id", "id", when=present),
        Column("Name", "name", when=present),
        Column(
            "Description",
            "description",
            lambda value: value.replace("\n", "<br />"),
            when=present,
        ),
        Column(
            "FlavourText",
            "flavour_text",
            lambda value: value.replace("\n", "<br />"),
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
        Column("MinLevel", "min_level", when=lambda value: value != 0),
        Column("ModsKey", "modifier_ids", joined_ids, when=present),
    )

    _incursion_room_page_name = {
        "English": "incursion room",
    }

    def export(self, parsed_args, incursion_rooms):
        r = ExporterResult()

        if not incursion_rooms:
            console(
                "No incursion rooms  found for the specified parameters. Quitting.",
                msg=Msg.warning,
            )
            return r
        console("Found %s rooms..." % len(incursion_rooms))

        console("Additional files may be loaded. Processing information - this may take a while...")
        self._image_init(parsed_args)
        atlases = {}

        console("Parsing data into templates...")
        for incursion_room in incursion_rooms:
            if "TEMPLATE" in game_id(incursion_room):
                console('Skipping template room "%s"' % game_id(incursion_room), msg=Msg.warning)
                continue
            elif not incursion_room["Name"]:
                console(
                    'Skipping incursion room "%s" without a name' % game_id(incursion_room),
                    msg=Msg.warning,
                )
                continue
            data = project(incursion_room, self._COPY_KEYS, required=True)

            if incursion_room["IncursionArchitectKey"]:
                mv = incursion_room["IncursionArchitectKey"]["MonsterVarietiesKey"]
                data["architect_metadata_id"] = game_id(mv)
                data["architect_name"] = mv["Name"]

            if parsed_args.store_images and incursion_room["UIIcon"]:
                record = self.data_context.ui_images[incursion_room["UIIcon"]]
                if record.source not in atlases:
                    raw = self.file_system.get_file(record.source)
                    atlases[record.source] = decode_dds(self.file_system.extract_dds(raw))
                icon = room_image(atlases[record.source], record)
                icon.save(self._img_path / f"{data['icon']} incursion room icon.png")

            language = get_language()
            appendix = self._NAME_APPENDIX_BY_ID.get(language, {}).get(data["id"])
            page = incursion_room["Name"]
            if appendix is not None:
                page += appendix

            page_type = self._incursion_room_page_name.get(language, "incursion room")
            Record(
                "incursion",
                game_id(incursion_room),
                data,
                title=page,
                alternatives=(incursion_room["Name"] + " (%s)" % page_type,),
            ).emit(r, self.schema, parsed_args)

        return r
