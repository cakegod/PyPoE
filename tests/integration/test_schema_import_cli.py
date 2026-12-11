import importlib.util
import json
import struct
import subprocess
import sys

import pytest

from PyPoE.game.formats.dat import DAT_FILE_MAGIC_NUMBER, RelationalReader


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
            "PyPoE.game.schemas.generator.import_schema",
            "--schema-file",
            str(source),
            "--output",
            str(output),
            "--adapt-version",
            "stable",
            "--poe2" if sequel == 2 else "--no-poe2",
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
