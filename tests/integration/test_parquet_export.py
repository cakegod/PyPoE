import json
from pathlib import Path

import pytest

from PyPoE.game.formats.dat import DAT_FILE_MAGIC_NUMBER
from PyPoE.table_export import parquet as writer

ROOT = Path(__file__).resolve().parents[1] / "fixtures" / "minimal_data"
TABLE = "ItemClasses.dat"


def test_parquet_cli_help_explains_the_required_output_directory(exporter_cli):
    result = exporter_cli("export", "table", "--help")
    assert result.returncode == 0, result.stdout + result.stderr
    assert "Parquet directory (required)" in " ".join(result.stdout.split())
    assert not result.stderr


def test_parquet_matches_all_json_columns_on_real_table(tmp_path, exporter_cli, monkeypatch):
    pa = pytest.importorskip("pyarrow")
    parquet = pytest.importorskip("pyarrow.parquet")
    # Exercise multiple full batches and one short tail with just 105 real rows.
    monkeypatch.setattr(writer, "_BATCH_ROWS", 32)
    assert exporter_cli("settings", "set", "ggpk_path", ROOT).returncode == 0
    json_target = tmp_path / "json"
    result = exporter_cli("export", "table", TABLE, "--game", "1", "-o", json_target, "--objects")
    assert result.returncode == 0, result.stdout + result.stderr
    expected_rows = json.loads(json_target.read_text())[0]["data"]

    target = tmp_path / "table-exports"
    result = exporter_cli(
        "export", "table", TABLE, "--game", "1", "--format", "parquet", "-o", target
    )
    assert result.returncode == 0, result.stdout + result.stderr
    assert [p.name for p in target.iterdir()] == ["ItemClasses.parquet"]
    table = parquet.read_table(target / "ItemClasses.parquet")
    assert table.schema.field("_rowid").nullable is False
    assert table.schema.field("ItemClassCategory").type == pa.uint64()
    assert table.schema.field("IdentifyAchievements").type == pa.list_(pa.uint64())
    assert table.schema.field("Data0").type == pa.list_(pa.int8())
    assert table.to_pylist() == [dict(row, _rowid=i) for i, row in enumerate(expected_rows)]


def test_parquet_writes_typed_empty_tables(tmp_path, exporter_cli):
    pa = pytest.importorskip("pyarrow")
    parquet = pytest.importorskip("pyarrow.parquet")
    root = tmp_path / "poe2"
    file = root / "Data" / "Balance" / "ItemClasses.datc64"
    file.parent.mkdir(parents=True)
    file.write_bytes(bytes(4) + DAT_FILE_MAGIC_NUMBER)
    assert exporter_cli("settings", "set", "poe2_data_dir", root).returncode == 0

    target = tmp_path / "empty"
    result = exporter_cli(
        "export", "table", "Data/Balance/ItemClasses.datc64", "--format", "parquet", "-o", target
    )
    assert result.returncode == 0, result.stdout + result.stderr
    table = parquet.read_table(target / "ItemClasses.parquet")
    assert table.num_rows == 0
    assert table.schema.field("_rowid").type == pa.int64()
    assert table.schema.field("Id").type == pa.string()


def test_interrupted_parquet_export_preserves_previous_file(tmp_path, exporter_cli, monkeypatch):
    parquet = pytest.importorskip("pyarrow.parquet")
    original_write = parquet.ParquetWriter.write_batch

    def write_then_fail(self, batch, **kwargs):
        original_write(self, batch, **kwargs)
        raise OSError("no space left after writing a row group")

    monkeypatch.setattr(parquet.ParquetWriter, "write_batch", write_then_fail)
    target = tmp_path / "exports"
    target.mkdir()
    existing = target / "ItemClasses.parquet"
    existing.write_bytes(b"previous export")
    result = exporter_cli(
        "export",
        "table",
        TABLE,
        "--game",
        "1",
        "--data-dir",
        ROOT,
        "--format",
        "parquet",
        "-o",
        target,
    )
    assert result.returncode == 1
    assert "no space left" in result.stderr
    assert not result.stdout
    assert existing.read_bytes() == b"previous export"
    assert list(target.iterdir()) == [existing]
