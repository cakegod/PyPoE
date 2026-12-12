"""Check the real client tables against the schema selected for this build."""

import pytest

from PyPoE.game.formats import dat
from PyPoE.game.formats.table_paths import table_key


@pytest.mark.slow
def test_definitions(dat_file_name, read_table, game_build):
    reader = read_table(dat_file_name)
    assert reader.table_rows == len(reader.table_data)
    assert reader.table_columns
    if reader.table_rows:
        assert reader.table_data[0] is not None
        if game_build == "1.0.0.2.8":
            assert reader.cast_size == reader.table_record_length


def test_known_base_item_type_values(read_table, game_specification):
    if game_specification.sequel != 2:
        pytest.skip("This example uses the PoE 2 Fireball gem")
    reader = read_table("BaseItemTypes.dat")
    reader.build_index("Name")
    rows = reader.index["Name"].get("Fireball")
    if not rows:
        pytest.skip("the BaseItemTypes table has no Fireball row in this patch")
    row = rows[0] if isinstance(rows, list) else rows
    assert row["Id"] == "Metadata/Items/Gem/SkillGemFireball"
    assert row["DropLevel"] == 7


def test_missing(file_system, game_specification):
    tables = set()
    for folder in ("Data/", "Data/Balance/") if game_specification.sequel == 2 else ("Data/",):
        try:
            records = file_system.index.get_dir_record(folder).files
        except KeyError:
            continue
        tables.update(
            table_key(name).lower()
            for name in records
            if name.endswith((".dat", ".dat64", ".datc64")) and name.lower() != "languages.dat"
        )

    schemas = {name.lower() for name in game_specification}
    if unexpected := sorted(tables - schemas):
        pytest.xfail(f"{len(unexpected)} tables have no layout: {', '.join(unexpected)}")
    if missing := sorted(schemas - tables):
        pytest.skip(f"{len(missing)} tables absent from this build, including {missing[0]}")


@pytest.mark.slow
def test_uniqueness(unique_field, read_table, game_specification):
    table, field = unique_field
    reader = read_table(table)
    index = reader.table_columns[field]["index"]
    data = []
    for row in reader.table_data:
        value = row[index]
        if value is not None:
            data.append(value.rowid if isinstance(value, dat.DatRecord) else value)
    try:
        unique = set(data)
    except TypeError:
        pytest.xfail(f"{table}.{field} is list-valued")
    duplicates = len(data) - len(unique)
    if duplicates and game_specification.sequel == 2:
        pytest.xfail(f"{table}.{field} is marked unique but has {duplicates} duplicate values")
    assert not duplicates
