import importlib.util
import json
import struct
import subprocess
import sys
from argparse import Namespace

import pytest

from PyPoE.game.formats.dat import DAT_FILE_MAGIC_NUMBER, RelationalReader
from PyPoE.game.schemas import load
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
            "data",
            "schema",
            str(source),
            "--output",
            str(output),
            "--adapt-version",
            "stable",
            "--game",
            str(sequel),
        ],
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0, result.stdout + result.stderr
    module_spec = importlib.util.spec_from_file_location("fixture_spec", output)
    assert module_spec is not None
    assert module_spec.loader is not None
    generated = importlib.util.module_from_spec(module_spec)
    module_spec.loader.exec_module(generated)
    spec = generated.specification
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
    generate(Namespace(source=str(source), output=output, game=1, adapt_version=[]))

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
