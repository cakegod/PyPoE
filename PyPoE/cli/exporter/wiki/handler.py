"""
Wiki Export Base Parser

Overview
===============================================================================

+----------+------------------------------------------------------------------+
| Path     | PyPoE/cli/exporter/wiki/handler.py                               |
+----------+------------------------------------------------------------------+
| Version  | 1.0.0a0                                                          |
+----------+------------------------------------------------------------------+
| Revision | $Id$                  |
+----------+------------------------------------------------------------------+
| Author   | Omega_K2                                                         |
+----------+------------------------------------------------------------------+

Description
===============================================================================

Base classes and related functions for Wiki Export Parsers.

Agreement
===============================================================================

See PyPoE/LICENSE
"""

# =============================================================================
# Imports
# =============================================================================

import os
import re
import sys
import time
from collections.abc import Iterable
from concurrent.futures import ThreadPoolExecutor, wait

# Python
from difflib import unified_diff
from itertools import islice
from queue import Empty, SimpleQueue
from threading import Lock
from typing import List, Union

from requests.exceptions import HTTPError

# 3rd Party
try:
    import mwclient
except Exception:
    mwclient = None

# self
from PyPoE import __version__
from PyPoE.cli.core import Msg, console
from PyPoE.cli.exporter import config
from PyPoE.cli.exporter._command_args import BuilderArguments, WikiArguments
from PyPoE.cli.exporter._command_args import add_parser_arguments as add_parser_arguments
from PyPoE.cli.exporter.util import fix_path, get_content_path
from PyPoE.cli.handler import BaseHandler

# =============================================================================
# Globals
# =============================================================================

__all__ = ["ExporterHandler", "ExporterResult", "WikiHandler"]

WIKIS = {
    "English": "www.poewiki.net/w",
}

# =============================================================================
# Classes
# =============================================================================


class WikiHandler(WikiArguments):
    def _error_catcher(self, *args, **kwargs):
        fail = 1
        while fail > 0:
            try:
                self.handle_page(*args, **kwargs)
                fail = 0
            except mwclient.APIError:
                console("APIError occurred. Retrying - total attempts: %s" % fail, msg=Msg.error)
                time.sleep(0.01 * 1.5**fail)
                fail += 1
            except HTTPError as e:
                if "429" in e.args[0]:
                    console(e.args[0], Msg.error)
                    console("Retrying in 30s- total attempts: %s" % fail)
                    time.sleep(30)
                    fail += 1
                else:
                    console(
                        "HTTPError occurred. Retrying - total attempts: %s" % fail, msg=Msg.error
                    )
                    fail += 1

    def recache_pages(self):
        try:
            while True:
                recache_page = self.pages_to_recache.get_nowait()
                console(f"Clearing page cache for {recache_page.name}")
                for retry in range(5):
                    try:
                        recache_page.touch()
                        recache_page.purge()
                        break
                    except Exception:
                        console(
                            f"Failed to clear page cache for {recache_page.name} ({retry} retries)",
                            Msg.warning,
                        )
                        time.sleep(0.01 * 2**retry)
                time.sleep(self.cmdargs.wiki_sleep)
        except Empty:
            pass

    def rebuild_data_pages(self):
        try:
            while True:
                data_page = self.data_pages_to_rebuild.get_nowait()
                console(f"Rebuilding Cargo data for {data_page.name}")
                for retry in range(5):
                    try:
                        # We just want to null edit. There's no need to also purge cache.
                        data_page.touch()
                        break
                    except Exception:
                        console(
                            f"Failed to rebuild Cargo data for {data_page.name} ({retry} retries)",
                            Msg.warning,
                        )
                        time.sleep(0.01 * 2**retry)
                time.sleep(self.cmdargs.wiki_sleep)

                # If this is a numbered data storage template, add the next one to the queue
                pattern = re.compile(r"^(Template:.+/store data )(\d+)$")
                match = pattern.search(data_page.name)
                if match:
                    new_page = match.group(1) + str(int(match.group(2)) + 1)
                    self.add_data_pages_to_queue(new_page, warn_not_exists=False)
        except Empty:
            pass

    def add_data_pages_to_queue(self, pages, warn_not_exists=True):
        if pages:
            if not isinstance(pages, List):
                pages = [pages]
            for wiki_page in pages:
                try:
                    page = self.site.pages[wiki_page]
                except mwclient.errors.InvalidPageTitle:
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
        if isinstance(row["wiki_page"], str):
            pages = [
                {"page": row["wiki_page"], "condition": None},
            ]
        else:
            pages = row["wiki_page"]
        console('Scanning for wiki page candidates "%s"' % ", ".join([p["page"] for p in pages]))
        if self.cmdargs.quiet:
            if self.cmdargs.wiki_threads == 1 or self.print_lock.acquire(False):
                print(f"processed: {rownum:>5}", end="\r")
                self.cmdargs.wiki_threads == 1 or self.print_lock.release()
        page_found = False
        new = False
        for pdata in pages:
            try:
                page = self.site.pages[pdata["page"]]
            except mwclient.errors.InvalidPageTitle:
                console(
                    f"Invalid page name {pdata['page']}. Skipping",
                    msg=Msg.warning,
                )
                continue

            if not page.can("edit"):
                console(
                    f"Cannot edit {pdata['page']}. Skipping",
                    msg=Msg.warning,
                )
                continue

            if page.exists:
                condition = pdata.get("condition")
                success = True
                if condition is None:
                    console(
                        'No conditions given - page content on "%s" will be overriden'
                        % pdata["page"],
                        msg=Msg.warning,
                    )
                    success = True
                elif callable(condition):
                    success = condition(page=page)
                elif isinstance(condition, Iterable):
                    for cond in condition:
                        success = cond(page=page)
                        if not success:
                            break
                else:
                    raise ValueError('Invalid condition type "%s"' % type(condition))
                if success:
                    console('All conditions met on page "%s". Editing.' % pdata["page"])
                    page_found = True
                    break
                else:
                    console(
                        'One or more conditions failed on page "%s". Skipping.' % pdata["page"],
                        msg=Msg.warning,
                    )
            elif self.cmdargs.only_existing:
                console(
                    'Page "%s" does not exist. Bot is set to only write to '
                    "existing pages, skipping." % pdata["page"],
                    msg=Msg.warning,
                )
                return
            else:
                console('Page "%s" does not exist. It will be created.' % pdata["page"])
                page_found = True
                new = True
                break

        if page_found:
            text = row["text"]
            if callable(text):
                kwargs = {}
                if not new:
                    kwargs["page"] = page
                text = text(**kwargs)

            if self.cmdargs.purge_cache == "all" and not new:
                self.pages_to_recache.put(page)
                self.add_data_pages_to_queue(pdata.get("data_pages"))

            wiki_lines = page.text().splitlines()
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
                    if previous_revision == new_lines:
                        console(
                            f"Update to {pdata['page']} would be a manual revert, skipping this row.",
                            msg=Msg.warning,
                        )
                        if self.cmdargs.wiki_diff and self.cmdargs.write:
                            os.makedirs(os.path.join(self.out_dir, "diff"), exist_ok=True)
                            out_path = os.path.join(self.out_dir, "diff", fix_path(row["out_file"]))
                            with open(out_path + ".norevert", "w") as f:
                                f.write(pdata["page"])
                        return
                except Exception:
                    pass

            if self.cmdargs.dry_run:
                if self.cmdargs.wiki_diff:
                    u_diff = unified_diff(wiki_lines, new_lines, page.name, "Export", lineterm="")
                    if self.cmdargs.write:
                        os.makedirs(os.path.join(self.out_dir, "diff"), exist_ok=True)
                        out_path = os.path.join(self.out_dir, "diff", fix_path(row["out_file"]))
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
                            self.cmdargs.wiki_message or row["wiki_message"],
                        ),
                    )
                if response["result"] == "Success":
                    console(
                        "Page was edited successfully (time: %s)" % response.get("newtimestamp")
                    )
                    if self.cmdargs.purge_cache == "edit":
                        self.pages_to_recache.put(page)
                        self.add_data_pages_to_queue(pdata.get("data_pages"))
                else:
                    # TODO: what happens if it fails?
                    console("Something went wrong, status code:", msg=Msg.error)
                    console(response, msg=Msg.error)
        else:
            console(
                f"No wiki page candidates found from {[page['page'] for page in pages]}, skipping"
                " this row.",
                msg=Msg.warning,
            )
            if self.cmdargs.wiki_diff and self.cmdargs.write:
                os.makedirs(os.path.join(self.out_dir, "diff"), exist_ok=True)
                out_path = os.path.join(self.out_dir, "diff", fix_path(row["out_file"]))
                with open(out_path + ".skip", "w") as f:
                    f.write("\n".join(p["page"] for p in pages))

    def get_version_string(self) -> str:
        if hasattr(self, "_version_string") and self._version_string:
            return self._version_string

        try:
            import subprocess

            status = subprocess.run(
                ["git", "status", "--porcelain"],
                capture_output=True,
                text=True,
                check=True,
            )
            if status.stdout.strip():
                while True:
                    ans = (
                        input(
                            "Uncommitted changes detected in the repository. "
                            "Please do not update the wiki before merging your change into the main github repo. "
                            "Continue? [y/n]: "
                        )
                        .strip()
                        .lower()
                    )
                    if ans in ("y", "yes"):
                        break
                    if ans in ("n", "no"):
                        raise SystemExit("Aborted due to uncommitted changes.")

            self._version_string = subprocess.run(
                ["git", "rev-parse", "--short", "HEAD"], capture_output=True, text=True, check=True
            ).stdout.strip()

        except Exception as e:
            console(f"Failed to get commit hash: {e}", msg=Msg.error)
            self._version_string = __version__

        try:
            if self.cmdargs.game_version:
                self._version_string += f" (game version {self.cmdargs.game_version})"
            else:
                ggpk_path = get_content_path(1)
                if ggpk_path.startswith("https://"):
                    pattern = re.compile(r"^\d+(?:\.\d+){2,}$")
                    for seg in ggpk_path.split("/"):
                        if pattern.match(seg):
                            self._version_string += f" (game version {seg})"
                            break
        except Exception as e:
            console(f"Failed to get game version: {e}", msg=Msg.error)

        return self._version_string

    def handle(self, *a, mwclient, result, cmdargs, parser, out_dir):
        # First row is handled separately to prompt the user for his password

        url = cmdargs.wiki_url or WIKIS.get(config.get_option("language"))
        if url is None:
            console('There is no wiki defined for language "%s"' % cmdargs.language, msg=Msg.error)
            return
        self.site = mwclient.Site(url, path="/", scheme="https")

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

            for i in range(cmdargs.wiki_threads):
                tp.submit(self.recache_pages)

            tp.shutdown(wait=True)
        else:
            console(f"Editing {len(result)} pages...")
            for rownum, row in enumerate(result):
                self._error_catcher(row=row, rownum=rownum)
                time.sleep(cmdargs.wiki_sleep)
            self.recache_pages()

        self.rebuild_data_pages()


class ExporterHandler(BuilderArguments, BaseHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)

    def get_wrap(self, cls, func, handler, wiki_handler):
        def wrapper(pargs, *args, **kwargs):
            # Check outdir, if specified:
            if hasattr(pargs, "outdir") and pargs.outdir:
                out_dir = pargs.outdir
            else:
                out_dir = config.get_option("out_dir")
            temp_dir = config.get_option("temp_dir")

            for item in (out_dir, temp_dir):
                if not os.path.exists(item):
                    console('Path "%s" does not exist' % item, msg=Msg.error)
                    return -1

            console("Reading .dat files...")
            parser = cls(base_path=temp_dir, parsed_args=pargs)

            console("Parsing...")
            if handler:
                return handler(parser, pargs, out_dir=out_dir)
            else:
                result = func(parser, pargs, *args, **kwargs)

                for item in result:
                    if callable(item["text"]):
                        text = item["text"]()
                    else:
                        text = item["text"]
                    if pargs.print:
                        console(text)

                    if pargs.write:
                        out_path = os.path.join(out_dir, fix_path(item["out_file"]))

                        console('Writing data to "%s"...' % out_path)
                        with open(out_path, "w", encoding="utf-8") as f:
                            f.write(text)

                if pargs.wiki:
                    if mwclient is None:
                        try:
                            # Will raise the exception appropriately
                            __import__("")
                        except ImportError:
                            console("Run pip install -e cli", msg=Msg.error)
                        except Exception:
                            raise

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
        if handler is None:
            for item in (func,):
                if item is None:
                    raise ValueError("Must set either handler or func")

        if wiki:
            if wiki_handler is not None:
                if not isinstance(wiki_handler, WikiHandler):
                    raise TypeError("wiki_handler must be a WikiHandler instance.")
            else:
                wiki_handler = WikiHandler()
            wiki_handler.add_arguments(parser)

        parser.set_defaults(func=self.get_wrap(cls, func, handler, wiki_handler))
        parser.add_argument(
            "-d", "--outdir", help="Destination directory. If empty, uses current directory."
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


class ExporterResult(list):
    def add_result(
        self,
        text=None,
        out_file=None,
        wiki_page=None,
        wiki_message="",
        data_pages: Union[List[str], None] = None,
        **extra,
    ):
        data = {
            "text": text,
            "out_file": out_file,
            "wiki_page": wiki_page,
            "wiki_message": wiki_message,
            "data_pages": data_pages,
        }
        data.update(extra)
        self.append(data)


# =============================================================================
# Functions
# =============================================================================
