"""PoE 2 modifier drafts from synthetic 1.0 DATC64 links."""

from typing import TYPE_CHECKING
lazy from pathlib import Path

import pytest

from pypoe.game.formats.dat import CastResult, Table
from pypoe.wiki.poe2.article import ArticleTemplate
from tests.conftest import write_bytes, write_text

if TYPE_CHECKING:
    from ._typing import ExporterCli, PoeTables, TableValue


@pytest.fixture
def tablet_patch(poe2_tables: PoeTables) -> Path:
    root, table = poe2_tables
    descriptions = root / "Data" / "StatDescriptions"
    descriptions.mkdir()
    write_text(
        descriptions / "tablet_stat_descriptions.csd",
        'description\n 1 tablet_count\n 1\n # "Tablets {0}"\n',
        encoding="utf-16",
    )
    table("Stats", "Q98x", ("tablet_count",))
    table("KeywordPopups", "72x")
    null = 0xFEFEFEFEFEFEFEFE

    def tablet(name: str, first: int, third: int) -> tuple[TableValue, ...]:
        # Id, optional mod type, level, four stat links, domain, name, generation.
        header: tuple[TableValue, ...] = (name, null, 1, first, null, third, null, 36, "", 1)
        # Slots 1 and 3 have distinct ranges. Slots 5-8 and BuffTemplate are null.
        return header + (9, 13, 0, 0, 4, 8) + (null,) * 5

    table(
        "Mods",
        "Q2xQ8xi" + "Q8x" * 4 + "iQi16x6i152xQ96xQ65xQ8xQ101xQ81x",
        tablet("Sparse", null, 0),
        tablet("Broken", 1, 0),
    )
    return root


@pytest.mark.shared_cli
def test_null_stat_link_does_not_hide_a_later_link_to_row_zero(
    tablet_patch: Path, exporter_cli: ExporterCli
) -> None:
    result = exporter_cli("mod", "export", "--id", "Sparse", "--patch", tablet_patch.name)
    assert result.returncode == 0, result.stderr
    fields = ArticleTemplate.read(result.stdout, "Mod").fields
    assert fields["stat1_id"] == "tablet_count"
    assert (fields["stat1_min"], fields["stat1_max"]) == ("4", "8")
    assert fields["stat_text"] == "Tablets (4-8)"
    assert "stat2_id" not in fields


@pytest.mark.shared_cli
def test_monster_export_keeps_default_order_with_game_only_and_hidden_stats(
    tablet_patch: Path, poe2_tables: PoeTables, exporter_cli: ExporterCli
) -> None:
    _, table = poe2_tables
    source = tablet_patch / "Data" / "StatDescriptions"
    write_text(
        source / "stat_descriptions.csd",
        """description
 1 compare_stat
 1
 # "Default {0}"
description
 1 missing_stat
 1
 # "Fallback {0}"
""",
        encoding="utf-16",
    )
    write_text(
        source / "monster_stat_descriptions.csd",
        """description
 1 compare_stat
 1
 # "Monster {0}"
description
 1 extra_stat
 1
 # "Game only {0}"
""",
        encoding="utf-16",
    )
    table("Stats", "Q98x", ("compare_stat",), ("extra_stat",), ("missing_stat",))
    null = 0xFEFEFEFEFEFEFEFE
    table(
        "Mods",
        "Q2xQ8xi" + "Q8x" * 4 + "iQi16x6i152xQ96xQ65xQ8xQ101xQ81x",
        ("Comparator", null, 1, 0, 1, 2, null, 3, "", 1, 9, 13, 4, 8, 2, 5) + (null,) * 5,
    )
    result = exporter_cli("mod", "export", "--id", "Comparator", "--patch", tablet_patch.name)
    assert result.returncode == 0, result.stderr
    fields = ArticleTemplate.read(result.stdout, "Mod").fields
    assert fields["stat_text"].split("<br>") == [
        '<span class="tooltip" title="Default (9-13)">Monster (9-13)</span>',
        "Game only (4-8)",
        "Fallback (2-5) (Hidden)",
    ]


@pytest.mark.shared_cli
def test_mod_export_applies_compounded_numeric_ranges_before_formatting(
    tablet_patch: Path, exporter_cli: ExporterCli
) -> None:
    source = tablet_patch / "Data" / "StatDescriptions" / "tablet_stat_descriptions.csd"
    write_text(
        source,
        'description\n 1 tablet_count\n 1\n # "Tablets {0}" negate 1 divide_by_two_0dp 1\n',
        encoding="utf-16",
    )
    result = exporter_cli("mod", "export", "--id", "Sparse", "--patch", tablet_patch.name)
    assert result.returncode == 0, result.stderr
    fields = ArticleTemplate.read(result.stdout, "Mod").fields
    assert fields["stat_text"] == "Tablets -(2-4)"
    assert (fields["stat1_min"], fields["stat1_max"]) == ("4", "8")


@pytest.mark.parametrize(
    "case",
    [pytest.param((False, "Broken", "Stat1", 1)), pytest.param((True, "Sparse", "Stat3", 0))],
    ids=["out-of-range", "missing-table"],
)
@pytest.mark.shared_cli
def test_unresolved_stat_cannot_replace_a_mod_draft(
    tablet_patch: Path,
    exporter_cli: ExporterCli,
    tmp_path: Path,
    case: tuple[bool, str, str, int],
) -> None:
    missing_table, name, slot, index = case
    if missing_table:
        (tablet_patch / "Data" / "Balance" / "Stats.datc64").unlink()
    output = tmp_path / "tablets.wiki"
    write_text(output, "complete draft", encoding="utf-8")
    result = exporter_cli(
        "mod", "export", "--domain", "tablet", "--patch", tablet_patch.name, "--quiet", "-o", output
    )
    assert result.returncode == 1
    assert not result.stdout
    assert name in result.stderr
    assert slot in result.stderr
    assert f"Stats row {index}" in result.stderr
    assert output.read_text(encoding="utf-8") == "complete draft"


@pytest.mark.shared_cli
def test_misencoded_include_is_not_a_missing_stat_description(
    tablet_patch: Path, exporter_cli: ExporterCli, tmp_path: Path
) -> None:
    folder = tablet_patch / "Data" / "StatDescriptions"
    source = folder / "tablet_stat_descriptions.csd"
    child = folder / "extra.csd"
    text = source.read_text(encoding="utf-16")
    write_text(source, 'include "Data/StatDescriptions/extra.csd"\n', encoding="utf-16")
    output = tmp_path / "draft.wiki"
    patch = tablet_patch.name
    args = ("mod", "export", "--id", "Sparse", "--patch", patch, "--quiet", "-o", output)

    write_bytes(child, text.encode("utf-16-le"))  # Valid without a byte-order mark.
    assert exporter_cli(*args).returncode == 0
    draft = output.read_bytes()
    assert b"Tablets (4-8)" in draft

    # An even-length UTF-8 file can decode as UTF-16 without a codec error.
    write_bytes(child, text.encode("utf-8"))
    failed = exporter_cli(*args)
    assert failed.returncode == 1
    assert not failed.stdout
    assert "extra.csd" in failed.stderr
    assert "UTF-16" in failed.stderr
    assert output.read_bytes() == draft

    write_text(child, "no_description tablet_count\n", encoding="utf-16")
    replacement = tmp_path / "next.wiki"
    assert exporter_cli(*args[:-1], replacement).returncode == 0
    assert output.read_bytes() == draft
    fields = ArticleTemplate.read(replacement.read_text(encoding="utf-8"), "Mod").fields
    assert fields["stat1_id"] == "tablet_count"
    assert not fields["stat_text"]


@pytest.mark.parametrize(
    ("language", "expected"),
    [
        ("English", "Count (4-8), again (4-8)"),
        ("French", "Nombre +(4-8), encore (4-8)"),
        ("German", "Count (4-8), again (4-8)"),
    ],
)
@pytest.mark.shared_cli
def test_repeated_client_string_ranges_match_localized_descriptions(
    tablet_patch: Path,
    poe2_tables: PoeTables,
    exporter_cli: ExporterCli,
    language: str,
    expected: str,
) -> None:
    _, table = poe2_tables
    plain = "Count {0}, again {0}"
    signed = "Nombre {0:+d}, encore {0}"
    table("ClientStrings", "QQ36x", ("CountEN", plain), ("CountFR", signed))
    assert exporter_cli("config", "set", "language", language).returncode == 0
    file = tablet_patch / "Data" / "StatDescriptions" / "tablet_stat_descriptions.csd"

    def render(english: str, french: str) -> dict[str, str]:
        write_text(
            file,
            f'description\n 1 tablet_count\n 1\n # {english}\nlang "French"\n 1\n # {french}\n',
            encoding="utf-16",
        )
        result = exporter_cli("mod", "export", "--id", "Sparse", "--patch", tablet_patch.name)
        assert result.returncode == 0, result.stderr
        return ArticleTemplate.read(result.stdout, "Mod").fields

    direct = render(f'"{plain}"', f'"{signed}"')
    assert direct["stat_text"] == expected
    assert (
        render('"{0}" custom_client_string CountEN', '"{0}" custom_client_string CountFR') == direct
    )


def test_mod_row_export_only_reads_selected_rows(
    tablet_patch: Path,
    poe2_tables: PoeTables,
    exporter_cli: ExporterCli,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _, table = poe2_tables
    table("Stats", "Q98x", ("tablet_count",), ("other",))
    table("ReminderText", "QQQ", ("Unused", "Ignore", ""), ("TestReminder", "Details", ""))
    description = tablet_patch / "Data" / "StatDescriptions" / "tablet_stat_descriptions.csd"
    write_text(
        description,
        'description\n 1 tablet_count\n 1\n # "Tablets {0}" reminderstring TestReminder\n',
        encoding="utf-16",
    )
    reads: set[tuple[str, int, str]] = set()
    raw_cell = Table.raw_cell

    def track(reader: Table, rowid: int, column: int) -> CastResult:
        if reader.file_name in {"Mods.dat64", "Stats.dat64", "ReminderText.dat64"}:
            reads.add((reader.file_name, rowid, list(reader.specification.fields)[column]))
        return raw_cell(reader, rowid, column)

    monkeypatch.setattr(Table, "raw_cell", track)
    result = exporter_cli("mod", "export", "--rows", "0", "1", "--patch", tablet_patch.name)
    assert result.returncode == 0, result.stderr
    fields = ArticleTemplate.read(result.stdout, "Mod").fields
    assert fields["id"] == "Sparse"
    assert fields["stat_text"] == "Tablets (4-8)"
    assert {(name, row) for name, row, _ in reads} == {
        ("Mods.dat64", 0),
        ("Stats.dat64", 0),
        ("ReminderText.dat64", 1),
    }
    # The index scans ID offsets directly. Only the matching text needs a cell read.
    assert {field for name, _, field in reads if name == "ReminderText.dat64"} == {"Text"}


def test_mod_batch_keeps_id_indexes_for_the_other_builders(tablet_patch: Path) -> None:
    from pypoe.export.context import DataContext
    from pypoe.export.jobs import release_jobs
    from pypoe.game.formats.identity import Language

    context = DataContext(str(tablet_patch), Language("English"), tablet_patch.name)
    job = next(job for job in release_jobs() if job.name == "mods")
    source, args = job.open(context)
    from dataclasses import replace

    args = replace(args, end=1)
    assert len(job.command.build(source, args)) == 1
    assert source.rr is context.rr
    assert context.rr["Stats.dat64"].index["Id"]["tablet_count"].rowid == 0
