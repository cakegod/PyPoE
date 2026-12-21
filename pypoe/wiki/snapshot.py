"""Revision cache and a read-only view over a captured wiki database."""

import gzip
import json
import re
import sqlite3
import zlib
from contextlib import closing
from dataclasses import asdict, dataclass, replace
from typing import TYPE_CHECKING, TypedDict, TypeGuard, Unpack, cast, override
lazy from pathlib import Path

import msgspec

from pypoe.game.source.manifest import sha256
from pypoe.support.diagnostics import console
from pypoe.support.options import validate_options
from pypoe.support.progress import report_progress
from pypoe.wiki.api import PageQuery, Snapshot, WikiAPI, page_queries
from pypoe.wiki.sites import POE2, Site

if TYPE_CHECKING:
    from collections.abc import Iterable, Iterator, Mapping

# Keep redirects to distinguish missing articles from alternative titles.
_REDIRECT = re.compile(r"^\s*#redirect\s*:?\s*\[\[\s*([^#|\]]+)", re.IGNORECASE)


def _is_list(value: object) -> TypeGuard[list[object]]:
    return isinstance(value, list)


def _json_value(raw: str | bytes, error: str) -> dict[str, object]:
    try:
        return msgspec.json.decode(raw, type=dict[str, object])
    except (ValueError, TypeError) as exc:
        raise ValueError(error) from exc


def _object(value: object, error: str) -> dict[str, object]:
    try:
        return msgspec.convert(value, type=dict[str, object])
    except (ValueError, TypeError) as exc:
        raise ValueError(error) from exc


_MISSING = object()


def _text_field(data: dict[str, object], key: str, error: str, default: object = _MISSING) -> str:
    value = data.get(key, default)
    if value is _MISSING or not isinstance(value, str):
        raise ValueError(error)
    return value


def _int_field(data: dict[str, object], key: str, error: str, default: object = _MISSING) -> int:
    value = data.get(key, default)
    if value is _MISSING or type(value) is not int:
        raise ValueError(error)
    return value


def _bool_field(data: dict[str, object], key: str, error: str, *, default: bool = False) -> bool:
    value = data.get(key, default)
    if type(value) is not bool:
        raise ValueError(error)
    return value


def _snapshot(value: object, error: str) -> Snapshot:
    data = _object(value, error)
    title = _text_field(data, "title", error)
    page_id = _int_field(data, "page_id", error)
    revision = _int_field(data, "revision", error)
    text = _text_field(data, "text", error)
    server_time = _text_field(data, "server_time", error)
    namespace = _int_field(data, "namespace", error, 0)
    model = _text_field(data, "model", error, "wikitext")
    redirect = _bool_field(data, "redirect", error, default=False)
    modified = _text_field(data, "modified", error, "")
    return Snapshot(
        title, page_id, revision, text, server_time, namespace, model, redirect, modified
    )


def snapshot_report(path: Path, site: Site) -> dict[str, object]:
    report = path.with_name("report.json")
    if path.name != "pages.jsonl.gz" or not report.is_file():
        return {}
    info = _json_value(report.read_bytes(), f"Expected a snapshot from {site.domain}.")
    if info.get("wiki") != site.api:
        raise ValueError(f"Expected a snapshot from {site.domain}.")
    snapshot_sha = info.get("snapshot_sha256")
    if bool(snapshot_sha) and snapshot_sha != sha256(path):
        raise ValueError("Snapshot changed since the audit. Capture it again.")
    return info


def _validate_page_identity(
    page: Snapshot, title: str, site: Site, path: Path, number: int
) -> None:
    if not bool(title) or page.page_id < 0 or page.revision < 0:
        raise ValueError(f"Invalid page identity in {path} at line {number}.")
    if bool(page.page_id) != bool(page.revision):
        raise ValueError(f"Invalid page identity in {path} at line {number}.")
    if page.missing and (bool(page.text) or page.redirect):
        raise ValueError(f"Invalid page identity in {path} at line {number}.")
    if site.normalize(title)[1] != page.namespace:
        raise ValueError(f"Invalid page identity in {path} at line {number}.")
    if not bool(page.model):
        raise ValueError(f"Invalid page identity in {path} at line {number}.")


def _read_snapshot_lines(
    source: Iterator[str],
    path: Path,
    site: Site,
    titles: set[str],
    page_ids: set[int],
) -> Iterator[Snapshot]:
    for number, line in enumerate(source, 1):
        error = f"Invalid wiki snapshot {path} at line {number}."
        try:
            page = _snapshot(_json_value(line, error), error)
        except (TypeError, ValueError, json.JSONDecodeError) as exc:
            raise ValueError(error) from exc
        title = site.normalize(page.title)[0]
        _validate_page_identity(page, title, site, path, number)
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


def read_snapshot(path: Path, site: Site = POE2) -> Iterator[Snapshot]:
    # A saved capture describes one revision per page, not a revision history.
    titles: set[str] = set()
    page_ids: set[int] = set()
    opener = gzip.open if path.suffix == ".gz" else open
    try:
        with opener(path, "rt", encoding="utf-8") as source:
            yield from _read_snapshot_lines(source, path, site, titles, page_ids)
    except (gzip.BadGzipFile, EOFError, zlib.error, UnicodeDecodeError) as exc:
        raise ValueError(f"Damaged wiki snapshot {path}. Retry with a complete copy.") from exc
    if not bool(titles):
        raise ValueError(f"Empty wiki snapshot {path}. Retry with a complete copy.")


def _cached_page(
    raw: str, key: int, state: tuple[int, str, str], ns: int, *, items_only: bool
) -> Snapshot:
    revision, title, timestamp = state
    error = f"Unreadable wiki cache for {title!r}. Use a fresh cache."
    try:
        page = _snapshot(_json_value(raw, error), error)
    except (ValueError, TypeError) as exc:
        raise ValueError(error) from exc
    if page.title != title or page.page_id != key:
        raise ValueError(f"Wiki cache mismatch for {title!r}. Use a fresh cache.")
    if page.revision != revision or page.namespace != ns:
        raise ValueError(f"Wiki cache mismatch for {title!r}. Use a fresh cache.")
    if items_only and (page.redirect or page.model != "wikitext"):
        raise ValueError(f"Wiki cache mismatch for {title!r}. Use a fresh cache.")
    return replace(page, server_time=timestamp)


def _index_queries(
    api: WikiAPI, ns: int, listing: Mapping[str, str | int], *, preview: bool
) -> Iterator[tuple[PageQuery, str]]:
    # Only complete game namespaces are eligible. Item transclusion membership
    # can change without an edit to the article itself.
    cache = api.preview_cache if preview and ns in {10002, 10004, 10012} else None
    if bool(bool(cache) and (cached := cache.load(api, ns))):
        cached_rows, timestamp = cached
        if _is_list(cached_rows):
            entries = [_object(row, "Invalid wiki page index. Run again.") for row in cached_rows]
            yield {"pages": entries}, timestamp
            return
    rows: list[dict[str, object]] = []
    start = None
    for query, timestamp in page_queries(api, prop="info", **listing):
        yield query, timestamp
        if bool(cache):
            start = start or timestamp
            rows.extend(
                {
                    "pageid": row.get("pageid"),
                    "title": row.get("title"),
                    "lastrevid": row.get("lastrevid"),
                    "ns": row.get("ns"),
                }
                for row in query.get("pages", ())
            )
    if bool(cache) and bool(start) and len(rows) > api.list_limit:
        cache.store(ns, start, rows)


class _ImportOptions(TypedDict, total=False):
    items_only: bool
    exclude: set[int] | None
    stats: dict[str, int] | None
    preview: bool


@dataclass(frozen=True, slots=True)
class _ImportSettings:
    items_only: bool = False
    exclude: set[int] | None = None
    stats: dict[str, int] | None = None
    preview: bool = False


def _import_settings(options: _ImportOptions) -> _ImportSettings:
    validate_options("import_wiki", options, _ImportOptions)
    return _ImportSettings(
        items_only=options.get("items_only", False),
        exclude=options.get("exclude"),
        stats=options.get("stats"),
        preview=options.get("preview", False),
    )


def _index_entry(row: dict[str, object], ns: int, *, items_only: bool) -> tuple[int, str, int]:
    key = row.get("pageid")
    revision = row.get("lastrevid")
    title = row.get("title")
    if type(key) is not int or key <= 0:
        raise ValueError("Incomplete wiki page index. Run again.")
    if type(revision) is not int or revision <= 0:
        raise ValueError("Incomplete wiki page index. Run again.")
    if not isinstance(title, str) or not bool(title.strip()):
        raise ValueError("Incomplete wiki page index. Run again.")
    if type(row.get("ns")) is not int or row["ns"] != ns:
        raise ValueError("Incomplete wiki page index. Run again.")
    if bool(
        bool(row.get("missing")) or bool(row.get("invalid")) or (items_only and row.get("redirect"))
    ):
        raise ValueError("Incomplete wiki page index. Run again.")
    return key, title, revision


class _WikiImporter:
    api: WikiAPI
    db: sqlite3.Connection
    site: Site
    settings: _ImportSettings

    def __init__(
        self, api: WikiAPI, db: sqlite3.Connection, site: Site, settings: _ImportSettings
    ) -> None:
        self.api = api
        self.db = db
        self.site = site
        self.settings = settings

    def _label(self, ns: int) -> str:
        if self.settings.items_only:
            return "Item pages"
        return self.site.namespaces[ns] or "Articles"

    def _listing(self, ns: int) -> dict[str, str | int]:
        if self.settings.items_only:
            return {
                "generator": "embeddedin",
                "geititle": "Template:Item",
                "geinamespace": ns,
                "geifilterredir": "nonredirects",
                "geilimit": self.api.list_limit,
            }
        return {"generator": "allpages", "gapnamespace": ns, "gaplimit": self.api.list_limit}

    def _index(self, ns: int) -> dict[int, tuple[int, str, str]]:
        current: dict[int, tuple[int, str, str]] = {}
        titles: dict[str, int] = {}
        label = self._label(ns)
        exclude = self.settings.exclude
        for query, timestamp in _index_queries(
            self.api, ns, self._listing(ns), preview=self.settings.preview
        ):
            for row in query.get("pages", ()):
                key, title, revision = _index_entry(row, ns, items_only=self.settings.items_only)
                if key in current or titles.setdefault(self.site.normalize(title)[0], key) != key:
                    raise ValueError(f"Duplicate wiki page in index: {title!r}. Run again.")
                if bool(exclude) and key in exclude:
                    continue
                if title.startswith("Module:PyPoE/data/"):
                    continue
                current[key] = revision, title, timestamp
            report_progress("Indexing " + label, len(current), unit="pages")
        if self.settings.items_only and not bool(titles):
            raise ValueError("Empty wiki item index. Run again.")
        return current

    def _pending(self, ns: int, current: dict[int, tuple[int, str, str]]) -> list[int]:
        rows = cast(
            "Iterable[tuple[int, int, str]]",
            self.db.execute("SELECT id, revision, title FROM wiki WHERE ns=?", (ns,)),
        )
        cached = {key for key, rev, title in rows if current.get(key, ())[:2] == (rev, title)}
        return [key for key in current if key not in cached]

    def _seed(
        self, ns: int, current: dict[int, tuple[int, str, str]], pending: list[int]
    ) -> tuple[list[int], dict[int, Snapshot]]:
        seeded: dict[int, Snapshot] = {}
        has_seed = cast(
            "object | None",
            self.db.execute(
                "SELECT 1 FROM sqlite_master WHERE type='table' AND name='seed'"
            ).fetchone(),
        )
        if not (bool(self.settings.preview and bool(pending) and has_seed)):
            return pending, seeded
        for key in pending:
            revision, title, _ = current[key]
            result = cast(
                "tuple[str] | None",
                self.db.execute(
                    "SELECT data FROM seed WHERE id=? AND revision=? AND title=? AND ns=?",
                    (key, revision, title, ns),
                ).fetchone(),
            )
            if bool(result):
                seeded[key] = _cached_page(
                    result[0], key, current[key], ns, items_only=self.settings.items_only
                )
        pending = [key for key in pending if key not in seeded]
        return pending, seeded

    def _fetched_page(
        self,
        row: dict[str, object],
        ns: int,
        current: dict[int, tuple[int, str, str]],
        seen: dict[int, Snapshot],
        timestamp: str,
    ) -> None:
        key = cast("int", row.get("pageid"))
        revision, title, _ = current[key]
        if row.get("ns") != ns or row.get("title") != title:
            raise ValueError(f"{title} changed during the import. Run again.")
        if row.get("lastrevid", revision) != revision:
            raise ValueError(f"{title} changed during the import. Run again.")
        if bool(self.settings.items_only and row.get("redirect")):
            raise ValueError(f"{title} changed during the import. Run again.")
        if not bool(row.get("revisions")):
            return
        page = Snapshot.from_page(row, timestamp)
        if page.revision != revision or not seen.setdefault(key, page).same_revision(page):
            raise ValueError(f"{title} changed during the import. Run again.")

    def _fetch(
        self,
        ns: int,
        label: str,
        current: dict[int, tuple[int, str, str]],
        pending: list[int],
    ) -> str:
        detail = f"{len(current):,} candidates · {len(current) - len(pending):,} cached"
        for offset in range(0, len(pending), self.api.title_limit):
            report_progress("Fetching " + label, offset, len(pending), "pages", detail=detail)
            group = pending[offset : offset + self.api.title_limit]
            seen: dict[int, Snapshot] = {}
            for query, timestamp in page_queries(
                self.api,
                pageids="|".join(map(str, group)),
                prop="info|revisions",
                rvprop="ids|content|contentmodel|timestamp",
                rvslots="main",
            ):
                for row in query.get("pages", ()):
                    key = row.get("pageid")
                    if bool(type(key) is not int or key not in group or row.get("missing")):
                        raise ValueError("Unexpected page in wiki import. Run again.")
                    self._fetched_page(row, ns, current, seen, timestamp)
            if bool(missing := set(group) - seen.keys()):
                raise ValueError(
                    f"Incomplete wiki import for page IDs {sorted(missing)}. Run again."
                )
            with self.db:
                self.db.executemany(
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
                ).close()
        return detail

    def run_namespace(self, ns: int) -> Iterator[Snapshot]:
        current = self._index(ns)
        if not bool(current):
            if self.settings.stats is not None:
                self.settings.stats.update(candidates=0, cached=0, downloads=0)
            return
        label = self._label(ns)
        pending, seeded = self._seed(ns, current, self._pending(ns, current))
        if self.settings.stats is not None:
            self.settings.stats.update(
                candidates=len(current),
                cached=len(current) - len(pending),
                downloads=len(pending),
            )
        console(f"{label} · {len(current):,} indexed · {len(pending):,} to fetch")
        detail = self._fetch(ns, label, current, pending)
        report_progress("Cached " + label, len(current), len(current), "pages", detail=detail)
        cached_rows = cast(
            "Iterable[tuple[int, str]]",
            self.db.execute("SELECT id, data FROM wiki WHERE ns=?", (ns,)),
        )
        for key, raw in cached_rows:
            if key in current and key not in seeded:
                yield _cached_page(
                    raw, key, current.pop(key), ns, items_only=self.settings.items_only
                )
        if current.keys() != seeded.keys():
            raise ValueError("Incomplete wiki cache. Run again.")
        yield from seeded.values()


def _import_wiki(
    api: WikiAPI,
    cache: Path,
    namespaces: Iterable[int],
    settings: _ImportSettings,
) -> Iterator[Snapshot]:
    site = api.site
    cache = site.cache_path(cache)
    cache.parent.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(cache)) as db:
        db.execute("""CREATE TABLE IF NOT EXISTS wiki (
            id INTEGER PRIMARY KEY, revision INTEGER, title TEXT, ns INTEGER, data TEXT
        )""").close()
        importer = _WikiImporter(api, db, site, settings)
        for ns in namespaces:
            yield from importer.run_namespace(ns)


def import_wiki(
    api: WikiAPI,
    cache: Path,
    namespaces: Iterable[int],
    **options: Unpack[_ImportOptions],
) -> Iterator[Snapshot]:
    """Refresh the page index and transfer only new or changed revisions.

    Checkpoint every batch. Yield only pages still in the index, including moves.
    A cache hit needs a fresh starttimestamp for edit conflict detection.

    Yields:
        The generated values."""
    yield from _import_wiki(api, cache, namespaces, _import_settings(options))


class SnapshotWiki(WikiAPI):
    """Serve the updater's title and listing reads entirely from one import."""

    site: Site
    complete: frozenset[int]
    pages: dict[str, Snapshot]
    timestamp: str

    def __init__(
        self, pages: Iterable[Snapshot], *, site: Site = POE2, complete: Iterable[int] = ()
    ) -> None:
        object.__init__(self)
        self.site = site
        self.complete = frozenset(complete)
        self.pages = {site.normalize(p.title)[0]: p for p in pages}
        self.timestamp = max((p.server_time for p in self.pages.values()), default="")

    @classmethod
    def open(cls, path: Path, site: Site = POE2) -> SnapshotWiki:
        """Only an intact live audit proves absence across its captured namespaces.

        Returns:
            The computed value."""
        info = snapshot_report(path, site)
        return cls.from_report(read_snapshot(path, site), site, info)

    @classmethod
    def from_report(
        cls, pages: Iterable[Snapshot], site: Site, info: Mapping[str, object]
    ) -> SnapshotWiki:
        complete: list[int] = []
        if bool(info.get("snapshot_sha256")) and info.get("source") == "live":
            raw_complete = info.get("complete_namespaces")
            if _is_list(raw_complete) and all(
                type(ns) is int and ns in site.namespaces for ns in raw_complete
            ):
                complete = [ns for ns in raw_complete if type(ns) is int]
            else:
                msg = "Invalid snapshot namespace coverage."
                raise ValueError(msg)
        wiki = cls(pages, site=site, complete=complete)
        if bool(complete) and len(wiki.pages) != info.get("pages"):
            msg = "Incomplete audit snapshot. Capture it again."
            raise ValueError(msg)
        return wiki

    @override
    def _request(
        self, method: str, upload: bytes | None = None, /, **values: str | int
    ) -> dict[str, object]:
        del method, upload, values
        raise ValueError("A wiki snapshot is read-only")

    @override
    def listings(self, kind: str, **values: str | int) -> Iterator[dict[str, object]]:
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
            if bool(
                not page.missing
                and page.namespace == ns
                and not page.redirect
                and (not bool(template) or template.search(page.text))
            ):
                yield {"title": page.title}

    @override
    def snapshots(
        self,
        titles: Iterable[str],
        *,
        images: set[tuple[str, str]] | None = None,
        script_errors: set[str] | None = None,
    ) -> dict[str, Snapshot | None]:
        if script_errors is not None:
            raise ValueError("Script error categories require a live wiki lookup")
        if images is not None:
            raise ValueError("Linked images require a live wiki lookup")
        found: dict[str, Snapshot | None] = {}
        for raw in titles:
            name, ns = self.site.normalize(raw)
            seen: set[str] = set()
            page = self.pages.get(name)
            while bool(page) and page.redirect:
                if page.title in seen or not (bool(target := _REDIRECT.match(page.text))):
                    page = None
                    break
                seen.add(page.title)
                page = self.pages.get(self.site.normalize(target[1])[0])
            if bool(seen) and bool(page) and page.missing:
                page = None
            if not bool(page) and not bool(seen) and ns in self.complete:
                page = Snapshot(name, 0, 0, "", self.timestamp, ns)
            found[raw] = page
        return found


class NamespacePreview(SnapshotWiki):
    """Use a freshly indexed game namespace for a preview, not as an edit base."""

    api: WikiAPI
    namespace: int

    def __init__(self, api: WikiAPI, pages: Iterable[Snapshot], namespace: int) -> None:
        super().__init__(pages, site=api.site)
        self.api = api
        self.namespace = namespace

    @override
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
        direct: list[str] = []
        for raw in titles:
            name, ns = self.site.normalize(raw)
            page = self.pages.get(name)
            # Leave redirects, unusual title normalization and an empty index
            # to MediaWiki. Simple game IDs map directly to this namespace.
            if self._needs_direct_lookup(raw, name, ns, page):
                direct.append(raw)
            else:
                found[raw] = page or Snapshot(name, 0, 0, "", self.timestamp, ns)
        if bool(direct):
            found.update(self.api.snapshots(direct))
        return found

    def _needs_direct_lookup(self, raw: str, name: str, ns: int, page: Snapshot | None) -> bool:
        identifier = raw.partition(":")[2]
        if not bool(self.timestamp) or ns != self.namespace:
            return True
        if not bool(re.fullmatch(r"[A-Za-z0-9_~-]{1,255}", identifier)):
            return True
        if "~~~" in identifier or not bool(name.partition(":")[2]):
            return True
        return bool(page and page.redirect)
