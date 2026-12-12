"""Frame rendered pages and hash them in builder order."""

import hashlib
import struct

__all__ = ["PageDigest", "encode_page"]


def encode_page(title: str, body: bytes) -> bytes:
    """Frame the UTF-8 title and text with little-endian byte lengths."""
    name = title.encode()
    return struct.pack("<I", len(name)) + name + struct.pack("<I", len(body)) + body


class PageDigest:
    """Hash pages in builder order without retaining rendered text."""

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
