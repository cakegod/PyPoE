"""Frame rendered pages and hash them in builder order."""

import hashlib
import struct
from collections.abc import Iterable
from operator import itemgetter
from pathlib import Path
from typing import Protocol

from PyPoE.support.atomic import atomic_output

__all__ = ["PageDigest", "encode_page", "write_page_list"]


def encode_page(title: str, body: bytes) -> bytes:
    """Frame the UTF-8 title and text with little-endian byte lengths.

    Returns:
        The computed value."""
    name = title.encode()
    return struct.pack("<I", len(name)) + name + struct.pack("<I", len(body)) + body


class _Hash(Protocol):
    def update(self, data: bytes, /) -> None: ...
    def hexdigest(self) -> str: ...


class PageDigest:
    """Hash pages in builder order without retaining rendered text."""

    _hash: _Hash
    pages: int
    byte_count: int
    failures: int

    def __init__(self) -> None:
        self._hash = hashlib.sha256()
        self.pages = self.byte_count = self.failures = 0

    @property
    def sha256(self) -> str:
        return self._hash.hexdigest()

    def update(self, frame: bytes) -> None:
        self._hash.update(frame)
        self.pages += 1
        self.byte_count += len(frame)


def write_page_list(directory: Path, rows: Iterable[tuple[str, str]]) -> str | None:
    """Write a title-sorted ``sha256<TAB>title`` list and return its summary.

    Returns:
        The computed value.

    Raises:
        OSError: Raised for invalid or unsupported input."""
    ordered = sorted(rows, key=itemgetter(1))
    if not ordered:
        return None
    text = "".join(f"{digest}\t{title}\n" for digest, title in ordered)
    path = directory / "pages.jsonl"
    with atomic_output(path) as temporary:
        written = temporary.write_text(text, encoding="utf-8")
        if written != len(text):
            msg = "Incomplete page list write"
            raise OSError(msg)
    digest = hashlib.sha256(text.encode()).hexdigest()
    return f"PAGE_LIST {path} SHA256 {digest} PAGES {len(ordered)}"
