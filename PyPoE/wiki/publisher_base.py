"""Shared wiki site maintenance and version handling.

The two games publish different page shapes, so only the site work that is the
same for both lives here.
"""

import re
import shutil
import time
from argparse import Namespace
from collections.abc import Callable
from queue import Empty, SimpleQueue
from typing import Protocol

from requests.exceptions import HTTPError

try:
    import mwclient
except Exception:
    mwclient = None

from PyPoE import __version__
from PyPoE.cli.console import Msg, console
from PyPoE.cli.export_paths import Sequel, get_content_path
from PyPoE.wiki.arguments import WikiArguments

__all__ = ["WikiHandlerBase"]


class _Page(Protocol):
    name: str

    def touch(self) -> object: ...
    def purge(self) -> object: ...


class WikiHandlerBase(WikiArguments):
    """Retry, cache and version work shared by the two wiki handlers."""

    GAME: Sequel
    _version_string: str
    cmdargs: Namespace
    handle_page: Callable[..., object]
    pages_to_recache: SimpleQueue[_Page]
    data_pages_to_rebuild: SimpleQueue[_Page]
    add_data_pages_to_queue: Callable[..., None]

    def _error_catcher(self, *args, **kwargs):
        if mwclient is None:
            raise RuntimeError("mwclient is required for wiki access")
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

    def get_version_string(self) -> str:
        if hasattr(self, "_version_string") and self._version_string:
            return self._version_string

        try:
            import subprocess

            git = shutil.which("git")
            if git is None:
                raise FileNotFoundError("git is not on PATH")
            status = subprocess.run(  # noqa: S603
                [git, "status", "--porcelain"],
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

            self._version_string = subprocess.run(  # noqa: S603
                [git, "rev-parse", "--short", "HEAD"], capture_output=True, text=True, check=True
            ).stdout.strip()

        except Exception as e:
            console(f"Failed to get commit hash: {e}", msg=Msg.error)
            self._version_string = __version__

        try:
            if self.cmdargs.game_version:
                self._version_string += f" (game version {self.cmdargs.game_version})"
            else:
                ggpk_path = get_content_path(self.GAME)
                if ggpk_path.startswith("https://"):
                    pattern = re.compile(r"^\d+(?:\.\d+){2,}$")
                    for seg in ggpk_path.split("/"):
                        if pattern.match(seg):
                            self._version_string += f" (game version {seg})"
                            break
        except Exception as e:
            console(f"Failed to get game version: {e}", msg=Msg.error)

        return self._version_string
