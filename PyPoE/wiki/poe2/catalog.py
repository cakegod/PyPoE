"""Content-addressed, read-only client data for Scribunto.

Each record belongs to a table, never to an article title. A single manifest
selects a release after all referenced data pages have been verified.
"""

import math
import re
from collections.abc import Iterator, Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path

from PyPoE.game.formats.dat import Table
from PyPoE.wiki.poe2.gem_review import content_digest

CATALOG = "Module:PyPoE/catalog"
DATA_ROOT = "Module:PyPoE/data/"
FORMAT = 1
PAGE_BYTES = 192 * 1024
_ESCAPE = {n: f"\\{n:03}" for n in range(32)} | {34: '\\"', 92: "\\\\", 127: "\\127"}


def literal(value: object) -> str:
    """Emit only Lua literals. Escape every string, including keys and line breaks."""
    if value is None:
        return "nil"
    if isinstance(value, str):
        return '"' + value.translate(_ESCAPE) + '"'
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, int):
        # Lua 5.1 numbers are doubles. Preserve large identifiers exactly.
        return str(int(value)) if abs(value) < 2**53 else literal(str(int(value)))
    if isinstance(value, float) and math.isfinite(value):
        return repr(value)
    if isinstance(value, (list, tuple)):
        return "{" + ",".join(map(literal, value)) + "}"
    if isinstance(value, Mapping):
        return "{" + ",".join(f"[{literal(k)}]={literal(v)}" for k, v in value.items()) + "}"
    raise ValueError(f"Unrepresentable field value: {value!r}")


@dataclass(frozen=True, slots=True)
class Dataset:
    name: str
    digest: str
    count: int
    key: str
    build: str


@dataclass(slots=True)
class Catalog:
    directory: Path
    build: str
    page_bytes: int = PAGE_BYTES
    tables: dict[str, Dataset] = field(default_factory=dict)
    shards: dict[str, Path] = field(default_factory=dict)
    failures: set[str] = field(default_factory=set)

    def store(self, body: str) -> str:
        text = "return " + body
        if len(text.encode()) > self.page_bytes:
            raise ValueError("A single row or table directory exceeds the module size budget")
        digest = content_digest(text)
        if digest not in self.shards:
            self.directory.mkdir(exist_ok=True, parents=True)
            path = self.directory / f"{digest}.lua"
            path.write_bytes(text.encode())
            self.shards[digest] = path
        return digest

    def _parts(
        self, entries: Sequence[str], ends: Sequence[str | int]
    ) -> Iterator[tuple[str | int, str]]:
        """Split fixed row ranges so one changed cell cannot move every later shard."""

        def emit(start: int, end: int) -> Iterator[tuple[str | int, str]]:
            body = "{" + ",\n".join(entries[start:end]) + "}"
            if len(body.encode()) + 7 > self.page_bytes and end - start > 1:
                mid = (start + end) // 2
                yield from emit(start, mid)
                yield from emit(mid, end)
            else:
                yield ends[end - 1], self.store(body)

        for start in range(0, len(entries), 2048):
            yield from emit(start, min(start + 2048, len(entries)))

    def add(self, name: str, table: Table) -> Dataset:
        """Publish all physical columns in client order, including zero and false."""
        spec = table.specification
        if table.table_rows and table.cast_size != table.table_record_length:
            raise ValueError(
                f"Row layout mismatch: schema {table.cast_size}, client {table.table_record_length}"
            )
        fields = list(spec.fields)
        key = "Id" if "Id" in fields else next(iter(spec.columns_unique), "")
        directory: dict[str, object] = {
            "fields": fields,
            "types": [f.type for f in spec.fields.values()],
            "key": key,
            "count": table.table_rows,
            "links": {
                k: [f.key.removesuffix(".dat"), f.key_offset, f.key_id or ""]
                for k, f in spec.fields.items()
                if f.key
            },
        }
        rows = []
        ids: dict[str, int] = {}
        col = fields.index(key) if key else None
        for number, row in enumerate(table.table_data, 1):
            values = list(row)
            if len(values) != len(fields):
                raise ValueError(f"Unexpected field count in row {number - 1}")
            rows.append(literal(values))
            if col is not None and isinstance(values[col], (str, int)) and values[col] != "":
                value = str(values[col])
                # Ambiguous identifiers remain queryable by exact, build-scoped row.
                ids[value] = 0 if value in ids else number
        inline = ""
        if sum(map(len, rows)) < self.page_bytes:
            header = literal(directory)[:-1]
            inline = header + ',["rows"]={' + ",\n".join(rows) + '},["ids"]=' + literal(ids) + "}"
        if inline and len(inline.encode()) + 7 <= self.page_bytes:
            digest = self.store(inline)
        else:
            directory["parts"] = list(self._parts(rows, range(1, len(rows) + 1)))
            keys = sorted(ids)
            directory["keyParts"] = list(
                self._parts([f"[{literal(k)}]={ids[k]}" for k in keys], keys)
            )
            digest = self.store(literal(directory))
        dataset = Dataset(name, digest, table.table_rows, key, self.build)
        self.tables[name] = dataset
        return dataset

    def manifest(self, previous: Mapping[str, Dataset] | None = None) -> str:
        # Keep the last readable version of a failed table, labelled with its own build.
        tables = {k: v for k, v in (previous or {}).items() if k in self.failures}
        tables.update(self.tables)
        rows = [f"return {{format={FORMAT},build={literal(self.build)},tables={{"]
        for name, dataset in sorted(tables.items()):
            if not re.fullmatch(r"[a-zA-Z0-9_]+", name):
                raise ValueError(f"Unsupported catalog name {name!r}")
            rows.append(
                f"[{literal(name)}]={literal([dataset.digest, dataset.count, dataset.key, dataset.build])},"
            )
        rows.append("}}")
        body = "\n".join(rows)
        return "-- PyPoE " + content_digest(body) + "\n" + body


_ENTRY = re.compile(r'\["(\w+)"\]=\{"([a-f0-9]{64})",(\d+),"(\w*)","([0-9.]+)"\},')


def read_manifest(text: str) -> dict[str, Dataset]:
    """Accept only our own complete manifest, without executing any wiki code."""
    marker, _, body = text.partition("\n")
    lines = body.splitlines()
    if (
        marker != "-- PyPoE " + content_digest(body)
        or not lines
        or not lines[0].startswith(f"return {{format={FORMAT},")
        or lines[-1] != "}}"
    ):
        raise ValueError("Existing catalog is edited or uses a different reader format")
    result = {}
    for line in lines[1:-1]:
        match = _ENTRY.fullmatch(line)
        if not match:
            raise ValueError("Unrecognized table entry in existing catalog")
        name, digest, count, key, build = match.groups()
        result[name] = Dataset(name, digest, int(count), key, build)
    return result
