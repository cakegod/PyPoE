"""PoE 2 modifier drafts from synthetic 1.0 DATC64 links."""

import struct
from typing import TYPE_CHECKING, cast
lazy from pathlib import Path

import pytest

from pypoe.game.formats.dat import DAT_FILE_MAGIC_NUMBER, CastResult, Table
from pypoe.wiki.poe2.article import ArticleTemplate
from tests._exchange import Command, service
from tests.conftest import write_bytes, write_text
lazy from tests._native import Native

if TYPE_CHECKING:
    from ._typing import ExporterCli, PoeTables, TableValue, TableWriter

_NULL = 0xFEFEFEFEFEFEFEFE
_FORMATS = {"string": "Q", "ref": "Q8x", "int": "i", "bool": "?", "list": "QQ"}
_DEFAULTS: dict[str, object] = {"string": "", "ref": _NULL, "int": 0, "bool": 0, "list": []}
_MODS = {
    "Id": (0, "string"),
    "ModType": (10, "ref"),
    "Level": (26, "int"),
    "Stat1": (30, "ref"),
    "Stat2": (46, "ref"),
    "Stat3": (62, "ref"),
    "Stat4": (78, "ref"),
    "Domain": (94, "int"),
    "Name": (98, "string"),
    "GenerationType": (106, "int"),
    "Families": (110, "list"),
    "Stat1Min": (126, "int"),
    "Stat1Max": (130, "int"),
    "Stat2Min": (134, "int"),
    "Stat2Max": (138, "int"),
    "Stat3Min": (142, "int"),
    "Stat3Max": (146, "int"),
    "Stat4Min": (150, "int"),
    "Stat4Max": (154, "int"),
    "SpawnWeight_Tags": (158, "list"),
    "Tags": (190, "list"),
    "GrantedEffectsPerLevel": (206, "list"),
    "Stat5Min": (294, "int"),
    "Stat5Max": (298, "int"),
    "Stat5": (302, "ref"),
    "Stat6Min": (398, "int"),
    "Stat6Max": (402, "int"),
    "Stat6": (406, "ref"),
    "MaxLevel": (422, "int"),
    "Stat7Min": (471, "int"),
    "Stat7Max": (475, "int"),
    "Stat7": (479, "ref"),
    "Stat8": (495, "ref"),
    "Stat8Min": (511, "int"),
    "Stat8Max": (515, "int"),
    "ImplicitTags": (523, "list"),
    "BuffTemplate": (604, "ref"),
    "BuffTemplate2": (632, "list"),
    "SpawnWeight_Values": (677, "list"),
}
_STATS = {"Id": (0, "string"), "IsPublic": (8, "bool")}
_MODTYPES = {"Name": (0, "string"), "Stat": (8, "list")}
_BUFFS = {
    "Id": (0, "string"),
    "BuffDefinition": (8, "ref"),
    "AuraRadius": (40, "int"),
    "Stats": (97, "list"),
}


def _write_rows(
    table: TableWriter,
    name: str,
    fields: dict[str, tuple[int, str]],
    rows: list[dict[str, object]],
    size: int,
) -> None:
    layout = ""
    columns: list[tuple[str, str]] = []
    position = 0
    for field, (offset, kind) in sorted(fields.items(), key=lambda item: item[1][0]):
        if offset > position:
            layout += f"{offset - position}x"
        format_ = _FORMATS[kind]
        layout += format_
        position = offset + struct.calcsize("<" + format_)
        columns.append((field, kind))
    if position < size:
        layout += f"{size - position}x"
    packed = [
        cast(
            "tuple[TableValue, ...]",
            tuple(row.get(field, _DEFAULTS[kind]) for field, kind in columns),
        )
        for row in rows
    ]
    table(name, layout, *packed)


def _write_keywords(path: Path, rows: list[tuple[str, str]]) -> None:
    payload = bytearray(DAT_FILE_MAGIC_NUMBER)
    records = bytearray()
    for id_, term in rows:
        cells: list[int] = []
        for text in (id_, term, "", "", ""):
            cells.append(len(payload))
            payload.extend(text.encode("utf-16-le") + bytes(4))
        records.extend(struct.pack("<QQQQQQ8xQ8x", *cells, _NULL, _NULL))
    path.parent.mkdir(parents=True, exist_ok=True)
    write_bytes(path, struct.pack("<I", len(rows)) + records + payload)


def _mod_row(mod_id: str, **changes: object) -> dict[str, object]:
    row: dict[str, object] = {
        "Id": mod_id,
        "Level": 1,
        "Domain": 36,
        "GenerationType": 1,
        "MaxLevel": 100,
        "Stat1Min": 0,
        "Stat1Max": 0,
        "Stat2Min": 0,
        "Stat2Max": 0,
        "Stat3Min": 0,
        "Stat3Max": 0,
        "Stat4Min": 0,
        "Stat4Max": 0,
    }
    row.update(changes)
    return row


def _mod_tables(
    root: Path,
    table: TableWriter,
    *,
    stats: list[dict[str, object]],
    mods: list[dict[str, object]],
    extra: dict[str, object] | None = None,
) -> None:
    values = extra or {}
    folder = root / "Data" / "StatDescriptions"
    folder.mkdir(parents=True, exist_ok=True)
    for name, body in cast("dict[str, str]", values.get("descriptions", {})).items():
        write_text(folder / name, body, encoding="utf-16")
    _write_rows(table, "Stats", _STATS, stats, 106)
    mod_types = cast("list[dict[str, object]] | None", values.get("mod_types"))
    if mod_types is not None:
        _write_rows(table, "ModType", _MODTYPES, mod_types, 41)
    buffs = cast("list[dict[str, object]] | None", values.get("buffs"))
    if buffs is not None:
        _write_rows(table, "BuffTemplates", _BUFFS, buffs, 155)
        _write_rows(
            table, "BuffDefinitions", {"Id": (0, "string")}, [{"Id": "Aura"}, {"Id": "Aura2"}], 367
        )
    _write_rows(table, "Mods", _MODS, mods, 693)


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


@pytest.mark.shared_cli
def test_client_choices_fail_closed_and_keep_tier_and_range_labels(
    poe2_tables: PoeTables, exporter_cli: ExporterCli
) -> None:
    root, table = poe2_tables
    table("KeywordPopups", "72x")
    table("AffinityTiers", "Qii", ("Lesser", 0, 0), ("Medium", 0, 0), ("Greater", 0, 0))
    table(
        "Affinities",
        "Q8xiQ156x",
        *(
            (tier, index, f"{label} {name} Affinity")
            for tier, label in enumerate(("Lesser", "Moderate", "Greater"))
            for index, name in ((2, "Glacial"), (1, "Molten"))
        ),
    )
    table("IndexableMonsterMods", "5i", (2, 0, 0, 0, 0), (1, 1, 0, 0, 0))
    modifiers = [
        _mod_row("Shrouded", Name="Shrouded"),
        _mod_row("Hungering", Name="TBD"),
        _mod_row("Affinity", Stat1=0, Stat1Min=1, Stat1Max=1),
        _mod_row("RandomAffinity", Stat1=0, Stat1Min=1, Stat1Max=2),
        _mod_row("Monster", Stat1=1, Stat1Min=1, Stat1Max=1),
        _mod_row("MonsterRowZero", Stat1=1, Stat1Min=2, Stat1Max=2),
        _mod_row("RandomMonster", Stat1=1, Stat1Min=1, Stat1Max=2),
        _mod_row("UnknownMonster", Stat1=1, Stat1Min=3, Stat1Max=3),
        _mod_row("UnknownRangeEndpoint", Stat1=1, Stat1Min=1, Stat1Max=3),
    ]
    _mod_tables(
        root,
        table,
        stats=[{"Id": "affinity"}, {"Id": "monster_choice"}],
        mods=modifiers,
        extra={
            "descriptions": {
                "tablet_stat_descriptions.csd": (
                    'description\n 1 affinity\n 1\n # "Grants {0}" medium_affinity 1\n'
                    'description\n 1 monster_choice\n 1\n # "Steal {0}" headhunter_indexable_monster_mod_name 1\n'
                )
            }
        },
    )

    def render(id_: str) -> str:
        result = exporter_cli("mod", "export", "--id", id_, "--patch", root.name)
        assert result.returncode == 0, result.stderr
        return str(ArticleTemplate.read(result.stdout, "Mod").fields["stat_text"])

    def rejects(id_: str, reason: str) -> None:
        result = exporter_cli("mod", "export", "--id", id_, "--patch", root.name)
        assert result.returncode == 1
        assert not result.stdout
        assert reason in result.stderr

    assert render("Affinity") == "Grants Moderate Molten Affinity"
    assert render("RandomAffinity") == "Grants a Moderate Affinity"
    assert render("Monster") == "Steal Hungering"
    assert render("MonsterRowZero") == "Steal Shrouded"
    assert render("RandomMonster") == "Steal a specific Monster Modifier"
    rejects("UnknownMonster", "unknown choice 3")
    rejects("UnknownRangeEndpoint", "unknown choice 3")
    table("IndexableMonsterMods", "5i", (1, 1, 0, 0, 0), (3, 0, 0, 0, 0))
    rejects("Monster", "incomplete choice index")
    table("IndexableMonsterMods", "5i", (1, 1, 0, 0, 0), (2, 0, 0, 0, 0), (2, 0, 0, 0, 0))
    rejects("Monster", "missing or duplicate choice 2")
    table("IndexableMonsterMods", "5i", (1, 1, 0, 0, 0), (2, 20, 0, 0, 0))
    rejects("Monster", "Unknown monster modifier row 20")
    null_integer = -0x1010102
    table("IndexableMonsterMods", "5i", (1, null_integer, 0, 0, 0))
    rejects("Monster", "ModsRow value is not an integer")
    table("IndexableMonsterMods", "5i", (null_integer, 1, 0, 0, 0))
    rejects("Monster", "Index value is not an integer")
    table("IndexableMonsterMods", "5i", (1, 1, 0, 0, 0), (2, 2, 0, 0, 0))
    rejects("Monster", "missing or duplicate choice 2")

    table("Affinities", "Q8xiQ156x", (0, 1, ""), (1, 1, "Moderate Molten Affinity"))
    assert render("Affinity") == "Grants Moderate Molten Affinity"
    table(
        "Affinities",
        "Q8xiQ156x",
        (1, 1, "Moderate Molten Affinity"),
        (1, 3, "Moderate Glacial Affinity"),
    )
    rejects("Affinity", "incomplete choice index")
    (root / "Data" / "Balance" / "AffinityTiers.datc64").unlink()
    table("Affinities", "Q8xiQ156x")
    rejects("Affinity", "unknown choice 1")


@pytest.mark.shared_native
@pytest.mark.usefixtures("native")
def test_mod_row_export_only_reads_selected_rows(
    command_io: Command,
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

    def cell(table: str, rowid: int, column: str) -> None:
        if table in {"Mods.dat64", "Stats.dat64", "ReminderText.dat64"}:
            reads.add((table, rowid, column))

    command_io.options["trace"] = ["cell"]
    command_io.service = service({"cell": cell})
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


@pytest.mark.shared_native
def test_mod_batch_keeps_id_indexes_for_the_other_builders(
    native: Native | None, tablet_patch: Path
) -> None:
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
    if native is not None:
        assert native(
            "client.mod_batch", str(tablet_patch), tablet_patch.name, 0, 1, "tablet_count"
        ) == [1, True, 0]


@pytest.mark.shared_cli
def test_mod_review_reports_missing_and_assumed_translations(
    poe2_tables: PoeTables, exporter_cli: ExporterCli
) -> None:
    root, table = poe2_tables
    _mod_tables(
        root,
        table,
        stats=[
            {"Id": "tablet_count", "IsPublic": 1},
            {"Id": "untranslated", "IsPublic": 1},
            {"Id": "private_stat", "IsPublic": 0},
        ],
        extra={
            "descriptions": {
                "tablet_stat_descriptions.csd": 'description\n 1 tablet_count\n 1\n # "Tablets {0}"\n'
            },
            "mod_types": [{"Name": "Private", "Stat": [2]}],
        },
        mods=[
            _mod_row("Missing", Stat1=1, Stat1Min=1, Stat1Max=2, Stat3=0, Stat3Min=4, Stat3Max=8),
            _mod_row("MappedPrivate", ModType=0, Stat1=2, Stat1Min=1, Stat1Max=2),
        ],
    )
    patch = root.name
    result = exporter_cli("mod", "export", "--rows", "0", "2", "--patch", patch, "--quiet")
    assert result.returncode == 0, result.stderr
    assert result.stderr == "Review mod_Missing.txt · Missing translation for untranslated\n"
    private = exporter_cli("mod", "export", "--id", "MappedPrivate", "--patch", patch, "--quiet")
    assert private.returncode == 0, private.stderr
    assert not private.stderr
    fields = ArticleTemplate.read(private.stdout, "Mod").fields
    assert fields["stat1_id"] == "private_stat"
    assert not fields["stat_text"]

    _mod_tables(
        root,
        table,
        stats=[{"Id": "tablet_count", "IsPublic": 1}],
        extra={
            "descriptions": {
                "tablet_stat_descriptions.csd": 'description\n 2 tablet_count companion\n 1\n # # "Tablets {0}"\n'
            }
        },
        mods=[_mod_row("Partial", Stat1=0, Stat1Min=4, Stat1Max=8)],
    )
    partial = exporter_cli("mod", "export", "--id", "Partial", "--patch", patch, "--quiet")
    assert partial.returncode == 0, partial.stderr
    assert partial.stderr == (
        "Review mod_Partial.txt · Translation assumed zero for missing inputs: companion\n"
    )
    assert ArticleTemplate.read(partial.stdout, "Mod").fields["stat_text"] == "Tablets (4-8)"


@pytest.mark.shared_cli
def test_mod_review_reports_conflicts_unfinished_and_unused_files(
    poe2_tables: PoeTables, exporter_cli: ExporterCli, tmp_path: Path
) -> None:
    root, table = poe2_tables
    _mod_tables(
        root,
        table,
        stats=[{"Id": "tablet_count", "IsPublic": 1}, {"Id": "untranslated", "IsPublic": 1}],
        extra={
            "descriptions": {
                "tablet_stat_descriptions.csd": 'description\n 1 tablet_count\n 1\n # "Tablets {0}"\n'
            }
        },
        mods=[
            _mod_row("Missing", Stat1=1, Stat1Min=9, Stat1Max=13, Stat3=0, Stat3Min=4, Stat3Max=8),
            _mod_row(
                "Unused",
                Stat1=0,
                Stat1Min=9,
                Stat1Max=13,
                Stat2=0,
                Stat2Min=4,
                Stat2Max=8,
                Name="[DNT-UNUSED]",
            ),
            _mod_row(
                "Unfinished",
                Stat1=0,
                Stat1Min=9,
                Stat1Max=13,
                Stat2=0,
                Stat2Min=4,
                Stat2Max=8,
                Name="[DNT]",
            ),
        ],
    )
    patch = root.name
    result = exporter_cli("mod", "export", "--rows", "0", "3", "--patch", patch, "--quiet")
    assert result.returncode == 0, result.stderr
    assert result.stderr == (
        "Review mod_Missing.txt · Missing translation for untranslated\n"
        "Review mod_Unused - unused.txt · Conflicting ranges for tablet_count; translation omitted. "
        "No modifier description for the client effect\n"
        "Review mod_Unfinished.txt · Conflicting ranges for tablet_count; translation omitted. "
        "Client marks the modifier as unfinished or unused. "
        "No modifier description for the client effect\n"
    )
    out = tmp_path / "out"
    result = exporter_cli(
        "mod", "export", "--rows", "0", "3", "--patch", patch, "--output-dir", out
    )
    assert result.returncode == 0, result.stderr
    assert sorted(p.name for p in out.iterdir()) == [
        "mod_Missing - review.txt",
        "mod_Unfinished - review.txt",
        "mod_Unused - unused - review.txt",
    ]
    assert "Check the 3 files marked 'review' for incomplete data." in result.stderr
    lua = tmp_path / "lua"
    result = exporter_cli(
        "mod",
        "export",
        "--rows",
        "0",
        "3",
        "--patch",
        patch,
        "--format",
        "lua",
        "--output-dir",
        lua,
    )
    assert result.returncode == 0, result.stderr
    assert sorted(p.name for p in lua.iterdir()) == [
        "mod_Missing - review.lua",
        "mod_Unfinished - review.lua",
        "mod_Unused - unused - review.lua",
    ]


@pytest.mark.shared_cli
def test_mod_review_reports_storage_modtype_grants_and_bounds(
    poe2_tables: PoeTables, exporter_cli: ExporterCli
) -> None:
    root, table = poe2_tables
    mods = [
        _mod_row("InactiveOk", ModType=0, Stat2Min=1, Stat2Max=5),
        _mod_row("InactiveBad", Stat2Min=1, Stat2Max=5),
        _mod_row("Mismatch", ModType=0, Stat1=1, Stat1Min=1, Stat1Max=2),
        _mod_row("Placeholder", ModType=1, Stat1=0, Stat1Min=4, Stat1Max=8, Name="TBD"),
        _mod_row("Level", ModType=1, Stat1=0, Stat1Min=4, Stat1Max=8, MaxLevel=0),
        _mod_row("TwoBuffs", BuffTemplate=0, BuffTemplate2=[1], Stat1=0, Stat1Min=5, Stat1Max=9),
        _mod_row("BuffOnly", BuffTemplate=1),
        _mod_row("MonsterMark", ModType=2, Stat1=4, Stat1Min=5, Stat1Max=9),
    ]
    _mod_tables(
        root,
        table,
        stats=[
            {"Id": "tablet_count", "IsPublic": 1},
            {"Id": "untranslated", "IsPublic": 1},
            {"Id": "private_stat", "IsPublic": 0},
            {"Id": "buff_stat", "IsPublic": 1},
            {"Id": "monster_stat", "IsPublic": 1},
        ],
        extra={
            "descriptions": {
                "tablet_stat_descriptions.csd": (
                    'description\n 1 tablet_count\n 1\n # "Tablets {0}"\n'
                    'description\n 1 monster_stat\n 1\n # "<Monster Mod> {0}"\n'
                )
            },
            "mod_types": [
                {"Name": "Empty", "Stat": []},
                {"Name": "Tablet", "Stat": [0]},
                {"Name": "Monster", "Stat": [4]},
            ],
            "buffs": [
                {"Id": "BuffT", "BuffDefinition": 0, "AuraRadius": 40, "Stats": [3]},
                {"Id": "BuffT2", "BuffDefinition": 1, "AuraRadius": 10, "Stats": []},
            ],
        },
        mods=mods,
    )
    result = exporter_cli("mod", "export", "--rows", "0", "8", "--patch", root.name, "--quiet")
    assert result.returncode == 0, result.stderr
    assert result.stderr == (
        "Review mod_InactiveBad.txt · Stat2 has a nonzero range but no stat ID (1, 5). "
        "No modifier description for the client effect\n"
        "Review mod_Mismatch.txt · Linked stats disagree with ModType. "
        "Missing translation for untranslated. No modifier description for the client effect\n"
        "Review mod_Level.txt · Invalid modifier level range\n"
        "Review mod_TwoBuffs.txt · Multiple granted buffs cannot share one wiki field\n"
        "Review mod_MonsterMark.txt · Client description has an unresolved monster modifier\n"
    )
    drafts = result.stdout.split("\n\n")
    assert len(drafts) == len(mods)
    placeholder = ArticleTemplate.read(drafts[3], "Mod").fields
    assert "name" not in placeholder
    assert placeholder["mod_type"] == "Tablet"
    assert placeholder["stat_text"] == "Tablets (4-8)"
    level = ArticleTemplate.read(drafts[4], "Mod").fields
    assert level["max_level"] == "0"
    two = ArticleTemplate.read(drafts[5], "Mod").fields
    assert two["granted_buff_id"] == "Aura"
    assert two["granted_buff_value"] == "40"
    buff_only = ArticleTemplate.read(drafts[6], "Mod").fields
    assert buff_only["granted_buff_id"] == "Aura2"
    assert buff_only["granted_buff_value"] == "10"
    assert not buff_only["stat_text"]
    monster = ArticleTemplate.read(drafts[7], "Mod").fields
    assert monster["stat_text"] == "<Monster Mod> (5-9)"


@pytest.mark.shared_cli
def test_mod_french_keyword_links_use_english_terms(
    poe2_tables: PoeTables, exporter_cli: ExporterCli
) -> None:
    root, table = poe2_tables
    _mod_tables(
        root,
        table,
        stats=[{"Id": "tablet_count", "IsPublic": 1}],
        extra={
            "descriptions": {
                "tablet_stat_descriptions.csd": (
                    'description\n 1 tablet_count\n 1\n # "{0} de [Strength|Force]"\n'
                    'lang "French"\n 1\n # "{0} de [Strength|Force]"\n'
                )
            }
        },
        mods=[_mod_row("French", Stat1=0, Stat1Min=5, Stat1Max=8)],
    )
    _write_keywords(root / "Data" / "Balance" / "KeywordPopups.datc64", [("Strength", "Strength")])
    _write_keywords(
        root / "Data" / "Balance" / "French" / "KeywordPopups.datc64", [("Strength", "Force")]
    )
    result = exporter_cli(
        "mod", "export", "--id", "French", "--patch", root.name, "--language", "French", "--quiet"
    )
    assert result.returncode == 0, result.stderr
    fields = ArticleTemplate.read(result.stdout, "Mod").fields
    assert fields["stat_text"] == "(5-8) de [[Strength|Force]]"


@pytest.mark.shared_cli
def test_mod_review_limit_and_debug(poe2_tables: PoeTables, exporter_cli: ExporterCli) -> None:
    root, table = poe2_tables
    _mod_tables(
        root,
        table,
        stats=[{"Id": "tablet_count", "IsPublic": 1}],
        extra={
            "descriptions": {
                "tablet_stat_descriptions.csd": 'description\n 1 tablet_count\n 1\n # "Tablets {0}"\n'
            }
        },
        mods=[_mod_row(f"M{i}") for i in range(6)],
    )
    args = ("mod", "export", "--rows", "0", "6", "--patch", root.name, "--quiet")
    result = exporter_cli(*args)
    assert result.returncode == 0, result.stderr
    expected = "".join(
        f"Review mod_M{i}.txt · No modifier description for the client effect\n" for i in range(5)
    )
    assert result.stderr == expected + "Review needed for 6 drafts. Use --debug for all reasons.\n"
    debug = exporter_cli(*args, "--debug")
    assert debug.returncode == 0, debug.stderr
    assert debug.stderr == "".join(
        f"Review mod_M{i}.txt · No modifier description for the client effect\n" for i in range(6)
    )


@pytest.mark.shared_cli
def test_mod_review_monster_defaults_cover_missing_and_heist_supplements(
    poe2_tables: PoeTables, exporter_cli: ExporterCli
) -> None:
    root, table = poe2_tables
    _mod_tables(
        root,
        table,
        stats=[
            {"Id": "compare_stat", "IsPublic": 1},
            {"Id": "extra_stat", "IsPublic": 1},
            {"Id": "missing_stat", "IsPublic": 1},
            {"Id": "map_gain", "IsPublic": 1},
            {"Id": "heist_contract_lockdown_timer_+%", "IsPublic": 1},
        ],
        extra={
            "descriptions": {
                "stat_descriptions.csd": (
                    'description\n 1 compare_stat\n 1\n # "Default {0}"\n'
                    'description\n 1 missing_stat\n 1\n # "Fallback {0}"\n'
                ),
                "monster_stat_descriptions.csd": (
                    'description\n 1 compare_stat\n 1\n # "Monster {0}"\n'
                    'description\n 1 extra_stat\n 1\n # "Game only {0}"\n'
                ),
                "map_stat_descriptions.csd": 'description\n 1 map_gain\n 1\n # "Waystones {0}"\n',
                "heist_equipment_stat_descriptions.csd": (
                    'description\n 1 heist_contract_lockdown_timer_+%\n 1\n # "Lockdown {0}"\n'
                ),
            }
        },
        mods=[
            _mod_row(
                "Monster",
                Domain=3,
                Stat1=0,
                Stat1Min=9,
                Stat1Max=13,
                Stat2=1,
                Stat2Min=4,
                Stat2Max=8,
                Stat3=2,
                Stat3Min=2,
                Stat3Max=5,
            ),
            _mod_row(
                "Heist",
                Domain=23,
                Stat1=3,
                Stat1Min=4,
                Stat1Max=8,
                Stat2=4,
                Stat2Min=9,
                Stat2Max=13,
            ),
        ],
    )
    result = exporter_cli("mod", "export", "--rows", "0", "2", "--patch", root.name, "--quiet")
    assert result.returncode == 0, result.stderr
    assert not result.stderr
    monster, heist = result.stdout.split("\n\n")
    fields = ArticleTemplate.read(monster, "Mod").fields
    assert fields["stat_text"].split("<br>") == [
        '<span class="tooltip" title="Default (9-13)">Monster (9-13)</span>',
        "Game only (4-8)",
        "Fallback (2-5) (Hidden)",
    ]
    assert ArticleTemplate.read(heist, "Mod").fields["stat_text"] == (
        "Waystones (4-8)<br>Lockdown (9-13)"
    )


@pytest.mark.parametrize(
    "case",
    [
        (4154, "monster_dropped_item_rarity_+%", "MapEndgameBossBonusRarity"),
        (9871, "dummy_stat_display_nothing", "LifeRegenerationAuraUniqueAmulet21"),
        (10304, "dummy_stat_display_nothing", "NearbyAlliesHaveFortifyUnique__1__"),
        (32449, "dummy_stat_display_nothing", "MemoryAltarContainsHarbinger"),
    ],
)
@pytest.mark.shared_cli
def test_mod_review_poe1_conflict_preserves_existing_file(
    poe1_data: str, exporter_cli: ExporterCli, tmp_path: Path, case: tuple[int, str, str]
) -> None:
    row, stat, mod_id = case
    output = tmp_path / "existing.wiki"
    write_text(output, "complete draft", encoding="utf-8")
    data = Path(poe1_data)
    if not data.is_absolute():
        data = Path(__file__).resolve().parents[2] / data
    result = exporter_cli(
        "mod",
        "export",
        "--game",
        "1",
        "--rows",
        str(row),
        str(row + 1),
        "--data-dir",
        str(data),
        "--quiet",
        "-o",
        output,
    )
    assert result.returncode == 1
    assert not result.stdout
    assert result.stderr == f"Error: Conflicting amounts for {stat} in {mod_id}\n"
    assert output.read_text(encoding="utf-8") == "complete draft"


@pytest.mark.shared_cli
def test_mod_poe1_keeps_repeated_equal_slots_and_one_description(
    poe1_data: str, exporter_cli: ExporterCli
) -> None:
    data = Path(poe1_data)
    if not data.is_absolute():
        data = Path(__file__).resolve().parents[2] / data
    result = exporter_cli(
        "mod",
        "export",
        "--game",
        "1",
        "--id",
        "MapPinnacleBossBonusRarity",
        "--data-dir",
        str(data),
        "--quiet",
    )
    assert result.returncode == 0, result.stderr
    fields = ArticleTemplate.read(result.stdout, "Mod").fields
    assert "<br>" not in fields["stat_text"]
    range_endpoints = 2
    assert fields["stat_text"].count("30000%") == range_endpoints
    for slot in range(1, 6):
        assert fields[f"stat{slot}_id"] == "monster_dropped_item_rarity_+%"
        assert fields[f"stat{slot}_min"] == fields[f"stat{slot}_max"] == "30000"
