import json
import os
import py_compile
import runpy
import struct
import subprocess
import sys
from argparse import Namespace
from types import ModuleType

import pytest

from PyPoE.game.formats.dat import DAT_FILE_MAGIC_NUMBER, DatFile, RelationalReader
from PyPoE.game.schemas import load, load_for_poe2_patch
from PyPoE.game.schemas.generator.import_schema import generate


def _column(name, type_, **changes):
    return {
        "name": name,
        "type": type_,
        "interval": False,
        "array": False,
        "references": None,
        "unique": False,
        "file": None,
        "files": [],
        "description": None,
        **changes,
    }


@pytest.mark.parametrize(("sequel", "suffix", "width"), [(1, ".dat", "I"), (2, ".datc64", "Q")])
def test_schema_import_filters_and_generates_working_alias_and_relation(
    tmp_path, sequel, suffix, width
):
    source = tmp_path / "schema.json"
    source.write_text(
        json.dumps(
            {
                "tables": [
                    {
                        "name": "AtlasNode",
                        "validFor": 3,
                        "columns": [
                            _column("Area1", "foreignrow", references={"table": "WorldAreas"}),
                            _column("WeightValue", "i32", interval=True),
                        ],
                    },
                    {"name": "WorldAreas", "validFor": 3, "columns": [_column("Value", "i32")]},
                    {"name": "OnlyOne", "validFor": 1, "columns": [_column("Value", "i32")]},
                    {"name": "OnlyTwo", "validFor": 2, "columns": [_column("Value", "i32")]},
                ]
            }
        )
    )
    output = tmp_path / "generated.py"
    result = subprocess.run(
        [
            sys.executable,
            "-m",
            "PyPoE",
            "schema",
            "generate",
            str(source),
            "--output",
            str(output),
            "--game",
            str(sequel),
        ],
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0, result.stdout + result.stderr
    spec = load(path=output)
    assert spec.sequel == sequel
    assert set(spec) == {
        "AtlasNode.dat",
        "WorldAreas.dat",
        "OnlyTwo.dat" if sequel == 2 else "OnlyOne.dat",
    }

    folder = tmp_path / ("Data/Balance" if sequel == 2 else "Data")
    folder.mkdir(parents=True)
    (folder / f"AtlasNode{suffix}").write_bytes(
        struct.pack(f"<I{width}{width}ii", 1, 0, 0, 2, 8) + DAT_FILE_MAGIC_NUMBER
    )
    (folder / f"WorldAreas{suffix}").write_bytes(struct.pack("<Ii", 1, 42) + DAT_FILE_MAGIC_NUMBER)
    reader = RelationalReader(path_or_file_system=str(tmp_path), specification=spec)
    row = reader["AtlasNode.dat"][0]
    assert row["Area1"]["Value"] == 42
    assert row["WorldAreasKey"] is row["Area1"]
    assert row["WeightMin"] == 2 and row["WeightMax"] == 8


def test_schema_generation_preserves_literals_and_numbers_unnamed_columns_per_table(tmp_path):
    source, output = tmp_path / "schema.json", tmp_path / "schema.py"
    description = 'A "quoted" path\nData\\New'
    columns = [
        _column('Display"Name', "string", description=description),
        _column(None, "i32", interval=True),
        _column(None, "bool"),
        _column(None, "i32"),
        _column(None, "bool"),
    ]
    tables = [{"name": name, "validFor": 3, "columns": columns} for name in ("Z", "A")]
    source.write_text(json.dumps({"tables": tables}), encoding="utf-8")
    generate(Namespace(source=str(source), output=output, game=1))

    spec = load(path=output)
    assert list(spec) == ["A.dat", "Z.dat"]
    for table in spec.values():
        assert list(table.fields) == [
            'Display"Name',
            "Unknown0Min",
            "Unknown0Max",
            "Flag0",
            "Unknown1",
            "Flag1",
        ]
        assert table.fields['Display"Name'].description == description


def test_regenerated_schema_ignores_stale_timestamp_bytecode(tmp_path, exporter_cli):
    source, output = tmp_path / "schema.json", tmp_path / "candidate.py"

    def regenerate(hash_type, offset_type):
        columns = [_column("Hash", hash_type), _column("Offset", offset_type)]
        table = {"name": "Sample", "validFor": 2, "columns": columns}
        source.write_text(json.dumps({"tables": [table]}), encoding="utf-8")
        result = exporter_cli("schema", "generate", source, "--game", "2", "-o", output)
        assert result.returncode == 0, result.stderr

    regenerate("i32", "u32")
    stamp = output.stat()
    # Model two same-size generations in one second, even when Python runs with -B.
    py_compile.compile(
        str(output), doraise=True, invalidation_mode=py_compile.PycInvalidationMode.TIMESTAMP
    )
    output.unlink()  # A fresh export refuses to replace an existing file.
    regenerate("u32", "i32")
    assert output.stat().st_size == stamp.st_size
    os.utime(output, ns=(stamp.st_atime_ns, stamp.st_mtime_ns))

    raw = struct.pack("<IIi", 1, 0xF0000001, -7) + DAT_FILE_MAGIC_NUMBER
    for reload in (False, True):
        table = DatFile("Sample.dat", load(path=output, reload=reload))
        row = table.read(raw, use_dat_value=False, x64=True).table_data[0]
        assert (row["Hash"], row["Offset"]) == (0xF0000001, -7)


def test_schema_reserves_authored_names_without_moving_anonymous_fields(tmp_path, exporter_cli):
    source, output = tmp_path / "schema.json", tmp_path / "candidate.py"
    columns = [
        _column(None, "i32"),
        _column("Unknown0", "u32", unique=True),
        _column(None, "i32", interval=True),
        _column("Unknown2Max", "i32"),
        _column("Flag0", "bool"),
        _column(None, "bool"),
    ]
    tables = [
        {"name": "Sample", "validFor": 1, "columns": [_column("Other", "u32")]},
        {"name": "Sample", "validFor": 2, "columns": columns},
    ]
    source.write_text(json.dumps({"tables": tables}), encoding="utf-8")
    result = exporter_cli("schema", "generate", source, "--game", "2", "-o", output)
    assert result.returncode == 0, result.stderr

    spec = load(path=output)
    assert list(spec["Sample.dat"].columns_unique) == ["Unknown0"]
    raw = (
        struct.pack("<IiIiii??", 1, -3, 0xF0000001, -7, 41, 9, False, True) + DAT_FILE_MAGIC_NUMBER
    )
    table = DatFile("Sample.dat", spec).read(raw, use_dat_value=False, x64=True)
    row = table.table_data[0]
    assert {name: row[name] for name in spec["Sample.dat"].fields} == {
        "Unknown1": -3,
        "Unknown0": 0xF0000001,
        "Unknown3Min": -7,
        "Unknown3Max": 41,
        "Unknown2Max": 9,
        "Flag0": False,
        "Flag1": True,
    }


@pytest.mark.parametrize(
    ("layouts", "reason"),
    [
        (
            [[_column("WeightValue", "i32", interval=True), _column("WeightMin", "i32")]],
            "WeightMin",
        ),
        ([[_column("Id", "i32"), _column("Id", "u32")]], "Id"),
        ([[_column("Old", "i32")], [_column("New", "u32")]], "duplicate table"),
    ],
)
def test_schema_rejects_ambiguous_names_before_output(tmp_path, exporter_cli, layouts, reason):
    source, output = tmp_path / "schema.json", tmp_path / "candidate.py"
    tables = [{"name": "Sample", "validFor": 3, "columns": columns} for columns in layouts]
    source.write_text(json.dumps({"tables": tables}), encoding="utf-8")
    output.write_bytes(b"previous candidate")
    for destination in (output, "-"):
        result = exporter_cli(
            "--quiet", "schema", "generate", source, "--game", "2", "-o", destination
        )
        assert result.returncode == 1
        assert result.stdout == ""
        assert "Sample.dat" in result.stderr and reason in result.stderr
        assert output.read_bytes() == b"previous candidate"


def test_bundled_schemas_share_only_matching_ordered_layouts(tmp_path, monkeypatch):
    from PyPoE.game.schemas.generator.import_schema import bundled_modules

    source = tmp_path / "schema.json"
    tables = [
        {"name": name, "validFor": game, "columns": [_column(key, "i32") for key in keys]}
        for name, game, keys in [("Both", 3, "AB"), ("Local", 1, "AB"), ("Local", 2, "BA")]
    ]
    source.write_text(json.dumps({"tables": tables}), encoding="utf-8")
    modules = bundled_modules(str(source))
    assert "Both.dat" in modules["shared.py"] and "Local.dat" not in modules["shared.py"]
    for name in ("poe1.py", "poe2.py"):
        assert "Local.dat" in modules[name] and "'Both.dat': table(" not in modules[name]
    assert "def for_patch(" in modules["poe2.py"]
    assert "def for_patch(" not in modules["poe1.py"]
    # Replacing almost the entire upstream schema must still recover both builds.
    shared = ModuleType("PyPoE.game.schemas.shared")
    monkeypatch.setitem(sys.modules, shared.__name__, shared)
    for name, source_text in modules.items():
        (tmp_path / name).write_text(source_text, encoding="utf-8")
    vars(shared).update(runpy.run_path(str(tmp_path / "shared.py")))
    candidate = runpy.run_path(str(tmp_path / "poe2.py"))
    assert list(candidate["specification"]) == ["Both.dat", "Local.dat"]
    for patch in (None, (1, 0, 0, 1)):
        expected = load_for_poe2_patch("1.0.0.1" if patch else None)
        actual = candidate["for_patch"](patch)
        assert list(actual) == list(expected)
        assert actual.as_dict() == expected.as_dict()
