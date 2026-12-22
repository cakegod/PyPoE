"""Write resolved, synthetic wiki fixtures as ordinary loose DAT64 clients.

The test helpers use either physical row IDs or inline records for foreign
keys. Assign those records actual ordinals before writing the owning tables.
No renderer or production data reader participates in the encoding.
"""

import struct
from collections import defaultdict
from collections.abc import Mapping
from typing import TYPE_CHECKING, cast, final

from pypoe.game.formats.dat import DAT_FILE_MAGIC_NUMBER, DatRecord
from tests.conftest import write_bytes
from tests.integration import pin_loose_tables

if TYPE_CHECKING:
    from collections.abc import Iterable
    from pathlib import Path

    from pypoe.game.schemas.fields import Specification


type Row = Mapping[str, object] | DatRecord
_FORMATS = {
    "bool": "?",
    "byte": "b",
    "ubyte": "B",
    "short": "h",
    "ushort": "H",
    "int": "i",
    "uint": "I",
    "float": "f",
    "ref|generic": "Q",
    "ref|self": "Q",
    "ref|out": "Q8x",
}
_MISSING = {
    "int": -16843010,
    "uint": 0xFFFFFFFF,
    "ref|generic": 0xFEFEFEFEFEFEFEFE,
    "ref|self": 0xFEFEFEFEFEFEFEFE,
    "ref|out": 0xFEFEFEFEFEFEFEFE,
}


@final
class BinaryClient:
    def __init__(self, schema: Specification, tables: Mapping[str, Iterable[Row]]) -> None:
        self.schema = schema
        self.rows: dict[str, list[Row]] = defaultdict(list)
        self.index: dict[tuple[str, int], int] = {}
        self.work: list[tuple[str, Row]] = []
        for path, rows in tables.items():
            name = path.split(".", 1)[0] + ".dat"
            if name in self.rows:
                continue
            self.rows[name] = list(rows)
            for i, row in enumerate(self.rows[name]):
                self.index[name, id(row)] = i
                self.work.append((name, row))

    def _value(self, kind: str, target: str | None, value: object, tail: bytearray) -> bytes:
        if kind.startswith("ref|list|"):
            items = cast("Iterable[object]", value or ())
            parts = [self._value(kind[9:], target, v, tail) for v in items]
            pointer = struct.pack("<QQ", len(parts), len(tail))
            tail.extend(b"".join(parts))
            return pointer
        if kind == "ref|string":
            pointer = struct.pack("<Q", len(tail))
            tail.extend(str(value or "").encode("utf-16-le") + bytes(4))
            return pointer
        if target and isinstance(value, (Mapping, DatRecord)):
            child = cast("Row", value)
            key = (target, id(child))
            if key not in self.index:
                self.index[key] = len(self.rows[target])
                self.rows[target].append(child)
                self.work.append((target, child))
            value = self.index[key]
        if value is None:
            value = _MISSING.get(kind, 0)
        return struct.pack("<" + _FORMATS[kind], value)

    def write(self, root: Path) -> None:
        data = root / "Data" / "Balance"
        data.mkdir(parents=True, exist_ok=True)
        pin_loose_tables(root)
        records: dict[str, bytearray] = defaultdict(bytearray)
        tails: dict[str, bytearray] = defaultdict(lambda: bytearray(DAT_FILE_MAGIC_NUMBER))
        # Iteration deliberately includes newly discovered children.
        for table, row in self.work:
            for name, field in self.schema[table].fields.items():
                value = row[name] if isinstance(row, DatRecord) else row.get(name)
                records[table].extend(self._value(field.type, field.key, value, tails[table]))
        for name in (
            "GemTags.dat",
            "Stats.dat",
            "Tags.dat",
            "ClientStrings.dat",
            "FlavourText.dat",
            "QuestItems.dat",
        ):
            _ = self.rows.setdefault(name, [])
        for name, rows in self.rows.items():
            write_bytes(
                data / (name + "c64"), struct.pack("<I", len(rows)) + records[name] + tails[name]
            )


def write_client(tables: object, root: Path) -> None:
    schema = cast("Specification", vars(tables)["specification"])
    BinaryClient(schema, cast("Mapping[str,Iterable[Row]]", tables)).write(root)
