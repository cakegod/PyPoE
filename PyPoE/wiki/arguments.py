"""CLI argument groups shared by the wiki exporters."""

import argparse
from argparse import Namespace
from collections.abc import Callable
from typing import Protocol


class BuilderOptions(Protocol):
    """The options read by builders. Each command registers only the fields it needs."""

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


def add_id_filter_argument(parser: argparse.ArgumentParser) -> None:
    parser.add_argument(
        "-ft-id",
        "--filter-id",
        "--filter-metadata-id",
        dest="re_id",
        help="Match internal IDs with a regular expression.",
    )


def add_item_filter_arguments(item_filter_parser: argparse.ArgumentParser) -> None:
    parser = item_filter_parser
    parser.add_argument(
        "-ft-n", "--filter-name", dest="re_name", help="Match item names with a regular expression."
    )
    add_id_filter_argument(parser)
    parser.add_argument(
        "-ft-c", "--filter-class", dest="item_class", nargs="*", help="Case-sensitive item classes."
    )
    parser.add_argument(
        "-ft-cid",
        "--filter-class-id",
        dest="item_class_id",
        nargs="*",
        help="Case-sensitive item class IDs.",
    )


def add_parser_arguments(parser: argparse.ArgumentParser) -> None:
    add = parser.add_argument
    add(
        "-w",
        "--wiki",
        action="store_true",
        help="Publish to the wiki. Combine with --wiki-dry-run to preview without edits.",
    )
    add("-w-u", "--wiki-user", dest="user", default="", help="Wiki user name.")
    add("-w-p", "-w-pw", "--wiki-password", dest="password", default="", help="Wiki password.")
    add(
        "-w-dr",
        "--wiki-dry-run",
        dest="dry_run",
        action="store_true",
        help="Preview changes without editing. Use with --wiki.",
    )
    add("-w-url", "--wiki-url", default="", help="URL of the wiki to update.")
    add(
        "-w-d",
        "--wiki-diff",
        action="store_true",
        help="With --wiki --wiki-dry-run, compare against the live page.",
    )
    add(
        "-w-pc",
        "--wiki-purge-cache",
        dest="purge_cache",
        choices=["all", "edit"],
        nargs="?",
        const="edit",
        help="Perform a null edit and cache purge on each page seen.",
    )
    add(
        "-w-msg",
        "--wiki-message",
        "--wiki-edit-message",
        default="",
        help="Override the edit summary.",
    )
    add(
        "-gv",
        "--game-version",
        default="",
        help="Game version for the edit summary. Defaults to the CDN version when available.",
    )


class WikiArguments:
    """Publishing flags shared by both games."""

    def add_arguments(self, parser: argparse.ArgumentParser) -> None:
        add_parser_arguments(parser)
        parser.add_argument(
            "-w-mt",
            "--wiki-max-threads",
            dest="wiki_threads",
            type=int,
            default=1,
            help="Maximum number of concurrent wiki editors.",
        )
        parser.add_argument(
            "-w-oe",
            "--wiki-only-existing",
            dest="only_existing",
            action="store_true",
            help="Only update existing pages.",
        )
        parser.add_argument(
            "-w-slp", "--wiki-sleep", type=int, default=0, help="Seconds between requests."
        )


class SelectorClass(Protocol):
    """The row-selection entry points a builder class must expose."""

    def by_id(self, parsed_args: Namespace) -> object: ...

    def by_name(self, parsed_args: Namespace) -> object: ...

    def by_rowid(self, parsed_args: Namespace) -> object: ...


class BuilderArguments:
    """Common selector and output flags for wiki builder commands."""

    def add_default_parsers(self, *args: object, **kwargs: object) -> None:
        raise NotImplementedError

    def add_command(
        self,
        sub_parser: argparse._SubParsersAction,
        name: str,
        description: str | None,
        cls: type,
        func: Callable[..., object],
        *args,
        **kwargs,
    ) -> argparse.ArgumentParser:
        command = sub_parser.add_parser(name, help=description)
        self.add_default_parsers(*args, parser=command, cls=cls, func=func, **kwargs)
        return command

    def add_default_subparser_filters(
        self, sub_parser: argparse._SubParsersAction, cls: type[SelectorClass], *args, **kwargs
    ) -> None:
        self.add_id_subparser_filters(sub_parser, cls, *args, **kwargs)
        self.add_name_subparser_filters(sub_parser, cls, *args, **kwargs)
        self.add_rowid_subparser_filters(sub_parser, cls, *args, **kwargs)

    def add_id_subparser_filters(
        self,
        sub_parser: argparse._SubParsersAction,
        cls: type[SelectorClass],
        *args,
        command="id",
        **kwargs,
    ) -> None:
        parser = self.add_command(
            sub_parser, command, "Select by internal ID.", cls, cls.by_id, *args, **kwargs
        )
        parser.add_argument(
            getattr(cls, "_ID_ARG", "id"), nargs="+", help="One or more internal IDs."
        )

    def add_name_subparser_filters(
        self, sub_parser: argparse._SubParsersAction, cls: type[SelectorClass], *args, **kwargs
    ) -> None:
        parser = self.add_command(
            sub_parser, "name", "Select by visible name.", cls, cls.by_name, *args, **kwargs
        )
        parser.add_argument(
            getattr(cls, "_NAME_ARG", "name"), nargs="+", help="One or more in-game names."
        )

    def add_rowid_subparser_filters(
        self,
        sub_parser: argparse._SubParsersAction,
        cls: type[SelectorClass],
        *args,
        command="rowid",
        **kwargs,
    ) -> None:
        parser = self.add_command(
            sub_parser,
            command,
            "Select rows in the primary DAT file.",
            cls,
            cls.by_rowid,
            *args,
            **kwargs,
        )
        parser.add_argument("start", nargs="?", type=int, default=0, help="First row to include.")
        parser.add_argument("end", nargs="?", type=int, help="First row to exclude.")

    def add_image_arguments(self, parser: argparse.ArgumentParser) -> None:
        parser.add_argument(
            "-im", "--store-images", action="store_true", help="Extract artwork. Requires Brotli."
        )
        parser.add_argument(
            "-im-c",
            "--convert-images",
            nargs="?",
            const=".png",
            help="Convert extracted images to a Pillow format (default .png) or md5sum for a hash.",
        )

    def add_format_argument(self, parser: argparse.ArgumentParser) -> None:
        parser.add_argument(
            "--format", choices=["template", "module"], default="template", help="Output format."
        )
