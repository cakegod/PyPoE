"""Core Wiki Exporter

Core Wiki Exporter
"""

import argparse

from PyPoE.cli.commands import BaseHandler
from PyPoE.wiki.poe1.admin import ADMIN_HANDLERS
from PyPoE.wiki.poe1.builders import WIKI_HANDLERS

__all__ = ["WikiHandler"]


class WikiHandler(BaseHandler):
    def __init__(self, sub_parser):
        # Parser
        self.parser = sub_parser.add_parser(
            "wiki",
            help="Build Path of Exile 1 wiki pages",
            epilog=(
                "Examples:\n"
                '  pypoe_exporter wiki items item name "Silver Flask" --print\n'
                "  pypoe_exporter wiki mods rowid 0 5 --print"
            ),
            formatter_class=argparse.RawDescriptionHelpFormatter,
        )
        self.parser.set_defaults(func=lambda args: self.parser.print_help())
        wiki_sub = self.parser.add_subparsers()

        for handler in WIKI_HANDLERS:
            handler(wiki_sub)

        for handler in ADMIN_HANDLERS:
            handler(wiki_sub)
