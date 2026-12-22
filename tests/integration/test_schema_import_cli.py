import json
import os
import py_compile
import runpy
import struct
import sys
from argparse import Namespace
from types import ModuleType
from typing import TYPE_CHECKING, cast

import pytest

from pypoe.game.formats.dat import DAT_FILE_MAGIC_NUMBER, DatFile, DatRecord, RelationalReader
from pypoe.game.schemas import load, load_for_poe2_patch
from pypoe.game.schemas.generator.import_schema import generate
from tests.conftest import write_bytes, write_text
lazy from tests._native import Native

from ._typing import ExporterCli, attr

if TYPE_CHECKING:
    from collections.abc import Callable
    from pathlib import Path

    from pypoe.game.schemas.fields import Specification

_POE2_SEQUEL = 2
_EXPECTED_AREA_VALUE = 42
_EXPECTED_WEIGHT_MIN = 2
_EXPECTED_WEIGHT_MAX = 8
_FALSE = False
_TRUE = True


def _column(name: str | None, type_: str, **changes: object) -> dict[str, object]:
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
@pytest.mark.shared_cli
def test_schema_import_filters_and_generates_working_alias_and_relation(
    exporter_cli: ExporterCli, tmp_path: Path, sequel: int, suffix: str, width: str
) -> None:
    source = tmp_path / "schema.json"
    write_text(
        source,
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
        ),
    )
    output = tmp_path / "generated.py"
    result = exporter_cli("schema", "generate", source, "--output", output, "--game", sequel)
    assert result.returncode == 0, result.stdout + result.stderr
    spec = load(path=output)
    assert spec.sequel == sequel
    assert set(spec) == {
        "AtlasNode.dat",
        "WorldAreas.dat",
        "OnlyTwo.dat" if sequel == _POE2_SEQUEL else "OnlyOne.dat",
    }

    folder = tmp_path / ("Data/Balance" if sequel == _POE2_SEQUEL else "Data")
    folder.mkdir(parents=True)
    write_bytes(
        folder / f"AtlasNode{suffix}",
        struct.pack(f"<I{width}{width}ii", 1, 0, 0, 2, 8) + DAT_FILE_MAGIC_NUMBER,
    )
    write_bytes(folder / f"WorldAreas{suffix}", struct.pack("<Ii", 1, 42) + DAT_FILE_MAGIC_NUMBER)
    reader = RelationalReader(path_or_file_system=str(tmp_path), specification=spec)
    row = reader["AtlasNode.dat"][0]
    area = row["Area1"]
    assert isinstance(area, DatRecord)
    assert area["Value"] == _EXPECTED_AREA_VALUE
    assert row["WorldAreasKey"] is area
    assert row["WeightMin"] == _EXPECTED_WEIGHT_MIN
    assert row["WeightMax"] == _EXPECTED_WEIGHT_MAX


@pytest.mark.shared_cli
def test_schema_generation_preserves_literals_and_numbers_unnamed_columns_per_table(
    tmp_path: Path,
    exporter_cli: ExporterCli,
) -> None:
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
    write_text(source, json.dumps({"tables": tables}), encoding="utf-8")
    result = exporter_cli("schema", "generate", source, "--game", 1, "-o", output)
    assert result.returncode == 0, result.stderr
    again = tmp_path / "second.py"
    result = exporter_cli("schema", "generate", source, "--game", 1, "-o", again)
    assert result.returncode == 0, result.stderr
    assert output.read_bytes() == again.read_bytes()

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


@pytest.mark.shared_cli
def test_regenerated_schema_ignores_stale_timestamp_bytecode(
    tmp_path: Path, exporter_cli: ExporterCli
) -> None:
    source, output = tmp_path / "schema.json", tmp_path / "candidate.py"

    def regenerate(hash_type: str, offset_type: str) -> None:
        columns = [_column("Hash", hash_type), _column("Offset", offset_type)]
        table = {"name": "Sample", "validFor": 2, "columns": columns}
        write_text(source, json.dumps({"tables": [table]}), encoding="utf-8")
        result = exporter_cli("schema", "generate", source, "--game", "2", "-o", output)
        assert result.returncode == 0, result.stderr

    regenerate("i32", "u32")
    stamp = output.stat()
    # Model two same-size generations in one second, even when Python runs with -B.
    assert (
        py_compile.compile(
            str(output), doraise=True, invalidation_mode=py_compile.PycInvalidationMode.TIMESTAMP
        )
        is not None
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


@pytest.mark.shared_cli
def test_schema_reserves_authored_names_without_moving_anonymous_fields(
    tmp_path: Path, exporter_cli: ExporterCli
) -> None:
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
    write_text(source, json.dumps({"tables": tables}), encoding="utf-8")
    result = exporter_cli("schema", "generate", source, "--game", "2", "-o", output)
    assert result.returncode == 0, result.stderr

    spec = load(path=output)
    assert list(spec["Sample.dat"].columns_unique) == ["Unknown0"]
    raw = (
        struct.pack("<IiIiii??", 1, -3, 0xF0000001, -7, 41, 9, _FALSE, _TRUE)
        + DAT_FILE_MAGIC_NUMBER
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
@pytest.mark.shared_cli
def test_schema_rejects_ambiguous_names_before_output(
    tmp_path: Path,
    exporter_cli: ExporterCli,
    layouts: list[list[dict[str, object]]],
    reason: str,
) -> None:
    source, output = tmp_path / "schema.json", tmp_path / "candidate.py"
    tables = [{"name": "Sample", "validFor": 3, "columns": columns} for columns in layouts]
    write_text(source, json.dumps({"tables": tables}), encoding="utf-8")
    write_bytes(output, b"previous candidate")
    for destination in (output, "-"):
        result = exporter_cli(
            "--quiet", "schema", "generate", source, "--game", "2", "-o", destination
        )
        assert result.returncode == 1
        assert not result.stdout
        assert "Sample.dat" in result.stderr
        assert reason in result.stderr
        assert output.read_bytes() == b"previous candidate"


@pytest.mark.shared_native
def test_bundled_schemas_share_only_matching_ordered_layouts(
    native: Native | None, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from pypoe.game.schemas.generator.import_schema import bundled_modules

    source = tmp_path / "schema.json"
    tables = [
        {"name": name, "validFor": game, "columns": [_column(key, "i32") for key in keys]}
        for name, game, keys in [("Both", 3, "AB"), ("Local", 1, "AB"), ("Local", 2, "BA")]
    ]
    write_text(source, json.dumps({"tables": tables}), encoding="utf-8")
    modules = bundled_modules(str(source))
    assert "Both.dat" in modules["shared.py"]
    assert "Local.dat" not in modules["shared.py"]
    for name in ("poe1.py", "poe2.py"):
        assert "Local.dat" in modules[name]
        assert "'Both.dat': table(" not in modules[name]
    assert "def for_patch(" in modules["poe2.py"]
    assert "def for_patch(" not in modules["poe1.py"]
    # Replacing almost the entire upstream schema must still recover older builds.
    if native is not None:
        assert native("schema.bundle", str(source)) == modules
    shared = ModuleType("pypoe.game.schemas.shared")
    monkeypatch.setitem(sys.modules, shared.__name__, shared)
    for name, source_text in modules.items():
        write_text(tmp_path / name, source_text, encoding="utf-8")
    vars(shared).update(cast("dict[str, object]", runpy.run_path(str(tmp_path / "shared.py"))))
    candidate = cast("dict[str, object]", runpy.run_path(str(tmp_path / "poe2.py")))
    specification = cast("Specification", candidate["specification"])
    assert list(specification) == ["Both.dat", "Local.dat"]
    for_patch = cast("Callable[[object], Specification]", candidate["for_patch"])
    for patch in (None, (1, 0, 0, 1), (1, 0, 0, 2, 6), (1, 0, 0, 4, 3)):
        expected = load_for_poe2_patch(patch)
        actual = for_patch(patch)
        assert list(actual) == list(expected)
        assert actual.as_dict() == expected.as_dict()


@pytest.mark.parametrize(
    ("updates", "reason"),
    [
        ({"interval": "false"}, "interval"),
        ({"array": 1}, "array"),
        ({"unique": "false"}, "unique"),
        ({"type": "futuretype"}, "type"),
        ({"references": {"table": ""}}, "references"),
        ({"files": ".dds"}, "files"),
        ({"name": 9}, "name"),
    ],
)
@pytest.mark.shared_cli
def test_invalid_column_never_writes_a_candidate(
    tmp_path: Path,
    exporter_cli: ExporterCli,
    updates: dict[str, object],
    reason: str,
) -> None:
    source, output = tmp_path / "input.json", tmp_path / "candidate.py"
    column = _column("Power", "i32") | updates
    table = {"name": "Sample", "validFor": 1, "columns": [column]}
    write_text(source, json.dumps({"tables": [table]}), encoding="utf-8")
    result = exporter_cli("schema", "generate", source, "--game", "1", "-o", output)
    assert result.returncode == 1
    assert "Sample.dat" in result.stderr
    assert "column 1" in result.stderr
    assert reason in result.stderr
    assert "Traceback" not in result.stderr
    assert not output.exists()


@pytest.mark.shared_cli
def test_duplicate_json_keys_cannot_silently_change_a_table_mask(
    tmp_path: Path, exporter_cli: ExporterCli
) -> None:
    source = tmp_path / "schema.json"
    write_text(
        source,
        '{"tables":[{"name":"Sample","columns":[],"validFor":1,"validFor":2}]}',
        encoding="utf-8",
    )
    result = exporter_cli("schema", "generate", source, "--game", 1)
    assert result.returncode == 1
    assert not result.stdout
    assert "validFor" in result.stderr
    with pytest.raises(ValueError, match="validFor"):
        generate(Namespace(source=str(source), output="-", game=1))


@pytest.mark.shared_cli
def test_foreign_key_must_exist_in_the_selected_game_before_output(
    tmp_path: Path, exporter_cli: ExporterCli
) -> None:
    source, output = tmp_path / "input.json", tmp_path / "candidate.py"
    link = _column("Target", "foreignrow", references={"table": "OnlyTwo"})
    tables = [
        {"name": "Both", "validFor": 3, "columns": [link]},
        {"name": "OnlyTwo", "validFor": 2, "columns": [_column("Id", "i32")]},
    ]
    write_text(source, json.dumps({"tables": tables}), encoding="utf-8")
    result = exporter_cli("schema", "generate", source, "--game", "1", "-o", output)
    assert result.returncode == 1
    assert "Both.dat" in result.stderr
    assert "OnlyTwo.dat" in result.stderr
    assert not output.exists()
    assert exporter_cli("schema", "generate", source, "--game", "2", "-o", output).returncode == 0
    assert load(output)["Both.dat"].fields["Target"].key == "OnlyTwo.dat"


@pytest.mark.shared_native
def test_ambiguous_suffixes_cannot_choose_an_arbitrary_alias(native: Native | None) -> None:
    from pypoe.game.schemas.fields import Alias, Field, Specification, TableSpec
    from pypoe.game.schemas.generator import import_schema

    virtual_fields = cast(
        "Callable[[str, set[str], Specification], dict[str, Alias]]",
        attr(import_schema, "_virtual_fields"),
    )
    old = Specification(1, {"Sample.dat": TableSpec([Field("int", name="ItemsKey")])})
    assert not virtual_fields("Sample", {"Items", "Item"}, old)
    assert virtual_fields("Sample", {"Items"}, old)["ItemsKey"].target == "Items"
    if native is not None:
        assert native("schema.alias", ["ItemsKey"], ["Items", "Item"]) == {}
        assert native("schema.alias", ["ItemsKey"], ["Items"]) == {"ItemsKey": "Items"}


@pytest.mark.parametrize("mask", [True, 1.0, "2", 0, 4])
@pytest.mark.shared_cli
def test_invalid_game_mask_cannot_select_or_hide_a_layout(
    tmp_path: Path, exporter_cli: ExporterCli, mask: object
) -> None:
    source, output = tmp_path / "schema.json", tmp_path / "candidate.py"
    write_text(
        source, json.dumps({"tables": [{"name": "Sample", "validFor": mask, "columns": []}]})
    )
    result = exporter_cli("schema", "generate", source, "--game", "2", "-o", output)
    assert result.returncode == 1
    assert "validFor" in result.stderr
    assert not output.exists()
