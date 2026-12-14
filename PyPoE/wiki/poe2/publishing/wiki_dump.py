"""Seed preview-only revisions from a trusted local PoE2Wiki MediaWiki export."""

import bz2
import gzip
import json
import sqlite3
from collections.abc import Iterator
from contextlib import closing
from dataclasses import asdict
from pathlib import Path
from urllib.parse import urlsplit

from defusedxml import ElementTree as ET

from PyPoE.support.progress import report_progress
from PyPoE.wiki.poe2.publishing.update_api import API_URL, Snapshot


def _pages(path: Path) -> Iterator[Snapshot]:
    opener = {".gz": gzip.open, ".bz2": bz2.open}.get(path.suffix, open)
    with opener(path, "rb") as stream:
        events = ET.iterparse(stream, events=("start", "end"), forbid_dtd=True)
        _, root = next(events)
        verified = False
        for event, element in events:
            if event != "end":
                continue
            element.tag = element.tag.rsplit("}", 1)[-1]
            if element.tag == "siteinfo":
                base = element.findtext("base", "")
                if urlsplit(base).hostname != urlsplit(API_URL).hostname:
                    raise ValueError("Expected an English PoE2Wiki XML export.")
                verified = True
            elif element.tag == "page":
                if not verified:
                    raise ValueError("Missing PoE2Wiki site information in XML export.")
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
    """Keep dump text out of audit and publish reads, even after a preview."""
    cache.parent.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(cache)) as db, db:
        db.execute(
            "CREATE TABLE IF NOT EXISTS seed (id INTEGER PRIMARY KEY, revision INTEGER, title TEXT, ns INTEGER, data TEXT)"
        )
        db.execute("DELETE FROM seed")
        count = 0
        try:
            for page in _pages(path):
                db.execute(
                    "INSERT OR REPLACE INTO seed VALUES(?,?,?,?,?)",
                    (
                        page.page_id,
                        page.revision,
                        page.title,
                        page.namespace,
                        json.dumps(asdict(page), ensure_ascii=False),
                    ),
                )
                count += 1
                report_progress("Reading wiki dump", count, unit="pages")
        except (ET.ParseError, EOFError, OSError) as exc:
            raise ValueError(f"Cannot read wiki XML dump: {exc}") from exc
        if not count:
            raise ValueError("No readable pages in this XML dump.")
        return count
