"""Copy unique items"""

from collections import defaultdict

import mwclient

from PyPoE.cli.console import console
from PyPoE.game.constants import poe2 as constants
from PyPoE.game.formats.dat import RelationalReader
from PyPoE.wiki.poe2.parser import BaseParser
from PyPoE.wiki.poe2.publisher import WIKIS, ExporterHandler, add_parser_arguments
from PyPoE.wiki.unique_copy import UniqueCopyActions

__all__ = []


class UniqueCommandHandler(ExporterHandler):
    def __init__(self, sub_parser):
        self.parser = sub_parser.add_parser(
            "unique",
            help="Unique item administrative utility functions",
        )
        self.parser.set_defaults(func=lambda args: self.parser.print_help())
        sub = self.parser.add_subparsers()

        copy = sub.add_parser(
            "copy", help="Copy unique item data from English wiki and translate various strings"
        )

        add_parser_arguments(copy)
        copy.add_argument(
            "-en-w-u",
            "--english-wiki-user",
            dest="en_user",
            help=(
                "Poewiki user name to use to login into the English wiki (source). Bot access"
                " speeds things up."
            ),
            action="store",
            type=str,
            default="",
        )

        copy.add_argument(
            "-en-w-p",
            "-en-w-pw",
            "--english-wiki-password",
            dest="en_password",
            help=(
                "Poewiki password to use to login into the English wiki (source). Bot access speeds"
                " things up."
            ),
            action="store",
            type=str,
            default="",
        )

        copy.add_argument(
            "-uf",
            "-cuf",
            "-c-uf",
            "--copy-upgraded-from",
            dest="copy_upgraded_from",
            help="Copy upgraded from",
            action="store_true",
            default=False,
        )

        copy.add_argument(
            "--ignore-drop-text",
            dest="ignore_drop_text",
            help="ingore drop text and do not prompt for translation",
            action="store_true",
            default=False,
        )

        copy.add_argument(
            "page",
            help="page of the unique item to process",
            nargs="+",
        )
        copy.set_defaults(
            func=self.get_wrap(
                cls=UniqueCopy,
                func=None,
                handler=UniqueCopy.run,
                wiki_handler=None,
            )
        )


class UniqueCopy(UniqueCopyActions, BaseParser):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)

        # Set this up at the earlist so no processing time is wasted
        if not self.parsed_args.user or not self.parsed_args.password:
            raise ValueError("User login to target wiki is required for this operation.")

        self.site_english = mwclient.Site(WIKIS["English"], path="/", scheme="https")
        self.site_english.login(self.parsed_args.en_user, self.parsed_args.en_password)
        self.site_other = mwclient.Site(WIKIS[self.lang], path="/", scheme="https")
        self.site_other.login(self.parsed_args.user, self.parsed_args.password)

        if self.lang == "English":
            raise ValueError("Can't export unique items TO English wiki")

        self.rr_english = RelationalReader(
            path_or_file_system=self.file_system,
            raise_error_on_missing_relation=False,
            read_options={
                "use_dat_value": False,
                "auto_build_index": True,
            },
            language="English",
        )

        console("Creating lookup cache...")
        self.words = []
        for row in self.rr_english["Words.dat"]:
            if row["WordlistsKey"] == constants.WORDLISTS.UNIQUE_ITEM:
                self.words.append(row)

        self.cache = defaultdict(BaseItemCacheInstance)
        for row in self.rr_english["BaseItemTypes.dat"]:
            self.cache[row["ItemClassesKey"]["Id"]].append(row)
            self.cache[row["ItemClassesKey"]["Id"]].index["Name"][row["Name"]].append(row)


class BaseItemCacheInstance(list):
    index = {"Name": defaultdict(list)}
