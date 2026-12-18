"""Prepare the independent wiki side while the game reader builds its inventory."""

import multiprocessing
import os
import sys
from concurrent.futures import ProcessPoolExecutor
from concurrent.futures.process import BrokenProcessPool
from contextlib import ExitStack
from pathlib import Path

from PyPoE.wiki.release.indexes import index_snapshot, indexed_snapshot, install_fields
from PyPoE.wiki.sites import SITES, Site
from PyPoE.wiki.snapshot import SnapshotWiki


def _load_items(snapshot: Path, game: int):
    wiki = SnapshotWiki.open(snapshot, SITES[game])
    return index_snapshot(snapshot, SITES[game], wiki=wiki), wiki.complete


def start_snapshot(stack: ExitStack, path: Path, site: Site):
    """Use one isolated parser for large captures. Never send a wiki session.

    Returns:
        The computed value."""
    if path.stat().st_size < 1_000_000:
        return None
    if wiki := indexed_snapshot(stack, path, site):
        return lambda: wiki
    if (
        (os.cpu_count() or 1) < 2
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
            items, complete = future.result()
        except BrokenProcessPool:
            return SnapshotWiki.open(path, site)
        pool.shutdown()
        install_fields(stack, items)
        return SnapshotWiki(items.pages, site=site, complete=complete)

    return finish
