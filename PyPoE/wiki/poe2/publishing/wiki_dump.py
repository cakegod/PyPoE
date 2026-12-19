"""Seed preview-only revisions from a trusted local PoE2Wiki MediaWiki export."""

import bz2
import gzip
import json
import sqlite3
from collections.abc import Iterator, Mapping
from contextlib import closing
from dataclasses import asdict
from pathlib import Path
from typing import Protocol, cast
from urllib.parse import urlsplit

from defusedxml import ElementTree

from PyPoE.support.progress import report_progress
from PyPoE.wiki.api import API_URL, Snapshot


class _Element(Protocol):
    tag: str
    text: str | None
    attrib: Mapping[str, str]

    def findtext(self, path: str, default: str = ...) -> str: ...
    def findall(self, path: str) -> list["_Element"]: ...
    def find(self, path: str) -> "_Element | None": ...
    def clear(self) -> None: ...


def _pages(path: Path) -> Iterator[Snapshot]:
    opener = {".gz": gzip.open, ".bz2": bz2.open}.get(path.suffix, open)
    with opener(path, "rb") as stream:
        events = cast(
            "Iterator[tuple[str, _Element]]",
            ElementTree.iterparse(stream, events=("start", "end"), forbid_dtd=True),
        )
        _, root = next(events)
        verified = False
        for event, element in events:
            if event != "end":
                continue
            element.tag = element.tag.rsplit("}", 1)[-1]
            if element.tag == "siteinfo":
                base = element.findtext("base", "")
                if urlsplit(base).hostname != urlsplit(API_URL).hostname:
                    msg = "Expected an English PoE2Wiki XML export."
                    raise ValueError(msg)
                verified = True
            elif element.tag == "page":
                if not verified:
                    msg = "Missing PoE2Wiki site information in XML export."
                    raise ValueError(msg)
                revisions = element.findall("revision")
                if revisions:
                    revision = max(revisions, key=lambda r: int(r.findtext("id", "0")))
                    text = revision.find("text")
                    if text is not None and "deleted" not in text.attrib and text.text:
                        yield Snapshot(
                            element.findtext("title", ""),
                            int(element.findtext("id", "")),
                            int(revision.findtext("id", "")),
                            text.text,
                            "",
                            int(element.findtext("ns", "")),
                            revision.findtext("model", "wikitext"),
                            element.find("redirect") is not None,
                            revision.findtext("timestamp", ""),
                        )
                root.clear()


def seed_dump(path: Path, cache: Path) -> int:
    """
    Keep dump text out of audit and publish reads, even after a preview.

    Returns:
        The computed value.

    Raises:
        ValueError: If the input is invalid.
    """
    cache.parent.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(cache)) as db, db:
        cursor = db.execute(
            "CREATE TABLE IF NOT EXISTS seed (id INTEGER PRIMARY KEY, revision INTEGER, title TEXT, ns INTEGER, data TEXT)"
        )
        cursor.close()
        cursor = db.execute("DELETE FROM seed")
        cursor.close()
        count = 0
        try:
            for page in _pages(path):
                cursor = db.execute(
                    "INSERT OR REPLACE INTO seed VALUES(?,?,?,?,?)",
                    (
                        page.page_id,
                        page.revision,
                        page.title,
                        page.namespace,
                        json.dumps(asdict(page), ensure_ascii=False),
                    ),
                )
                cursor.close()
                count += 1
                report_progress("Reading wiki dump", count, unit="pages")
        except (ElementTree.ParseError, EOFError, OSError) as exc:
            msg = f"Cannot read wiki XML dump: {exc}"
            raise ValueError(msg) from exc
        if not count:
            msg = "No readable pages in this XML dump."
            raise ValueError(msg)
        return count
