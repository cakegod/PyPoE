"""Rebuildable, local source indexes. No wiki decisions or write approvals."""

from __future__ import annotations

import hashlib
import zlib
from contextlib import ExitStack
from pathlib import Path

import msgspec

from PyPoE.game.source.builds import DEFAULT_CACHE_POE2
from PyPoE.support.atomic import atomic_output
from PyPoE.support.progress import report_progress
from PyPoE.wiki.api import Snapshot
from PyPoE.wiki.poe2.article import ArticleTemplate, comparison_fields, prepared_items
from PyPoE.wiki.release.history import prepared_removals, removal_note
from PyPoE.wiki.sites import POE2, Site
from PyPoE.wiki.snapshot import SnapshotWiki, snapshot_report

CACHE = DEFAULT_CACHE_POE2 / "comparison-index"
_FORMAT = 1


def _version(path: Path):
    info = path.stat()
    return info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns, info.st_ctime_ns


def _digest(values) -> str:
    return hashlib.sha256(msgspec.msgpack.encode(values)).hexdigest()


def _store(name: str, key: str, data) -> None:
    if CACHE.is_symlink():
        return
    raw = zlib.compress(msgspec.msgpack.encode(data), 1)
    try:
        CACHE.mkdir(parents=True, exist_ok=True)
        with atomic_output(CACHE / name) as temp:
            temp.write_bytes(key.encode() + hashlib.sha256(raw).digest() + raw)
    except OSError:
        # A read-only installation can always compare without an index.
        return


def _read(name: str, key: str, model):
    path = CACHE / name
    try:
        if path.is_symlink() or CACHE.is_symlink():
            return None
        with path.open("rb") as stream:
            if stream.read(64) != key.encode():
                return None
            expected = stream.read(32)
            raw = stream.read()
        if hashlib.sha256(raw).digest() != expected:
            return None
        return msgspec.msgpack.decode(zlib.decompress(raw), type=model)
    except (OSError, zlib.error, msgspec.DecodeError):
        return None


class WikiItems(msgspec.Struct):
    pages: list[Snapshot]
    fields: dict[int, dict[str, str]]
    removals: dict[int, str]


def _snapshot_key(site: Site, report: dict):
    wiki = Path(__file__).parents[1]
    return _digest(
        (
            _FORMAT,
            site.api,
            report,
            _version(Path(__file__)),
            _version(Path(__file__).with_name("history.py")),
            _version(Path(__file__).with_name("tooltips.py")),
            _version(wiki / "api.py"),
            _version(wiki / "sites.py"),
            _version(wiki / "snapshot.py"),
            _version(wiki / "poe2" / "article.py"),
            _version(wiki / "poe2" / "item_constants.py"),
        )
    )


def index_snapshot(path: Path, site: Site, *, wiki: SnapshotWiki | None = None) -> WikiItems:
    """Parse the article source independently of all builds and release history."""
    version = (
        _version(path),
        _version(path.with_name("report.json"))
        if path.with_name("report.json").is_file()
        else None,
    )
    if wiki is None:
        wiki = SnapshotWiki.open(path, site)
    titles = {
        row["title"] for row in wiki.listings("embeddedin", eititle="Template:Item", einamespace=0)
    }
    pages = list(wiki.pages.values())
    fields = {}
    removals = {}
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
        if report.get("snapshot_sha256"):
            if version != (_version(path), _version(path.with_name("report.json"))):
                raise ValueError("Snapshot changed while indexing. Compare again.")
            _store("wiki-" + report["snapshot_sha256"], _snapshot_key(site, report), index)
    return index


def install_fields(stack: ExitStack, index: WikiItems) -> None:
    fields = {index.pages[i].text: value for i, value in index.fields.items()}
    notes = {index.pages[i].text: value for i, value in index.removals.items()}
    stack.callback(prepared_items.reset, prepared_items.set(fields))
    stack.callback(prepared_removals.reset, prepared_removals.set(notes))


def indexed_snapshot(stack: ExitStack, path: Path, site: Site) -> SnapshotWiki | None:
    if site != POE2:
        return None
    report = snapshot_report(path, site)
    digest = report.get("snapshot_sha256")
    if not digest or report.get("source") != "live":
        return None
    index = _read("wiki-" + digest, _snapshot_key(site, report), WikiItems)
    if index is None:
        return None
    wiki = SnapshotWiki.from_report(index.pages, site, report)
    install_fields(stack, index)
    return wiki


def prepare_snapshot(path: Path, site: Site) -> None:
    if site == POE2 and path.stat().st_size >= 1_000_000:
        report_progress("Indexing item articles")
        index_snapshot(path, site)
