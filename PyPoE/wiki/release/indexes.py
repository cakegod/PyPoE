"""Rebuildable, local source indexes. No wiki decisions or write approvals."""

from __future__ import annotations

import hashlib
import zlib
from pathlib import Path
from typing import TYPE_CHECKING, TypeVar

import msgspec

from PyPoE.support.atomic import atomic_output
from PyPoE.support.file_version import file_version
from PyPoE.support.paths import DEFAULT_CACHE_POE2
from PyPoE.support.progress import report_progress
from PyPoE.wiki.api import Snapshot
from PyPoE.wiki.poe2.article import ArticleTemplate, comparison_fields, prepared_items
from PyPoE.wiki.release._errors import invalid_os
from PyPoE.wiki.release.history import prepared_removals, removal_note
from PyPoE.wiki.sites import POE2, Site
from PyPoE.wiki.snapshot import SnapshotWiki, snapshot_report

if TYPE_CHECKING:
    from contextlib import ExitStack

CACHE = DEFAULT_CACHE_POE2 / "comparison-index"
_FORMAT = 1
_T = TypeVar("_T")
_SNAPSHOT_SIZE = 1_000_000


def digest(values: object) -> str:
    return hashlib.sha256(msgspec.msgpack.encode(values)).hexdigest()


def _write_payload(name: str, payload: bytes) -> None:
    with atomic_output(CACHE / name) as temp:
        written = temp.write_bytes(payload)
        if written != len(payload):
            msg = f"Incomplete index write for {name}"
            invalid_os(msg)


def store(name: str, key: str, data: object) -> None:
    if CACHE.is_symlink():
        return
    raw = zlib.compress(msgspec.msgpack.encode(data), 1)
    try:
        CACHE.mkdir(parents=True, exist_ok=True)
        payload = key.encode() + hashlib.sha256(raw).digest() + raw
        _write_payload(name, payload)
    except OSError:
        # A read-only installation can always compare without an index.
        return


def _read_payload(path: Path, key: str) -> bytes | None:
    with path.open("rb") as stream:
        if stream.read(64) != key.encode():
            return None
        expected = stream.read(32)
        raw = stream.read()
    if hashlib.sha256(raw).digest() != expected:
        return None
    return zlib.decompress(raw)


def read(name: str, key: str, model: type[_T]) -> _T | None:
    path = CACHE / name
    try:
        if path.is_symlink() or CACHE.is_symlink():
            return None
        raw = _read_payload(path, key)
        if raw is None:
            return None
        return msgspec.msgpack.decode(raw, type=model)
    except (OSError, zlib.error, msgspec.DecodeError):
        return None


class WikiItems(msgspec.Struct):
    pages: list[Snapshot]
    fields: dict[int, dict[str, str]]
    removals: dict[int, str]


def _snapshot_key(site: Site, report: dict[str, object]) -> str:
    wiki = Path(__file__).parents[1]
    return digest(
        (
            _FORMAT,
            site.api,
            report,
            file_version(Path(__file__)),
            file_version(Path(__file__).with_name("history.py")),
            file_version(Path(__file__).with_name("tooltips.py")),
            file_version(wiki / "api.py"),
            file_version(wiki / "sites.py"),
            file_version(wiki / "snapshot.py"),
            file_version(wiki / "poe2" / "article.py"),
            file_version(wiki / "poe2" / "item_constants.py"),
        )
    )


def index_snapshot(path: Path, site: Site, *, wiki: SnapshotWiki | None = None) -> WikiItems:
    """Parse the article source independently of all builds and release history.

    Returns:
        The computed value.

    Raises:
        ValueError: Raised for invalid or unsupported input."""
    version = (
        file_version(path),
        file_version(path.with_name("report.json"))
        if path.with_name("report.json").is_file()
        else None,
    )
    if wiki is None:
        wiki = SnapshotWiki.open(path, site)
    titles: set[str] = set()
    for row in wiki.listings("embeddedin", eititle="Template:Item", einamespace=0):
        title = row.get("title")
        if isinstance(title, str):
            titles.add(title)
    pages = list(wiki.pages.values())
    fields: dict[int, dict[str, str]] = {}
    removals: dict[int, str] = {}
    for i, page in enumerate(pages):
        if page.title not in titles:
            continue
        try:
            values = comparison_fields(page.text)
            fields[i] = values
            if removed := values.get("removal_version"):
                removals[i] = removal_note(
                    ArticleTemplate.read(page.text), removed, str(values.get("name") or "")
                )
        except (ValueError, RecursionError):
            continue
    index = WikiItems(pages, fields, removals)
    if site == POE2 and 0 in wiki.complete:
        report = snapshot_report(path, site)
        snapshot_sha = report.get("snapshot_sha256")
        if isinstance(snapshot_sha, str) and snapshot_sha:
            if version != (file_version(path), file_version(path.with_name("report.json"))):
                msg = "Snapshot changed while indexing. Compare again."
                raise ValueError(msg)
            store("wiki-" + snapshot_sha, _snapshot_key(site, report), index)
    return index


def install_fields(stack: ExitStack, index: WikiItems) -> None:
    fields = {index.pages[i].text: value for i, value in index.fields.items()}
    notes = {index.pages[i].text: value for i, value in index.removals.items()}
    restore_items = stack.callback(prepared_items.reset, prepared_items.set(fields))
    del restore_items
    restore_removals = stack.callback(prepared_removals.reset, prepared_removals.set(notes))
    del restore_removals


def indexed_snapshot(stack: ExitStack, path: Path, site: Site) -> SnapshotWiki | None:
    if site != POE2:
        return None
    report = snapshot_report(path, site)
    snapshot_sha = report.get("snapshot_sha256")
    if not isinstance(snapshot_sha, str) or not snapshot_sha or report.get("source") != "live":
        return None
    index = read("wiki-" + snapshot_sha, _snapshot_key(site, report), WikiItems)
    if index is None:
        return None
    wiki = SnapshotWiki.from_report(index.pages, site, report)
    install_fields(stack, index)
    return wiki


def prepare_snapshot(path: Path, site: Site) -> None:
    if site == POE2 and path.stat().st_size >= _SNAPSHOT_SIZE:
        report_progress("Indexing item articles")
        prepared = index_snapshot(path, site)
        del prepared
