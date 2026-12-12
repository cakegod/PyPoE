"""Apply exporter results to a MediaWiki site.

Each publisher owns one run. Page reads may overlap. Writes are serialized,
and deferred cache and Cargo work starts after the page workers finish.
"""

import re
import time
from concurrent.futures import ThreadPoolExecutor
from contextvars import copy_context
from difflib import unified_diff
from itertools import islice
from pathlib import Path
from threading import Lock

from mwclient.errors import APIError, InvalidPageTitle
from requests.exceptions import HTTPError

from PyPoE.cli.core import Msg, console
from PyPoE.cli.exporter.util import fix_path
from PyPoE.cli.exporter.wiki_common.model import Action, Export, PublishPolicy
from PyPoE.cli.files import atomic_output

_BOT_PREFIX = "PyPoE/ExporterBot/"
_STORAGE_PAGE = re.compile(r"^(Template:.+/store[ _]data[ _])(\d+)$")


def _retry(operation, *args):
    """Retry transient MediaWiki and HTTP failures with a finite attempt budget."""
    for attempt in range(5):
        try:
            return operation(*args)
        except APIError as error:
            if attempt == 4 or error.code not in {"maxlag", "ratelimited", "readonly"}:
                raise
            delay = 2**attempt
        except HTTPError as error:
            response = error.response
            if response is None or attempt == 4:
                raise
            if response.status_code == 429:
                retry_after = response.headers.get("Retry-After", "")
                delay = int(retry_after) if retry_after.isdigit() else 30
            elif 500 <= response.status_code < 600:
                delay = 2**attempt
            else:
                raise
        console(f"Retrying wiki request in {delay}s (attempt {attempt + 2}/5)", msg=Msg.warning)
        time.sleep(delay)


def _before_manual_edit(page):
    """Return the version preceding a human edit, if visible to the bot."""
    revisions = list(islice(page.revisions(limit=2, prop="content|comment"), 2))
    if len(revisions) < 2 or revisions[0].get("comment", "").startswith(_BOT_PREFIX):
        return None
    previous = revisions[1]
    return previous.get("*", previous.get("slots", {}).get("main", {}).get("*"))


class WikiPublisher:
    def __init__(
        self, site, policy: PublishPolicy, *, version=None, diff_dir=None, workers=1, delay=0
    ):
        self.site = site
        self.policy = policy
        self.version = version
        self.diff_dir = Path(diff_dir) if diff_dir else None
        self.workers = workers
        self.delay = delay
        self._write_lock = Lock()
        self._queue_lock = Lock()
        self._pages = {}
        self._data_pages = {}

    def publish(self, rows: list[Export]):
        console(f"Processing {len(rows)} wiki pages...")
        try:
            self._run_workers(self._publish_row, rows)
        finally:
            # Successful edits still need their cache work if a later row fails.
            self._run_workers(self._purge_page, self._pages.values())
            self._rebuild_data_pages()

    def _run_workers(self, operation, items):
        if not items:
            return
        workers = self.workers
        if workers == 1:
            for item in items:
                operation(item)
            return
        with ThreadPoolExecutor(max_workers=workers) as pool:
            # Keep outstanding work bounded, propagate the CLI's console context,
            # and observe worker exceptions before scheduling the next batch.
            tasks = (pool.submit(copy_context().run, operation, item) for item in items)
            while batch := list(islice(tasks, 2 * workers)):
                for future in batch:
                    future.result()

    def _publish_row(self, row):
        _retry(self.handle_page, row)
        if self.delay:
            time.sleep(self.delay)

    def _editable_page(self, name):
        try:
            page = self.site.pages[name]
        except InvalidPageTitle:
            console(f'Invalid page name "{name}". Skipping.', msg=Msg.warning)
            return None
        if not page.can("edit"):
            console(f'Cannot edit "{name}". Skipping.', msg=Msg.warning)
            return None
        return page

    def handle_page(self, export: Export):
        for title in export.titles:
            page = self._editable_page(title)
            if page is None or (not page.exists and self.policy.only_existing):
                continue
            source = page.text() if page.exists else None
            text = export.render(source)
            if text is not None:
                self._apply(page, source, text, export)
                return

        console(f"No matching wiki page in {export.titles}. Skipping.", msg=Msg.warning)
        if self.policy.diff and self.diff_dir:
            self._write_diff(export, ".skip", "\n".join(export.titles))

    def _apply(self, page, source, text, export):
        # export.bash --cache deliberately combines dry-run with purge-cache all.
        if self.policy.purge_cache == "all" and page.exists:
            self._queue_refresh(page, export)

        previous = _before_manual_edit(page) if page.exists and source != text else None
        action = self.policy.decide(source, text, previous)
        match action:
            case Action.UNCHANGED:
                return
            case Action.UNTRANSLATED:
                console(f"Skipping untranslated page {page.name}")
            case Action.PROTECTED:
                console(f"Skipping manual edit on {page.name}", msg=Msg.warning)
                if self.policy.diff and self.diff_dir:
                    self._write_diff(export, ".norevert", page.name)
            case Action.PRINT:
                console(text)
            case Action.DIFF:
                diff = unified_diff(
                    (source or "").splitlines(), text.splitlines(), page.name, "Export", lineterm=""
                )
                self._write_diff(export, ".patch", "\n".join(diff))
            case Action.SAVE:
                message = self.policy.summary or export.summary
                with self._write_lock:
                    response = page.save(
                        text=text, summary=f"{_BOT_PREFIX}{self.version}: {message}"
                    )
                if response.get("result") != "Success":
                    raise RuntimeError(
                        f"Saving {page.name} failed with status {response.get('result')}"
                    )
                console(f"Updated {page.name}")
                if self.policy.purge_cache == "edit":
                    self._queue_refresh(page, export)

    def _write_diff(self, export, suffix, text):
        if not self.diff_dir:
            print(text)
            return
        self.diff_dir.mkdir(parents=True, exist_ok=True)
        path = self.diff_dir / (fix_path(export.filename) + suffix)
        with atomic_output(path) as output:
            output.write(text)

    def _queue_refresh(self, page, export):
        with self._queue_lock:
            self._pages[page.name] = page
            self._data_pages.update(dict.fromkeys(export.data_pages))

    def _purge_page(self, page):
        console(f"Clearing page cache for {page.name}")
        _retry(page.touch)
        _retry(page.purge)
        if self.delay:
            time.sleep(self.delay)

    def _rebuild_data_pages(self):
        # Numbered Cargo storage templates form a sequence ending at the
        # first missing page. Do not schedule an overlapping sequence twice.
        seen = set()
        for name in self._data_pages:
            while name not in seen:
                seen.add(name)
                page = _retry(self._editable_page, name)
                if page is None or not page.exists:
                    break
                console(f"Rebuilding Cargo data for {name}")
                _retry(page.touch)
                if self.delay:
                    time.sleep(self.delay)
                match = _STORAGE_PAGE.match(name)
                if not match:
                    break
                name = match[1] + str(int(match[2]) + 1)
