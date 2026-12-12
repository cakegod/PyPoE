"""
Overview
===============================================================================

+----------+------------------------------------------------------------------+
| Path     | PyPoE/cli/exporter/wiki/parsers/incursion.py                     |
+----------+------------------------------------------------------------------+
| Version  | 1.0.0a0                                                          |
+----------+------------------------------------------------------------------+
| Revision | $Id$                  |
+----------+------------------------------------------------------------------+
| Author   | Omega_K2                                                         |
+----------+------------------------------------------------------------------+

Description
===============================================================================

Parsers for incursion related things.

Agreement
===============================================================================

See PyPoE/LICENSE

Documentation
===============================================================================

Public API
-------------------------------------------------------------------------------

Internal API
-------------------------------------------------------------------------------
"""

# =============================================================================
# Imports
# =============================================================================

# Python
import os
from functools import partialmethod

# 3rd-party
from dds import decode_dds

from PyPoE.cli.core import Msg, console
from PyPoE.cli.exporter.wiki import parser
from PyPoE.cli.exporter.wiki.handler import ExporterHandler
from PyPoE.cli.exporter.wiki_common.catalog import ROOMS, command_group
from PyPoE.cli.exporter.wiki_common.columns import Column, joined_ids, project

# self
from PyPoE.cli.exporter.wiki_common.model import Export
from PyPoE.cli.exporter.wiki_common.templates import WikiTemplate
from PyPoE.poe.file.idl import IDLFile

# =============================================================================
# Globals
# =============================================================================

__all__ = []

# =============================================================================
# Classes
# =============================================================================


class IncursionRoomTemplate(WikiTemplate):
    COPY_KEYS = ()

    NAME = "Incursion room"
    ADD_INCLUDE = False
    INDENT = 24


class IncursionCommandHandler(ExporterHandler):
    def __init__(self, sub_parser):
        group = command_group(sub_parser, "incursion", "Incursion data exporter")
        ROOMS.register(self, group, IncursionRoomParser)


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
        Column("Id", "id"),
        Column("Name", "name"),
        Column("Description", "description", lambda value: value.replace("\n", "<br />")),
        Column("FlavourText", "flavour_text", lambda value: value.replace("\n", "<br />")),
        Column("Tier", "tier"),
        Column(
            "RoomUpgrade_IncursionRoomsKey",
            "upgrade_room_id",
            lambda value: value["Id"],
            when=lambda value: value is not None,
        ),
        Column(
            "UIIcon",
            "icon",
            lambda value: value.replace("Art/2DArt/UIImages/InGame/Incursion/Rooms/", ""),
        ),
        Column("MinLevel", "min_level", when=bool),
        Column("ModsKey", "modifier_ids", joined_ids, when=bool),
        # ('IncursionArchitectKey', {
        #    'template': 'architect_metadata_id',
        #    'format': lambda value: value['MonsterVarietiesKey']['Id'],
        #    'condition': lambda value: value is not None,
        # }),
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
        r: list[Export] = []

        if not incursion_rooms:
            console(
                "No incursion rooms  found for the specified parameters. Quitting.",
                msg=Msg.warning,
            )
            return r
        console("Found %s rooms..." % len(incursion_rooms))

        console("Additional files may be loaded. Processing information - this may take a while...")
        self._image_init(parsed_args)
        idl_sources = set()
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
            data = project(incursion_room, self._COPY_KEYS)

            if incursion_room["IncursionArchitectKey"]:
                mv = incursion_room["IncursionArchitectKey"]["MonsterVarietiesKey"]
                data["architect_metadata_id"] = mv["Id"]
                data["architect_name"] = mv["Name"]

            if parsed_args.store_images and incursion_room["UIIcon"]:
                idl_record = idl_lookup[incursion_room["UIIcon"]]
                src = os.path.join(self._img_path, os.path.split(idl_record.source)[-1])
                if src not in idl_sources:
                    console('Writing source file "%s" to images' % src)
                    with open(src, "wb") as f:
                        img_data = self.file_system.extract_dds(
                            self.file_system.get_file(idl_record.source)
                        )
                        f.write(img_data[:84])
                        if img_data[84:88].decode("ascii") == "DXT4":
                            f.write("DXT5".encode("ascii"))
                        else:
                            f.write(img_data[84:88])
                        f.write(img_data[88:])
                    idl_sources.add(src)

                with open(src, "rb") as fh:
                    src_data = fh.read()
                    crop = (idl_record.x1, idl_record.y1, idl_record.w, idl_record.h)
                    dst_img = decode_dds(src_data, crop)
                    dst_img.save(
                        "%(dst)s incursion room icon.png"
                        % {"dst": os.path.join(self._img_path, data["icon"])}
                    )

            language = self.lang
            appendix = self._NAME_APPENDIX_BY_ID[language].get(data["id"])
            page = data["name"]
            if appendix is not None:
                page += appendix

            r.append(
                Export(
                    page=page,
                    filename="incursion_room_%s.txt" % page,
                    content=IncursionRoomTemplate(data, parsed_args.format),
                    summary="Incursion room updater",
                    alternatives=(
                        data["name"] + " (%s)" % self._incursion_room_page_name[self.lang],
                    ),
                )
            )

        if idl_sources:
            console("Cleaning up image files that are no longer necessary")
            for src in idl_sources:
                os.remove(os.path.join(self._img_path, src))

        return r
