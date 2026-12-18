"""Revision cache and a read-only view over a captured wiki database."""

import gzip
import json
import re
import sqlite3
import zlib
from collections.abc import Iterable, Iterator
from contextlib import closing
from dataclasses import asdict, replace
from pathlib import Path

from PyPoE.game.source.manifest import sha256
from PyPoE.support.diagnostics import console
from PyPoE.support.progress import report_progress
from PyPoE.wiki.api import Snapshot, WikiAPI, page_queries
from PyPoE.wiki.sites import POE2, Site

# Keep redirects to distinguish missing articles from alternative titles.
_REDIRECT = re.compile(r"^\s*#redirect\s*:?\s*\[\[\s*([^#|\]]+)", re.IGNORECASE)


def snapshot_report(path: Path, site: Site) -> dict:
    report = path.with_name("report.json")
    if path.name != "pages.jsonl.gz" or not report.is_file():
        return {}
    info = json.loads(report.read_bytes())
    if not isinstance(info, dict) or info.get("wiki") != site.api:
        msg = f"Expected a snapshot from {site.domain}."
        raise ValueError(msg)
    if info.get("snapshot_sha256") and info["snapshot_sha256"] != sha256(path):
        msg = "Snapshot changed since the audit. Capture it again."
        raise ValueError(msg)
    return info


def read_snapshot(path: Path, site: Site = POE2) -> Iterator[Snapshot]:
    # A saved capture describes one revision per page, not a revision history.
    titles: set[str] = set()
    page_ids: set[int] = set()
    opener = gzip.open if path.suffix == ".gz" else open
    try:
        with opener(path, "rt", encoding="utf-8") as source:
            for number, line in enumerate(source, 1):
                try:
                    page = Snapshot(**json.loads(line))
                except (TypeError, json.JSONDecodeError) as exc:
                    msg = f"Invalid wiki snapshot {path} at line {number}."
                    raise ValueError(msg) from exc
                title = site.normalize(page.title)[0] if isinstance(page.title, str) else ""
                if (
                    not title
                    or type(page.page_id) is not int
                    or page.page_id < 0
                    or type(page.revision) is not int
                    or page.revision < 0
                    or bool(page.page_id) != bool(page.revision)
                    or not isinstance(page.text, str)
                    or (page.missing and (page.text or page.redirect))
                    or not isinstance(page.server_time, str)
                    or type(page.namespace) is not int
                    or site.normalize(title)[1] != page.namespace
                    or type(page.redirect) is not bool
                    or not isinstance(page.model, str)
                    or not page.model
                ):
                    msg = f"Invalid page identity in {path} at line {number}."
                    raise ValueError(msg)
                if title in titles or page.page_id in page_ids:
                    msg = (
                        f"Duplicate page title or ID ({title!r}, {page.page_id}) in {path} "
                        f"at line {number}. Use a single wiki snapshot."
                    )
                    raise ValueError(msg)
                titles.add(title)
                if not page.missing:
                    page_ids.add(page.page_id)
                yield page
        if not titles:
            msg = f"Empty wiki snapshot {path}. Retry with a complete copy."
            raise ValueError(msg)
    except (gzip.BadGzipFile, EOFError, zlib.error, UnicodeDecodeError) as exc:
        msg = f"Damaged wiki snapshot {path}. Retry with a complete copy."
        raise ValueError(msg) from exc


def _cached_page(
    raw: str, key: int, state: tuple[int, str, str], ns: int, items_only: bool
) -> Snapshot:
    revision, title, timestamp = state
    try:
        page = Snapshot(**json.loads(raw))
    except (ValueError, TypeError) as exc:
        msg = f"Unreadable wiki cache for {title!r}. Use a fresh cache."
        raise ValueError(msg) from exc
    if (
        page.title != title
        or type(page.page_id) is not int
        or page.page_id != key
        or type(page.revision) is not int
        or page.revision != revision
        or type(page.namespace) is not int
        or page.namespace != ns
        or not isinstance(page.text, str)
        or (items_only and (page.redirect or page.model != "wikitext"))
    ):
        msg = f"Wiki cache mismatch for {title!r}. Use a fresh cache."
        raise ValueError(msg)
    return replace(page, server_time=timestamp)


def _index_queries(
    api: WikiAPI, ns: int, listing: dict, preview: bool
) -> Iterator[tuple[dict, str]]:
    # Only complete game namespaces are eligible. Item transclusion membership
    # can change without an edit to the article itself.
    cache = api.preview_cache if preview and ns in {10002, 10004, 10012} else None
    if cache and (cached := cache.load(api, ns)):
        rows, timestamp = cached
        if isinstance(rows, list):
            yield {"pages": rows}, timestamp
            return
    rows = []
    start = None
    for query, timestamp in page_queries(api, prop="info", **listing):
        yield query, timestamp
        if cache:
            start = start or timestamp
            rows.extend(
                {k: row[k] for k in ("pageid", "title", "lastrevid", "ns")}
                for row in query["pages"]
            )
    if cache and start and len(rows) > api.list_limit:
        cache.store(ns, start, rows)


def import_wiki(
    api: WikiAPI,
    cache: Path,
    namespaces: Iterable[int],
    *,
    items_only: bool = False,
    exclude: set[int] | None = None,
    stats: dict[str, int] | None = None,
    preview: bool = False,
) -> Iterator[Snapshot]:
    """Refresh the page index and transfer only new or changed revisions.

    Checkpoint every batch. Yield only pages still in the index, including moves.
    A cache hit needs a fresh starttimestamp for edit conflict detection.
    """
    site = api.site
    cache = site.cache_path(cache)
    cache.parent.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(cache)) as db:
        db.execute("""CREATE TABLE IF NOT EXISTS wiki (
            id INTEGER PRIMARY KEY, revision INTEGER, title TEXT, ns INTEGER, data TEXT
        )""")
        for ns in namespaces:
            current: dict[int, tuple[int, str, str]] = {}
            titles: dict[str, int] = {}
            label = "Item pages" if items_only else site.namespaces[ns] or "Articles"
            # Get revision IDs in the discovery request, not in 50-title reads.
            listing: dict[str, str | int] = (
                {
                    "generator": "embeddedin",
                    "geititle": "Template:Item",
                    "geinamespace": ns,
                    "geifilterredir": "nonredirects",
                    "geilimit": api.list_limit,
                }
                if items_only
                else {"generator": "allpages", "gapnamespace": ns, "gaplimit": api.list_limit}
            )
            for query, timestamp in _index_queries(api, ns, listing, preview):
                for row in query["pages"]:
                    key, title, revision = row.get("pageid"), row.get("title"), row.get("lastrevid")
                    if (
                        type(key) is not int
                        or key <= 0
                        or type(revision) is not int
                        or revision <= 0
                        or not isinstance(title, str)
                        or not title.strip()
                        or type(row.get("ns")) is not int
                        or row["ns"] != ns
                        or row.get("missing")
                        or row.get("invalid")
                        or (items_only and row.get("redirect"))
                    ):
                        msg = "Incomplete wiki page index. Run again."
                        raise ValueError(msg)
                    if key in current or titles.setdefault(site.normalize(title)[0], key) != key:
                        msg = f"Duplicate wiki page in index: {title!r}. Run again."
                        raise ValueError(msg)
                    # Immutable data pages are verified separately by the catalog publisher.
                    if (not exclude or key not in exclude) and not title.startswith(
                        "Module:PyPoE/data/"
                    ):
                        current[key] = revision, title, timestamp
                report_progress("Indexing " + label, len(current), unit="pages")
            if items_only and not titles:
                msg = "Empty wiki item index. Run again."
                raise ValueError(msg)
            if not current:
                if stats is not None:
                    stats.update(candidates=0, cached=0, downloads=0)
                continue
            existing = {
                id_: (revision, title)
                for id_, revision, title in db.execute(
                    "SELECT id, revision, title FROM wiki WHERE ns=?", (ns,)
                )
            }
            pending = [i for i, state in current.items() if existing.get(i) != state[:2]]
            seeded: dict[int, Snapshot] = {}
            if (
                preview
                and pending
                and db.execute(
                    "SELECT 1 FROM sqlite_master WHERE type='table' AND name='seed'"
                ).fetchone()
            ):
                for key in pending:
                    revision, title, _ = current[key]
                    result = db.execute(
                        "SELECT data FROM seed WHERE id=? AND revision=? AND title=? AND ns=?",
                        (key, revision, title, ns),
                    ).fetchone()
                    if result:
                        seeded[key] = _cached_page(result[0], key, current[key], ns, items_only)
                pending = [key for key in pending if key not in seeded]
            if stats is not None:
                stats.update(
                    candidates=len(current),
                    cached=len(current) - len(pending),
                    downloads=len(pending),
                )
            console(
                f"{label} · {len(current):,} indexed · {len(pending):,} to fetch",
            )
            detail = f"{len(current):,} candidates · {len(current) - len(pending):,} cached"
            for offset in range(0, len(pending), api.title_limit):
                report_progress("Fetching " + label, offset, len(pending), "pages", detail=detail)
                group = pending[offset : offset + api.title_limit]
                seen: dict[int, Snapshot] = {}
                for query, timestamp in page_queries(
                    api,
                    pageids="|".join(map(str, group)),
                    prop="info|revisions",
                    rvprop="ids|content|contentmodel|timestamp",
                    rvslots="main",
                ):
                    for row in query["pages"]:
                        key = row.get("pageid")
                        if type(key) is not int or key not in group or row.get("missing"):
                            msg = "Unexpected page in wiki import. Run again."
                            raise ValueError(msg)
                        revision, title, _ = current[key]
                        if (
                            row.get("ns") != ns
                            or row.get("title") != title
                            or row.get("lastrevid", revision) != revision
                            or (items_only and row.get("redirect"))
                        ):
                            msg = f"{title} changed during the import. Run again."
                            raise ValueError(msg)
                        # Large batches can repeat info-only rows during continuation.
                        if not row.get("revisions"):
                            continue
                        page = Snapshot.from_page(row, timestamp)
                        if page.revision != revision or not seen.setdefault(
                            key, page
                        ).same_revision(page):
                            msg = f"{title} changed during the import. Run again."
                            raise ValueError(msg)
                if missing := set(group) - seen.keys():
                    msg = f"Incomplete wiki import for page IDs {sorted(missing)}. Run again."
                    raise ValueError(msg)
                with db:
                    db.executemany(
                        "INSERT OR REPLACE INTO wiki VALUES(?,?,?,?,?)",
                        (
                            (
                                key,
                                p.revision,
                                p.title,
                                ns,
                                json.dumps(asdict(p), ensure_ascii=False),
                            )
                            for key, p in seen.items()
                        ),
                    )
            report_progress("Cached " + label, len(current), len(current), "pages", detail=detail)
            for key, raw in db.execute("SELECT id, data FROM wiki WHERE ns=?", (ns,)):
                if key in current and key not in seeded:
                    yield _cached_page(raw, key, current.pop(key), ns, items_only)
            if current.keys() != seeded.keys():
                msg = "Incomplete wiki cache. Run again."
                raise ValueError(msg)
            yield from seeded.values()


class SnapshotWiki(WikiAPI):
    """Serve the updater's title and listing reads entirely from one import."""

    def __init__(
        self, pages: Iterable[Snapshot], *, site: Site = POE2, complete: Iterable[int] = ()
    ) -> None:
        self.site = site
        self.complete = frozenset(complete)
        self.pages = {site.normalize(p.title)[0]: p for p in pages}
        self.timestamp = max((p.server_time for p in self.pages.values()), default="")

    @classmethod
    def open(cls, path: Path, site: Site = POE2) -> "SnapshotWiki":
        """Only an intact live audit proves absence across its captured namespaces."""
        info = snapshot_report(path, site)
        return cls.from_report(read_snapshot(path, site), site, info)

    @classmethod
    def from_report(cls, pages: Iterable[Snapshot], site: Site, info: dict) -> "SnapshotWiki":
        complete = ()
        if info.get("snapshot_sha256") and info.get("source") == "live":
            complete = info.get("complete_namespaces")
            if not isinstance(complete, list) or not all(
                type(ns) is int and ns in site.namespaces for ns in complete
            ):
                msg = "Invalid snapshot namespace coverage."
                raise ValueError(msg)
        wiki = cls(pages, site=site, complete=complete)
        if complete and len(wiki.pages) != info.get("pages"):
            msg = "Incomplete audit snapshot. Capture it again."
            raise ValueError(msg)
        return wiki

    def _request(self, method: str, upload: bytes | None = None, /, **values: str | int) -> dict:
        msg = "A wiki snapshot is read-only"
        raise ValueError(msg)

    def listings(self, kind: str, **values: str | int) -> Iterator[dict]:
        if kind == "allpages":
            ns = values["apnamespace"]
            template = None
        elif kind == "embeddedin":
            ns = values["einamespace"]
            name = re.escape(str(values["eititle"]).removeprefix("Template:"))
            template = re.compile(r"\{\{\s*(?:Template:)?" + name + r"\s*[|}]", re.IGNORECASE)
        else:
            msg = f"Cannot query {kind} in a saved wiki snapshot"
            raise ValueError(msg)
        for page in self.pages.values():
            if (
                not page.missing
                and page.namespace == ns
                and not page.redirect
                and (not template or template.search(page.text))
            ):
                yield {"title": page.title}

    def snapshots(
        self,
        titles: Iterable[str],
        *,
        images: set[tuple[str, str]] | None = None,
        script_errors: set[str] | None = None,
    ) -> dict[str, Snapshot | None]:
        if script_errors is not None:
            msg = "Script error categories require a live wiki lookup"
            raise ValueError(msg)
        if images is not None:
            msg = "Linked images require a live wiki lookup"
            raise ValueError(msg)
        found = {}
        for raw in titles:
            name, ns = self.site.normalize(raw)
            seen = set()
            page = self.pages.get(name)
            while page and page.redirect:
                if page.title in seen or not (target := _REDIRECT.match(page.text)):
                    page = None
                    break
                seen.add(page.title)
                page = self.pages.get(self.site.normalize(target[1])[0])
            if seen and page and page.missing:
                page = None
            if not page and not seen and ns in self.complete:
                page = Snapshot(name, 0, 0, "", self.timestamp, ns)
            found[raw] = page
        return found


class NamespacePreview(SnapshotWiki):
    """Use a freshly indexed game namespace for a preview, not as an edit base."""

    def __init__(self, api: WikiAPI, pages: Iterable[Snapshot], namespace: int) -> None:
        super().__init__(pages, site=api.site)
        self.api = api
        self.namespace = namespace

    def snapshots(
        self,
        titles: Iterable[str],
        *,
        images: set[tuple[str, str]] | None = None,
        script_errors: set[str] | None = None,
    ) -> dict[str, Snapshot | None]:
        if script_errors is not None:
            return self.api.snapshots(titles, images=images, script_errors=script_errors)
        if images is not None:
            return self.api.snapshots(titles, images=images)
        found: dict[str, Snapshot | None] = {}
        direct = []
        for raw in titles:
            name, ns = self.site.normalize(raw)
            page = self.pages.get(name)
            # Leave redirects, unusual title normalization and an empty index
            # to MediaWiki. Simple game IDs map directly to this namespace.
            identifier = raw.partition(":")[2]
            if (
                not self.timestamp
                or ns != self.namespace
                or not re.fullmatch(r"[A-Za-z0-9_~-]{1,255}", identifier)
                or "~~~" in identifier
                or not name.partition(":")[2]
                or (page and page.redirect)
            ):
                direct.append(raw)
            else:
                found[raw] = page or Snapshot(name, 0, 0, "", self.timestamp, ns)
        if direct:
            found.update(self.api.snapshots(direct))
        return found
