"""Check the real client tables against the schema selected for this build."""

from typing import TYPE_CHECKING, cast

import pytest

from pypoe.game.formats.table_paths import find_table, table_key
lazy from pypoe.game.schemas.fields import Specification
lazy from pypoe.game.storage.filesystem import FileSystem
lazy from tests._native import Native

lazy from ._typing import ReadTable

if TYPE_CHECKING:
    from pypoe.game.formats.dat import IndexKey, Table

_POE2 = 2


@pytest.fixture(scope="module")
def schema_table(request: pytest.FixtureRequest, read_table: ReadTable) -> Table:
    """Reuse the current table for its layout and field checks, not the whole client.

    Returns:
        The table selected by the parametrized request.
    """
    param = cast("object", request.param)
    assert isinstance(param, str)
    return read_table(param)


@pytest.mark.slow
@pytest.mark.ported("client.goose")
def test_definitions(schema_table: Table, game_build: str | None) -> None:
    assert schema_table.table_rows == len(schema_table.table_data)
    assert schema_table.table_columns
    if schema_table.table_rows:
        assert schema_table.table_data[0] is not None
        if game_build in {"1.0.0.2.8", "1.0.0.4.3", "1.0.0.5.2"}:
            assert schema_table.cast_size == schema_table.table_record_length


@pytest.mark.shared_native
def test_known_base_item_type_values(
    native: Native | None,
    file_system: FileSystem,
    read_table: ReadTable,
    game_specification: Specification,
) -> None:
    if game_specification.sequel != _POE2:
        pytest.skip("This example uses the PoE 2 Fireball gem")
    reader = read_table("BaseItemTypes.dat")
    rows = [row for row in reader if row["Name"] == "Fireball"]
    if not rows:
        pytest.skip("the BaseItemTypes table has no Fireball row in this patch")
    reader.build_index("Name")
    assert reader.index["Name"].get("Fireball") == rows
    gem_id = "Metadata/Items/Gem/SkillGemFireball"
    assert [row["DropLevel"] for row in rows if row["Id"] == gem_id] == [7]
    if native is not None:
        assert native(
            "client.find",
            str(file_system.root_path),
            2,
            game_specification.poe2_patch,
            "BaseItemTypes",
            "Name",
            "Fireball",
            ["Id", "DropLevel"],
        ) == [[r["Id"], r["DropLevel"]] for r in rows]


@pytest.mark.shared_native
def test_missing(
    native: Native | None, file_system: FileSystem, game_specification: Specification
) -> None:
    index = file_system.index
    assert index is not None, "A bundle index is required to compare client and schema tables"
    tables: set[str] = set()
    for folder in ("Data/", "Data/Balance/") if game_specification.sequel == _POE2 else ("Data/",):
        try:
            records = index.get_dir_record(folder).files
        except FileNotFoundError:
            continue
        tables.update(
            table_key(name).lower()
            for name in records
            if name.endswith((".dat", ".dat64", ".datc64")) and name.lower() != "languages.dat"
        )

    # A hash-only index can resolve files that are absent from directory listings.
    for name in game_specification:
        if name.lower() not in tables:
            try:
                assert (
                    find_table(name, index.get_file_record, sequel=game_specification.sequel)
                    is not None
                )
            except FileNotFoundError:
                continue
            tables.add(name.lower())
    assert tables, "No DAT tables found in the selected client index"
    schemas = {name.lower() for name in game_specification}
    if native is not None:
        assert native(
            "client.tables",
            str(file_system.root_path),
            game_specification.sequel,
            game_specification.poe2_patch,
        ) == sorted(tables)
    if unexpected := sorted(tables - schemas):
        pytest.xfail(f"{len(unexpected)} tables have no layout: {', '.join(unexpected)}")
    if missing := sorted(schemas - tables):
        pytest.skip(f"{len(missing)} tables absent from this build, including {missing[0]}")


@pytest.mark.slow
@pytest.mark.ported("client.goose")
def test_uniqueness(schema_table: Table, unique_field: str) -> None:
    schema_table.build_index(unique_field)
    index = schema_table.index[unique_field]
    # Check every source key, not just the surviving entries in a possibly lossy index.
    expected = 0
    for row in schema_table:
        value = row[unique_field]
        values: list[object] = cast("list[object]", value) if isinstance(value, list) else [value]
        for key_value in values:
            if key_value is None:
                continue
            key = cast("IndexKey", key_value)
            expected += 1
            matches = index.get(key, ())
            if len(matches) != 1 or matches[0] is not row:
                pytest.fail(
                    f"{schema_table.file_name}.{unique_field}: expected {key!r} only at row {row.rowid}; indexed rows: {[other.rowid for other in matches[:5]]}"
                )
    # Also reject phantom entries and repeated values collapsed within a list.
    assert len(index) - int(None in index) == expected
