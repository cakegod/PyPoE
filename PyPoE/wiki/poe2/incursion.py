"""Parsers for incursion related things."""

import os
from collections import OrderedDict
from functools import partialmethod
from typing import ClassVar

from PyPoE.cli.console import Msg, console
from PyPoE.game.formats.idl import IDLFile
from PyPoE.wiki.arguments import BuilderOptions
from PyPoE.wiki.images import crop_icon, decode_dds
from PyPoE.wiki.parser_base import get_language
from PyPoE.wiki.poe2 import parser
from PyPoE.wiki.poe2.page import WikiPageEntry
from PyPoE.wiki.poe2.publisher import ExporterHandler, ExporterResult
from PyPoE.wiki.wikitext import ColumnMap

__all__ = []


class IncursionRoomWikiCondition(parser.WikiCondition):
    COPY_KEYS: ClassVar[tuple[str, ...]] = ()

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
    # IncursionRooms is absent from the 0.5.5.10 index.
    _files = []

    def _has_rooms(self) -> bool:
        index = self.file_system.index
        try:
            if index is None:
                raise KeyError("The data index is not loaded")
            index.get_file_record("Data/Balance/IncursionRooms.datc64")
            return True
        except (FileNotFoundError, KeyError):
            console(
                "IncursionRooms.datc64 is absent from this patch; skipping incursions.",
                msg=Msg.warning,
            )
            return False

    _incursion_column_index_filter = partialmethod(
        parser.BaseParser._column_index_filter,
        dat_file_name="IncursionRooms.dat64",
        error_msg="Several incursion rooms have not been found:\n%s",
    )

    _COPY_KEYS: ClassVar[ColumnMap] = (
        (
            (
                "Id",
                {
                    "template": "id",
                },
            ),
            (
                "Name",
                {
                    "template": "name",
                },
            ),
            (
                "Description",
                {
                    "template": "description",
                    "format": lambda value: value.replace("\n", "<br />"),
                },
            ),
            (
                "FlavourText",
                {
                    "template": "flavour_text",
                    "format": lambda value: value.replace("\n", "<br />"),
                },
            ),
            (
                "Tier",
                {
                    "template": "tier",
                },
            ),
            (
                "RoomUpgrade_IncursionRoomsKey",
                {
                    "template": "upgrade_room_id",
                    "format": lambda value: value["Id"],
                    "condition": lambda value: value is not None,
                },
            ),
            (
                "UIIcon",
                {
                    "template": "icon",
                    "format": lambda value: value.replace(
                        "Art/2DArt/UIImages/InGame/Incursion/Rooms/", ""
                    ),
                },
            ),
            (
                "MinLevel",
                {
                    "template": "min_level",
                    "default": 0,
                },
            ),
            (
                "ModsKey",
                {
                    "template": "modifier_ids",
                    "format": lambda value: ", ".join([v["Id"] for v in value]),
                    "condition": lambda value: value,
                },
            ),
            # ('IncursionArchitectKey', {
            #    'template': 'architect_metadata_id',
            #    'format': lambda value: value['MonsterVarietiesKey']['Id'],
            #    'condition': lambda value: value is not None,
            # }),
        )
    )

    _incursion_room_page_name: ClassVar[dict[parser.LanguageKey, str]] = {
        "English": "incursion room",
    }

    def by_rowid(self, parsed_args: BuilderOptions):
        if not self._has_rooms():
            return ExporterResult()
        return self.export(
            parsed_args,
            self.rr["IncursionRooms.dat64"][parsed_args.start : parsed_args.end],
        )

    def by_id(self, parsed_args: BuilderOptions):
        if not self._has_rooms():
            return ExporterResult()
        return self.export(
            parsed_args,
            self._incursion_column_index_filter(column_id="Id", arg_list=parsed_args.id),
        )

    def by_name(self, parsed_args: BuilderOptions):
        if not self._has_rooms():
            return ExporterResult()
        return self.export(
            parsed_args,
            self._incursion_column_index_filter(column_id="Name", arg_list=parsed_args.name),
        )

    def export(self, parsed_args: BuilderOptions, incursion_rooms) -> ExporterResult:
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
            if "TEMPLATE" in incursion_room["Id"]:
                console('Skipping template room "%s"' % incursion_room["Id"], msg=Msg.warning)
                continue
            elif not incursion_room["Name"]:
                console(
                    'Skipping incursion room "%s" without a name' % incursion_room["Id"],
                    msg=Msg.warning,
                )
                continue
            data: OrderedDict[str, object] = OrderedDict()

            for row_key, copy_data in self._COPY_KEYS:
                value = incursion_room[row_key]

                condition = copy_data.get("condition")
                if condition is not None and not condition(incursion_room):
                    continue

                # Skip default values to reduce size of template
                if value == copy_data.get("default"):
                    continue

                fmt = copy_data.get("format")
                if fmt:
                    value = fmt(value)
                data[copy_data["template"]] = value

            if incursion_room["IncursionArchitectKey"]:
                mv = incursion_room["IncursionArchitectKey"]["MonsterVarietiesKey"]
                data["architect_metadata_id"] = mv["Id"]
                data["architect_name"] = mv["Name"]

            cond = IncursionRoomWikiCondition(
                data=data,
                cmdargs=parsed_args,
            )

            # Template fields are rendered as text, so page names are too.
            room_name = str(data["name"])

            if parsed_args.store_images and incursion_room["UIIcon"]:
                idl_record = idl_lookup[incursion_room["UIIcon"]]
                source = idl_record.source
                if source not in atlases:
                    data_dds = self.file_system.extract_dds(self.file_system.get_file(source))
                    atlases[source] = decode_dds(data_dds)
                dst_img = crop_icon(
                    atlases[source], idl_record.x1, idl_record.y1, idl_record.w, idl_record.h
                )
                icon_name = str(data["icon"])
                dst_img.save(
                    os.path.join(self._img_path, f"{icon_name} incursion room icon.png")
                )

            wiki_page: list[WikiPageEntry] = [
                {
                    "page": room_name,
                    "condition": cond,
                },
                {
                    "page": room_name
                    + " (%s)" % (self._incursion_room_page_name[get_language()]),
                    "condition": cond,
                },
            ]

            r.add_result(
                text=cond,
                out_file="incursion_room_%s.txt" % room_name,
                wiki_page=wiki_page,
                wiki_message="Incursion room updater",
            )

        return r
