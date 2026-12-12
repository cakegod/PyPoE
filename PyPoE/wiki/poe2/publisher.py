"""Wiki Export Base Parser

Base classes and related functions for Wiki Export Parsers.
"""

import logging
import os
import sys
import time
from concurrent.futures import ThreadPoolExecutor, wait
from difflib import unified_diff
from itertools import islice
from queue import SimpleQueue
from threading import Lock

try:
    import mwclient
except Exception:
    mwclient = None

from PyPoE.cli.commands import BaseHandler
from PyPoE.cli.configuration import ConfigKey
from PyPoE.cli.console import Msg, console
from PyPoE.cli.export_config import config
from PyPoE.cli.export_paths import Sequel, fix_path
from PyPoE.wiki.arguments import BuilderArguments, add_id_filter_argument
from PyPoE.wiki.arguments import add_parser_arguments as add_parser_arguments
from PyPoE.wiki.poe2.page import ExporterResult
from PyPoE.wiki.poe2.parser import use_data_context
from PyPoE.wiki.poe2.runner import BuilderCommand, output_pages
from PyPoE.wiki.publisher_base import WikiHandlerBase

__all__ = ["ExporterHandler", "ExporterResult", "TemplateHandler", "WikiHandler"]

WIKIS = {
    "English": "www.poe2wiki.net/w",
}


class WikiHandler(WikiHandlerBase):
    GAME = Sequel.POE2

    def add_data_pages_to_queue(self, pages, warn_not_exists=True):
        if pages:
            if isinstance(pages, str):
                pages = [pages]
            for wiki_page in pages:
                try:
                    page = self.site.pages[wiki_page]
                except self.mwclient.errors.InvalidPageTitle:
                    console(
                        f"Invalid name for data page {wiki_page}. Skipping",
                        msg=Msg.warning,
                    )
                    continue

                if not page.can("edit"):
                    console(
                        f"Cannot rebuild data page {wiki_page}. No permission to edit. Skipping",
                        msg=Msg.warning,
                    )
                    continue

                if page.exists:
                    self.data_pages_to_rebuild.put(page)
                elif warn_not_exists:
                    console(
                        f"Data page {wiki_page} does not exist. Skipping",
                        msg=Msg.warning,
                    )

    def handle_page(self, *a, row=None, rownum=None):
        titles = [candidate.title for candidate in row.candidates]
        console('Scanning for wiki page candidates "%s"' % ", ".join(titles))
        if self.cmdargs.quiet:
            if self.cmdargs.wiki_threads == 1 or self.print_lock.acquire(False):
                print(f"processed: {rownum:>5}", end="\r")
                self.cmdargs.wiki_threads == 1 or self.print_lock.release()
        page_found = False
        new = False
        match = None
        previous_text = ""
        for candidate in row.candidates:
            title = candidate.title
            if candidate.blocked:
                console(
                    f'Refusing to write "{title}": its namespace has no pages '
                    "on poe2wiki. This needs a wiki-side decision first.",
                    msg=Msg.error,
                )
                continue

            try:
                page = self.site.pages[title]
            except self.mwclient.errors.InvalidPageTitle:
                console(
                    f"Invalid page name {title}. Skipping",
                    msg=Msg.warning,
                )
                continue

            if not self.cmdargs.dry_run and not page.can("edit"):
                console(
                    f"Cannot edit {title}. Skipping",
                    msg=Msg.warning,
                )
                continue

            if page.exists:
                previous_text = page.text()
                match = candidate.match(previous_text)
                if match is None:
                    console(
                        f'Page "{title}" does not match the template. Skipping.', msg=Msg.warning
                    )
                    continue
                if candidate.condition is None:
                    console(f'No condition given; replacing content on "{title}".', msg=Msg.warning)
                page_found = True
                break
            elif self.cmdargs.only_existing:
                console(
                    'Page "%s" does not exist. Bot is set to only write to '
                    "existing pages, skipping." % title,
                    msg=Msg.warning,
                )
                return
            else:
                console('Page "%s" does not exist. It will be created.' % title)
                page_found = True
                new = True
                break

        if page_found:
            text = row.render(match)
            if not self.cmdargs.dry_run and self.cmdargs.purge_cache == "all" and not new:
                self.pages_to_recache.put(page)
                self.add_data_pages_to_queue(candidate.data_pages)

            wiki_lines = previous_text.splitlines() if not new else []
            new_lines = text.splitlines()
            if wiki_lines == new_lines:
                console("No update required. Skipping.")
                return
            if ("[DNT" in text or "[UNUSED" in text) and new:
                console("Found text marked as 'Do Not Translate'. Skipping.")
                return

            if not new:
                try:
                    rev1, rev2 = (
                        islice(page.revisions(limit=2, prop="content|comment"), 2)
                        if page.exists
                        else [None, None]
                    )
                    previous_revision = (
                        page.exists
                        and not rev1["comment"].startswith("PyPoE/ExporterBot/")
                        and rev2["*"]
                    )
                    if (
                        isinstance(previous_revision, str)
                        and previous_revision.splitlines() == new_lines
                    ):
                        console(
                            f"Update to {title} would be a manual revert, skipping this row.",
                            msg=Msg.warning,
                        )
                        if self.cmdargs.wiki_diff and self.cmdargs.write:
                            os.makedirs(os.path.join(self.out_dir, "diff"), exist_ok=True)
                            out_path = os.path.join(self.out_dir, "diff", fix_path(row.out_file))
                            with open(out_path + ".norevert", "w") as f:
                                f.write(title)
                        return
                except Exception:
                    logging.getLogger(__name__).debug(
                        "Could not check earlier wiki revisions", exc_info=True
                    )

            if self.cmdargs.dry_run:
                if self.cmdargs.wiki_diff:
                    u_diff = unified_diff(wiki_lines, new_lines, page.name, "Export", lineterm="")
                    if self.cmdargs.write:
                        os.makedirs(os.path.join(self.out_dir, "diff"), exist_ok=True)
                        out_path = os.path.join(self.out_dir, "diff", fix_path(row.out_file))
                        with open(out_path + ".patch", "w") as f:
                            f.write("\n".join(u_diff))
                    else:
                        sys.stdout.write("\n".join(u_diff) + "\n")
                else:
                    console(text)
            else:
                with self.write_lock:
                    response = page.save(
                        text=text,
                        summary="PyPoE/ExporterBot/%s: %s"
                        % (
                            self.get_version_string(),
                            self.cmdargs.wiki_message or row.wiki_message,
                        ),
                    )
                if response["result"] == "Success":
                    console(
                        "Page was edited successfully (time: %s)" % response.get("newtimestamp")
                    )
                    if self.cmdargs.purge_cache == "edit":
                        self.pages_to_recache.put(page)
                        self.add_data_pages_to_queue(candidate.data_pages)
                else:
                    # TODO: what happens if it fails?
                    console("Something went wrong, status code:", msg=Msg.error)
                    console(response, msg=Msg.error)
        else:
            console(
                f"No wiki page candidates found from {titles}, skipping this row.",
                msg=Msg.warning,
            )
            if self.cmdargs.wiki_diff and self.cmdargs.write:
                os.makedirs(os.path.join(self.out_dir, "diff"), exist_ok=True)
                out_path = os.path.join(self.out_dir, "diff", fix_path(row.out_file))
                with open(out_path + ".skip", "w") as f:
                    f.write("\n".join(titles))

    def handle(self, *a, mwclient, result, cmdargs, parser, out_dir):
        if cmdargs.dry_run and cmdargs.purge_cache:
            console("Ignoring --wiki-purge-cache during a dry run.", msg=Msg.warning)

        # A plain dry run is offline: print the page and never open a wiki
        # connection, so it cannot write or ask for credentials.
        if cmdargs.dry_run and not cmdargs.wiki_diff:
            for row in result:
                blocked = [candidate.title for candidate in row.candidates if candidate.blocked]
                if blocked:
                    console(
                        "Refusing dry-run output for %s: its namespace is empty on poe2wiki."
                        % ", ".join(blocked),
                        msg=Msg.error,
                    )
                    continue
                print(row.render())
            return

        # First row is handled separately to prompt the user for his password
        url = cmdargs.wiki_url or WIKIS.get(config.get_option(ConfigKey.LANGUAGE, safe=False))
        if url is None:
            console('There is no wiki defined for language "%s"' % cmdargs.language, msg=Msg.error)
            return
        self.site = mwclient.Site(url, path="/", scheme="https")

        if not cmdargs.dry_run:
            self.site.login(
                username=cmdargs.user or input("Enter your poewiki user name:\n"),
                password=cmdargs.password
                or input(
                    "Please enter your password for the specified user\n"
                    "WARNING: Password will be visible in console\n"
                ),
            )
        self.mwclient = mwclient
        self.cmdargs = cmdargs
        self.parser = parser
        self.out_dir = out_dir
        self.pages_to_recache = SimpleQueue()
        self.data_pages_to_rebuild = SimpleQueue()
        self.print_lock = Lock()
        self.write_lock = Lock()

        if not cmdargs.dry_run:
            console(f"Exporting wiki pages with comment `{self.get_version_string()}`")

        if cmdargs.wiki_threads > 1:
            console("Starting thread pool...")
            tp = ThreadPoolExecutor(max_workers=cmdargs.wiki_threads)

            if cmdargs.quiet:
                print(f"processing {len(result):>5} pages")
            wait(
                tp.submit(self._error_catcher, row=row, rownum=rownum)
                for (rownum, row) in enumerate(result)
            )
            if cmdargs.quiet:
                print(f"processed: {len(result):>5}")

            if not cmdargs.dry_run:
                for _ in range(cmdargs.wiki_threads):
                    tp.submit(self.recache_pages)

            tp.shutdown(wait=True)
        else:
            console(f"Editing {len(result)} pages...")
            for rownum, row in enumerate(result):
                self._error_catcher(row=row, rownum=rownum)
                time.sleep(cmdargs.wiki_sleep)
            if not cmdargs.dry_run:
                self.recache_pages()

        if not cmdargs.dry_run:
            self.rebuild_data_pages()


def command_group(parent, name, description):
    parser = parent.add_parser(name, help=description)
    parser.set_defaults(func=lambda args: parser.print_help())
    return parser


class ExporterHandler(BuilderArguments, BaseHandler):
    def commands(self, parent, name, description):
        self.parser = command_group(parent, name, description)
        return self.parser.add_subparsers()

    @staticmethod
    def output_directory(args):
        directory = getattr(args, "outdir", None) or config.option.get("out_dir") or os.getcwd()
        if getattr(args, "write", False):
            os.makedirs(directory, exist_ok=True)
        return directory

    def get_wrap(self, cls, func, handler, wiki_handler, *, command=None):
        command = command or BuilderCommand(cls, func)

        def wrapper(pargs, *args, **kwargs):
            out_dir = self.output_directory(pargs)
            temp_dir = config.option.get("temp_dir") or os.getcwd()
            console("Reading .dat files...")
            parser = command.open(temp_dir, pargs)

            console("Parsing...")
            if handler:
                with use_data_context(getattr(parser, "data_context", None)):
                    return handler(parser, pargs, out_dir=out_dir)

            result = command.build(parser, pargs, *args, **kwargs)
            output_pages(result, pargs, out_dir)

            if pargs.wiki:
                if mwclient is None and (not pargs.dry_run or pargs.wiki_diff):
                    console("The mwclient package is required for wiki access.", msg=Msg.error)
                    return 1

                if wiki_handler is None:
                    console("No wiki-handler defined for this function", msg=Msg.error)
                    return 0

                console("Running wikibot...")
                console("-" * 80)
                wiki_handler.handle(
                    mwclient=mwclient,
                    result=result,
                    cmdargs=pargs,
                    parser=parser,
                    out_dir=out_dir,
                )
                console("-" * 80)
                console("Completed wikibot execution.")

            console("Done.")

            return 0

        return wrapper

    def add_default_parsers(
        self, parser, cls, func=None, handler=None, wiki=True, wiki_handler=None
    ):
        if handler is None and func is None:
            raise ValueError("Must set either handler or func")

        if wiki:
            if wiki_handler is None:
                wiki_handler = WikiHandler()
            elif not isinstance(wiki_handler, WikiHandler):
                raise TypeError("wiki_handler must be a WikiHandler instance.")
            wiki_handler.add_arguments(parser)

        command = BuilderCommand(cls, func)
        parser.set_defaults(
            builder_command=command,
            func=self.get_wrap(cls, func, handler, wiki_handler, command=command),
        )
        self.add_output_arguments(parser)

    @staticmethod
    def add_output_arguments(parser):
        parser.add_argument(
            "-d",
            "--outdir",
            help="Directory for --write (default: saved out_dir or current directory).",
        )
        parser.add_argument("-p", "--print", action="store_true", help="Print rendered pages.")
        parser.add_argument(
            "-wr",
            "--write",
            action="store_true",
            help="Write rendered pages to the output directory.",
        )


class TemplateHandler(ExporterHandler):
    """Legacy template commands share output and row selectors."""

    images = False

    def add_default_parsers(self, *args, **kwargs):
        super().add_default_parsers(*args, **kwargs)
        self.add_format_argument(kwargs["parser"])
        if self.images:
            self.add_image_arguments(kwargs["parser"])

    def add_filtered_commands(self, commands, cls, filters=add_id_filter_argument):
        self.add_default_subparser_filters(commands, cls)
        parser = self.add_command(commands, "filter", "Select rows by filter.", cls, cls.by_filter)
        filters(parser)
        return parser
