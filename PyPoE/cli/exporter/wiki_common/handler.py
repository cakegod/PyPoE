"""CLI adapters for parser selection, local output and wiki publishing."""

import re
import subprocess
from argparse import Namespace
from collections.abc import Callable
from dataclasses import dataclass
from getpass import getpass
from pathlib import Path

import mwclient

from PyPoE import __version__
from PyPoE.cli.config import ConfigError
from PyPoE.cli.core import Msg, console
from PyPoE.cli.exporter.settings import command_config
from PyPoE.cli.exporter.util import fix_path
from PyPoE.cli.exporter.wiki_common.catalog import command_group
from PyPoE.cli.exporter.wiki_common.model import Export, PublishPolicy
from PyPoE.cli.exporter.wiki_common.parser import WikiParser
from PyPoE.cli.exporter.wiki_common.publishing import WikiPublisher
from PyPoE.cli.files import atomic_output
from PyPoE.cli.handler import BaseHandler


def _revision():
    try:
        status = subprocess.run(
            ["git", "status", "--porcelain"], capture_output=True, text=True, check=True
        )
        if status.stdout.strip():
            while True:
                answer = (
                    input(
                        "Uncommitted changes detected in the repository. "
                        "Please do not update the wiki before merging your change into the main "
                        "github repo. Continue? [y/n]: "
                    )
                    .strip()
                    .lower()
                )
                if answer in {"y", "yes"}:
                    break
                if answer in {"n", "no"}:
                    raise SystemExit("Aborted due to uncommitted changes.")
        return subprocess.run(
            ["git", "rev-parse", "--short", "HEAD"], capture_output=True, text=True, check=True
        ).stdout.strip()
    except (OSError, subprocess.CalledProcessError) as error:
        console(f"Failed to get commit hash: {error}", msg=Msg.warning)
        return __version__


def version_string(game_version, root_path):
    """Use the game data already opened by the parser for the edit summary."""
    revision = _revision()
    if not game_version and str(root_path).startswith("https://"):
        game_version = next(
            (part for part in root_path.split("/") if re.fullmatch(r"\d+(?:\.\d+){2,}", part)),
            None,
        )
    if game_version:
        return f"{revision} (game version {game_version})"
    return revision


class WikiHandler:
    """Authenticate and create a fresh publisher for each invocation."""

    def handle(self, result, cmdargs, parser, out_dir):
        url = cmdargs.wiki_url or self.target.sites.get(parser.lang)
        if not url:
            raise ConfigError(f'There is no wiki defined for language "{parser.lang}"')
        version = None
        if not cmdargs.dry_run:
            version = version_string(cmdargs.game_version, parser.file_system.root_path)
            console(f"Exporting wiki pages with revision {version}")
        site = mwclient.Site(url, path="/", scheme="https")
        site.login(
            username=cmdargs.user or input("Enter your poewiki user name:\n"),
            password=cmdargs.password or getpass("Wiki password: "),
        )
        policy = PublishPolicy(
            dry_run=cmdargs.dry_run,
            diff=cmdargs.wiki_diff,
            only_existing=cmdargs.only_existing,
            purge_cache=cmdargs.purge_cache,
            summary=cmdargs.wiki_message,
        )
        WikiPublisher(
            site,
            policy,
            version=version,
            diff_dir=Path(out_dir) / "diff" if cmdargs.write else None,
            workers=cmdargs.wiki_threads,
            delay=cmdargs.wiki_sleep,
        ).publish(result)

    def add_arguments(self, parser):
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


def write_local_results(rows, args, out_dir):
    """Render the local form only when it has a destination."""
    if not (args.print or args.write):
        return
    for export in rows:
        text = export.render()
        if args.print:
            console(text)
        if args.write:
            path = Path(out_dir) / fix_path(export.filename)
            console(f'Writing data to "{path}"...')
            with atomic_output(path) as output:
                output.write(text)


@dataclass(frozen=True, slots=True)
class ExportCommand:
    """Bind the parser and selection at registration. Open game data only on invocation."""

    parser_type: type[WikiParser]
    select: Callable[[WikiParser, Namespace], list[Export]]
    wiki: WikiHandler

    def __call__(self, args):
        config = command_config(args)
        out_dir = args.outdir or config.get_option("out_dir")
        parser = self.parser_type(base_path=config.get_option("temp_dir"), parsed_args=args)
        result = self.select(parser, args)
        write_local_results(result, args, out_dir)
        if args.wiki:
            self.wiki.handle(result, args, parser, out_dir)
        console("Done.")
        return 0


class ExporterHandler(BaseHandler):
    """Common CLI destinations available to game-specific commands."""

    wiki_handler_type: type[WikiHandler]

    def add_lua_commands(self, parent, modules, *, images):
        commands = command_group(parent, "lua", "Export Lua modules")
        for name, cls, description in modules:
            parser = commands.add_parser(name, help=description)
            self.add_default_parsers(parser, cls, cls.main)
            if images:
                self.add_image_arguments(parser)

    def add_default_parsers(self, parser, cls, func):
        wiki = self.wiki_handler_type()
        wiki.add_arguments(parser)
        parser.set_defaults(func=ExportCommand(cls, func, wiki))
        parser.add_argument(
            "-d",
            "--outdir",
            help="Destination directory. Defaults to the configured output directory.",
        )
        parser.add_argument(
            "-p",
            "--print",
            help="Print the contents of the file",
            action="store_true",
        )
        parser.add_argument(
            "-wr",
            "--write",
            help="Write to file",
            action="store_true",
        )

    def add_image_arguments(self, parser):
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

    def add_format_argument(self, parser):
        parser.add_argument(
            "--format",
            help="Output format",
            choices=["template", "module"],
            default="template",
        )


class ExporterResult(list[Export]):
    """Accept the original add_result spelling for external parser modules."""

    def add_result(self, text, out_file, wiki_page, wiki_message="", data_pages=None):
        if isinstance(wiki_page, str):
            titles = [wiki_page]
        else:
            # Never drop a custom edit guard while adapting an old parser.
            for candidate in wiki_page:
                condition = candidate.get("condition")
                if condition is not None and condition is not text:
                    raise TypeError("Move custom page conditions into WikiTemplate.render")
            titles = [candidate["page"] for candidate in wiki_page]
            data_pages = wiki_page[0].get("data_pages") or data_pages
        if isinstance(data_pages, str):
            data_pages = (data_pages,)
        self.append(
            Export(
                page=titles[0],
                filename=out_file,
                content=text,
                summary=wiki_message,
                alternatives=tuple(titles[1:]),
                data_pages=tuple(data_pages or ()),
            )
        )


def add_parser_arguments(parser):
    parser.add_argument(
        "-w",
        "--wiki",
        help="Write to the wiki page",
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
        help="Don't actually save the wiki page and print it instead",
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
            "For use with --wiki-dry-run. Instead of printing the new page, print a diff against"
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
