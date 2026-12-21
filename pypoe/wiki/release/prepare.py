"""Prepare the independent wiki side while the game reader builds its inventory."""

import multiprocessing
import os
import sys
from concurrent.futures import ProcessPoolExecutor
from concurrent.futures.process import BrokenProcessPool
lazy from collections.abc import Callable
lazy from contextlib import ExitStack
lazy from pathlib import Path

from pypoe.wiki.release.indexes import WikiItems, index_snapshot, indexed_snapshot, install_fields
from pypoe.wiki.sites import SITES, Site
from pypoe.wiki.snapshot import SnapshotWiki

_SNAPSHOT_SIZE = 1_000_000
_MIN_CPUS = 2


def _load_items(snapshot: Path, game: int) -> tuple[WikiItems, frozenset[int]]:
    wiki = SnapshotWiki.open(snapshot, SITES[game])
    return index_snapshot(snapshot, SITES[game], wiki=wiki), wiki.complete


def start_snapshot(stack: ExitStack, path: Path, site: Site) -> Callable[[], SnapshotWiki] | None:
    """Use one isolated parser for large captures. Never send a wiki session.

    Returns:
        The computed value."""
    if path.stat().st_size < _SNAPSHOT_SIZE:
        return None
    if bool(wiki := indexed_snapshot(stack, path, site)):
        return lambda: wiki
    if (
        (os.cpu_count() or 1) < _MIN_CPUS
        or multiprocessing.current_process().daemon
        or not bool(getattr(sys.modules["__main__"], "__file__", None))
    ):
        return None
    try:
        pool = stack.enter_context(
            ProcessPoolExecutor(1, mp_context=multiprocessing.get_context("spawn"))
        )
        future = pool.submit(_load_items, path, site.game)
    except OSError, RuntimeError:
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
