"""Hash the rendered text of a full PoE 2 wiki dry run.

The hash covers every page candidate in builder order. For each page, the
stream is:

* a 4-byte unsigned little-endian length of the UTF-8 title
* the UTF-8 title
* a 4-byte unsigned little-endian length of the UTF-8 rendered text
* the UTF-8 rendered text

The SHA-256 digest of that stream is the page hash. It does not cover timing,
memory, console output, or wiki metadata.

The baseline for the live patch 1.0.0.2.5 is 30,968 pages, 23,438,688
bytes and
``9a76ab00e75d005f3da9387584f1834f292017dfde910539edd5e9942faa1c2e``.
The patch CDN keeps only the live build, so a baseline is reproducible only
while its patch is live. See ``docs/history/page-hash-baseline.md``.

Usage (accepts options for ``pypoe export all``)::

    python tools/release/page_hash.py --patch 1.0.0.2.5

The command is always the full ``pypoe export all`` run.
"""

from __future__ import annotations

import hashlib
import struct
import sys
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from pathlib import Path

from PyPoE.cli.frontend import main_cli
from PyPoE.support.atomic import atomic_output
from PyPoE.wiki.poe2.batch import PageDigest, capture_pages, encode_page

CACHE_ROOT = Path(".cache/pypoe2")


@dataclass(frozen=True, slots=True)
class PageHash:
    sha256: str
    byte_count: int
    pages: int


def encode_pages(pages: Iterable[tuple[str, str]]) -> bytes:
    """Encode page title/text pairs with the length-prefixed stream above."""
    return b"".join(encode_page(title, text.encode()) for title, text in pages)


def hash_pages(pages: Iterable[tuple[str, str]]) -> PageHash:
    """Return the SHA-256, byte count and page count for title/text pairs."""
    digest = PageDigest()
    for title, text in pages:
        digest.update(encode_page(title, text.encode()))
    return PageHash(digest.sha256, digest.byte_count, digest.pages)


class PageList(PageDigest):
    """Keep each page's own SHA-256 and title while hashing the stream."""

    def __init__(self) -> None:
        super().__init__()
        self.rows: list[tuple[str, str]] = []

    def update(self, frame: bytes) -> None:
        size = struct.unpack_from("<I", frame)[0]
        title = frame[4 : 4 + size].decode()
        body = frame[4 + size + 4 :]
        self.rows.append((hashlib.sha256(body).hexdigest(), title))
        super().update(frame)


def _patch(args: Sequence[str]) -> str | None:
    for index, value in enumerate(args):
        if value == "--patch" and index + 1 < len(args):
            return args[index + 1]
        if value.startswith("--patch="):
            return value.removeprefix("--patch=")
    return None


def _write_page_list(patch: str | None, pages: PageList) -> None:
    if patch is None:
        return
    directory = CACHE_ROOT / patch
    if not directory.is_dir():
        return
    text = "".join(
        f"{digest}\t{title}\n" for digest, title in sorted(pages.rows, key=lambda row: row[1])
    )
    path = directory / "pages.jsonl"
    with atomic_output(path) as temporary:
        temporary.write_text(text, encoding="utf-8")
    digest = hashlib.sha256(text.encode()).hexdigest()
    print(f"PAGE_LIST {path} SHA256 {digest} PAGES {len(pages.rows)}", flush=True)


def main(argv: Sequence[str] | None = None) -> int:
    """Run one full exporter pass and print PAGE_HASH for its output."""
    args = sys.argv[1:] if argv is None else argv
    pages = PageList()
    with capture_pages(pages) as result:
        rc = main_cli(["export", "all", *args])
    print(
        f"PAGE_HASH {result.sha256} BYTES {result.byte_count} PAGES {result.pages}",
        flush=True,
    )
    _write_page_list(_patch(args), pages)
    return rc


if __name__ == "__main__":
    raise SystemExit(main())
