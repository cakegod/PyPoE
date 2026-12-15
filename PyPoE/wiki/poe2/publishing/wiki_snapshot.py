"""Revision cache and a read-only view over a captured PoE2Wiki database."""

import gzip
import json
import re
import sqlite3
import zlib
from collections.abc import Iterable, Iterator
from contextlib import closing
from dataclasses import asdict, replace
from pathlib import Path

from PyPoE.support.diagnostics import console
from PyPoE.support.progress import report_progress
from PyPoE.wiki.poe2.publishing.update_api import Snapshot, WikiAPI
from PyPoE.wiki.poe2.titles import NAMESPACES, normalize_title

# Keep redirects to distinguish missing articles from alternative titles.
_REDIRECT = re.compile(r"^\s*#redirect\s*:?\s*\[\[\s*([^#|\]]+)", re.I)


def read_snapshot(path: Path) -> Iterator[Snapshot]:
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
                    raise ValueError(f"Invalid wiki snapshot {path} at line {number}.") from exc
                title = normalize_title(page.title)[0] if isinstance(page.title, str) else ""
                if not title or type(page.page_id) is not int or page.page_id < 0:
                    raise ValueError(f"Invalid page identity in {path} at line {number}.")
                if title in titles or page.page_id in page_ids:
                    raise ValueError(
                        f"Duplicate page title or ID ({title!r}, {page.page_id}) in {path} "
                        f"at line {number}. Use a single wiki snapshot."
                    )
                titles.add(title)
                if not page.missing:
                    page_ids.add(page.page_id)
                yield page
        if not titles:
            raise ValueError(f"Empty wiki snapshot {path}. Retry with a complete copy.")
    except (gzip.BadGzipFile, EOFError, zlib.error, UnicodeDecodeError) as exc:
        raise ValueError(f"Damaged wiki snapshot {path}. Retry with a complete copy.") from exc


def _query(api: WikiAPI, **values: str | int) -> Iterator[tuple[list[dict], str]]:
    more = {}
    while True:
        response = api._request("GET", action="query", curtimestamp=1, **values, **more)
        yield response.get("query", {}).get("pages", []), response["curtimestamp"]
        more = response.get("continue", {})
        if not more:
            return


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
    cache.parent.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(cache)) as db:
        db.execute("""CREATE TABLE IF NOT EXISTS wiki (
            id INTEGER PRIMARY KEY, revision INTEGER, title TEXT, ns INTEGER, data TEXT
        )""")
        for ns in namespaces:
            current = {}
            label = "Item pages" if items_only else NAMESPACES[ns] or "Articles"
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
            for rows, timestamp in _query(api, prop="info", **listing):
                for row in rows:
                    if exclude and row.get("pageid") in exclude:
                        continue
                    # Immutable data pages are verified separately by the catalog publisher.
                    if "pageid" in row and not row["title"].startswith("Module:PyPoE/data/"):
                        current[row["pageid"]] = row["lastrevid"], row["title"], timestamp
                report_progress("Indexing " + label, len(current), unit="pages")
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
                    revision, title, timestamp = current[key]
                    result = db.execute(
                        "SELECT data FROM seed WHERE id=? AND revision=? AND title=? AND ns=?",
                        (key, revision, title, ns),
                    ).fetchone()
                    if result:
                        page = Snapshot(**json.loads(result[0]))
                        if not (items_only and page.redirect):
                            seeded[key] = replace(page, server_time=timestamp)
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
                seen = set()
                for rows, timestamp in _query(
                    api,
                    pageids="|".join(map(str, group)),
                    prop="info|revisions",
                    rvprop="ids|content|contentmodel|timestamp",
                    rvslots="main",
                ):
                    for row in rows:
                        if not row.get("revisions"):
                            continue
                        page = Snapshot.from_page(row, timestamp)
                        seen.add(page.page_id)
                        if (
                            page.namespace != ns
                            or page.title != current[page.page_id][1]
                            or (items_only and page.redirect)
                        ):
                            raise ValueError(f"{page.title} moved during the import. Run again.")
                        db.execute(
                            "INSERT OR REPLACE INTO wiki VALUES(?,?,?,?,?)",
                            (
                                page.page_id,
                                page.revision,
                                page.title,
                                ns,
                                json.dumps(asdict(page), ensure_ascii=False),
                            ),
                        )
                    db.commit()
                if set(group) != seen:
                    raise ValueError(
                        f"Incomplete wiki import for page IDs {sorted(set(group) - seen)}. Run again."
                    )
            report_progress("Cached " + label, len(current), len(current), "pages", detail=detail)
            for key, raw in db.execute("SELECT id, data FROM wiki WHERE ns=?", (ns,)):
                if key in current and key not in seeded:
                    yield replace(Snapshot(**json.loads(raw)), server_time=current[key][2])
            yield from seeded.values()


class SnapshotWiki(WikiAPI):
    """Serve the updater's title and listing reads entirely from one import."""

    def __init__(self, pages: Iterable[Snapshot]) -> None:
        self.pages = {normalize_title(p.title)[0]: p for p in pages}
        self.timestamp = max((p.server_time for p in self.pages.values()), default="")

    def _request(self, method: str, **values: str | int) -> dict:
        raise ValueError("A wiki snapshot is read-only")

    def listings(self, kind: str, **values: str | int) -> Iterator[dict]:
        if kind == "allpages":
            ns = values["apnamespace"]
            template = None
        elif kind == "embeddedin":
            ns = values["einamespace"]
            name = re.escape(str(values["eititle"]).removeprefix("Template:"))
            template = re.compile(r"\{\{\s*(?:Template:)?" + name + r"\s*[|}]", re.I)
        else:
            raise ValueError(f"Cannot query {kind} in a saved wiki snapshot")
        for page in self.pages.values():
            if (
                page.namespace == ns
                and not page.redirect
                and (not template or template.search(page.text))
            ):
                yield {"title": page.title}

    def snapshots(self, titles: Iterable[str]) -> dict[str, Snapshot | None]:
        found = {}
        for raw in titles:
            name, ns = normalize_title(raw)
            seen = set()
            page = self.pages.get(name)
            while page and page.redirect:
                if page.title in seen or not (target := _REDIRECT.match(page.text)):
                    page = None
                    break
                seen.add(page.title)
                page = self.pages.get(normalize_title(target[1])[0])
            if not page and not seen and name not in self.pages:
                page = Snapshot(name, 0, 0, "", self.timestamp, ns)
            found[raw] = page
        return found
