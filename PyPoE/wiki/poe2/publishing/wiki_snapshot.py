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
from PyPoE.wiki.poe2.publishing.update_api import MAX_TITLES, Snapshot, WikiAPI

# Keep redirects to distinguish missing articles from alternative titles.
NAMESPACES = {
    0: "",
    10: "Template",
    828: "Module",
    10000: "Buff",
    10002: "Passive Skill",
    10004: "Modifier",
    10006: "Monster",
    10008: "Stat",
    10010: "Skill",
    10012: "Area",
    10014: "Guide",
    10016: "Map",
    14: "Category",
    4: "Path of Exile 2 Wiki",
    12: "Help",
    8: "MediaWiki",
    274: "Widget",
    6: "File",
}
_PREFIX = {name.casefold(): ns for ns, name in NAMESPACES.items() if name}
_REDIRECT = re.compile(r"^\s*#redirect\s*:?\s*\[\[\s*([^#|\]]+)", re.I)


def read_snapshot(path: Path) -> Iterator[Snapshot]:
    opener = gzip.open if path.suffix == ".gz" else open
    try:
        with opener(path, "rt", encoding="utf-8") as source:
            for number, line in enumerate(source, 1):
                try:
                    page = Snapshot(**json.loads(line))
                except (TypeError, json.JSONDecodeError) as exc:
                    raise ValueError(f"Invalid wiki snapshot {path} at line {number}.") from exc
                yield page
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


def import_wiki(api: WikiAPI, cache: Path, namespaces: Iterable[int]) -> Iterator[Snapshot]:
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
            for rows, timestamp in _query(
                api, generator="allpages", gapnamespace=ns, gaplimit=500, prop="info"
            ):
                for row in rows:
                    # Immutable data pages are verified separately by the catalog publisher.
                    if "pageid" in row and not row["title"].startswith("Module:PyPoE/data/"):
                        current[row["pageid"]] = row["lastrevid"], row["title"], timestamp
            if not current:
                continue
            existing = {
                id_: (revision, title)
                for id_, revision, title in db.execute(
                    "SELECT id, revision, title FROM wiki WHERE ns=?", (ns,)
                )
            }
            pending = [i for i, state in current.items() if existing.get(i) != state[:2]]
            console(
                f"{NAMESPACES[ns] or 'Articles'} · {len(current):,} indexed · {len(pending):,} to fetch",
            )
            for offset in range(0, len(pending), MAX_TITLES):
                group = pending[offset : offset + MAX_TITLES]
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
                        if page.namespace != ns or page.title != current[page.page_id][1]:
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
            for key, raw in db.execute("SELECT id, data FROM wiki WHERE ns=?", (ns,)):
                if key in current:
                    yield replace(Snapshot(**json.loads(raw)), server_time=current[key][2])


def _title(name: str) -> tuple[str, int]:
    name = " ".join(name.replace("_", " ").strip().lstrip(":").split())
    prefix, sep, rest = name.partition(":")
    ns = _PREFIX.get(prefix.casefold(), 0) if sep else 0
    if ns:
        name = rest.strip()
    name = name[:1].upper() + name[1:]
    return (f"{NAMESPACES[ns]}:{name}" if ns else name), ns


class SnapshotWiki(WikiAPI):
    """Serve the updater's title and listing reads entirely from one import."""

    def __init__(self, pages: Iterable[Snapshot]) -> None:
        self.pages = {p.title: p for p in pages}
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
            name, ns = _title(raw)
            seen = set()
            page = self.pages.get(name)
            while page and page.redirect:
                if page.title in seen or not (target := _REDIRECT.match(page.text)):
                    page = None
                    break
                seen.add(page.title)
                page = self.pages.get(_title(target[1])[0])
            if not page and not seen and name not in self.pages:
                page = Snapshot(name, 0, 0, "", self.timestamp, ns)
            found[raw] = page
        return found
