"""Check known row counts without downloading anything."""

import pytest

TABLES = ("BaseItemTypes.dat", "ItemClasses.dat", "SkillGems.dat", "Stats.dat")
COUNTS = {
    "0.5.5.10": (5496, 118, 1191, 27299),
    "1.0.0.2.8": (5921, 124, 1492, 30149),
    "3.30.0.6": (5670, 105, 860, 23651),
    "3.30.0.9": (5670, 105, 860, 23661),
}


@pytest.mark.parametrize("name", TABLES)
def test_cache_parses_real_tables(name, read_table, game_build):
    reader = read_table(name)
    assert reader.table_rows == len(reader.table_data) > 0
    if counts := COUNTS.get(game_build):
        assert reader.table_rows == counts[TABLES.index(name)]
