from pathlib import Path
from typing import TYPE_CHECKING, TypedDict

import msgspec
import pytest

from pypoe.game.formats.dat import DAT_FILE_MAGIC_NUMBER
from pypoe.table_export import parquet as writer
from tests._exchange import Command, service
from tests.conftest import write_bytes, write_text
lazy from tests._native import Native

if TYPE_CHECKING:
    from io import BytesIO

    from ._typing import ExporterCli

ROOT = Path(__file__).resolve().parents[1] / "fixtures" / "minimal_data"
TABLE = "ItemClasses.dat"
_EXPECTED_ITEM_CLASSES = 105


class _JsonTable(TypedDict):
    data: list[dict[str, object]]


@pytest.mark.shared_cli
def test_parquet_cli_help_explains_the_required_output_directory(
    exporter_cli: ExporterCli,
) -> None:
    result = exporter_cli("table", "export", "--help")
    assert result.returncode == 0, result.stdout + result.stderr
    assert "Parquet requires --output-dir DIR" in " ".join(result.stdout.split())
    assert not result.stderr


@pytest.mark.shared_cli
def test_parquet_matches_all_json_columns_on_real_table(
    tmp_path: Path, exporter_cli: ExporterCli, monkeypatch: pytest.MonkeyPatch
) -> None:
    pytest.importorskip("pyarrow")
    import pyarrow as pa
    from pyarrow import parquet

    from pypoe.game.formats.dat import Table

    def eager_rows(_: Table) -> None:
        pytest.fail("A streaming export must not materialize the random-access row cache")

    monkeypatch.setattr(Table, "table_data", property(eager_rows))
    # Exercise multiple full batches and one short tail with just 105 real rows.
    monkeypatch.setattr(writer, "_BATCH_ROWS", 32)
    assert exporter_cli("config", "set", "ggpk_path", ROOT).returncode == 0
    json_target = tmp_path / "json"
    result = exporter_cli("table", "export", TABLE, "--game", "1", "-o", json_target, "--objects")
    assert result.returncode == 0, result.stdout + result.stderr
    expected_rows = msgspec.json.decode(json_target.read_bytes(), type=list[_JsonTable])[0]["data"]

    target = tmp_path / "table-exports"
    result = exporter_cli(
        "table", "export", TABLE, "--game", "1", "--format", "parquet", "--output-dir", target
    )
    assert result.returncode == 0, result.stdout + result.stderr
    assert [p.name for p in target.iterdir()] == ["ItemClasses.parquet"]
    table = parquet.read_table(target / "ItemClasses.parquet")
    assert table.schema.field("_rowid").nullable is False
    assert table.schema.field("ItemClassCategory").type == pa.uint64()
    assert table.schema.field("IdentifyAchievements").type == pa.list_(pa.uint64())
    assert table.schema.field("Data0").type == pa.list_(pa.int8())
    assert table.to_pylist() == [dict(row, _rowid=i) for i, row in enumerate(expected_rows)]


@pytest.mark.shared_cli
def test_parquet_writes_typed_empty_tables(tmp_path: Path, exporter_cli: ExporterCli) -> None:
    pytest.importorskip("pyarrow")
    import pyarrow as pa
    from pyarrow import parquet

    root = tmp_path / "poe2"
    file = root / "Data" / "Balance" / "ItemClasses.datc64"
    file.parent.mkdir(parents=True)
    write_bytes(file, bytes(4) + DAT_FILE_MAGIC_NUMBER)
    assert exporter_cli("config", "set", "poe2_data_dir", root).returncode == 0

    target = tmp_path / "empty"
    result = exporter_cli(
        "table",
        "export",
        "Data/Balance/ItemClasses.datc64",
        "--format",
        "parquet",
        "--output-dir",
        target,
    )
    assert result.returncode == 0, result.stdout + result.stderr
    table = parquet.read_table(target / "ItemClasses.parquet")
    assert table.num_rows == 0
    assert table.schema.field("_rowid").type == pa.int64()
    assert table.schema.field("Id").type == pa.string()


@pytest.mark.shared_native
@pytest.mark.usefixtures("native")
def test_parquet_preserves_a_directory_created_during_export(
    command_io: Command, tmp_path: Path, exporter_cli: ExporterCli, monkeypatch: pytest.MonkeyPatch
) -> None:
    pytest.importorskip("pyarrow.parquet")
    from pyarrow import RecordBatch, parquet

    original_write = parquet.ParquetWriter.write_batch
    target = tmp_path / "tables"

    def write_then_create_destination(self: parquet.ParquetWriter, batch: RecordBatch) -> None:
        original_write(self, batch)
        target.mkdir(exist_ok=True)

    monkeypatch.setattr(parquet.ParquetWriter, "write_batch", write_then_create_destination)

    def after_batch() -> None:
        target.mkdir(exist_ok=True)

    command_io.options["hooks"] = ["after_batch"]
    command_io.service = service({"after_batch": after_batch})
    result = exporter_cli(
        "table",
        "export",
        TABLE,
        "--game",
        "1",
        "--data-dir",
        ROOT,
        "--format",
        "parquet",
        "--output-dir",
        target,
    )
    assert result.returncode == 1, result.stdout + result.stderr
    assert "already exists" in result.stderr
    assert target.is_dir()
    assert not list(target.iterdir())
    assert not list(tmp_path.glob(".pypoe-*"))


@pytest.mark.shared_native
@pytest.mark.usefixtures("native")
def test_interrupted_parquet_export_preserves_previous_file(
    command_io: Command, tmp_path: Path, exporter_cli: ExporterCli, monkeypatch: pytest.MonkeyPatch
) -> None:
    pytest.importorskip("pyarrow.parquet")
    from pyarrow import RecordBatch, parquet

    original_write = parquet.ParquetWriter.write_batch

    def write_then_fail(self: parquet.ParquetWriter, batch: RecordBatch) -> None:
        original_write(self, batch)
        message = "no space left after writing a row group"
        raise OSError(message)

    monkeypatch.setattr(parquet.ParquetWriter, "write_batch", write_then_fail)
    target = tmp_path / "exports"
    target.mkdir()
    existing = target / "ItemClasses.parquet"
    write_bytes(existing, b"previous export")

    def after_batch() -> None:
        raise OSError("no space left after writing a row group")

    command_io.options["hooks"] = ["after_batch"]
    command_io.service = service({"after_batch": after_batch})
    result = exporter_cli(
        "table",
        "export",
        TABLE,
        "--game",
        "1",
        "--data-dir",
        ROOT,
        "--format",
        "parquet",
        "--output-dir",
        tmp_path / "candidate",
    )
    assert result.returncode == 1
    assert "no space left" in result.stderr
    assert not (tmp_path / "candidate").exists()
    assert not result.stdout
    assert existing.read_bytes() == b"previous export"
    assert list(target.iterdir()) == [existing]


@pytest.fixture
def parquet_batch(tmp_path: Path) -> tuple[str | Path, ...]:
    pytest.importorskip("pyarrow.parquet")
    folder = tmp_path / "Data"
    folder.mkdir()
    write_bytes(folder / "ItemClasses.datc64", (ROOT / "Data/ItemClasses.datc64").read_bytes())
    return (
        "table",
        "export",
        "ItemClasses",
        "Stats",
        "--game",
        "1",
        "--data-dir",
        tmp_path,
        "--format",
        "parquet",
    )


@pytest.mark.parametrize("problem", ["missing", "truncated", "directory"])
@pytest.mark.shared_cli
def test_late_parquet_failure_preserves_the_previous_batch(
    tmp_path: Path,
    exporter_cli: ExporterCli,
    parquet_batch: tuple[str | Path, ...],
    problem: str,
) -> None:
    target = tmp_path / "tables"
    target.mkdir()
    first, last = target / "ItemClasses.parquet", target / "Stats.parquet"
    write_bytes(first, b"previous export")
    if problem == "directory":
        write_bytes(tmp_path / "Data/Stats.datc64", bytes(4) + DAT_FILE_MAGIC_NUMBER)
        last.mkdir()
    elif problem == "truncated":
        write_bytes(tmp_path / "Data/Stats.datc64", b"bad")

    original = set(target.iterdir())
    result = exporter_cli(*parquet_batch, "--output-dir", target)
    assert result.returncode == 1
    assert not result.stdout
    assert "already exists" in result.stderr
    if problem != "directory":
        failed = exporter_cli(*parquet_batch, "--output-dir", tmp_path / "candidate")
        assert failed.returncode == 1
        assert "Stats" in failed.stderr
        assert not (tmp_path / "candidate").exists()
    assert set(target.iterdir()) == original
    assert first.read_bytes() == b"previous export"
    if problem == "directory":
        assert last.is_dir()
        assert str(target) in result.stderr


@pytest.mark.shared_cli
def test_failed_parquet_batch_leaves_no_new_directory(
    tmp_path: Path, exporter_cli: ExporterCli, parquet_batch: tuple[str | Path, ...]
) -> None:
    original = set(tmp_path.iterdir())
    result = exporter_cli(*parquet_batch, "--output-dir", tmp_path / "tables")
    assert result.returncode == 1
    assert "Stats" in result.stderr
    assert set(tmp_path.iterdir()) == original


@pytest.mark.parametrize("existing", [False, True], ids=["new", "refresh"])
@pytest.mark.shared_cli
def test_completed_parquet_batch_publishes_only_selected_tables(
    tmp_path: Path,
    exporter_cli: ExporterCli,
    parquet_batch: tuple[str | Path, ...],
    *,
    existing: bool,
) -> None:
    pytest.importorskip("pyarrow.parquet")
    from pyarrow import parquet

    target = tmp_path / "tables"
    first, last = target / "ItemClasses.parquet", target / "Stats.parquet"
    notes = target / "notes.txt"
    if existing:
        target.mkdir()
        write_bytes(first, b"old")
        write_bytes(last, b"old")
        write_text(notes, "keep")
    write_bytes(tmp_path / "Data/Stats.datc64", bytes(4) + DAT_FILE_MAGIC_NUMBER)

    result = exporter_cli(*parquet_batch, "--output-dir", target)
    assert not result.stdout
    if existing:
        assert result.returncode == 1
        assert "already exists" in result.stderr
        assert first.read_bytes() == last.read_bytes() == b"old"
        assert notes.read_text() == "keep"
        return
    assert result.returncode == 0, result.stderr
    assert "Wrote 2 Parquet file(s)" in result.stderr
    assert parquet.read_table(first).num_rows == _EXPECTED_ITEM_CLASSES
    assert parquet.read_table(last).num_rows == 0


@pytest.mark.shared_native
@pytest.mark.usefixtures("native")
def test_parquet_releases_finished_rows_before_loading_next_table(
    command_io: Command,
    tmp_path: Path,
    exporter_cli: ExporterCli,
    parquet_batch: tuple[str | Path, ...],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from weakref import WeakSet

    from pypoe.game.formats.dat import Table

    write_bytes(tmp_path / "Data/Stats.datc64", bytes(4) + DAT_FILE_MAGIC_NUMBER)
    readers: WeakSet[Table] = WeakSet()
    retained: list[tuple[str, int]] = []
    load = Table.load

    def track(reader: Table, raw: bytes | BytesIO) -> None:
        retained.append((reader.file_name, sum(len(t.table_data) for t in readers)))
        readers.add(reader)
        load(reader, raw)

    monkeypatch.setattr(Table, "load", track)

    def on_load(name: str, live_rows: int) -> None:
        retained.append((name, live_rows))

    command_io.options["trace"] = ["load"]
    command_io.service = service({"load": on_load})
    result = exporter_cli(*parquet_batch, "--output-dir", tmp_path / "tables")
    assert result.returncode == 0, result.stderr
    assert retained == [("ItemClasses.dat", 0), ("Stats.dat", 0)]


@pytest.mark.parametrize("x64", [False, True])
@pytest.mark.shared_native
def test_parquet_follows_the_binary_plan_through_nested_pointers(
    native: Native | None, tmp_path: Path, *, x64: bool
) -> None:
    pytest.importorskip("pyarrow")
    import pyarrow as pa
    from pyarrow import parquet

    from pypoe.game.formats.dat import Table
    from pypoe.game.schemas.fields import Field, Specification, TableSpec

    fields = [
        Field("ref|list|ref|out", name="Ids"),
        Field("ref|ref|string", name="Name"),
        Field("ref|list|ref|list|short", name="Groups"),
        Field("float", name="Scale"),
    ]
    table = Table(
        "Test.dat", specification=Specification(2, {"Test.dat": TableSpec(fields)}), x64=x64
    )
    assert table.read(bytes(4) + DAT_FILE_MAGIC_NUMBER) == []
    path = tmp_path / "test.parquet"
    writer.write_table(path, table)
    schema = parquet.read_schema(path)
    assert schema.types == [
        pa.int64(),
        pa.list_(pa.uint64() if x64 else pa.uint32()),
        pa.string(),
        pa.list_(pa.list_(pa.int16())),
        pa.float32(),
    ]
    if native is not None:
        other = tmp_path / "native.parquet"
        assert (
            native(
                "parquet.write",
                str(other),
                x64,
                [[f.name, f.type] for f in fields],
                bytes(4) + DAT_FILE_MAGIC_NUMBER,
            )
            == 0
        )
        assert parquet.read_schema(other) == schema
