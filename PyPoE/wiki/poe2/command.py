"""Core Wiki Exporter

Core Wiki Exporter
"""

import argparse

from PyPoE.cli.commands import BaseHandler
from PyPoE.cli.data_paths import add_data_arguments
from PyPoE.wiki.poe2.admin import ADMIN_HANDLERS
from PyPoE.wiki.poe2.batch import AllCommandHandler
from PyPoE.wiki.poe2.builders import WIKI_BUILDERS

__all__ = ["WikiHandler"]


class WikiHandler(BaseHandler):
    def __init__(self, sub_parser):
        # Parser
        self.parser = sub_parser.add_parser(
            "poe2wiki",
            help="Build Path of Exile 2 wiki pages",
            epilog=(
                "For a single PoE 2 export, try: pypoe gem 'Falling Thunder' or pypoe item NAME.\n\n"
                "Advanced examples:\n"
                "  pypoe_exporter poe2wiki all --wiki-dry-run\n"
                "  pypoe_exporter poe2wiki ascendancy name Deadeye Titan -w --wiki-dry-run\n"
                "  pypoe_exporter poe2wiki items item rowid 0 5 --print"
            ),
            formatter_class=argparse.RawDescriptionHelpFormatter,
        )
        self.parser.set_defaults(func=lambda args: self.parser.print_help())
        add_data_arguments(self.parser)
        wiki_sub = self.parser.add_subparsers()

        jobs = []
        for handler, batch_jobs in WIKI_BUILDERS:
            handler(wiki_sub)
            jobs.extend(batch_jobs)

        for handler in ADMIN_HANDLERS:
            handler(wiki_sub)

        # The all command is not a builder parser; it owns the one-process run.
        AllCommandHandler(wiki_sub, wiki_parser=self.parser, jobs=jobs)
