"""
Core Wiki Exporter

Overview
===============================================================================

+----------+------------------------------------------------------------------+
| Path     | PyPoE/cli/exporter/poe2wiki/core.py                              |
+----------+------------------------------------------------------------------+
| Version  | 1.0.0a0                                                          |
+----------+------------------------------------------------------------------+
| Revision | $Id$                  |
+----------+------------------------------------------------------------------+
| Author   | Omega_K2                                                         |
+----------+------------------------------------------------------------------+

Description
===============================================================================

Core Wiki Exporter

Agreement
===============================================================================

See PyPoE/LICENSE
"""

# =============================================================================
# Imports
# =============================================================================

# Python
import argparse

# self
from PyPoE.cli.exporter import config
from PyPoE.cli.exporter.poe2wiki.admin import ADMIN_HANDLERS
from PyPoE.cli.exporter.poe2wiki.all import AllCommandHandler
from PyPoE.cli.exporter.poe2wiki.parsers import WIKI_BUILDERS
from PyPoE.cli.handler import BaseHandler

# =============================================================================
# Globals
# =============================================================================

__all__ = ["WikiHandler"]

# =============================================================================
# Classes
# =============================================================================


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
