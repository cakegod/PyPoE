"""Prepare the independent wiki side while the game reader builds its inventory."""

import multiprocessing
import os
import sys
from concurrent.futures import ProcessPoolExecutor
from concurrent.futures.process import BrokenProcessPool
from contextlib import ExitStack
from pathlib import Path

from PyPoE.wiki.poe2.article import comparison_fields, prepared_items
from PyPoE.wiki.sites import SITES, Site
from PyPoE.wiki.snapshot import SnapshotWiki


def _load_items(snapshot: Path, game: int):
    wiki = SnapshotWiki.open(snapshot, SITES[game])
    fields = {}
    for row in wiki.listings("embeddedin", eititle="Template:Item", einamespace=0):
        page = wiki.pages[wiki.site.normalize(row["title"])[0]]
        try:
            fields[page.text] = comparison_fields(page.text)
        except ValueError:
            # Leave invalid or ambiguous articles to the normal diagnostics.
            continue
    return list(wiki.pages.values()), wiki.complete, fields


def start_snapshot(stack: ExitStack, path: Path, site: Site):
    """Use one isolated parser for large captures. Never send a wiki session."""
    if (
        path.stat().st_size < 1_000_000
        or (os.cpu_count() or 1) < 2
        or multiprocessing.current_process().daemon
        or not getattr(sys.modules["__main__"], "__file__", None)
    ):
        return None
    try:
        pool = stack.enter_context(
            ProcessPoolExecutor(1, mp_context=multiprocessing.get_context("spawn"))
        )
        future = pool.submit(_load_items, path, site.game)
    except (OSError, RuntimeError):
        return None

    def finish() -> SnapshotWiki:
        try:
            pages, complete, fields = future.result()
        except BrokenProcessPool:
            return SnapshotWiki.open(path, site)
        pool.shutdown()
        stack.callback(prepared_items.reset, prepared_items.set(fields))
        return SnapshotWiki(pages, site=site, complete=complete)

    return finish
