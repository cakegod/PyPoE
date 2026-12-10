"""Core Wiki Exporter

Core Wiki Exporter
"""

import argparse

from PyPoE.cli.commands import BaseHandler
from PyPoE.cli.export_config import config
from PyPoE.wiki.poe2.admin import ADMIN_HANDLERS
from PyPoE.wiki.poe2.batch import AllCommandHandler
from PyPoE.wiki.poe2.builders import WIKI_BUILDERS

__all__ = ["WikiHandler"]


class WikiHandler(BaseHandler):
    def __init__(self, sub_parser):
        # The PoE 2 exporter must not use the PoE 1 data root implicitly.
        # An explicit setting wins; otherwise BaseParser falls back to the
        # cached PoE 2 data or the configured ggpk path.
        config.add_option(
            "poe2_data_dir",
            'is_directory(default="", exists=True, allow_empty=True, allow_http=True)',
        )

        # Parser
        self.parser = sub_parser.add_parser(
            "poe2wiki",
            help="PoE2 Wiki Exporter",
            epilog=(
                "Examples:\n"
                "  pypoe_exporter poe2wiki all --wiki-dry-run\n"
                "  pypoe_exporter poe2wiki ascendancy name Deadeye Titan -w --wiki-dry-run\n"
                "  pypoe_exporter poe2wiki items item rowid 0 5 --print"
            ),
            formatter_class=argparse.RawDescriptionHelpFormatter,
        )
        self.parser.set_defaults(func=lambda args: self.parser.print_help())
        wiki_sub = self.parser.add_subparsers()

        jobs = []
        for handler, batch_jobs in WIKI_BUILDERS:
            handler(wiki_sub)
            jobs.extend(batch_jobs)

        for handler in ADMIN_HANDLERS:
            handler(wiki_sub)

        # The all command is not a builder parser; it owns the one-process run.
        AllCommandHandler(wiki_sub, wiki_parser=self.parser, jobs=jobs)
