"""Generate the synthetic DAT and header files for the Goose benchmark.

The standalone Goose harness (see README) uses the untouched
goose/tables/table_json.goose from branch refactor/goose. This script writes:

  data.dat            synthetic fixed-width DAT with the 6-column fixture
  header.json         the encoded header bytes write_json_table expects
  virtual_header.json the encoded virtual header bytes

Usage:
  python bench_goose.py generate <rows> <variant 0..7> <outdir>
"""

from __future__ import annotations

import json
import struct
import sys
from pathlib import Path

_REPO = Path(__file__).resolve().parents[2]
if str(_REPO) not in sys.path:
    sys.path.insert(0, str(_REPO))

from pypoe.game.schemas.fields import Field, TableSpec, VirtualField

WORD = 8


def write_string(tail: bytearray, text: str) -> int:
    offset = 8 + len(tail)
    tail.extend(text.encode("utf-16-le"))
    tail.extend(b"\x00\x00\x00\x00")
    return offset


def build_dat(rows_count: int) -> bytes:
    tail = bytearray()
    rows = bytearray()
    for i in range(rows_count):
        name = f"row-{i}-波🌊"
        name_offset = write_string(tail, name)
        tag_offsets = [
            write_string(tail, "tagA"),
            write_string(tail, f"tag-{i % 7}"),
            write_string(tail, "波"),
        ]
        list_offset = 8 + len(tail)
        for offset in tag_offsets:
            tail.extend(struct.pack("<Q", offset))
        rows.extend(struct.pack("<i", i))
        rows.extend(struct.pack("<Q", name_offset))
        rows.extend(struct.pack("<d", i * 0.25))
        rows.extend(struct.pack("<?", i % 2 == 0))
        rows.extend(struct.pack("<Q", 3))
        rows.extend(struct.pack("<Q", list_offset))
        rows.extend(struct.pack("<I", 4294967290 + (i % 5)))
    return struct.pack("<I", rows_count) + bytes(rows) + b"\xbb" * 8 + bytes(tail)


def field_header(fields, virtuals, variant: int, name: str, record_length: int):
    by_name = variant % 4 >= 2
    ascii_only = variant % 2 == 1
    compact = variant < 4
    header_members = []
    for i, field in enumerate(fields):
        header_members.append({"name": field.name, "rowid": i, **field.as_dict()})
    virtual_members = []
    for i, field in enumerate(virtuals):
        virtual_members.append({"name": field.name, "rowid": i, **field.as_dict()})
    header = (
        {f["name"]: f for f in header_members} if by_name else header_members
    )
    virtual_header = (
        {f["name"]: f for f in virtual_members} if by_name else virtual_members
    )

    def encode(value) -> bytes:
        text = json.dumps(
            value,
            ensure_ascii=ascii_only,
            indent=None if compact else 4,
            separators=(",", ":") if compact else (",", ": "),
        )
        if not compact:
            text = text.replace("\n", "\n        ")
        return text.encode("utf-8")

    return encode(header), encode(virtual_header)


def make_spec():
    fields = [
        Field("int", name="Id"),
        Field("ref|string", name="Name"),
        Field("double", name="Weight"),
        Field("bool", name="Flag"),
        Field("ref|list|ref|string", name="Tags"),
        Field("uint", name="Big"),
    ]
    virtuals = [
        VirtualField("Label", ["Name"], alias=True),
        VirtualField("Pair", ["Id", "Weight"], zip=True),
    ]
    return fields, virtuals


def main() -> int:
    if len(sys.argv) != 5 or sys.argv[1] != "generate":
        print("usage: bench_goose.py generate <rows> <variant> <outdir>")
        return 2
    rows = int(sys.argv[2])
    variant = int(sys.argv[3])
    outdir = Path(sys.argv[4])
    outdir.mkdir(parents=True, exist_ok=True)
    name = f"Rows{rows}.dat"
    fields, virtuals = make_spec()
    TableSpec(fields, virtuals)
    header, virtual_header = field_header(fields, virtuals, variant, name, 42)
    (outdir / "data.dat").write_bytes(build_dat(rows))
    (outdir / "header.json").write_bytes(header)
    (outdir / "virtual_header.json").write_bytes(virtual_header)
    (outdir / "name.txt").write_text(name, encoding="utf-8")
    print(f"rows={rows} variant={variant} outdir={outdir}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
