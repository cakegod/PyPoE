"""PoE 1 draft selection through the CLI against synthetic DATC64 tables."""

import json
import re
from dataclasses import asdict
from typing import TYPE_CHECKING, Protocol, cast
lazy from pathlib import Path

import pytest
from mwparserfromhell import parse
lazy from mwparserfromhell.nodes import Template

from tests._exchange import Command, service
from tests.conftest import write_bytes, write_text

from . import pin_loose_tables

if TYPE_CHECKING:
    from collections.abc import Callable

    from ._typing import ExporterCli, PoeTables


class _Parsed(Protocol):
    def filter_templates(self) -> list[Template]: ...


class _Workers(Protocol):
    async def wait_for_complete(self) -> None: ...


def _templates(text: str) -> list[Template]:
    return cast("_Parsed", cast("object", parse(text))).filter_templates()


@pytest.fixture
def map_patch(poe1_tables: PoeTables) -> str:
    root, table = poe1_tables
    table(
        "MapSeries",
        "QQ88x",
        ("Map", "Original"),
        # Different IDs can share the same display name.
        ("Map2", "Archive"),
        ("MapAtlas", "Archive"),
        ("Necropolis", "Necropolis"),
        ("Mercenaries", "Mercenaries"),
        ("Faridun", "Mirage"),
    )
    table("ItemClasses", "QQ137x", ("MapKey", "Maps"), ("Map", "Maps"))
    # Id, class, size, name, inherited definition, drop level, null flavour reference.
    null = 0xFEFEFEFEFEFEFEFE
    table(
        "BaseItemTypes",
        "QQ8xiiQQiQ313x",
        ("Metadata/Items/Maps/MapKeyVaalTemple", 0, 1, 1, "Vaal Temple Map", "Base", 82, null),
        ("Metadata/Items/Maps/MapKeyBeach", 0, 1, 1, "Beach Map", "Base", 59, null),
        ("Metadata/Items/Maps/MapWorldsVaalTemple", 1, 1, 1, "Vaal Temple Map", "Base", 71, null),
        ("Metadata/Items/Maps/MapArcade", 1, 1, 1, "Arcade Map", "Base", 60, null),
        ("Metadata/Items/Maps/Map2Arcade", 1, 1, 1, "Arcade Map", "Base", 60, null),
        ("Metadata/Items/Maps/MapAtlasArcade", 1, 1, 1, "Arcade Map", "Base", 60, null),
    )
    write_text(
        root / "Base.it",
        'version 1\nextends "nothing"\nBase\n{\n tag = "map"\n}\n',
        encoding="utf-16",
    )
    # Key order differs from both base-item and tier order.
    table("MapKeys", "Q8xii?", (1, 2, 9, False), (0, 16, 5, True))
    table("MapTiers", "iii", (16, 83, 98), (2, 69, 87))
    # Older series use Maps: base, regular area, unique area, tier, generation.
    table(
        "Maps",
        "Q8xQ8xQ56xi36xi3x",
        (2, 0, 1, 9, 4),
        (3, 2, null, 1, 1),
        (4, 2, null, 3, 2),
        (5, 2, null, 4, 3),
    )
    # The Necropolis tier is 12, unlike the base tier of 9.
    table("MapSeriesTiers", "Q8xi72xi4xi16x", (0, 0, 12, 0))
    table("WorldAreas", "Q30xi604x", ("Temple", 68), ("UniqueTemple", 85), ("Arcade", 60))
    return root.name


@pytest.mark.parametrize(
    "case",
    [
        pytest.param(("Mirage", "Vaal Temple Map", "MapKeyVaalTemple", "16", "83")),
        pytest.param(("Mirage", "Beach Map", "MapKeyBeach", "2", "69")),
        pytest.param(("Necropolis", "Vaal Temple Map", "MapWorldsVaalTemple", "12", "79")),
        pytest.param(("Original", "Arcade Map", "MapArcade", "1", "68")),
    ],
)
@pytest.mark.shared_cli
def test_map_export_joins_the_selected_series_and_tier(
    map_patch: str,
    exporter_cli: ExporterCli,
    case: tuple[str, str, str, str, str],
) -> None:
    series, name, base, tier, level = case
    result = exporter_cli(
        "map", "export", name, "--patch", map_patch, "--series", series, "--quiet"
    )
    assert result.returncode == 0, result.stderr
    [item] = _templates(result.stdout)
    assert item.name.matches("Item")
    fields = {str(p.name).strip(): str(p.value).strip() for p in item.params}
    assert fields["metadata_id"] == "Metadata/Items/Maps/" + base
    assert fields["map_series"] == series
    assert (fields["map_tier"], fields["map_area_level"]) == (tier, level)


@pytest.mark.shared_cli
def test_off_atlas_tiers_come_from_series_columns_and_carry_forward(
    map_patch: str, poe1_tables: PoeTables, exporter_cli: ExporterCli
) -> None:
    _, table = poe1_tables
    worlds = ("Sanctuary", "HarbingerMid", "Hydra", "Trialmaster", "CourtyardOfWasting", "Beach")
    prefix = "Metadata/Items/Maps/MapWorlds"
    null = 0xFEFEFEFEFEFEFEFE
    table(
        "BaseItemTypes",
        "QQ8xiiQQiQ313x",
        *((prefix + name, 1, 1, 1, name, "Base", 70, null) for name in worlds),
    )
    table("Maps", "Q8xQ8xQ56xi36xi3x", *((i, 0, null, 9, 4) for i in range(len(worlds))))
    tiers = (
        (0, 17, 0),  # Sanctuary enters at Necropolis.
        (10, 0, 0),  # Harbinger and old guardians enter at MapWorlds.
        (16, 0, 0),
        (16, 0, 0),
        (0, 0, 16),  # Memory maps enter at Mercenaries.
        (0, 0, 0),  # Ordinary Beach is not exported with a zero tier.
    )
    table(
        "MapSeriesTiers",
        "Q8xi72xi4xi16x",
        *(
            (i, map_worlds, necropolis, mercenaries)
            for i, (map_worlds, necropolis, mercenaries) in enumerate(tiers)
        ),
    )

    def exported(series: str) -> list[tuple[str, int]]:
        result = exporter_cli("map", "export", "--all", "--patch", map_patch, "--series-id", series)
        assert result.returncode == 0, result.stderr
        return [
            (str(item.get("metadata_id").value).strip(), int(str(item.get("map_tier").value)))
            for item in _templates(result.stdout)
        ]

    assert exported("Necropolis") == [
        (prefix + name, tier) for name, tier in zip(worlds[:4], (17, 10, 16, 16), strict=True)
    ]
    assert exported("Mercenaries") == [
        (prefix + name, tier) for name, tier in zip(worlds[:5], (17, 10, 16, 16, 16), strict=True)
    ]


@pytest.mark.shared_cli
def test_complete_map_selection_keeps_each_requested_key_once(
    map_patch: str, exporter_cli: ExporterCli
) -> None:
    names = ("Vaal Temple Map", "Beach Map", "Vaal Temple Map")
    result = exporter_cli("map", "export", *names, "--patch", map_patch, "--quiet")
    assert result.returncode == 0, result.stderr
    items = _templates(result.stdout)
    assert sorted(str(item.get("name").value).strip() for item in items) == sorted(set(names))


@pytest.mark.parametrize(
    "case",
    [
        pytest.param(("Mirage", "Vaal Temple Map", "Beaach Map")),
        pytest.param(("Necropolis", "Vaal Temple Map", "Beach Map")),
        pytest.param(("Original", "Arcade Map", "Vaal Temple Map")),
    ],
)
@pytest.mark.shared_cli
def test_incomplete_map_selection_preserves_the_previous_draft(
    map_patch: str,
    exporter_cli: ExporterCli,
    tmp_path: Path,
    case: tuple[str, str, str],
) -> None:
    series, valid, missing = case
    target = tmp_path / "maps.wiki"
    write_text(target, "complete draft", encoding="utf-8")
    args = ("--patch", map_patch, "--series", series, "--quiet")
    result = exporter_cli("map", "export", valid, missing, *args, "-o", target)
    assert result.returncode == 1
    assert not result.stdout
    assert missing in result.stderr
    assert series in result.stderr
    assert target.read_text(encoding="utf-8") == "complete draft"


@pytest.mark.shared_cli
def test_missing_map_is_reported_before_any_images_or_split_files(
    map_patch: str, exporter_cli: ExporterCli, tmp_path: Path
) -> None:
    output = tmp_path / "drafts"
    images = tmp_path / "images"
    args = ("--images-dir", images, "--output-dir", output, "--patch", map_patch, "--quiet")
    result = exporter_cli("map", "export", "Vaal Temple Map", "Absent Map", *args)
    assert result.returncode == 1
    assert not result.stdout
    assert "Absent Map" in result.stderr
    assert not images.exists()
    assert not output.exists()


@pytest.mark.parametrize(
    "case",
    [
        pytest.param((("--series-id", "Unknown"), 2, "--kind series")),
        pytest.param((("--series", "Mirage"), 2, "--kind series")),
        pytest.param((("--series-id", ""), 2, "--kind series")),
        pytest.param((("--all-series",), 2, "--kind series")),
        pytest.param((("Beach Map",), 2, "map items")),
        pytest.param((("--all",), 2, "map items")),
    ],
)
@pytest.mark.shared_cli
def test_series_catalogue_rejects_selectors_before_replacing_a_draft(
    map_patch: str,
    exporter_cli: ExporterCli,
    tmp_path: Path,
    case: tuple[tuple[str, ...], int, str],
) -> None:
    selection, status, hint = case
    target = tmp_path / "map_series.lua"
    write_text(target, "existing draft", encoding="utf-8")
    args = ("map", "export", "--kind", "series", "--patch", map_patch, "--quiet")
    result = exporter_cli(*args, *selection, "-o", target)
    assert result.returncode == status
    assert not result.stdout
    assert hint in result.stderr
    assert target.read_text(encoding="utf-8") == "existing draft"


@pytest.mark.shared_cli
def test_map_catalogue_lists_every_series_and_atlas_honours_the_filter(
    map_patch: str, exporter_cli: ExporterCli
) -> None:
    args = ("map", "export", "--patch", map_patch, "--quiet", "--kind")
    catalogue = exporter_cli(*args, "series")
    assert catalogue.returncode == 0, catalogue.stderr
    assert re.findall(r'id = "([^"]+)"', catalogue.stdout) == [
        "Map",
        "Map2",
        "MapAtlas",
        "Necropolis",
        "Mercenaries",
        "Faridun",
    ]

    atlas = exporter_cli(*args, "atlas", "--series-id", "Necropolis")
    assert atlas.returncode == 0, atlas.stderr
    assert atlas == exporter_cli(*args, "atlas", "--series", "Necropolis")
    assert re.findall(r'series_id = "([^"]+)"', atlas.stdout) == ["Necropolis", "Necropolis"]
    assert re.findall(r'area_id = "([^"]+)"', atlas.stdout) == ["Temple", "UniqueTemple"]


@pytest.mark.shared_native
@pytest.mark.usefixtures("native")
def test_historical_map_and_atlas_share_the_selected_tier(
    command_io: Command, map_patch: str, exporter_cli: ExporterCli, monkeypatch: pytest.MonkeyPatch
) -> None:
    from pypoe.wiki.poe1.maps import MapsParser

    expected_tiers = 2
    reads = 0
    tier = cast(
        "Callable[[MapsParser, object, object], int]", vars(MapsParser)["_get_map_series_tier"]
    )

    def counted(parser: MapsParser, row: object, series: object) -> int:
        nonlocal reads
        reads += 1
        return tier(parser, row, series)

    monkeypatch.setattr(MapsParser, "_get_map_series_tier", counted)

    def tier_read() -> None:
        nonlocal reads
        reads += 1

    command_io.options["trace"] = ["tier"]
    command_io.service = service({"tier": tier_read})
    args = ("map", "export", "--patch", map_patch, "--series-id", "Necropolis", "--quiet")
    items = exporter_cli(*args, "Vaal Temple Map")
    assert items.returncode == 0, items.stderr
    [item] = _templates(items.stdout)
    assert str(item.get("map_tier").value).strip() == "12"
    item_reads, reads = reads, 0
    atlas = exporter_cli(*args, "--kind", "atlas")
    assert atlas.returncode == 0, atlas.stderr
    assert atlas.stdout.count("tier_0 = 12") == expected_tiers
    assert (item_reads, reads) == (1, 1)


@pytest.mark.shared_cli
def test_legacy_series_has_no_atlas_export(map_patch: str, exporter_cli: ExporterCli) -> None:
    result = exporter_cli(
        "map", "export", "--patch", map_patch, "--kind", "atlas", "--series-id", "Map2"
    )
    assert result.returncode == 1
    assert not result.stdout
    assert "No Atlas node data for legacy map series Archive" in result.stderr


@pytest.mark.shared_native
@pytest.mark.usefixtures("terminal_session")
async def test_tui_selects_series_by_id_for_drafts_and_comparisons(
    map_patch: str,
    poe1_tables: PoeTables,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    pytest.importorskip("textual")
    from pypoe.tui.choices import ActionMenu
    from pypoe.tui.session import Session, Source
    from pypoe.tui.shell import Shell
    from pypoe.tui.wiki_updates import WikiTask

    root, _ = poe1_tables
    monkeypatch.chdir(tmp_path)
    session = Session(offline=True)
    session.source = Source(1, root, map_patch)
    snapshot = tmp_path / "pages.jsonl"
    snapshot.touch()
    session.wiki_copy = snapshot
    app = Shell(session=session)

    async with app.run_test(size=(110, 30)) as pilot:
        for topic, export in (("map", False), ("atlas", True), ("map-series", True)):
            form = WikiTask(session.source, topic, export=export)
            await app.push_screen(form)
            if topic != "map-series":
                form.actions.restore("series")
                await pilot.press("enter")
                workers = cast("_Workers", cast("object", app.workers))
                await workers.wait_for_complete()
                await pilot.pause()
                assert isinstance(app.screen, ActionMenu), form.status.content
                if topic == "map":
                    await pilot.press(*"archive")
                    assert {o.id for o in app.screen.actions.options} == {"Map2", "MapAtlas"}
                    key = "Map2"
                else:
                    assert "Map2" not in {o.id for o in app.screen.actions.options}
                    key = "Necropolis"
                app.screen.actions.restore(key)
                await pilot.press("enter")
                assert app.screen is form
                assert form.series_id == key
                argv = form.request().argv
                assert argv[argv.index("--series-id") + 1] == key
            else:
                assert "series" not in {o.id for o in form.actions.options}
            job = form.request()
            if export:
                result = await app.runner(job.argv)
                assert result.returncode == 0, result.stderr
                [lua] = job.directory.glob("*.lua")
                assert "Necropolis" in lua.read_text()
            await pilot.press("escape")


def _check_map_review(
    exporter_cli: ExporterCli,
    args: tuple[object, ...],
    state: Path,
    map_patch: str,
    expected: tuple[str, str, str, str],
) -> None:
    from pypoe.wiki.release.review import Review
    from pypoe.wiki.sites import POE1

    title, current, series, atlas = expected
    result = exporter_cli(
        *args, "--topic", "map", "--topic", "map-series", "--topic", "atlas", "--run-id", "maps"
    )
    assert result.returncode == 0, result.stderr
    folder = POE1.state(state) / map_patch / "maps"
    review = Review.read(folder)
    assert review.completed, review.errors
    assert review.report["series_id"] == "Necropolis"
    assert review.report["generated"] == {"maps": 1, "map-series": 1, "atlas-nodes": 1}
    rows = (
        cast("dict[str, object]", json.loads(line))
        for line in (folder / "plan.jsonl").read_text().splitlines()
    )
    proposals = {cast("str", row["title"]): cast("str", row["after"]) for row in rows}
    assert proposals == {
        title: "Lead\n" + current + "Notes",
        "Module:Atlas/map series": series.strip(),
        "Module:Atlas/nodes Necropolis": atlas.strip(),
    }, [row.detail() for row in review.problems]
    details = exporter_cli("wiki", "review", folder, "--page", title)
    assert details.returncode == 0
    assert "map_tier" in details.stdout
    refused = exporter_cli("wiki", "review", folder, "--approve-all")
    assert refused.returncode
    assert not list(folder.glob("approval*.json"))

    # A saved subset rechecks only the selected series and Lua, with no second proposal for maps.
    selected = [row for row in review.changes if row.topic == "atlas-nodes"]
    marks = review.save_selection(selected)
    result = exporter_cli(
        *args,
        "--topic",
        "atlas",
        "--run-id",
        "selected",
        "--marks",
        marks.path,
        "--marks-sha256",
        marks.digest,
    )
    assert result.returncode == 0, result.stderr
    recheck = Review.read(folder.parent / "selected")
    assert recheck.completed
    assert recheck.report["generated"] == {"atlas-nodes": 1}
    [row] = recheck.changes
    assert row.digest == selected[0].digest


@pytest.mark.shared_cli
def test_map_comparison_preserves_prose_and_saves_exact_series_lua(
    map_patch: str, poe1_tables: PoeTables, exporter_cli: ExporterCli, tmp_path: Path
) -> None:
    from pypoe.wiki.api import Snapshot

    root, _ = poe1_tables
    pin_loose_tables(root)
    local = ("map", "export", "--quiet", "--patch", map_patch)
    series = exporter_cli(*local, "--kind", "series").stdout
    atlas = exporter_cli(*local, "--kind", "atlas", "--series-id", "Necropolis").stdout
    current = exporter_cli(*local, "--all", "--series-id", "Necropolis").stdout
    old = re.sub(r"(map_tier\s*=\s*)12", r"\g<1>9", current)
    assert old != current
    title = "Map:Vaal Temple Map (Necropolis)"
    copy = tmp_path / "copy.jsonl"
    pages = [
        Snapshot(title, 8, 77, "Lead\n" + old + "Notes", "now", 10016),
        Snapshot("Module:Atlas/map series", 0, 0, "", "now", 828),
        Snapshot("Module:Atlas/nodes Necropolis", 0, 0, "", "now", 828),
    ]
    write_text(copy, "".join(json.dumps(asdict(p)) + "\n" for p in pages))
    state = tmp_path / "reviews"
    args = (
        "wiki",
        "compare",
        "--game",
        "1",
        "--data-dir",
        root,
        "--offline",
        "--wiki-snapshot",
        copy,
        "--state-dir",
        state,
        "--series-id",
        "Necropolis",
        "--create",
    )
    _check_map_review(exporter_cli, args, state, map_patch, (title, current, series, atlas))


@pytest.mark.shared_native
@pytest.mark.usefixtures("inventory_backend")
def test_wiki_inventory_uses_the_same_series_destinations_and_lua(
    map_patch: str, poe1_tables: PoeTables, exporter_cli: ExporterCli, tmp_path: Path
) -> None:
    from pypoe.export.context import DataContext
    from pypoe.game.formats.identity import Language
    from pypoe.wiki.inventory import build_inventory

    root, _ = poe1_tables
    context = DataContext(str(root), Language("English"), map_patch, game=1)
    topics = {"maps", "map-series", "atlas-nodes"}
    inventory = build_inventory(context, topics, tmp_path, "", series_id="Necropolis")
    assert not inventory.failures
    assert set(inventory.pages) == topics
    [legacy] = inventory.pages["maps"]
    assert legacy.titles == ("Map:Vaal Temple Map (Necropolis)", "Map:Vaal Temple Map")
    assert legacy.identity == ("maps", "Metadata/Items/Maps/MapWorldsVaalTemple#Necropolis")
    [series] = inventory.pages["map-series"]
    [atlas] = inventory.pages["atlas-nodes"]
    assert series.title == "Module:Atlas/map series"
    assert atlas.title == "Module:Atlas/nodes_Necropolis"
    for draft, args in (
        (legacy, ["--all", "--series-id", "Necropolis"]),
        (series, ["--kind", "series"]),
        (atlas, ["--kind", "atlas", "--series-id", "Necropolis"]),
    ):
        local = exporter_cli("map", "export", "--quiet", "--patch", map_patch, *args)
        assert draft.game == 1
        assert draft.text == local.stdout.strip()
    targets = {"maps": {"Metadata/Items/Maps/MapKeyBeach#Faridun"}}
    current = build_inventory(context, {"maps"}, tmp_path, "", targets=targets)
    [beach] = current.pages["maps"]
    assert beach.title == "Beach Map"
    assert beach.identity[1] in targets["maps"]


@pytest.mark.parametrize(
    ("selection", "status", "hint"),
    [
        (("--all", "--series-id", "Missing"), 1, "--kind series"),
        (("--kind", "atlas", "--series", "Missing"), 1, "--kind series"),
        (("--all", "--series", "Mirage", "--series", "Necropolis"), 2, "--series"),
        (
            ("--kind", "atlas", "--series-id", "Faridun", "--series-id", "Necropolis"),
            2,
            "--series-id",
        ),
    ],
)
@pytest.mark.shared_cli
def test_invalid_map_series_points_to_the_selector(
    map_patch: str,
    exporter_cli: ExporterCli,
    selection: tuple[str, ...],
    status: int,
    hint: str,
) -> None:
    result = exporter_cli("map", "export", *selection, "--patch", map_patch, "--quiet")
    assert result.returncode == status
    assert not result.stdout
    assert hint in result.stderr
    assert "KeyError" not in result.stderr
    if status == 1:
        assert selection[-1] in result.stderr


@pytest.mark.shared_cli
def test_series_id_disambiguates_maps_with_the_same_series_name(
    map_patch: str, exporter_cli: ExporterCli
) -> None:
    args = ("map", "export", "Arcade Map", "--patch", map_patch, "--quiet")
    ambiguous = exporter_cli(*args, "--series", "Archive")
    assert ambiguous.returncode == 1
    assert not ambiguous.stdout
    assert all(word in ambiguous.stderr for word in ("Archive", "--series-id", "Map2", "MapAtlas"))
    for series_id in ("Map2", "MapAtlas"):
        result = exporter_cli(*args, "--series-id", series_id)
        assert result.returncode == 0, result.stderr
        [item] = _templates(result.stdout)
        assert (
            str(item.get("metadata_id").value).strip() == f"Metadata/Items/Maps/{series_id}Arcade"
        )


@pytest.mark.parametrize(
    "case",
    [
        pytest.param((b"*missing.dds", "missing.dds")),
        pytest.param((b"*icon.dds", "Cyclic DDS alias:")),
        pytest.param((b"*second.dds", "Cyclic DDS alias:")),
        pytest.param((b"\x80\x00\x00\x00broken", "brotli")),
    ],
    ids=["missing-target", "self-link", "two-link-cycle", "broken-compression"],
)
@pytest.mark.shared_cli
def test_missing_or_unreadable_icon_preserves_previous_dds(
    map_patch: str,
    poe1_tables: PoeTables,
    exporter_cli: ExporterCli,
    tmp_path: Path,
    case: tuple[bytes, str],
) -> None:
    root, table = poe1_tables
    replacement, error = case
    table("ItemVisualIdentity", "QQ604x", ("FixtureIcon", "icon.dds"))
    write_bytes(root / "icon.dds", b"*target.dds")
    write_bytes(root / "second.dds", b"*icon.dds")
    target = root / "target.dds"
    write_bytes(target, b"DDS " + bytes(124))
    args = ("map", "export", "Arcade Map", "--series-id", "Map", "--patch", map_patch)
    images = tmp_path / "images"
    first = exporter_cli(*args, "--images-dir", images)
    assert first.returncode == 0, first.stderr
    [image] = images.glob("*.dds")
    original = image.read_bytes()
    assert original == target.read_bytes()

    write_bytes(root / "icon.dds", replacement)
    collision = exporter_cli(*args, "--images-dir", images, "--quiet")
    assert collision.returncode == 1
    assert error in collision.stderr
    assert "already exists" not in collision.stderr
    assert image.read_bytes() == original
    retry = tmp_path / "new artwork"
    repeat = exporter_cli(*args, "--images-dir", retry, "--quiet")
    assert not retry.exists()
    assert repeat.returncode == 1
    assert not repeat.stdout
    assert error in repeat.stderr
    assert "recursion" not in repeat.stderr


@pytest.mark.shared_native
@pytest.mark.usefixtures("native")
def test_page_write_failure_leaves_no_artwork(
    command_io: Command,
    map_patch: str,
    poe1_tables: PoeTables,
    exporter_cli: ExporterCli,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    root, table = poe1_tables
    table("ItemVisualIdentity", "QQ604x", ("FixtureIcon", "icon.dds"))
    write_bytes(root / "icon.dds", b"DDS " + bytes(124))
    images = tmp_path / "artwork"
    draft = tmp_path / "draft.wiki"

    def fail_write(*_args: object, **_kwargs: object) -> None:
        raise OSError("Draft write failed")

    monkeypatch.setattr("pypoe.cli.commands.export.write_output", fail_write)
    command_io.service = service({"write": fail_write})
    command_io.options["hooks"] = ["write"]
    result = exporter_cli(
        "map",
        "export",
        "Arcade Map",
        "--series-id",
        "Map",
        "--patch",
        map_patch,
        "--images-dir",
        images,
        "-o",
        draft,
    )
    assert result.returncode == 1
    assert "Draft write failed" in result.stderr
    assert not draft.exists()
    assert not images.exists()
