"""Check known row counts without downloading anything."""

import pytest

TABLES = ("BaseItemTypes.dat", "ItemClasses.dat", "SkillGems.dat", "Stats.dat")
POE2_COUNTS = {
    "0.5.5.10": (5496, 118, 1191, 27299),
    "1.0.0.2.8": (5921, 124, 1492, 30149),
}
POE1_COUNTS = (5670, 105, 860, 23651)


@pytest.mark.parametrize("name", TABLES)
def test_cache_parses_real_tables(name, read_table, game_specification, game_build):
    reader = read_table(name)
    assert reader.table_rows == len(reader.table_data) > 0
    counts = POE2_COUNTS.get(game_build) if game_specification.sequel == 2 else POE1_COUNTS
    if counts:
        assert reader.table_rows == counts[TABLES.index(name)]
