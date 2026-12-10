"""Core Wiki Exporter

Core Wiki Exporter
"""

import argparse

from PyPoE.cli.commands import BaseHandler
from PyPoE.cli.console import Msg, console
from PyPoE.cli.export_config import config
from PyPoE.wiki.poe1.admin import ADMIN_HANDLERS
from PyPoE.wiki.poe1.builders import WIKI_HANDLERS

__all__ = ["WikiHandler"]


class WikiHandler(BaseHandler):
    def __init__(self, sub_parser):
        # Config Options
        config.add_option("temp_dir", "is_directory(exists=True, make_absolute=True)")
        config.add_option("out_dir", "is_directory(exists=True, make_absolute=True)")
        config.register_setup("temp_dir", self._setup)
        config.add_setup_variable("temp_dir", "hash", 'string(default="")')
        config.add_setup_listener("version", self._ver_dist_changed)
        config.add_setup_listener("ggpk_path", self._ver_dist_changed)

        # Parser
        self.parser = sub_parser.add_parser(
            "wiki",
            help="Wiki Exporter",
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

    def _ver_dist_changed(self, key, value, old_value):
        if value == old_value:
            return
        config.set_setup_variable("temp_dir", "performed", False)
        console('Setup needs to be performed due to changes to "%s"' % key, msg=Msg.warning)

    def _setup(self, args):
        """
        :param args: argparse args passed on
        :return:
        """
        console("Done.")
