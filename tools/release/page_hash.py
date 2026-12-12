"""Hash the rendered text of a full PoE 2 wiki dry run.

The hash covers every page candidate in builder order. For each page, the
stream is:

* a 4-byte unsigned little-endian length of the UTF-8 title
* the UTF-8 title
* a 4-byte unsigned little-endian length of the UTF-8 rendered text
* the UTF-8 rendered text

The SHA-256 digest of that stream is the page hash. It does not cover timing,
memory, console output, or wiki metadata.

The baseline for patch 0.5.5.10 is 27,927 pages, 22,484,886 bytes and
``39dfd498744503f8f48ff0f73a30cc69c56569a4128c357768c3bce7c5e30b1c``.
The baseline for patch 1.0.0.1 is 30,876 pages, 24,064,705 bytes and
``cbe4131690140083747e010fd8bb49e7f2a336b8a3eb9fc2f0247015f4e2dc4e``.
See ``docs/history/page-hash-baseline.md``.

Usage (accepts options for ``pypoe export all``)::

    python tools/release/page_hash.py --patch 0.5.5.10

The command is always the full ``pypoe export all`` run.
"""

from __future__ import annotations

import sys
from collections.abc import Iterable, Sequence
from dataclasses import dataclass

from PyPoE.cli.frontend import main_cli
from PyPoE.wiki.poe2.batch import PageDigest, capture_pages, encode_page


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


def main(argv: Sequence[str] | None = None) -> int:
    """Run one full exporter pass and print PAGE_HASH for its output."""
    args = sys.argv[1:] if argv is None else argv
    with capture_pages() as result:
        rc = main_cli(["export", "all", *args])
    print(
        f"PAGE_HASH {result.sha256} BYTES {result.byte_count} PAGES {result.pages}",
        flush=True,
    )
    return rc


if __name__ == "__main__":
    raise SystemExit(main())
