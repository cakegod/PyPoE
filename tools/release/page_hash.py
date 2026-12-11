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
See ``docs/history/page-hash-baseline.md``.

Usage (exporter arguments go before ``all``)::

    python tools/release/page_hash.py --patch 0.5.5.10

The command is always the full ``all --wiki-dry-run`` run.
"""

from __future__ import annotations

import hashlib
import struct
import sys
from collections.abc import Iterable, Sequence, Set
from dataclasses import dataclass

from PyPoE.cli import export
from PyPoE.cli.console import Msg, console
from PyPoE.wiki.poe2 import batch
from PyPoE.wiki.poe2.page import PageResult


@dataclass(frozen=True, slots=True)
class PageHash:
    sha256: str
    bytes: int
    pages: int


def encode_pages(pages: Iterable[tuple[str, str]]) -> bytes:
    """Encode page title/text pairs with the length-prefixed stream above."""
    chunks: list[bytes] = []
    for title, text in pages:
        title_bytes = title.encode("utf-8")
        text_bytes = text.encode("utf-8")
        chunks.append(struct.pack("<I", len(title_bytes)))
        chunks.append(title_bytes)
        chunks.append(struct.pack("<I", len(text_bytes)))
        chunks.append(text_bytes)
    return b"".join(chunks)


def hash_pages(pages: Iterable[tuple[str, str]]) -> PageHash:
    """Return the SHA-256, byte count and page count for title/text pairs."""
    page_list = list(pages)
    stream = encode_pages(page_list)
    return PageHash(hashlib.sha256(stream).hexdigest(), len(stream), len(page_list))


def _hash_render(
    self: batch.AllCommandHandler,
    result: Iterable[PageResult],
    titles: Set[str] | None,
    fail_fast: bool = False,
) -> batch.PageCounts:
    """Replace ``_render_result`` so the rendered text can be hashed."""
    counts = batch.PageCounts()
    for row in result:
        try:
            text = row.render()
        except Exception as exc:
            counts.failures += 1
            console(f"Failed to render a page: {exc}", msg=Msg.error)
            if fail_fast:
                break
            continue
        for candidate in row.candidates:
            pages.append((candidate.title, text))
            counts.pages += 1
            if candidate.blocked:
                counts.blocked += 1
            elif titles is not None:
                if self._title_key(candidate.title) in titles:
                    counts.updated += 1
                else:
                    counts.created += 1
    return counts


pages: list[tuple[str, str]] = []


def main(argv: Sequence[str] | None = None) -> int:
    """Run one full exporter pass and print ``PAGE_HASH`` for its output."""
    batch.AllCommandHandler._render_result = _hash_render
    args = list(sys.argv[1:] if argv is None else argv)
    rc = export.main(["poe2wiki", *args, "all", "--wiki-dry-run"])
    result = hash_pages(pages)
    print(
        f"PAGE_HASH {result.sha256} BYTES {result.bytes} PAGES {result.pages}",
        flush=True,
    )
    return rc


if __name__ == "__main__":
    raise SystemExit(main())
