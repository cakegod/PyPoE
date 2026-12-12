"""Parsers for incursion related things."""

import os
from functools import partialmethod

from PyPoE.cli.configuration import ConfigKey
from PyPoE.cli.console import Msg, console
from PyPoE.cli.export_config import config
from PyPoE.game.formats.idl import IDLFile
from PyPoE.wiki.columns import Column, joined_ids, present, project
from PyPoE.wiki.game_id import game_id
from PyPoE.wiki.images import crop_icon, decode_dds
from PyPoE.wiki.poe1 import parser
from PyPoE.wiki.poe1.publisher import ExporterHandler, ExporterResult

__all__ = []


class IncursionRoomWikiCondition(parser.WikiCondition):
    COPY_KEYS = ()

    NAME = "Incursion room"
    ADD_INCLUDE = False
    INDENT = 24


class IncursionCommandHandler(ExporterHandler):
    def __init__(self, sub_parser):
        self.parser = sub_parser.add_parser(
            "incursion",
            help="Incursion data exporter",
        )
        self.parser.set_defaults(func=lambda args: self.parser.print_help())

        sub = self.parser.add_subparsers()
        rooms = sub.add_parser(
            "rooms",
            help="Exporting incursion rooms",
        )
        rooms.set_defaults(func=lambda args: rooms.print_help())

        self.add_default_subparser_filters(
            sub_parser=rooms.add_subparsers(),
            cls=IncursionRoomParser,
        )

    def add_default_parsers(self, *args, **kwargs):
        super().add_default_parsers(*args, **kwargs)
        parser = kwargs["parser"]
        self.add_format_argument(parser)
        self.add_image_arguments(parser)


class IncursionRoomParser(parser.BaseParser):
    _files = [
        "IncursionRooms.datc64",
    ]

    _incursion_column_index_filter = partialmethod(
        parser.BaseParser._column_index_filter,
        dat_file_name="IncursionRooms.dat64",
        error_msg="Several incursion rooms have not been found:\n%s",
    )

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
        Column(
            "UIIcon",
            "icon",
            lambda value: value.replace("Art/2DArt/UIImages/InGame/Incursion/Rooms/", ""),
            when=present,
        ),
        Column("MinLevel", "min_level", when=lambda value: value != 0),
        Column("ModsKey", "modifier_ids", joined_ids, when=present),
    )

    _incursion_room_page_name = {
        "English": "incursion room",
    }

    def by_rowid(self, parsed_args):
        return self.export(
            parsed_args,
            self.rr["IncursionRooms.dat64"][parsed_args.start : parsed_args.end],
        )

    def by_id(self, parsed_args):
        return self.export(
            parsed_args,
            self._incursion_column_index_filter(column_id="Id", arg_list=parsed_args.id),
        )

    def by_name(self, parsed_args):
        return self.export(
            parsed_args,
            self._incursion_column_index_filter(column_id="Name", arg_list=parsed_args.name),
        )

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
        if parsed_args.store_images:
            idl = IDLFile()
            idl.read(file_path_or_raw=self.file_system.get_file("Art/UIImages1.txt"))
            idl_lookup = idl.as_dict()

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

            cond = IncursionRoomWikiCondition(
                data=data,
                cmdargs=parsed_args,
            )

            if parsed_args.store_images and incursion_room["UIIcon"]:
                idl_record = idl_lookup[incursion_room["UIIcon"]]
                source = idl_record.source
                if source not in atlases:
                    data_dds = self.file_system.extract_dds(self.file_system.get_file(source))
                    atlases[source] = decode_dds(data_dds)
                dst_img = crop_icon(
                    atlases[source], idl_record.x1, idl_record.y1, idl_record.w, idl_record.h
                )
                dst_img.save(
                    os.path.join(self._img_path, f"{data['icon']} incursion room icon.png")
                )

            language = config.get_option(ConfigKey.LANGUAGE)
            appendix = self._NAME_APPENDIX_BY_ID[language].get(data["id"])
            page = incursion_room["Name"]
            if appendix is not None:
                page += appendix

            r.add_result(
                text=cond,
                out_file="incursion_room_%s.txt" % page,
                wiki_page=[
                    {
                        "page": page,
                        "condition": cond,
                    },
                    {
                        "page": incursion_room["Name"]
                        + " (%s)"
                        % (self._incursion_room_page_name[config.get_option(ConfigKey.LANGUAGE)]),
                        "condition": cond,
                    },
                ],
                wiki_message="Incursion room updater",
            )

        return r
