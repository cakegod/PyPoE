"""PoE 2 modifier drafts from synthetic 1.0 DATC64 links."""

import pytest

from PyPoE.wiki.poe2.article import ArticleTemplate


@pytest.fixture
def tablet_patch(poe2_tables):
    root, table = poe2_tables
    descriptions = root / "Data" / "StatDescriptions"
    descriptions.mkdir()
    (descriptions / "tablet_stat_descriptions.csd").write_text(
        'description\n 1 tablet_count\n 1\n # "Tablets {0}"\n', encoding="utf-16"
    )
    table("Stats", "Q98x", ("tablet_count",))
    table("KeywordPopups", "72x")
    null = 0xFEFEFEFEFEFEFEFE

    def tablet(name, first, third):
        # Id, optional mod type, level, four stat links, domain, name, generation.
        header = (name, null, 1, first, null, third, null, 36, "", 1)
        # Slots 1 and 3 have distinct ranges. Slots 5-8 and BuffTemplate are null.
        return header + (9, 13, 0, 0, 4, 8) + (null,) * 5

    table(
        "Mods",
        "Q2xQ8xi" + "Q8x" * 4 + "iQi16x6i152xQ96xQ65xQ8xQ101xQ81x",
        tablet("Sparse", null, 0),
        tablet("Broken", 1, 0),
    )
    return root


def test_null_stat_link_does_not_hide_a_later_link_to_row_zero(tablet_patch, exporter_cli):
    result = exporter_cli("export", "mod", "--id", "Sparse", "--patch", tablet_patch.name)
    assert result.returncode == 0, result.stderr
    fields = ArticleTemplate.read(result.stdout, "Mod").fields
    assert fields["stat1_id"] == "tablet_count"
    assert (fields["stat1_min"], fields["stat1_max"]) == ("4", "8")
    assert fields["stat_text"] == "Tablets (4-8)"
    assert "stat2_id" not in fields


@pytest.mark.parametrize(
    ("missing_table", "name", "slot", "index"),
    [(False, "Broken", "Stat1", 1), (True, "Sparse", "Stat3", 0)],
    ids=["out-of-range", "missing-table"],
)
def test_unresolved_stat_cannot_replace_a_mod_draft(
    tablet_patch, exporter_cli, tmp_path, missing_table, name, slot, index
):
    if missing_table:
        (tablet_patch / "Data" / "Balance" / "Stats.datc64").unlink()
    output = tmp_path / "tablets.wiki"
    output.write_text("complete draft", encoding="utf-8")
    result = exporter_cli(
        "export", "mod", "--domain", "tablet", "--patch", tablet_patch.name, "--quiet", "-o", output
    )
    assert result.returncode == 1 and not result.stdout
    assert name in result.stderr and slot in result.stderr
    assert f"Stats row {index}" in result.stderr
    assert output.read_text(encoding="utf-8") == "complete draft"
