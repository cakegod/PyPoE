"""Shared unique-item administration command and lookup cache.

The game modules supply the parser base, the wiki map and the unique wordlist.
Everything else is the same rule for both games.
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Mapping
from typing import Protocol

import mwclient

from PyPoE.cli.console import console
from PyPoE.game.formats.dat import RelationalReader
from PyPoE.wiki.game_id import game_id
from PyPoE.wiki.unique_copy import BaseItemCacheInstance, UniqueCopyActions


def init_unique_copy(host: UniqueCopyActions, *, unique_wordlist: int, wikis: Mapping[str, str]):
    """Set up the wiki sites and the English lookup data for one copy command."""
    # Set this up at the earliest so no processing time is wasted
    args = host.parsed_args
    if not args.user or not args.password:
        raise ValueError("User login to target wiki is required for this operation.")

    host.site_english = mwclient.Site(wikis["English"], path="/", scheme="https")
    host.site_english.login(args.en_user, args.en_password)
    host.site_other = mwclient.Site(wikis[host.lang], path="/", scheme="https")
    host.site_other.login(args.user, args.password)

    if host.lang == "English":
        raise ValueError("Can't export unique items TO English wiki")

    host.rr_english = RelationalReader(
        path_or_file_system=host.file_system,
        raise_error_on_missing_relation=False,
        read_options={
            "use_dat_value": False,
            "auto_build_index": True,
        },
        language="English",
    )

    console("Creating lookup cache...")
    host.words = []
    for row in host.rr_english["Words.dat"]:
        if row["WordlistsKey"] == unique_wordlist:
            host.words.append(row)

    host.cache = defaultdict(BaseItemCacheInstance)
    for row in host.rr_english["BaseItemTypes.dat"]:
        host.cache[game_id(row["ItemClassesKey"])].append(row)
        host.cache[game_id(row["ItemClassesKey"])].index["Name"][row["Name"]].append(row)


class _CommandHandler(Protocol):
    def get_wrap(self, *args, **kwargs): ...


def add_unique_command(handler: _CommandHandler, sub_parser, run_cls: type[UniqueCopyActions]):
    """Register the shared ``unique copy`` command on one game handler."""
    parser = sub_parser.add_parser(
        "unique",
        help="Unique item administrative utility functions",
    )
    parser.set_defaults(func=lambda args: parser.print_help())
    copy = parser.add_subparsers().add_parser(
        "copy", help="Copy unique item data from English wiki and translate various strings"
    )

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
        func=handler.get_wrap(
            cls=run_cls,
            func=None,
            handler=run_cls.run,
            wiki_handler=None,
        )
    )
    return parser
