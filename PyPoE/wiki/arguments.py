"""CLI argument groups shared by the wiki exporters."""

import argparse
from argparse import Namespace
from typing import Protocol


class BuilderOptions(Protocol):
    """The ``argparse`` options a wiki builder actually reads.

    ``argparse`` hands builders an untyped ``Namespace``; this protocol names
    the fields the builders consume so they can be passed around precisely.
    Each command registers a different argument group (filters, image output,
    map series, ...), so only the fields a code path reads need to exist at
    runtime; the protocol records every field any builder may consume.
    """

    def __contains__(self, key: str) -> bool: ...

    # Generic output and publishing flags.
    print: bool
    write: bool
    outdir: str | None
    wiki: bool
    dry_run: bool
    wiki_diff: bool
    purge_cache: str | None
    wiki_message: str
    wiki_threads: int
    wiki_sleep: int
    wiki_url: str
    only_existing: bool
    quiet: bool
    user: str
    password: str
    game_version: str
    language: str

    # Selection filters.
    id: list[str]
    name: list[str]
    re_id: str | None
    re_name: str | None
    item_class: list[str] | None
    item_class_id: list[str] | None
    start: int
    end: int | None
    skill_id: list[str]
    monster_id: list[str]
    monster_name: list[str]

    # Builder specific options.
    format: str
    store_images: bool
    convert_images: str | None
    english_file_link: bool
    map_series: str | None
    map_series_id: str | None
    domain: str | None
    generation_type: str | None
    game_mode: str | None
    page: list[str]
    copy_upgraded_from: bool
    ignore_drop_text: bool
    en_user: str
    en_password: str


def add_item_filter_arguments(item_filter_parser: argparse.ArgumentParser) -> None:
    item_filter_parser.add_argument(
        "-ft-n",
        "--filter-name",
        help="Filter by item name using regular expression.",
        dest="re_name",
    )
    item_filter_parser.add_argument(
        "-ft-id",
        "--filter-id",
        "--filter-metadata-id",
        help="Filter by item metadata ID using regular expression",
        dest="re_id",
    )
    item_filter_parser.add_argument(
        "-ft-c",
        "--filter-class",
        help="Filter by item class(es). Case sensitive.",
        nargs="*",
        dest="item_class",
    )
    item_filter_parser.add_argument(
        "-ft-cid",
        "--filter-class-id",
        help="Filter by item class ID(s). Case sensitive.",
        nargs="*",
        dest="item_class_id",
    )


def add_parser_arguments(parser: argparse.ArgumentParser) -> None:
    parser.add_argument(
        "-w",
        "--wiki",
        help="Publish to the wiki. Combine with --wiki-dry-run to preview without edits.",
        action="store_true",
    )

    parser.add_argument(
        "-w-u",
        "--wiki-user",
        dest="user",
        help="Poewiki user name to use to login into the wiki",
        action="store",
        type=str,
        default="",
    )

    parser.add_argument(
        "-w-p",
        "-w-pw",
        "--wiki-password",
        dest="password",
        help="Poewiki password to use to login into the wiki",
        action="store",
        type=str,
        default="",
    )

    parser.add_argument(
        "-w-dr",
        "--wiki-dry-run",
        dest="dry_run",
        help="Preview instead of publishing. Use with --wiki.",
        action="store_true",
    )

    parser.add_argument(
        "-w-url",
        "--wiki-url",
        dest="wiki_url",
        help="Url of the wiki to update",
        action="store",
        type=str,
        default="",
    )

    parser.add_argument(
        "-w-d",
        "--wiki-diff",
        dest="wiki_diff",
        help=(
            "With --wiki --wiki-dry-run: read the live wiki and show a diff against"
            " the existing page."
        ),
        action="store_true",
    )

    parser.add_argument(
        "-w-pc",
        "--wiki-purge-cache",
        dest="purge_cache",
        help="Perform a null edit and cache purge on each page seen.",
        choices=["all", "edit"],
        nargs="?",
        const="edit",
    )

    parser.add_argument(
        "-w-msg",
        "--wiki-message",
        "--wiki-edit-message",
        dest="wiki_message",
        help="Override the default edit message",
        action="store",
        type=str,
        default="",
    )

    parser.add_argument(
        "-gv",
        "--game-version",
        dest="game_version",
        help=(
            "Specify the game version to include in the edit summary (e.g., 3.27.4.2). "
            "If omitted, the version is inferred from the CDN URL when possible."
        ),
        action="store",
        type=str,
        default="",
    )


class WikiArguments:
    """Publishing flags; the two publishers own their separate behavior."""

    def add_arguments(self, parser: argparse.ArgumentParser) -> None:
        add_parser_arguments(parser)
        parser.add_argument(
            "-w-mt",
            "--wiki-max-threads",
            dest="wiki_threads",
            help="Maximum number of threads to spawn when editing wiki",
            action="store",
            type=int,
            default=1,
        )

        parser.add_argument(
            "-w-oe",
            "--wiki-only-existing",
            dest="only_existing",
            help="Only write to existing pages and do not create new ones",
            action="store_true",
        )

        parser.add_argument(
            "-w-slp",
            "--wiki-sleep",
            dest="wiki_sleep",
            help="Time to sleep in seconds between requests",
            type=int,
            default=0,
        )


class SelectorClass(Protocol):
    """The row-selection entry points a builder class must expose."""

    def by_id(self, parsed_args: Namespace) -> object: ...

    def by_name(self, parsed_args: Namespace) -> object: ...

    def by_rowid(self, parsed_args: Namespace) -> object: ...


class BuilderArguments:
    """Common selector and output flags for wiki builder commands."""

    def add_default_parsers(self, *args: object, **kwargs: object) -> None:
        """Register the shared output/publishing flags for a builder parser.

        Concrete handlers (see :class:`ExporterHandler`) override this to add
        their own flags; the declaration here keeps the shared selector helpers
        below precise about the object they run against.
        """
        raise NotImplementedError

    def add_default_subparser_filters(
        self,
        sub_parser: argparse._SubParsersAction,
        cls: type[SelectorClass],
        *args: object,
        **kwargs: object,
    ) -> None:
        """
        Adds default sub parsers for id, name and rowid.

        Parameters
        ----------
        sub_parser
        cls: object
            Expected to have the methods:
            by_id    - handling for id based searching
            by_name  - handling for name based searching
            by_rowid - handling for rowid based searching

        Returns
        -------

        """
        # By id
        self.add_id_subparser_filters(sub_parser, cls, *args, **kwargs)

        # by name
        self.add_name_subparser_filters(sub_parser, cls, *args, **kwargs)

        # by row ID
        self.add_rowid_subparser_filters(sub_parser, cls, *args, **kwargs)

    def add_name_subparser_filters(
        self,
        sub_parser: argparse._SubParsersAction,
        cls: type[SelectorClass],
        *args: object,
        **kwargs: object,
    ) -> None:
        """
        Adds default sub parsers for id, name and rowid.

        Parameters
        ----------
        sub_parser
        cls: object
            Expected to have the methods:
            by_name  - handling for name based searching

        Returns
        -------

        """
        a_name = sub_parser.add_parser("name", help="Extract via a list of names.")
        self.add_default_parsers(*args, parser=a_name, cls=cls, func=cls.by_name, **kwargs)
        a_name.add_argument(
            "name",
            help="Visible name (i.e. the name you see in game). Can be specified multiple times.",
            nargs="+",
        )

    def add_rowid_subparser_filters(
        self,
        sub_parser: argparse._SubParsersAction,
        cls: type[SelectorClass],
        *args: object,
        **kwargs: object,
    ) -> None:
        """
        Adds default sub parsers for id, name and rowid.

        Parameters
        ----------
        sub_parser
        cls: object
            Expected to have the methods:
            by_rowid - handling for rowid based searching

        Returns
        -------

        """
        a_rid = sub_parser.add_parser("rowid", help="Extract via rowid in the primary dat file.")
        self.add_default_parsers(*args, parser=a_rid, cls=cls, func=cls.by_rowid, **kwargs)
        a_rid.add_argument(
            "start",
            help="Starting index",
            nargs="?",
            type=int,
            default=0,
        )
        a_rid.add_argument(
            "end",
            nargs="?",
            help="Ending index",
            type=int,
        )

    def add_id_subparser_filters(
        self,
        sub_parser: argparse._SubParsersAction,
        cls: type[SelectorClass],
        *args: object,
        **kwargs: object,
    ) -> None:
        """
        Adds default sub parsers for id, name and rowid.

        Parameters
        ----------
        sub_parser
        cls: object
            Expected to have the methods:
            by_id    - handling for id based searching

        Returns
        -------

        """
        a_id = sub_parser.add_parser("id", help="Extract via a list of internal ids.")
        self.add_default_parsers(*args, parser=a_id, cls=cls, func=cls.by_id, **kwargs)
        a_id.add_argument(
            "id",
            help="Internal id. Can be specified multiple times.",
            nargs="+",
        )

    def add_image_arguments(self, parser: argparse.ArgumentParser) -> None:
        parser.add_argument(
            "-im",
            "--store-images",
            help=(
                "If specified item 2d art images will be extracted. "
                "Requires brotli to be installed."
            ),
            action="store_true",
            dest="store_images",
        )

        parser.add_argument(
            "-im-c",
            "--convert-images",
            help=(
                "Convert extracted images. Can be any file type supported by PIL (default .png), "
                "or md5sum to just save a hash"
            ),
            action="store",
            nargs="?",
            const=".png",
            dest="convert_images",
        )

    def add_format_argument(self, parser: argparse.ArgumentParser) -> None:
        parser.add_argument(
            "--format",
            help="Output format",
            choices=["template", "module"],
            default="template",
        )
