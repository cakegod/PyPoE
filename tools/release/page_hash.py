"""Hash rendered PoE 2 pages in builder order for a reproducibility check.

Run with the same client data and export options on both revisions, e.g.
``python tools/release/page_hash.py --patch BUILD``. Only titles and rendered
text contribute to the digest.
"""

from __future__ import annotations

import hashlib
import struct
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING

from typing_extensions import override

from PyPoE.cli.frontend import main_cli
from PyPoE.export.batch import PageDigest, capture_pages, encode_page
from PyPoE.export.page_stream import write_page_list

if TYPE_CHECKING:
    from collections.abc import Iterable, Sequence

CACHE_ROOT = Path(".cache/pypoe2")


@dataclass(frozen=True, slots=True)
class PageHash:
    sha256: str
    byte_count: int
    pages: int


def encode_pages(pages: Iterable[tuple[str, str]]) -> bytes:
    """Encode page title/text pairs with the shared length-prefixed page format.

    Returns:
        The concatenated encoded pages.
    """
    return b"".join(encode_page(title, text.encode()) for title, text in pages)


def hash_pages(pages: Iterable[tuple[str, str]]) -> PageHash:
    """Hash page title/text pairs.

    Returns:
        The digest, byte count and page count.
    """
    digest = PageDigest()
    for title, text in pages:
        digest.update(encode_page(title, text.encode()))
    return PageHash(digest.sha256, digest.byte_count, digest.pages)


class PageList(PageDigest):
    """Keep each page's own SHA-256 and title while hashing the stream."""

    def __init__(self) -> None:
        super().__init__()
        self.rows: list[tuple[str, str]] = []

    @override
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


def main(argv: Sequence[str] | None = None) -> int:
    """Run one full exporter pass and print PAGE_HASH for its output.

    Returns:
        The exporter exit code.
    """
    args = sys.argv[1:] if argv is None else argv
    pages = PageList()
    with capture_pages(pages) as result:
        rc = main_cli(["batch", "export", *args])
    print(
        f"PAGE_HASH {result.sha256} BYTES {result.byte_count} PAGES {result.pages}",
        flush=True,
    )
    patch = _patch(args)
    if rc == 0 and patch is not None:
        directory = CACHE_ROOT / patch
        if directory.is_dir():
            summary = write_page_list(directory, pages.rows)
            if summary:
                print(summary, flush=True)
    return rc


if __name__ == "__main__":
    raise SystemExit(main())
