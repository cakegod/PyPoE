"""Verify an existing PoE2Wiki audit archive and publish pinned native JSONL shards.

Read-only with respect to the audit and wiki. The resulting source specification
describes exact supplied bytes, not a simultaneous, complete or live wiki view.
"""

import argparse
import gzip
import hashlib
import json
import os
import re
import tempfile
from contextlib import contextmanager
from dataclasses import dataclass, field
from pathlib import Path
from typing import BinaryIO, cast, final
lazy from collections.abc import Generator

from pypoe.support.invalid import invalid

SITE = "https://www.poe2wiki.net/api.php"
MAX_TOTAL = 8 * 1024**3
MAX_SHARD = 64 * 1024**2
MAX_PAGE = 4 * 1024**2
MAX_ROWS = 2_000_000
MAX_SHARDS = 4096
MAX_REPORT = 4 * 1024**2
MAX_TITLE = 512
MAX_MODEL = 128
ASCII_SPACE = 32
ASCII_DELETE = 127
DEFAULT_SHARD = 16 * 1024**2
HIDDEN = frozenset(
    {
        "missing",
        "invalid",
        "texthidden",
        "contenthidden",
        "suppressed",
        "titlehidden",
        "revidhidden",
        "actionhidden",
        "loghidden",
    }
)
_STANDARD = (
    "",
    "Talk",
    "User",
    "User talk",
    "Path of Exile 2 Wiki",
    "Path of Exile 2 Wiki talk",
    "File",
    "File talk",
    "MediaWiki",
    "MediaWiki talk",
    "Template",
    "Template talk",
    "Help",
    "Help talk",
    "Category",
    "Category talk",
)
_CUSTOM = ("Buff", "Passive Skill", "Modifier", "Monster", "Stat", "Skill", "Area", "Guide", "Map")
_NAMESPACES = {
    **{name: index for index, name in enumerate(_STANDARD) if name},
    **{name: 10000 + 2 * index for index, name in enumerate(_CUSTOM)},
    "Widget": 274,
    "Module": 828,
    "Module talk": 829,
}
_ALIASES = {
    **{name.lower(): name for name in _NAMESPACES},
    "image": "File",
    "image talk": "File talk",
    "special": "Special",
    "media": "Media",
}


def _unique_pairs(pairs: list[tuple[str, object]]) -> dict[str, object]:
    result: dict[str, object] = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"Duplicate JSON member: {key}")
        result[key] = value
    return result


def _invalid_constant(value: str) -> object:
    raise ValueError(f"Invalid JSON constant: {value}")


def strict_object(raw: bytes) -> dict[str, object]:
    obj = cast(
        "object",
        json.loads(
            raw.decode("utf-8"), object_pairs_hook=_unique_pairs, parse_constant=_invalid_constant
        ),
    )
    if not isinstance(obj, dict):
        invalid("Expected a JSON object")
    return cast("dict[str, object]", obj)


def string_field(row: dict[str, object], key: str) -> str:
    value = row.get(key)
    if not isinstance(value, str):
        invalid(f"Expected string field: {key}")
    _ = value.encode("utf-8")  # Reject escaped lone surrogate values, too.
    return value


def integer_field(row: dict[str, object], key: str) -> int:
    value = row.get(key)
    if type(value) is not int:
        raise ValueError(f"Expected integer field: {key}")
    return value


def sha_pin(value: object) -> str:
    if not isinstance(value, str) or re.fullmatch(r"[0-9a-f]{64}", value) is None:
        raise ValueError("Expected lowercase SHA-256 pin")
    return value


def _ascii_capital(s: str) -> str:
    return s[0].upper() + s[1:] if s and "a" <= s[0] <= "z" else s


def valid_title(title: str, ns: int) -> bool:
    if not title or len(title.encode("utf-8")) > MAX_TITLE or "_" in title:
        return False
    if (
        any(ord(c) < ASCII_SPACE or ord(c) == ASCII_DELETE or c in "#<>[]|{}" for c in title)
        or title != title.strip(" ")
        or "  " in title
    ):
        return False
    prefix, sep, local = title.partition(":")
    known = _ALIASES.get(prefix.strip(" ").lower()) if sep else None
    if known is not None:
        return (
            bool(local)
            and title == f"{known}:{_ascii_capital(local.strip(' '))}"
            and (_NAMESPACES.get(known) == ns)
        )
    return ns == 0 and _ascii_capital(title) == title


def valid_model(model: str) -> bool:
    return (
        bool(model)
        and len(model.encode("utf-8")) <= MAX_MODEL
        and all(ord(c) >= ASCII_SPACE and ord(c) != ASCII_DELETE for c in model)
    )


def _record_page(raw: bytes) -> tuple[str, int, int]:
    row = strict_object(raw)
    if HIDDEN.intersection(row):
        raise ValueError("Hidden or missing capture record")
    title = string_field(row, "title")
    ns = integer_field(row, "namespace")
    ident = integer_field(row, "page_id")
    revision = integer_field(row, "revision")
    model = string_field(row, "model")
    text = string_field(row, "text")
    if not valid_title(title, ns) or not 0 < ident < 2**63 or not 0 < revision < 2**63:
        invalid("Invalid visible page identity or size")
    if (
        len(text.encode("utf-8")) > MAX_PAGE
        or not valid_model(model)
        or not string_field(row, "server_time")
    ):
        raise ValueError("Invalid visible page identity or size")
    return title, ident, revision


@final
class _HashReader:
    """Hash the exact compressed stream read by the single forward decompressor."""

    def __init__(self, source: BinaryIO) -> None:
        self.source = source
        self.digest = hashlib.sha256()
        self.bytes = 0

    def read(self, size: int = -1, /) -> bytes:
        data = self.source.read(size)
        self.bytes += len(data)
        if self.bytes > MAX_TOTAL:
            raise ValueError("Compressed archive exceeds byte limit")
        self.digest.update(data)
        return data


@dataclass(slots=True)
class _Shards:
    stage: Path
    destination: Path
    limit: int
    data: bytearray = field(default_factory=bytearray)
    batches: list[dict[str, object]] = field(default_factory=list)

    def flush(self) -> None:
        if not self.data:
            return
        if len(self.batches) >= MAX_SHARDS:
            raise ValueError("Too many archive shards")
        digest = hashlib.sha256(self.data).hexdigest()
        name = f"{digest}.jsonl"
        with (self.stage / name).open("xb") as out:
            if out.write(self.data) != len(self.data):
                raise OSError("Incomplete shard write")
        self.batches.append(
            {"path": str(self.destination / name), "format": "jsonl", "sha256": digest}
        )
        self.data.clear()

    def append(self, row: bytes) -> None:
        if len(self.data) + len(row) > self.limit:
            self.flush()
        self.data.extend(row)


def _audit_report(audit: Path) -> tuple[bytes, str, int]:
    with (audit / "report.json").open("rb") as f:
        raw = f.read(MAX_REPORT + 1)
    if len(raw) > MAX_REPORT:
        raise ValueError("Audit report exceeds byte limit")
    report = strict_object(raw)
    if report.get("wiki") != SITE:
        raise ValueError("Expected PoE2Wiki audit")
    expected = sha_pin(report.get("snapshot_sha256"))
    pages = integer_field(report, "pages")
    if not 1 <= pages <= MAX_ROWS:
        raise ValueError("Invalid declared page count")
    return raw, expected, pages


def _decode_archive(path: Path, shards: _Shards, pages: int, expected: str) -> tuple[int, int]:
    titles: set[str] = set()
    ids: set[int] = set()
    revisions: set[int] = set()
    count = total = 0
    with path.open("rb") as compressed:
        reader = _HashReader(compressed)
        # GzipFile in read mode only requires the forward read interface.
        with gzip.GzipFile(fileobj=cast("BinaryIO", cast("object", reader)), mode="rb") as archive:
            while row := archive.readline(MAX_SHARD + 1):
                if len(row) > MAX_SHARD or not row.endswith(b"\n"):
                    raise ValueError("Invalid or oversized JSONL row")
                total += len(row)
                count += 1
                if total > MAX_TOTAL or count > pages:
                    raise ValueError("Archive exceeds declared count or byte limit")
                title, ident, revision = _record_page(row)
                if title in titles or ident in ids or revision in revisions:
                    raise ValueError("Repeated page title, ID or revision")
                titles.add(title)
                ids.add(ident)
                revisions.add(revision)
                shards.append(row)
        # gzip consumes all concatenated members and permitted trailing
        # padding; remaining bytes must still be bound to the exact pin.
        if reader.read(1):
            raise ValueError("Unexpected trailing archive bytes")
        if count != pages or reader.digest.hexdigest() != expected:
            raise ValueError("Archive count or compressed SHA-256 mismatch")
    shards.flush()
    return count, total


def write_json(path: Path, value: object) -> None:
    _ = path.write_text(json.dumps(value, indent=2) + "\n", encoding="utf-8")


@contextmanager
def fresh_stage(destination: Path, prefix: str) -> Generator[tuple[Path, Path]]:
    """Publish a private directory only after all of its writers succeed.

    Yields:
        Staging path and absolute publication destination.

    Raises:
        FileExistsError: Destination already exists or appears during staging.
    """
    destination = destination.absolute()
    if os.path.lexists(destination):
        raise FileExistsError(destination)
    temp = tempfile.TemporaryDirectory(prefix=prefix, dir=destination.parent)
    try:
        stage = Path(temp.name)
        yield stage, destination
        if os.path.lexists(destination):
            raise FileExistsError(destination)
        _ = stage.rename(destination)
    finally:
        temp.cleanup()


def prepare_archive(audit: Path, destination: Path, shard_bytes: int = DEFAULT_SHARD) -> Path:
    if not 1 <= shard_bytes <= MAX_SHARD:
        raise ValueError("Invalid shard byte limit")
    report_raw, expected, pages = _audit_report(audit)
    # All work stays private until complete EOF, compressed digest and the
    # declared page count have passed.
    with fresh_stage(destination, ".wiki-archive-") as (stage, published):
        shards = _Shards(stage, published, shard_bytes)
        count, total = _decode_archive(audit / "pages.jsonl.gz", shards, pages, expected)
        spec = {"site": SITE, "batches": shards.batches}
        manifest = {
            "wiki": SITE,
            "audit_sha256": hashlib.sha256(report_raw).hexdigest(),
            "snapshot_sha256": expected,
            "pages": count,
            "decoded_bytes": total,
            "scope": "supplied_visible_revisions_only",
            "complete_namespace_claim": False,
        }
        write_json(stage / "source-spec.json", spec)
        write_json(stage / "archive-binding.json", manifest)
    return published / "source-spec.json"


class _Options(argparse.Namespace):
    audit: Path = Path()
    destination: Path = Path()
    shard_bytes: int = DEFAULT_SHARD


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    _ = parser.add_argument("audit", type=Path)
    _ = parser.add_argument("destination", type=Path)
    _ = parser.add_argument("--shard-bytes", type=int, default=DEFAULT_SHARD)
    args = parser.parse_args(namespace=_Options())
    try:
        path = prepare_archive(args.audit, args.destination, args.shard_bytes)
    except (OSError, EOFError, ValueError, UnicodeError) as exc:
        parser.error(str(exc))
    print(path)


if __name__ == "__main__":
    main()
