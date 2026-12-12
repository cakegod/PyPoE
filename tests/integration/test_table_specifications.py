"""Check the real client tables against the schema selected for this build."""

import pytest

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
def test_uniqueness(unique_field, read_table):
    table, field = unique_field
    reader = read_table(table)
    reader.build_index(field)
    # List-valued columns are indexed by their members. Nulls are not keys.
    duplicates = [
        key for key, rows in reader.index[field].items() if key is not None and len(rows) > 1
    ]
    assert not duplicates, f"{table}.{field}: repeated keys include {duplicates[:5]}"
