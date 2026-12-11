"""Ascendancy-class infobox exporter. The live pages contain a large manual
article body. The WikiCondition replaces only the first ``{{Ascendancy class}}``
template and keeps the rest of the page, so a run cannot replace the article
with an infobox-only stub.
"""

from collections import OrderedDict
from functools import partialmethod

from PyPoE.cli.console import Msg, console
from PyPoE.wiki.game_id import game_id
from PyPoE.wiki.poe2 import parser
from PyPoE.wiki.poe2.publisher import ExporterHandler, ExporterResult

__all__ = []


class AscendancyWikiCondition(parser.WikiCondition):
    # Keep existing page values out of the infobox data. The live article body
    # is still preserved by WikiCondition.
    COPY_KEYS = ()
    NAME = "Ascendancy class"
    ADD_INCLUDE = False
    INDENT = 2

    def _get_text(self, data):
        return ("{{Ascendancy class\n|name = %s\n|flavour_text = %s\n}}") % (
            data["name"],
            data["flavour_text"],
        )


class AscendancyCommandHandler(ExporterHandler):
    def __init__(self, sub_parser):
        self.parser = sub_parser.add_parser(
            "ascendancy",
            help="Ascendancy-class infobox exporter",
        )
        self.parser.set_defaults(func=lambda args: self.parser.print_help())

        sub = self.parser.add_subparsers()
        self.add_default_subparser_filters(
            sub_parser=sub,
            cls=AscendancyParser,
        )

    def add_default_parsers(self, *args, **kwargs):
        super().add_default_parsers(*args, **kwargs)
        self.add_format_argument(kwargs["parser"])


class AscendancyParser(parser.BaseParser):
    _files = [
        "Ascendancy.dat",
        "Characters.dat",
    ]

    _ascendancy_column_index_filter = partialmethod(
        parser.BaseParser._column_index_filter,
        dat_file_name="Ascendancy.dat",
        error_msg="Several ascendancies have not been found:\n%s",
    )

    def by_rowid(self, parsed_args):
        return self.export(
            parsed_args,
            self.rr["Ascendancy.dat"].table_data[parsed_args.start : parsed_args.end],
        )

    def by_id(self, parsed_args):
        return self.export(
            parsed_args,
            self._ascendancy_column_index_filter(
                column_id="Id",
                arg_list=parsed_args.id,
            ),
        )

    def by_name(self, parsed_args):
        return self.export(
            parsed_args,
            self._ascendancy_column_index_filter(
                column_id="Name",
                arg_list=parsed_args.name,
            ),
        )

    def export(self, parsed_args, ascendancies):
        r = ExporterResult()

        rows = [
            row
            for row in ascendancies
            if row["Name"]
            and not row["Name"].startswith(("[DNT", "[UNUSED"))
            and not row["Disabled"]
        ]
        console("%s ascendancy classes left for processing." % len(rows))

        if not rows:
            console(
                "No ascendancy classes found for the specified parameters. Quitting.",
                msg=Msg.warning,
            )
            return r

        for row in rows:
            flavour_text = (row["FlavourText"] or "").replace("\r\n", "\n").replace("\r", "\n")
            if not game_id(row) or not flavour_text:
                console(
                    'Skipping ascendancy "%s" with no Id or FlavourText' % row["Name"],
                    msg=Msg.warning,
                )
                continue

            # 1.0 stores the public ascendancy name in Name. The older patch
            # only has the internal character id here, so keep that output.
            display_name = (
                row["Name"] if getattr(self.specification, "poe2_patch", None) else game_id(row)
            )
            data = OrderedDict(
                (
                    ("name", display_name),
                    ("flavour_text", "''%s''" % flavour_text),
                )
            )
            condition = AscendancyWikiCondition(
                data=data,
                cmdargs=parsed_args,
            )

            r.add_result(
                text=condition,
                out_file="ascendancy_%s.txt" % game_id(row),
                wiki_page=[
                    {
                        "page": row["Name"],
                        "condition": condition,
                    },
                ],
                wiki_message="Ascendancy updater",
            )

        return r
