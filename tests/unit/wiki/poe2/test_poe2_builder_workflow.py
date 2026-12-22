import json
from collections import UserDict
from collections.abc import Callable, Iterable, Iterator, Mapping, Sequence
from dataclasses import asdict, dataclass, replace
from typing import TYPE_CHECKING, Protocol, cast, overload, runtime_checkable

import msgspec
import pytest

from pypoe.cli.frontend import main_cli
from pypoe.export import batch
from pypoe.export import context as export_context
from pypoe.export.context import DataContext, get_language, use_data_context
from pypoe.export.jobs import release_jobs
from pypoe.game.formats.identity import Language
from pypoe.game.formats.translations import (
    PartialTagMatchWarning,
    TranslationQuantifier,
    TranslationQuantifierHandler,
)
from pypoe.game.schemas.fields import TableSpec
from pypoe.game.source import manifest
from pypoe.support.settings import config
from pypoe.wiki.api import Snapshot
from pypoe.wiki.assets import article_art
from pypoe.wiki.contract import bulk_export, release_preview
from pypoe.wiki.item_rules import ItemRule
from pypoe.wiki.poe2.article import article_fields
from pypoe.wiki.poe2.items import ItemsParser
from pypoe.wiki.release.contracts import merge
from pypoe.wiki.release.tooltips import TooltipReview
lazy from tests._native import Native

from ._access import get_attribute, set_attribute
from ._checks import expect_result
from ._io import write_bytes as _write_bytes
from ._io import write_text as _write_text

if TYPE_CHECKING:
    from pathlib import Path

    from pypoe.export.draft import Draft
    from pypoe.game.formats.dat import IndexMap
    from pypoe.wiki.selection import Row
    from tests.conftest import CliResult


TWO = 2
THREE = 3


class ItemRow(UserDict[str, object]):
    rowid: int = 0


class Table:
    specification: TableSpec
    table_data: Table
    table_rows: int
    _index: dict[str, object]
    _rows: list[ItemRow]

    def __init__(
        self,
        rows: Iterable[Mapping[str, object]] = (),
        **indexes: object,
    ) -> None:
        self._rows = [row if isinstance(row, ItemRow) else ItemRow(row) for row in rows]
        self.specification = TableSpec()
        self.table_data = self
        self.table_rows = len(self._rows)
        self._index = indexes

    @property
    def index(self) -> dict[str, object]:
        return self._index

    def __iter__(self) -> Iterator[ItemRow]:
        return iter(self._rows)

    def __len__(self) -> int:
        return len(self._rows)

    @overload
    def __getitem__(self, item: int) -> ItemRow: ...

    @overload
    def __getitem__(self, item: slice) -> list[ItemRow]: ...

    def __getitem__(self, item: int | slice) -> ItemRow | list[ItemRow]:
        return self._rows[item]

    def append(self, row: Mapping[str, object]) -> None:
        self._rows.append(row if isinstance(row, ItemRow) else ItemRow(row))
        self.table_rows = len(self._rows)

    def extend(self, rows: Iterable[Mapping[str, object]]) -> None:
        self._rows.extend(row if isinstance(row, ItemRow) else ItemRow(row) for row in rows)
        self.table_rows = len(self._rows)

    def build_index(self, column: str) -> None:
        groups: dict[object, list[ItemRow]] = {}
        for row in self._rows:
            groups.setdefault(row[column], []).append(row)
        self._index[column] = groups

    def ensure_index(self, column: str) -> None:
        if column not in self._index:
            self.build_index(column)


def item_row(
    name: str, path: str, item_class: str, *, rowid: int = 0, drop_level: int = 14
) -> ItemRow:
    item = ItemRow(
        Name=name,
        Id="Metadata/Items/Test/" + path,
        ItemClass={"Id": item_class},
        Width=1,
        Height=3,
        FlavourText=None,
        DropLevel=drop_level,
        InheritsFrom="Metadata/Items/Test/Base",
        TagsKeys=[],
        Implicit_Mods=[],
    )
    item.rowid = rowid
    return item


@runtime_checkable
class _TableStore(Protocol):
    def add(self, name: str, *rows: Mapping[str, object]) -> Table: ...

    def __getitem__(self, name: str) -> Table: ...

    def __setitem__(self, name: str, value: Table) -> None: ...

    def __delitem__(self, name: str) -> None: ...


def _tables(context: DataContext) -> _TableStore:
    return cast("_TableStore", cast("object", context.rr))


def _rows(values: Iterable[object]) -> Sequence[Row]:
    return cast("Sequence[Row]", cast("object", list(values)))


def _private(obj: object, name: str) -> object:
    return get_attribute(obj, name)


def _load_json(data: str | bytes) -> dict[str, object]:
    parsed = msgspec.json.decode(data, type=object)
    assert isinstance(parsed, dict)
    return cast("dict[str, object]", cast("dict[object, object]", parsed))


def _context_factory(context: DataContext) -> Callable[..., DataContext]:
    def make(*args: object, **kwargs: object) -> DataContext:
        del args, kwargs
        return context

    return make


def _digest(*_: object) -> str:
    return "b" * 64


def _keyword_target(key: str, display: str) -> str:
    del display
    return key


@pytest.fixture
def item_context(
    tmp_path: Path, dat_tables: Callable[[object], _TableStore]
) -> Callable[..., DataContext]:
    def make(*items: ItemRow, patch: str | None = None) -> DataContext:
        context = export_context.DataContext(str(tmp_path), Language("English"), patch)
        tables = dat_tables(context.specification)
        set_attribute(context, "rr", tables)
        tables["BaseItemTypes.dat64"] = Table(items)
        expect_result(tables.add("ItemInherentSkills.dat64"))
        base = tmp_path / "Metadata/Items/Test/Base.it"
        base.parent.mkdir(parents=True, exist_ok=True)
        _write_text(
            base, 'version 1\nextends "nothing"\nBase\n{\n tag = "test"\n}\n', encoding="utf-16"
        )
        context.quantifiers = {}
        return context

    return make


@pytest.fixture
def item_data(
    item_context: Callable[..., DataContext], request: pytest.FixtureRequest
) -> DataContext:
    item = item_row("Fixture Sceptre", "Sceptre", "Sceptre")
    context = item_context(item, patch=getattr(request, "param", None))
    effect = _tables(context).add("GrantedEffects.dat64", {"Id": "FixtureSpellPlayer"})[0]
    expect_result(_tables(context).add("ItemSpirit.dat64", {"BaseItemType": 0, "SpiritGranted": 0}))
    expect_result(
        _tables(context).add(
            "ItemInherentSkills.dat64",
            {"BaseItemType": 0, "SkillsGranted": [{"GemEffects": [{"GrantedEffect": effect}]}]},
        )
    )
    expect_result(
        _tables(context).add("GrantedEffectsPerLevel.dat64", {"GrantedEffect": effect, "Level": 40})
    )
    return context


@pytest.mark.shared_native
def test_language_defaults_to_english_when_unset(
    native: Native | None, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delitem(config.option, "language", raising=False)
    assert get_language() == "English"
    if native is not None:
        assert native("settings.language", None) == "English"


@pytest.mark.shared_native
def test_wiki_builders_share_translations_in_the_selected_language(
    native: Native | None, tmp_path: Path
) -> None:
    context = export_context.DataContext(str(tmp_path), Language("French"))
    cache = context.translation_cache()
    assert cache.language == "French"
    assert cache.share_includes
    assert context.translation_cache(language="French") is cache
    custom = context.translation_cache(merge_with_custom_file=True)
    assert custom.language == "French"
    assert custom.share_includes
    assert custom is not cache
    if native is not None:
        assert native("csd.context", ["French", "French", "French"], [False, False, True]) == [
            ["French", True, 0],
            ["French", True, 0],
            ["French", True, 1],
        ]


@pytest.mark.shared_native
@pytest.mark.usefixtures("client_commands")
def test_ascendancy_export_only_needs_its_own_table(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    context = export_context.DataContext(str(tmp_path), Language("English"), "1.0.0.1")
    context.quantifiers = {}
    set_attribute(
        context,
        "rr",
        {
            "Ascendancy.dat": Table(
                [
                    {
                        "Name": "Deadeye",
                        "Id": "Ranger1",
                        "Disabled": False,
                        "FlavourText": "Aim true.",
                    }
                ]
            )
        },
    )
    monkeypatch.setattr(export_context, "DataContext", _context_factory(context))
    assert main_cli(["ascendancy", "export", "--all", "--data-dir", str(tmp_path)]) == 0
    result = capsys.readouterr().out
    assert "|name = Deadeye" in result
    assert "|flavour_text = ''Aim true.''" in result


@pytest.mark.parametrize(
    ("item_data", "required_intelligence"),
    [("0.5.5.10", None), ("1.0.0.1", "18")],
    indirect=["item_data"],
)
@pytest.mark.shared_native
@pytest.mark.usefixtures("client_commands")
def test_single_and_batch_item_builders_render_same_page(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    item_data: DataContext,
    required_intelligence: str | None,
    exporter_cli: Callable[..., CliResult],
) -> None:
    expect_result(
        _tables(item_data).add(
            "AttributeRequirements.dat64",
            {"BaseItemType": 0, "ReqStr": 0, "ReqInt": 18, "ReqDex": 0},
        )
    )
    job = next(release_jobs())
    command = batch.Batch([job])
    monkeypatch.setenv("PYPOE2_DATA_DIR", str(tmp_path))
    monkeypatch.setattr(export_context, "DataContext", _context_factory(item_data))
    # The fixture exposes both spellings read by the two layers, as the real
    # RelationalReader would via its table resolver.
    _tables(item_data)["BaseItemTypes.datc64"] = _tables(item_data)["BaseItemTypes.dat64"]
    _tables(item_data)["BaseItemTypes.dat"] = _tables(item_data)["BaseItemTypes.dat64"]
    target = tmp_path / "item.wiki"
    result = exporter_cli("item", "export", "--rows", "0", "1", "-o", target)
    assert result.returncode == 0, result.stderr
    single = target.read_text(encoding="utf-8").rstrip("\n")

    output = tmp_path / "batch"
    assert command.run(fail_fast=True, directory=output) == 0
    [page] = output.glob("*.wiki")
    assert page.read_text(encoding="utf-8") == single
    fields = article_fields(single)
    assert fields["spirit"] == "0"
    assert fields["inherent_skill1_id"] == "FixtureSpellPlayer"
    assert fields["inherent_skill1_max_level"] == "20"
    assert "inherent_skill1_min_level" not in fields
    assert fields.get("required_intelligence") == required_intelligence
    assert not fields.keys() & {"required_strength", "required_dexterity"}


@pytest.mark.parametrize(("english", "icon"), [(True, "StarStaff"), (False, "SceptreÉtoilé")])
@pytest.mark.shared_native
@pytest.mark.usefixtures("item_backend")
def test_localized_item_icon_matches_exported_filename(
    item_data: DataContext, tmp_path: Path, *, english: bool, icon: str
) -> None:
    source, args = next(release_jobs()).open(item_data, english_file_link=english)
    assert isinstance(source, ItemsParser)
    source.lang = Language("French")
    item = _tables(item_data)[source.table_name][0]
    art = {"DDSFile": "icon.dds", "Composition": None}
    item.update(Name="Sceptre:Étoilé", ItemVisualIdentity=art)
    set_attribute(
        source, "english_reader", {source.table_name: Table([ItemRow(item, Name="Staff")])}
    )
    set_attribute(source, "_rules", {str(item["Id"]): ItemRule(page="Star:Staff")})
    _write_bytes(tmp_path / "icon.dds", b"fixture")
    args = replace(args, store_images=True, convert_images="md5sum")

    [page] = source.export(args, _rows([item]))
    assert page.title == "Sceptre:Étoilé"
    assert f"|inventory_icon = {icon}" in page.text
    assert (tmp_path / "img" / f"{icon} inventory icon.md5sum").is_file()


@pytest.mark.parametrize(
    ("override", "expected"),
    [({}, "Staff"), ({"name": "Wand"}, "Wand"), ({"icon": "Star"}, "Star")],
)
@pytest.mark.shared_native
@pytest.mark.usefixtures("item_backend")
def test_english_art_never_renames_localized_items(
    item_data: DataContext, override: dict[str, str], expected: str
) -> None:
    source, args = next(release_jobs()).open(item_data)
    assert isinstance(source, ItemsParser)
    source.lang = Language("French")
    item = _tables(item_data)[source.table_name][0]
    item["Name"] = "Bâton"
    set_attribute(
        source, "english_reader", {source.table_name: Table([ItemRow(item, Name="Staff")])}
    )
    set_attribute(
        source,
        "_rules",
        {str(item["Id"]): ItemRule(name=override.get("name"), icon=override.get("icon"))},
    )
    [page] = source.export(args, _rows([item]))
    assert page.fields
    assert page.fields["name"] == page.title == "Bâton"
    assert page.fields["inventory_icon"] == expected


@pytest.mark.shared_cli
def test_standalone_uniques_needs_no_game_data(exporter_cli: Callable[..., CliResult]) -> None:
    result = exporter_cli("unique", "export", "Widowhail")
    assert result.returncode == 0, result.stdout + result.stderr
    assert "|name" in result.stdout
    assert "Widowhail" in result.stdout


def _first_quantifier(value: object) -> str:
    del value
    return "first"


def _second_quantifier(value: object) -> str:
    del value
    return "second"


@pytest.mark.shared_native
def test_exports_keep_data_dependent_quantifiers_in_their_own_context(
    native: Native | None, tmp_path: Path
) -> None:
    first = export_context.DataContext(
        str(tmp_path / "first"), Language("French"), "3.30.0.9.2", game=1
    )
    second = export_context.DataContext(str(tmp_path / "second"), Language("English"), "1.0.0.4.3")
    first.quantifiers = {}
    second.quantifiers = {}
    handler = TranslationQuantifierHandler()
    name = "passive_hash"
    global_quantifier = handler.handlers[name]

    lookup_quantifier = cast("Callable[[str], object]", _private(handler, "_lookup_quantifier"))
    with use_data_context(first):
        assert get_language() == "French"
        first_quantifier = TranslationQuantifier(id=name, handler=_first_quantifier)
        with use_data_context(second):
            assert get_language() == "English"
            second_quantifier = TranslationQuantifier(id=name, handler=_second_quantifier)
            assert lookup_quantifier(name) is second_quantifier
        assert get_language() == "French"
        assert lookup_quantifier(name) is first_quantifier
    assert handler.handlers[name] is global_quantifier
    if native is not None:
        assert native("csd.scope", ["French", "English"], name) == [
            ["French", 0],
            ["English", 1],
            ["French", 0],
            ["English", None],
        ]


@pytest.mark.shared_native
def test_wiki_data_context_uses_the_manifest_even_in_a_renamed_folder(
    native: Native | None, tmp_path: Path
) -> None:
    import json

    root = tmp_path / "1.0.0.1"
    root.mkdir()

    def fields() -> dict[str, object]:
        context = export_context.DataContext(str(root), Language("English"))
        return dict(context.specification["GrantedEffects.dat"].fields)

    if native is not None:
        assert native("cache.patch", str(root), None) == "1.0.0.1"
        assert native("schema.has", str(root), "GrantedEffects", "Unknown7") is True
    assert "Unknown7" in fields()
    _write_text(
        root / "manifest.json", json.dumps({"patch": "0.5.5.10", "files": {}, "tables": {}})
    )
    assert "Unknown7" not in fields()
    if native is not None:
        assert native("schema.has", str(root), "GrantedEffects", "Unknown7") is False


@pytest.mark.shared_native
@pytest.mark.usefixtures("item_backend")
def test_uncut_gem_inventory_round_trips_without_progression(
    item_data: DataContext, tmp_path: Path
) -> None:
    from pypoe.wiki.inventory import build_inventory
    from pypoe.wiki.poe2.gem_projection import project_gems
    from pypoe.wiki.poe2.gems.infobox import GEM_FORMAT, GEM_TABLES
    from pypoe.wiki.poe2.publishing.article_review import review_article

    base = _tables(item_data)["BaseItemTypes.dat64"][0]
    base.update(
        Name="Uncut Skill Gem (Level 2)",
        Id="Metadata/Items/Gems/SkillGemUncut2",
        ItemClass={"Id": "UncutSkillGemStackable"},
    )
    base_id = base["Id"]
    assert isinstance(base_id, str)
    _tables(item_data)["ClientStrings.dat64"] = Table(
        Id={
            "ItemDescriptionUncutSkillGem": {"Text": "Choose a skill."},
            "SkillGemBlueText": {"Text": "Grants a level {0} gem."},
        }
    )
    job = next(release_jobs())
    source, args = job.open(item_data, english_file_link=False)
    assert isinstance(source, ItemsParser)
    args = replace(args, item_scope="gems")
    [page] = source.export(args, _rows([base]))
    fields = article_fields(page.text)
    assert fields["gem_format"] == str(GEM_FORMAT)
    assert fields["description"] == "Grants a level # gem."
    assert fields["help_text"] == "Choose a skill."
    assert not fields.keys() & (GEM_TABLES | {"skill_id", "gem_level_count"})
    assert not review_article(page.text, fields, base_id).diff

    args = replace(args, item_scope="items")
    assert not source.export(args, _rows([base]))

    _tables(item_data)["SkillGems.dat64"] = Table(BaseItemType={})
    with pytest.raises(ValueError, match="No named skill gems"):
        expect_result(project_gems(item_data))
    target_sets: tuple[set[str], ...] = (
        {base_id},
        {base_id, "Metadata/Missing"},
        {base_id + "#Wrong"},
        set(),
    )
    for targets in target_sets:
        inventory = build_inventory(
            item_data, {"gems"}, tmp_path, "digest", targets={"gems": targets}
        )
        expected = {base_id} & targets
        assert {p.identity[1] for p in inventory.pages.get("gems", ())} == expected
        assert {key for _, key, _ in inventory.failures} == targets - expected


@pytest.mark.shared_native
@pytest.mark.usefixtures("client_commands")
def test_row_export_does_not_resolve_an_unrelated_items_missing_class(
    item_data: DataContext,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    table = _tables(item_data)["BaseItemTypes.dat64"]
    table.append({"Name": "Unrelated base", "Id": "Metadata/Items/Test/Unrelated"})
    monkeypatch.setattr(export_context, "DataContext", _context_factory(item_data))
    assert main_cli(["item", "export", "--rows", "0", "1", "--data-dir", str(tmp_path)]) == 0
    assert "|name = Fixture Sceptre" in capsys.readouterr().out


@pytest.mark.shared_native
@pytest.mark.usefixtures("client_commands")
def test_find_and_export_a_quoted_item_without_exact_case(
    item_data: DataContext,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.setattr(export_context, "DataContext", _context_factory(item_data))
    options = ["--data-dir", str(tmp_path), "--quiet"]
    assert main_cli(["item", "find", "FIXTURE scep", *options]) == 0
    assert capsys.readouterr().out == "Fixture Sceptre\n"
    assert main_cli(["item", "export", "fixture SCEPTRE", *options]) == 0
    assert "Fixture Sceptre" in capsys.readouterr().out

    target = tmp_path / "existing.wiki"
    _write_text(target, "unchanged", encoding="utf-8")
    assert (
        main_cli(
            ["item", "export", "Fixture Sceptre", "Fixtur Sceptre", "-o", str(target), *options]
        )
        == 1
    )
    assert "Did you mean Fixture Sceptre?" in capsys.readouterr().err
    assert target.read_text(encoding="utf-8") == "unchanged"


@pytest.mark.shared_native
@pytest.mark.usefixtures("client_commands")
def test_item_picker_distinguishes_local_variants_and_skips_missing_quests(
    item_data: DataContext,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.setattr(export_context, "DataContext", _context_factory(item_data))
    items = _tables(item_data)["BaseItemTypes.dat64"]
    items[0].update(Name="Two-Stone Ring", ItemClass={"Id": "Ring"}, DropLevel=35)
    items.extend(
        [ItemRow(items[0]), ItemRow(items[0], Name="Lost Key", ItemClass={"Id": "QuestItem"})]
    )
    _tables(item_data)["QuestItems.dat64"] = Table()
    for i, item in enumerate(items):
        item.rowid = i
        item["Id"] = "Metadata/Items/Rings/FourRing13" + "abc"[i]
    options = ["--data-dir", str(tmp_path), "--quiet"]
    assert main_cli(["item", "find", *options]) == 0
    names = ["Two-Stone Ring (Fire and Cold)", "Two-Stone Ring (Fire and Lightning)"]
    assert capsys.readouterr().out.splitlines() == names
    assert main_cli(["item", "export", "Two-Stone Ring", *options]) == 1
    message = capsys.readouterr().err
    assert all(name in message for name in names)
    assert main_cli(["item", "export", names[1], *options]) == 0
    draft = capsys.readouterr().out
    assert "|name = Two-Stone Ring\n" in draft
    assert "FourRing13b" in draft
    assert "FourRing13a" not in draft
    # Each choice can be saved locally, without making it an automatic wiki title.
    source, args = next(release_jobs()).open(item_data, item_scope="items")
    assert isinstance(source, ItemsParser)
    records = source.by_rowid(args)
    assert [p.title for p in records] == names
    assert all(not p.titles for p in records)
    assert records.skipped == [
        ("Lost Key", "No matching QuestItems.dat64 record for Metadata/Items/Rings/FourRing13c")
    ]
    assert main_cli(["item", "export", "--all", *options]) == 0
    assert capsys.readouterr().out.count("|name = Two-Stone Ring") == TWO


@pytest.mark.shared_native
@pytest.mark.usefixtures("client_commands")
def test_bulk_and_release_use_the_same_local_ring_variants(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    item_context: Callable[..., DataContext],
    exporter_cli: Callable[..., CliResult],
) -> None:
    items = [item_row("Two-Stone Ring", code, "Ring", rowid=i) for i, code in enumerate("abc")]
    for item in items:
        item["Id"] = "Metadata/Items/Rings/FourRing13" + str(item["Id"])[-1]
        item["ItemVisualIdentity"] = {"Composition": 0, "DDSFile": f"Art/{item.rowid}.dds"}
    build = "1.0.0.2.8"
    source = item_context(*items, patch=build)
    expect_result(_tables(source).add("SkillGems.dat64"))
    _tables(source)["BaseItemTypes.dat"] = _tables(source)["BaseItemTypes.dat64"]
    monkeypatch.setattr(export_context, "DataContext", _context_factory(source))
    monkeypatch.setattr(manifest, "pinned_index_sha256", _digest)

    for fmt in ("wikitext", "lua"):
        job = bulk_export(
            "item",
            game=2,
            data_dir=tmp_path,
            patch=build,
            language="English",
            output_dir=tmp_path / fmt,
            format=fmt,
        )
        result = exporter_cli(*job.argv)
        assert not result.returncode, result.stderr
        assert len(list(job.directory.iterdir())) == THREE
        assert exporter_cli(*job.argv).returncode
    draft = (tmp_path / "wikitext" / "item_Two-Stone Ring (Fire and Cold).txt").read_text()
    assert str(items[0]["Id"]) in draft
    assert "Fire and Cold" not in draft
    for file in (tmp_path / "wikitext").glob("*.txt"):
        with pytest.raises(ValueError, match=r"Ambiguous.*Two-Stone Ring"):
            expect_result(list(article_art(source, file.read_text())))
    assert (
        (tmp_path / "lua" / "item_Two-Stone Ring (Fire and Cold).lua")
        .read_text()
        .startswith("return ")
    )
    expected = draft + "\nThe editor wrote this."
    old = expected.replace("drop_level = 14", "drop_level = 12")
    current = Snapshot("Old Ring", 1, 23, old, "now")
    snapshot = tmp_path / "offline.jsonl"
    _write_text(snapshot, json.dumps(asdict(current)) + "\n")
    job = release_preview(
        "item", data_dir=tmp_path, patch=build, snapshot=snapshot, state_dir=tmp_path, create=True
    )
    result = exporter_cli(*job.argv)
    assert not result.returncode, result.stderr
    report = _load_json(job.report.read_bytes())
    counts = cast("dict[str, object]", report["counts"])
    assert counts["items"] == {"review": 2, "update": 1}
    change = _load_json((job.directory / "plan.jsonl").read_bytes())
    assert change["title"] == "Old Ring"
    assert change["after"] == expected


@pytest.mark.shared_native
@pytest.mark.usefixtures("client_commands")
def test_retired_pinnacle_keys_do_not_hide_current_fragments(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    exporter_cli: Callable[..., CliResult],
    item_context: Callable[..., DataContext],
) -> None:
    name = "Primary Calamity Fragment"
    retired = item_row(name, "PinnacleKeyUber1", "PinnacleKey_OLD")
    current = item_row(name, "BurningMonolithKeyUber1", "PinnacleKeyStackable", rowid=1)
    # A same-name quest item is a genuine conflict, not a retired base.
    crisis = item_row(
        "Ancient Crisis Fragment", "BurningMonolithKey1", "PinnacleKeyStackable", rowid=2
    )
    quest = item_row("Ancient Crisis Fragment", "BurningMonolithKey1Quest", "QuestItem", rowid=3)
    context = item_context(retired, current, crisis, quest, patch="1.0.0.2.8")
    expect_result(_tables(context).add("QuestItems.dat64", {"BaseItemType": quest.rowid}))
    monkeypatch.setattr(export_context, "DataContext", _context_factory(context))

    options = ("--data-dir", tmp_path, "--quiet")
    named = exporter_cli("item", "export", name, *options)
    assert named.returncode == 0, named.stderr
    assert article_fields(named.stdout)["metadata_id"] == current["Id"]
    assert exporter_cli("item", "export", "--id", current["Id"], *options).stdout == named.stdout
    bulk = exporter_cli("item", "export", "--all", *options)
    assert bulk.returncode == 0, bulk.stderr
    assert bulk.stdout.startswith(named.stdout)
    assert str(retired["Id"]) not in bulk.stdout
    assert str(crisis["Id"]) in bulk.stdout
    assert str(quest["Id"]) in bulk.stdout


@pytest.mark.parametrize("case", ["paired", "no flag", "different art", "two quests"])
@pytest.mark.shared_native
@pytest.mark.usefixtures("item_backend")
def test_quest_variant_requires_a_distinct_flag_and_shared_visual(
    item_context: Callable[..., DataContext], case: str
) -> None:
    fragment = item_row("Fragment", "Fragment", "PinnacleKeyStackable")
    quest = item_row("Fragment", "Quest", "QuestItem", rowid=1)
    fragment["ItemVisualIdentity"] = {"Id": "FragmentIcon"}
    quest["ItemVisualIdentity"] = {"Id": "Other" if case == "different art" else "FragmentIcon"}
    items = [fragment, quest]
    if case == "two quests":
        items.append(item_row("Fragment", "OtherQuest", "QuestItem", rowid=2))
    context = item_context(*items)
    expect_result(
        _tables(context).add(
            "CurrencyItems.dat64",
            {"BaseItemType": 0, "StackSize": 5, "CurrencyTab_StackSize": 5000},
        )
    )
    expect_result(
        _tables(context).add(
            "QuestItems.dat64",
            {
                "BaseItemType": 1,
                "TriggeredQuestFlag": None if case == "no flag" else {"Id": "Held"},
            },
            {"BaseItemType": 2, "TriggeredQuestFlag": {"Id": "OtherHeld"}},
        )
    )
    normal, variant, *_ = _item_projections(context)
    if case == "paired":
        assert normal.title == "Fragment"
        assert not normal.match_only
        assert variant.title == "Fragment (quest item)"
        assert not variant.match_only
        assert article_fields(variant.text)["name"] == "Fragment"
        assert article_fields(variant.text)["metadata_id"] == quest["Id"]
    else:
        assert normal.match_only
        assert variant.match_only


@dataclass(frozen=True, slots=True)
class _ShieldCase:
    class_id: str
    patch: str


@pytest.mark.parametrize(
    "case",
    [
        _ShieldCase("Shield", "0.5.5.10"),
        _ShieldCase("Buckler", "1.0.0.2.8"),
        _ShieldCase("TowerShield", "1.0.0.2.8"),
        _ShieldCase("Targe", "1.0.0.2.8"),
        _ShieldCase("CrestShield", "1.0.0.2.8"),
    ],
)
@pytest.mark.shared_native
@pytest.mark.usefixtures("client_commands")
def test_shield_classes_keep_their_own_id_and_all_components(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    exporter_cli: Callable[..., CliResult],
    item_context: Callable[..., DataContext],
    case: _ShieldCase,
) -> None:
    class_id, patch = case.class_id, case.patch
    shield = item_row("Fixture Shield", "Shield", class_id, drop_level=17)
    context = item_context(shield, patch=patch)
    skill = {"GemEffects": [{"GrantedEffect": {"Id": "ShieldBlockPlayer"}}]}
    expect_result(
        _tables(context).add(
            "ItemInherentSkills.dat64", {"BaseItemType": 0, "SkillsGranted": [skill]}
        )
    )
    expect_result(
        _tables(context).add(
            "AttributeRequirements.dat64",
            {"BaseItemType": 0, "ReqStr": 31, "ReqDex": 0, "ReqInt": 0},
        )
    )
    expect_result(
        _tables(context).add(
            "ArmourTypes.dat64",
            {
                "BaseItemType": 0,
                "Armour": 87,
                "Evasion": 0,
                "EnergyShield": 0,
                "IncreasedMovementSpeed": 0,
            },
        )
    )
    expect_result(_tables(context).add("ShieldTypes.dat64", {"BaseItemType": 0, "Block": 26}))
    monkeypatch.setattr(export_context, "DataContext", _context_factory(context))

    result = exporter_cli("item", "export", shield["Name"], "--data-dir", tmp_path, "--quiet")
    assert result.returncode == 0, result.stderr
    fields = article_fields(result.stdout)
    expected = {
        "class_id": class_id,
        "required_level": "17",
        "required_strength": "31",
        "armour_min": "87",
        "armour_max": "87",
        "block": "26",
        "inherent_skill1_id": "ShieldBlockPlayer",
    }
    assert {key: fields.get(key) for key in expected} == expected


@pytest.mark.shared_native
@pytest.mark.usefixtures("client_commands")
def test_flask_export_joins_recovery_and_charges_to_the_same_base(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    exporter_cli: Callable[..., CliResult],
    item_context: Callable[..., DataContext],
) -> None:
    life = item_row("Fixture Life Flask", "LifeFlask", "LifeFlask", drop_level=16)
    mana = item_row("Fixture Mana Flask", "ManaFlask", "ManaFlask", rowid=1, drop_level=23)
    item_data = item_context(life, mana)
    expect_result(
        _tables(item_data).add(
            "Flasks.dat64",
            # Recovery is keyed by numeric BaseItemTypes row; order is deliberately reversed.
            {
                "BaseItemType": 1,
                "LifePerUse": 0,
                "ManaPerUse": 240,
                "RecoveryTime": 50,
                "UtilityBuff": [],
            },
            {
                "BaseItemType": 0,
                "LifePerUse": 300,
                "ManaPerUse": 0,
                "RecoveryTime": 40,
                "UtilityBuff": [],
            },
        )
    )
    expect_result(
        _tables(item_data).add(
            "ComponentCharges.dat64",
            # Charges have a string metadata key, not a row number.
            {"BaseItemTypesKey": life["Id"], "MaxCharges": 70, "PerCharge": 7},
            {"BaseItemTypesKey": mana["Id"], "MaxCharges": 75, "PerCharge": 5},
        )
    )
    monkeypatch.setattr(export_context, "DataContext", _context_factory(item_data))

    for item, recovery, duration, maximum, per_use in (
        (life, {"flask_life": "300"}, "4", "70", "7"),
        (mana, {"flask_mana": "240"}, "5", "75", "5"),
    ):
        result = exporter_cli("item", "export", item["Name"], "--data-dir", tmp_path, "--quiet")
        assert result.returncode == 0, result.stderr
        fields = article_fields(result.stdout)
        assert fields["metadata_id"] == item["Id"]
        item_class = item["ItemClass"]
        assert isinstance(item_class, Mapping)
        assert fields["class_id"] == cast("Mapping[str, object]", item_class)["Id"]
        assert {k: fields[k] for k in ("flask_life", "flask_mana") if k in fields} == recovery
        assert fields["flask_duration"] == duration
        assert fields["charges_max"] == maximum
        assert fields["charges_per_use"] == per_use


@pytest.mark.parametrize("intro", ["", "Reforge an item."], ids=["no-intro", "with-intro"])
@pytest.mark.shared_native
@pytest.mark.usefixtures("client_commands")
def test_essence_description_joins_only_present_parts_in_client_order(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    exporter_cli: Callable[..., CliResult],
    item_context: Callable[..., DataContext],
    intro: str,
) -> None:
    base = item_row("Fixture Essence", "Essence", "StackableCurrency")
    context = item_context(base, patch="1.0.0.2.8")
    for table in ("Words", "TieredCurrency", "BlightCraftingItems", "AbyssBenchTicketTypes"):
        expect_result(_tables(context).add(table + ".dat64"))
    expect_result(
        _tables(context).add(
            "CurrencyItems.dat64",
            {
                "BaseItemType": 0,
                "StackSize": 10,
                "CurrencyTab_StackSize": 5000,
                "Description": intro,
            },
        )
    )
    other, essence = _tables(context).add(
        "Essences.dat64", {"BaseItemType": 1}, {"BaseItemType": 0}
    )
    expect_result(
        _tables(context).add(
            "EssenceMods.dat64",
            {"Essence": essence, "TargetItemCategory": {"Text": "Rings"}, "Text": "Add 7"},
            {"Essence": other, "Text": "Unrelated"},
            {"Essence": essence, "TargetItemCategory": None, "Text": "Add 3"},
            {"Essence": essence, "TargetItemCategory": {"Text": "Gloves"}, "Text": "Add 5"},
        )
    )
    monkeypatch.setattr(export_context, "DataContext", _context_factory(context))

    result = exporter_cli("item", "export", base["Name"], "--data-dir", tmp_path, "--quiet")
    assert result.returncode == 0, result.stderr
    fields = article_fields(result.stdout)
    expected = "Rings: Add 7<br>Add 3<br>Gloves: Add 5"
    assert fields["description"] == (f"{intro}<br>{expected}" if intro else expected)
    assert (fields["stack_size"], fields["stack_size_currency_tab"]) == ("10", "5000")


def _stackable_currency(
    item_context: Callable[..., DataContext], action: str
) -> tuple[DataContext, ItemRow]:
    base = item_row("Fixture Emotion", "Emotion", "StackableCurrency")
    context = item_context(base, patch="1.0.0.2.8")
    for name in (
        "Words",
        "BlightCraftingItems",
        "Essences",
        "TieredCurrency",
        "AbyssBenchTicketTypes",
        "ClientStrings",
    ):
        expect_result(_tables(context).add(name + ".dat64"))
    expect_result(
        _tables(context).add(
            "CurrencyItems.dat64",
            {
                "BaseItemType": 0,
                "StackSize": 10,
                "CurrencyTab_StackSize": 5000,
                "Action": action,
                "Description": "Intro",
            },
        )
    )
    return context, base


@pytest.mark.parametrize("count", [0, 1, 2])
@pytest.mark.shared_native
@pytest.mark.usefixtures("item_backend")
def test_liquid_emotion_requires_one_populated_outcome_row(
    item_context: Callable[..., DataContext], count: int
) -> None:
    context, base = _stackable_currency(item_context, "use_liquid_emotion")
    expect_result(
        _tables(context).add("LiquidEmotionOutcomes.dat64", *[{"BaseItemType": base}] * count)
    )
    [source] = _item_projections(context)
    assert "Incomplete liquid emotion outcomes" in source.hold
    assert ("no jewel modifiers" if count == 1 else f"found {count}") in source.hold
    with pytest.raises(ValueError, match="liquid emotion outcomes"):
        expect_result(merge(source, Snapshot(source.title, 0, 0, "", "now")))


@pytest.mark.shared_native
@pytest.mark.usefixtures("item_backend")
def test_liquid_emotion_keeps_fractured_alternatives_and_missing_diamond(
    item_context: Callable[..., DataContext], monkeypatch: pytest.MonkeyPatch
) -> None:
    context, base = _stackable_currency(item_context, "use_liquid_emotion_then_fracture")
    labels = {
        "LiquidEmotionStr": "Ruby",
        "LiquidEmotionInt": "Sapphire",
        "LiquidEmotionDex": "Emerald",
        "LiquidEmotionAllGemsEitherMod": "OR",
        "UnifiedCraftingCategoryPrefix": "Prefix",
        "UnifiedCraftingCategorySuffix": "Suffix",
        "ModStatJewelAddToNotable": "Notables grant {0}",
    }
    expect_result(
        _tables(context).add(
            "ClientStrings.dat64", *({"Id": k, "Text": v} for k, v in labels.items())
        )
    )
    pair = {
        "Prefix": {"RadiusJewelType": 2, "text": "(12-18)% increased Armour"},
        "Suffix": {"RadiusJewelType": 3, "text": "+1% to Fire Resistance"},
    }
    jewels = ("Ruby", "Sapphire", "Emerald")
    outcomes = {jewel + key: mod for jewel in jewels for key, mod in pair.items()}
    expect_result(
        _tables(context).add("LiquidEmotionOutcomes.dat64", {"BaseItemType": base, **outcomes})
    )
    source, args = next(release_jobs()).open(context, item_scope="items")
    assert isinstance(source, ItemsParser)

    def emotion_stats(mod: Mapping[str, object], **_: object) -> list[str]:
        return [str(mod["text"])]

    monkeypatch.setattr(source, "_get_stats", emotion_stats)
    [page] = source.by_rowid(args)
    assert not page.hold
    expected = "<br>".join(
        jewel
        + " Prefix: {{c|fractured|Notables grant (12-18)% increased Armour}}"
        + "<br>OR Suffix: {{c|fractured|+1% to Fire Resistance}}"
        for jewel in jewels
    )
    assert article_fields(page.text)["description"] == "Intro<br><br>" + expected


@pytest.mark.shared_native
@pytest.mark.usefixtures("client_commands")
def test_charm_keeps_buffs_in_client_order_and_isolates_broken_charms(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    exporter_cli: Callable[..., CliResult],
    item_context: Callable[..., DataContext],
) -> None:
    charm = item_row("Fixture Charm", "Charm", "UtilityFlask")
    shifted = item_row("Shifted Charm", "Shifted", "UtilityFlask", rowid=1)
    missing = item_row("Missing Charm", "Missing", "UtilityFlask", rowid=2)
    context = item_context(charm, shifted, missing, patch="1.0.0.2.8")
    resistance, speed, hidden, broken = _tables(context).add(
        "BuffDefinitions.dat64",
        {"Stats": [{"Id": "resist"}], "GrantedFlags": []},
        {"Stats": [{"Id": "speed"}], "GrantedFlags": [{"Id": "ward"}]},
        {"Stats": [{"Id": "untranslated"}], "GrantedFlags": []},
        {"Stats": [{"Id": "speed"}, None], "GrantedFlags": []},
    )
    buffs = [
        {"BuffDefinition": speed, "StatValues": [13]},
        {"BuffDefinition": hidden, "StatValues": [57]},
        {"BuffDefinition": resistance, "StatValues": [37]},
        {"BuffDefinition": resistance, "StatValues": [41]},
    ]
    invalid = {"BuffDefinition": broken, "StatValues": [None, 42]}
    flask = {"LifePerUse": 0, "ManaPerUse": 0, "RecoveryTime": 40}
    expect_result(
        _tables(context).add(
            "Flasks.dat64",
            {**flask, "BaseItemType": 0, "UtilityBuff": buffs},
            {**flask, "BaseItemType": 1, "UtilityBuff": [buffs[0], invalid]},
            {**flask, "BaseItemType": 2, "UtilityBuff": [None, buffs[0]]},
        )
    )
    expect_result(
        _tables(context).add(
            "ComponentCharges.dat64",
            *(
                {"BaseItemTypesKey": item["Id"], "MaxCharges": 70, "PerCharge": 7}
                for item in (charm, shifted, missing)
            ),
        )
    )
    path = tmp_path / "Data" / "StatDescriptions" / "stat_descriptions.csd"
    path.parent.mkdir(parents=True)
    _write_text(
        path,
        'description\n 1 resist\n 1\n # "Resistance {0}%"\ndescription\n 1 speed\n 1\n # "Speed {0}%"\ndescription\n 1 ward\n 1\n # "Ward active {0}"\n',
        encoding="utf-16",
    )
    monkeypatch.setattr(export_context, "DataContext", _context_factory(context))

    result = exporter_cli("item", "export", "--all", "--data-dir", tmp_path)
    assert result.returncode == 0, result.stderr
    assert "Flask buff expected integer amount for speed at slot 0" in result.stderr
    assert "Unresolved flask utility buff" in result.stderr
    assert str(shifted["Id"]) not in result.stdout
    assert str(missing["Id"]) not in result.stdout
    fields = article_fields(result.stdout)
    assert fields["metadata_id"] == charm["Id"]
    assert (
        fields["buff_stat_text"] == "Speed 13%<br>Ward active 1<br>Resistance 37%<br>Resistance 41%"
    )


@pytest.mark.shared_native
@pytest.mark.usefixtures("client_commands")
def test_bad_weapon_join_does_not_export_partial_fields_or_hide_the_valid_weapon(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    exporter_cli: Callable[..., CliResult],
    item_context: Callable[..., DataContext],
) -> None:
    valid = item_row("Valid Crossbow", "ValidCrossbow", "Crossbow")
    duplicate = item_row("Ambiguous Crossbow", "AmbiguousCrossbow", "Crossbow", rowid=1)
    item_data = item_context(valid, duplicate)
    weapon = {
        "CritChance": 700,
        "Speed": 1250,
        "DamageMin": 12,
        "DamageMax": 35,
        "RangeMax": 120,
        "ReloadTime": 850,
    }
    expect_result(
        _tables(item_data).add(
            "WeaponTypes.dat64",
            {"BaseItemType": 1, **weapon},
            {"BaseItemType": 0, **weapon},
            weapon | {"BaseItemType": 1, "DamageMax": 100},
        )
    )
    expect_result(
        _tables(item_data).add(
            "AttributeRequirements.dat64",
            {"BaseItemType": 0, "ReqStr": 5, "ReqDex": 23, "ReqInt": 0},
            {"BaseItemType": 1, "ReqStr": 1, "ReqDex": 2, "ReqInt": 0},
        )
    )
    monkeypatch.setattr(export_context, "DataContext", _context_factory(item_data))
    options = ["--data-dir", str(tmp_path)]

    result = exporter_cli("item", "export", "--all", *options)
    assert result.returncode == 0, result.stderr
    fields = article_fields(result.stdout)
    assert f"Multiple WeaponTypes.dat64 matches found for {duplicate['Id']}" in result.stderr
    expected = {
        "metadata_id": valid["Id"],
        "attack_speed": "0.8",
        "critical_strike_chance": "7",
        "physical_damage_min": "12",
        "physical_damage_max": "35",
        "reload_time": "0.85",
        "weapon_range": "12",
        "required_strength": "5",
        "required_dexterity": "23",
    }
    assert {key: fields.get(key) for key in expected} == expected
    assert "required_intelligence" not in fields

    for selection in (
        [str(valid["Name"]), str(duplicate["Name"])],
        ["--id", str(valid["Id"]), "--id", str(duplicate["Id"])],
    ):
        target = tmp_path / "partial"
        result = exporter_cli(
            "item", "export", *selection, "--quiet", "--output-dir", target, *options
        )
        assert result.returncode == 1
        assert not result.stdout
        assert not target.exists()
        assert selection[-1] in result.stderr

    dest = tmp_path / "existing.wiki"
    _write_text(dest, "unchanged", encoding="utf-8")
    assert exporter_cli("item", "export", duplicate["Name"], "-o", dest, *options).returncode == 1
    assert dest.read_text(encoding="utf-8") == "unchanged"


@pytest.mark.parametrize("explicit", [True, False])
@pytest.mark.shared_native
@pytest.mark.usefixtures("item_backend")
def test_belt_charm_slots_default_before_the_base_implicit(
    item_context: Callable[..., DataContext], *, explicit: bool
) -> None:
    belt = item_row("Fixture Belt", "Belt", "Belt")
    implicit_mods: list[dict[str, str]] = [{"Id": "LocalBeltImplicitResistance"}]
    belt["Implicit_Mods"] = implicit_mods
    if explicit:
        implicit_mods.append({"Id": "BeltImplicitCharmSlots1"})
    context = item_context(belt)
    [page] = _item_projections(context)
    fields = article_fields(page.text)
    assert not page.hold
    if explicit:
        assert fields["implicit1"] == "LocalBeltImplicitResistance"
        assert fields["implicit2"] == "BeltImplicitCharmSlots1"
    else:
        assert fields["implicit1"] == "BeltImplicitCharmSlots2"
        assert fields["implicit2"] == "LocalBeltImplicitResistance"


@pytest.mark.shared_native
@pytest.mark.usefixtures("item_backend")
def test_client_drop_level_sets_required_level(item_context: Callable[..., DataContext]) -> None:
    item = item_row("Stellar Amulet", "Amulet", "Amulet", drop_level=25)
    item["Id"] = "Metadata/Items/Amulets/FourAmulet8"
    [page] = _item_projections(item_context(item))
    fields = article_fields(page.text)
    assert fields["drop_level"] == "25"
    assert fields["required_level"] == "25"
    assert not page.hold


@pytest.mark.parametrize("cls", ["AtlasCurrency", "Expedition2Logbooks", "PinnacleKeyStackable"])
@pytest.mark.shared_native
@pytest.mark.usefixtures("item_backend")
def test_atlas_items_use_currency_rows(item_context: Callable[..., DataContext], cls: str) -> None:
    context = item_context(item_row("Fragment", "Fragment", cls))
    expect_result(
        _tables(context).add(
            "CurrencyItems.dat64",
            {"BaseItemType": 0, "StackSize": 5, "CurrencyTab_StackSize": 5000},
        )
    )
    [page] = _item_projections(context)
    fields = article_fields(page.text)
    assert not page.hold
    assert fields["stack_size"] == "5"
    assert fields["stack_size_currency_tab"] == "5000"


@pytest.mark.parametrize("broken", ["missing", "malformed", "nested"])
@pytest.mark.shared_native
@pytest.mark.usefixtures("item_backend")
def test_only_the_item_specific_definition_is_optional(
    item_context: Callable[..., DataContext], tmp_path: Path, broken: str
) -> None:
    item = item_row("Relic", "Relic", "Relic")
    context = item_context(item)
    source, args = next(release_jobs()).open(context, item_scope="items")
    assert isinstance(source, ItemsParser)
    base = tmp_path / "Metadata/Items/Test/Base.it"
    data = base.read_bytes()
    child = base.with_name("Relic.it")
    if broken == "missing":
        base.unlink()
        _write_bytes(child, data.replace("test".encode("utf-16le"), "child".encode("utf-16le")))
    elif broken == "malformed":
        _write_text(base, "invalid", encoding="utf-16")
    else:
        _write_text(child, 'version 1\nextends "Missing"\n', encoding="utf-16")
    [page] = source.export(args, _rows([item]))
    assert "Incomplete item definition" in page.hold
    assert ".it" in page.hold
    if broken == "missing":
        assert "|tags = child" in page.text
        child.unlink()
    if broken == "nested":
        assert "|tags = test" in page.text
        child.unlink()
    else:
        _write_bytes(base, data)
    [retried] = source.export(args, _rows([item]))
    assert not retried.hold
    assert "|tags = test" in retried.text


def _item_projections(context: DataContext) -> Sequence[Draft]:
    source, args = next(release_jobs()).open(context, item_scope="items")
    assert isinstance(source, ItemsParser)
    return source.by_rowid(args)


@pytest.mark.shared_native
@pytest.mark.usefixtures("item_backend")
def test_source_zeros_authorize_only_the_matched_items_omitted_values(
    item_context: Callable[..., DataContext],
) -> None:
    items = [item_row(name, name, "Shield", rowid=i) for i, name in enumerate(("First", "Second"))]
    context = item_context(*items)
    expect_result(
        _tables(context).add(
            "AttributeRequirements.dat64",
            {"BaseItemType": 0, "ReqStr": 11, "ReqInt": 0, "ReqDex": 0},
            {"BaseItemType": 1, "ReqStr": 0, "ReqInt": 18, "ReqDex": -1},
        )
    )
    expect_result(
        _tables(context).add(
            "ArmourTypes.dat64",
            *(
                {
                    "BaseItemType": i,
                    "Armour": i,
                    "Evasion": 7,
                    "EnergyShield": 5,
                    "IncreasedMovementSpeed": 0,
                }
                for i in (0, 1)
            ),
        )
    )
    expect_result(
        _tables(context).add(
            "ShieldTypes.dat64", *({"BaseItemType": i, "Block": 0} for i in (0, 1))
        )
    )
    first, second = _item_projections(context)
    assert first.cleared == {
        "armour_min",
        "armour_max",
        "required_intelligence",
        "required_dexterity",
        "movement_speed",
    }
    assert second.cleared == {"required_strength", "movement_speed"}
    assert "|block = 0" in first.text
    assert "|block = 0" in second.text

    def stale(source: Draft, fields: str) -> Snapshot:
        return Snapshot(
            source.title, 1, 2, source.text.replace("}}", fields + "}}") + "\nEditor text", "now"
        )

    before = stale(first, "|armour_min = 11\n|armour_max = 11\n|required_dexterity = 12\n")
    result = merge(first, before)
    assert "armour_" not in result
    assert "required_dexterity" not in result
    assert "Editor text" in result
    with pytest.raises(ValueError, match="required_dexterity"):
        expect_result(merge(second, stale(second, "|required_dexterity = 12\n")))


@pytest.mark.parametrize("level", [None, 0, 47, "missing"])
@pytest.mark.shared_native
@pytest.mark.usefixtures("item_backend")
def test_waystone_needs_its_own_map_level_for_release(
    item_context: Callable[..., DataContext], level: int | str | None
) -> None:
    context = item_context(item_row("Waystone", "Waystone", "Map"))
    expect_result(_tables(context).add("Maps.dat64", {"BaseItemType": 0, "Tier": 1}))
    expect_result(
        _tables(context).add(
            "MapTiers.dat64", {"Tier": 2 if level == "missing" else 1, "Level": level}
        )
    )
    [source] = _item_projections(context)
    if level in {None, "missing"}:
        assert "map area level" in source.hold
        with pytest.raises(ValueError, match="map area level"):
            expect_result(merge(source, Snapshot(source.title, 0, 0, "", "now")))
    else:
        assert not source.hold
        assert article_fields(source.text)["map_area_level"] == str(level)


@pytest.mark.parametrize("spirit", [None, 0, 15, "missing"])
@pytest.mark.shared_native
@pytest.mark.usefixtures("item_backend")
def test_missing_spirit_does_not_make_an_approvable_draft(
    item_data: DataContext, spirit: object
) -> None:
    if spirit == "missing":
        del _tables(item_data)["ItemSpirit.dat64"]
    else:
        expect_result(
            _tables(item_data).add("ItemSpirit.dat64", {"BaseItemType": 0, "SpiritGranted": spirit})
        )
    [source] = _item_projections(item_data)
    if spirit in {None, "missing"}:
        assert "spirit" in source.hold.lower()
    else:
        assert not source.hold
        assert article_fields(source.text)["spirit"] == str(spirit)


@pytest.mark.parametrize(("tier", "abyss"), [(0, 0), (12, 12), (0, 15), (10, 0), (11, 12)])
@pytest.mark.shared_native
@pytest.mark.usefixtures("item_backend")
def test_crafting_level_sources_must_agree_including_zero(
    item_context: Callable[..., DataContext], tier: int, abyss: int
) -> None:
    context = item_context(item_row("Currency", "Coin", "StackableCurrency"), patch="1.0.0.2.8")
    for name in ("BlightCraftingItems", "Essences"):
        expect_result(_tables(context).add(name + ".dat64"))
    expect_result(
        _tables(context).add(
            "CurrencyItems.dat64", {"BaseItemType": 0, "StackSize": 10, "CurrencyTab_StackSize": 0}
        )
    )
    expect_result(
        _tables(context).add("TieredCurrency.dat64", {"BaseItemType": 0, "MinimumModLevel": tier})
    )
    expect_result(
        _tables(context).add(
            "AbyssBenchTicketTypes.dat64",
            {"BaseItemType": 0, "MinimumModLevel": abyss, "MaximumItemLevel": 0},
        )
    )
    [source] = _item_projections(context)
    if tier != abyss:
        assert "Conflicting client values for crafting_mod_level_min" in source.hold
    else:
        assert not source.hold
        assert {"crafting_item_level_max", "stack_size_currency_tab"} <= source.cleared
        assert ("crafting_mod_level_min" in source.cleared) == (tier == 0)


@pytest.mark.parametrize(("limit", "minimum"), [(64, 0), (0, 35), (0, 50), (35, 0), (0, 65)])
@pytest.mark.shared_native
@pytest.mark.usefixtures("item_backend")
def test_forgemark_levels_follow_the_linked_base_not_the_name(
    item_context: Callable[..., DataContext], limit: int, minimum: int
) -> None:
    context, _ = _stackable_currency(item_context, "conquerors_reforge_weapon")
    expect_result(
        _tables(context).add(
            "ConquerorsCurrencyTypes.dat64",
            {"BaseItemType": 1, "MaximumItemLevel": 35, "MinimumModLevel": 0},
            {"BaseItemType": 0, "MaximumItemLevel": limit, "MinimumModLevel": minimum},
        )
    )
    [source] = _item_projections(context)
    assert not source.hold
    fields = article_fields(source.text)
    for key, value in (("crafting_item_level_max", limit), ("crafting_mod_level_min", minimum)):
        assert fields.get(key) == (str(value) if value else None)
        assert (key in source.cleared) == (value == 0)


@pytest.mark.shared_native
@pytest.mark.usefixtures("item_backend")
def test_missing_forgemark_row_cannot_clear_a_level(
    item_context: Callable[..., DataContext],
) -> None:
    context, _ = _stackable_currency(item_context, "conquerors_reforge_weapon")
    expect_result(_tables(context).add("ConquerorsCurrencyTypes.dat64"))
    [source] = _item_projections(context)
    assert "No matching ConquerorsCurrencyTypes" in source.hold
    assert not {"crafting_item_level_max", "crafting_mod_level_min"} & source.cleared


@pytest.mark.parametrize(
    ("stack", "suffix", "review"),
    [
        (20, " Split the stack.", False),
        (1, " Split the stack.", True),
        (20, " Split the stack. Note", True),
        (20, " Other.", True),
    ],
)
@pytest.mark.shared_native
@pytest.mark.usefixtures("item_backend")
def test_recognize_only_the_client_stack_hint_on_stackable_items(
    item_context: Callable[..., DataContext], stack: int, suffix: str, *, review: bool
) -> None:
    context, _ = _stackable_currency(item_context, "use")
    expect_result(
        _tables(context).add(
            "ClientStrings.dat64", {"Id": "ItemDisplayStackDescription", "Text": "Split the stack."}
        )
    )
    expect_result(
        _tables(context).add(
            "CurrencyItems.dat64",
            {
                "BaseItemType": 0,
                "StackSize": stack,
                "CurrencyTab_StackSize": 5000,
                "Directions": "Apply to a ring.",
            },
        )
    )
    [source] = _item_projections(context)
    existing = source.text.replace("Apply to a ring.", "Apply to a ring." + suffix)
    tooltips = TooltipReview()
    assert (
        merge(source, Snapshot(source.title, 5, 6, existing, "now"), tooltips=tooltips) == existing
    )
    assert ("help_text" in tooltips.differences) == review


def _augment(
    item_context: Callable[..., DataContext],
    tmp_path: Path,
    stats: Sequence[str | None],
    values: Sequence[object],
    csd: str,
    **extra: object,
) -> DataContext:
    raw_category = extra.pop("category", None)
    category = cast("Mapping[str, object] | None", raw_category)
    base = item_row("Augment", "Augment", "SoulCore")
    context = item_context(base, patch="1.0.0.4.3")
    expect_result(
        _tables(context).add(
            "CurrencyItems.dat64",
            {"BaseItemType": 0, "StackSize": 10, "CurrencyTab_StackSize": 5000},
        )
    )
    [core] = _tables(context).add(
        "SoulCores.dat64", {"BaseItemType": 0, "RequiredLevel": 10, **extra}
    )
    expect_result(
        _tables(context).add(
            "SoulCoreStats.dat64",
            {
                "SoulCore": core,
                "StatCategory": category or {"Display": "Armour"},
                "Stats": [
                    {"Id": key, "IsPublic": False} if key is not None else None for key in stats
                ],
                "StatsValues": list(values),
            },
        )
    )
    path = tmp_path / "Data" / "StatDescriptions" / "stat_descriptions.csd"
    path.parent.mkdir(parents=True)
    _write_text(path, csd, encoding="utf-16")
    return context


@pytest.mark.parametrize(
    "case", [("Omen", False), ("Omen", True), ("SoulCore", False), ("SoulCore", True)]
)
@pytest.mark.shared_native
@pytest.mark.usefixtures("client_commands")
def test_optional_stack_record_is_projected_with_one_join(
    item_context: Callable[..., DataContext],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    exporter_cli: Callable[..., CliResult],
    case: tuple[str, bool],
) -> None:
    kind, with_stack = case
    if kind == "Omen":
        item = item_row("Omen of Recombination", "Omen", kind)
        item["Id"] = "Metadata/Items/Currency/OmenRecombination"
        context = item_context(item)
    else:
        context = _augment(
            item_context,
            tmp_path,
            ["resist"],
            [15],
            'description\n 1 resist\n 1\n # "Resist {0}"\n',
            Limit={"Id": "AncientAugment", "Text": "{0} Ancient Augment", "Limit": 1},
        )
    tables = _tables(context)
    tables["CurrencyItems.dat64"] = Table()
    if with_stack:
        expect_result(
            tables.add(
                "CurrencyItems.dat64",
                {"BaseItemType": 0, "StackSize": 10, "CurrencyTab_StackSize": 5000},
            )
        )
    index_for = cast(
        "Callable[[ItemsParser, str, str], IndexMap]", _private(ItemsParser, "_index_for")
    )
    lookups = 0

    def counted(parser: ItemsParser, table: str, column: str) -> IndexMap:
        nonlocal lookups
        if table == "CurrencyItems.dat64":
            lookups += 1
        return index_for(parser, table, column)

    monkeypatch.setattr(export_context, "DataContext", _context_factory(context))
    monkeypatch.setattr(ItemsParser, "_index_for", counted)
    result = exporter_cli("item", "export", "--rows", "0", "1", "--data-dir", tmp_path, "--quiet")
    assert result.returncode == 0, result.stderr
    assert "No matching CurrencyItems.dat64" not in result.stderr
    assert article_fields(result.stdout).get("stack_size") == ("10" if with_stack else None)
    assert lookups == 1


@pytest.mark.parametrize(
    ("keys", "amounts"),
    [
        (["foo", None, "bar"], [None, 7, 9]),
        (["foo"], [True, 7]),
        (["foo"], [7, None]),
        (["foo"], [(7, 9)]),
        (["foo", "foo"], [1, 2]),
        ([], [7]),
    ],
)
@pytest.mark.shared_native
@pytest.mark.usefixtures("item_backend")
def test_augment_never_shifts_or_discards_unmatched_stat_slots(
    item_context: Callable[..., DataContext],
    tmp_path: Path,
    keys: Sequence[str | None],
    amounts: Sequence[object],
) -> None:
    context = _augment(
        item_context,
        tmp_path,
        keys,
        amounts,
        'description\n 1 foo\n 1\n # "Foo {0}"\ndescription\n 1 bar\n 1\n # "Bar {0}"\n',
    )
    [source] = _item_projections(context)
    assert not article_fields(source.text).get("augment_stat_text")
    assert "Augment" in source.hold


@dataclass(frozen=True, slots=True)
class _AugmentEffectCase:
    keys: tuple[str, ...]
    values: tuple[int, ...]
    expected: str


@pytest.mark.parametrize(
    "case",
    [
        _AugmentEffectCase(("local_physical_damage_+%",), (16,), "Damage 16"),
        _AugmentEffectCase(
            ("local_physical_damage_+%", "local_weapon_no_physical_damage"), (16, 1), "No damage"
        ),
        _AugmentEffectCase(("base_number_of_crossbow_bolts",), (1,), "Extra bolt"),
        _AugmentEffectCase(
            (
                "local_non_fox_idols_gain_additional_socketable_mods",
                "display_additional_socketable_mods_for_idols",
            ),
            (1, 1),
            "Bonded",
        ),
        _AugmentEffectCase(
            ("local_maximum_suffixes_allowed_+", "local_maximum_mods_allowed_+"),
            (1, 1),
            "+1 suffix",
        ),
        _AugmentEffectCase(
            ("companions_gain_onslaught_when_you_parry",),
            (1,),
            "[[Companion]]s gain [[Onslaught]] when you [[Parry]] (Hidden)",
        ),
    ],
)
@pytest.mark.shared_native
@pytest.mark.usefixtures("item_backend")
def test_augment_describes_one_complete_effect(
    item_context: Callable[..., DataContext],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    case: _AugmentEffectCase,
) -> None:
    context = _augment(
        item_context,
        tmp_path,
        case.keys,
        case.values,
        'description\n 2 local_physical_damage_+% local_weapon_no_physical_damage\n 2\n # 1 "No damage"\n # 0 "Damage {0}"\ndescription\n 2 base_number_of_crossbow_bolts quality_display_base_number_of_crossbow_bolts_is_gem\n 1\n 1 # "Extra bolt"\ndescription\n 1 local_non_fox_idols_gain_additional_socketable_mods\n 1\n 1 "Bonded"\ndescription\n 1 local_maximum_suffixes_allowed_+\n 1\n 1 "{0:+d} suffix"\n',
    )
    monkeypatch.setattr("pypoe.wiki.poe2.parser._keyword_target", _keyword_target)
    [source] = _item_projections(context)
    assert not source.hold
    assert article_fields(source.text)["augment_stat_text"] == "Armour: " + case.expected


@pytest.mark.parametrize(
    ("keys", "values", "reason"),
    [
        (
            ["local_maximum_suffixes_allowed_+", "local_maximum_mods_allowed_+"],
            [1, 2],
            "local_maximum_mods_allowed_+",
        ),
        (
            ["display_additional_socketable_mods_for_idols"],
            [1],
            "display_additional_socketable_mods_for_idols",
        ),
        (["foo"], [1], "missing_number"),
        (["foo", "bar"], [1], "different lengths"),
    ],
)
@pytest.mark.shared_native
@pytest.mark.usefixtures("item_backend")
def test_augment_incomplete_or_independent_stats_still_require_review(
    item_context: Callable[..., DataContext],
    tmp_path: Path,
    keys: list[str],
    values: list[int],
    reason: str,
) -> None:
    context = _augment(
        item_context,
        tmp_path,
        keys,
        values,
        'description\n 2 foo missing_number\n 1\n # # "Damage {0} to {1}"\ndescription\n 1 local_maximum_suffixes_allowed_+\n 1\n 1 "{0:+d} suffix"\n',
    )
    if reason == "missing_number":
        with pytest.warns(PartialTagMatchWarning):
            [source] = _item_projections(context)
    else:
        [source] = _item_projections(context)
    assert reason in source.hold


@pytest.mark.parametrize("directions", [True, False])
@pytest.mark.shared_native
@pytest.mark.usefixtures("item_backend")
def test_ancient_augment_directions_or_inherited_help_without_currency(
    item_context: Callable[..., DataContext], tmp_path: Path, *, directions: bool
) -> None:
    context = _augment(
        item_context,
        tmp_path,
        ["resist"],
        [15],
        'description\n 1 resist\n 1\n # "Resist {0}"\n',
        Limit={"Id": "AncientAugment", "Text": "{0} Ancient Augment", "Limit": 1},
        Description={"Text": "Use on Armour."} if directions else None,
    )
    expect_result(_tables(context).add("CurrencyItems.dat64"))
    expect_result(
        _tables(context).add(
            "ClientStrings.dat64", {"Id": "General", "Text": "Use on a Weapon or Armour."}
        )
    )
    path = tmp_path / "Metadata/Items/Test/Base.it"
    _write_text(
        path,
        'version 1\nextends "nothing"\nBase\n{\n description_text = "General"\n}\n',
        encoding="utf-16",
    )
    [source] = _item_projections(context)
    assert not source.hold
    fields = article_fields(source.text)
    if not directions:
        assert fields["help_text"] == "Use on a Weapon or Armour."
        assert "stack_size" not in fields
        return
    assert fields["help_text"] == "Use on Armour."
    assert "stack_size" not in fields
    assert fields["augment_stat_text"] == "Armour: Resist 15"
    old = source.text.replace("Use on Armour.", "Use on a Weapon or Armour.")
    base = Snapshot(source.title, 5, 6, old, "now")
    assert merge(source, base) == source.text
    custom = old.replace("Weapon", "custom Weapon")
    review = TooltipReview()
    assert merge(source, replace(base, text=custom), tooltips=review) == custom
    assert review.differences.keys() == {"help_text"}


@pytest.mark.shared_native
@pytest.mark.usefixtures("item_backend")
def test_unreviewed_soulcore_without_currency_row_is_held(
    item_context: Callable[..., DataContext], tmp_path: Path
) -> None:
    context = _augment(
        item_context,
        tmp_path,
        ["resist"],
        [15],
        'description\n 1 resist\n 1\n # "Resist {0}"\n',
        Limit={"Id": "Regular", "Text": "", "Limit": 1},
    )
    _tables(context)["CurrencyItems.dat64"] = Table()
    [source] = _item_projections(context)
    assert "No matching CurrencyItems.dat64 record" in source.hold


@pytest.mark.parametrize("item_data", ["1.0.0.4.3"], indirect=True)
@pytest.mark.shared_native
@pytest.mark.usefixtures("item_backend")
def test_missing_attribute_requirements_warns_except_reviewed_base(item_data: DataContext) -> None:
    _tables(item_data)["AttributeRequirements.dat64"] = Table()
    item = _tables(item_data)["BaseItemTypes.dat64"][0]
    [source] = _item_projections(item_data)
    assert "No matching AttributeRequirements.dat64 record" in source.hold
    item["Id"] = "Metadata/Items/Weapons/OneHandWeapons/OneHandMaces/FourOneHandMace14"
    [source] = _item_projections(item_data)
    assert "No matching AttributeRequirements.dat64 record" not in source.hold


@pytest.mark.shared_native("client.exportable_items")
@pytest.mark.usefixtures("check_native_calls")
def test_missing_quest_table_does_not_break_item_pickers(
    item_context: Callable[..., DataContext],
) -> None:
    from pypoe.wiki.poe2.items import exportable_items

    context = item_context(item_row("Lost Key", "LostKey", "QuestItem"))
    base_items = cast("Iterable[Row]", cast("object", _tables(context)["BaseItemTypes.dat64"]))
    assert list(exportable_items(context.rr, base_items)) == []


@pytest.mark.shared_native
@pytest.mark.usefixtures("item_backend")
def test_missing_client_stack_string_does_not_break_stackable_item(
    item_context: Callable[..., DataContext],
) -> None:
    context, _ = _stackable_currency(item_context, "use")
    expect_result(
        _tables(context).add(
            "CurrencyItems.dat64",
            {
                "BaseItemType": 0,
                "StackSize": 10,
                "CurrencyTab_StackSize": 5000,
                "Action": "use",
                "Directions": "Apply to a ring.",
            },
        )
    )
    [source] = _item_projections(context)
    assert not source.hold
    fields = article_fields(source.text)
    assert fields["help_text"] == "Apply to a ring."
    assert fields["stack_size"] == "10"


@pytest.mark.parametrize(
    ("class_id", "expected"),
    [
        ("Gloves", "Place in Gloves to apply. Split the stack."),
        ("Amulet", "Place in an Amulet to apply. Split the stack."),
    ],
)
@pytest.mark.shared_native
@pytest.mark.usefixtures("item_backend")
def test_stacked_soulcore_single_target_help_keeps_stack_hint(
    item_context: Callable[..., DataContext], tmp_path: Path, class_id: str, expected: str
) -> None:
    context = _augment(
        item_context,
        tmp_path,
        ["resist"],
        [15],
        'description\n 1 resist\n 1\n # "Resist {0}"\n',
        category={"Display": class_id, "TargetItemClasses": [{"Id": class_id}]},
    )
    expect_result(
        _tables(context).add(
            "CurrencyItems.dat64",
            {
                "BaseItemType": 0,
                "StackSize": 10,
                "CurrencyTab_StackSize": 5000,
                "Directions": "Place in a Weapon or Armour to apply.",
            },
        )
    )
    expect_result(
        _tables(context).add(
            "ClientStrings.dat64",
            {"Id": "ItemDisplayStackDescription", "Text": "Split the stack."},
        )
    )
    expect_result(_tables(context).add("Words.dat64"))
    [source] = _item_projections(context)
    assert not source.hold
    assert source.item_help.expanded == expected
    old = source.text.replace("Place in a Weapon or Armour to apply.", expected)
    review = TooltipReview()
    assert merge(source, Snapshot(source.title, 5, 6, old, "now"), tooltips=review) == old
    assert review.differences == {}


@pytest.mark.shared_native
@pytest.mark.usefixtures("item_backend")
def test_soulcore_single_target_help_ignores_empty_class_id(
    item_context: Callable[..., DataContext], tmp_path: Path
) -> None:
    context = _augment(
        item_context,
        tmp_path,
        ["resist"],
        [15],
        'description\n 1 resist\n 1\n # "Resist {0}"\n',
        category={"Display": "Gloves", "TargetItemClasses": [{"Id": ""}]},
    )
    [source] = _item_projections(context)
    assert not source.hold


@pytest.mark.parametrize("language", ["English", "French"])
@pytest.mark.shared_native
@pytest.mark.usefixtures("item_backend")
def test_stackable_currency_quest_variant_is_disambiguated(
    item_context: Callable[..., DataContext], tmp_path: Path, language: str
) -> None:
    normal = item_row("Fragment", "Fragment", "StackableCurrency")
    quest = item_row("Fragment", "Quest", "StackableCurrency", rowid=1)
    normal["ItemVisualIdentity"] = {"Id": "FragmentIcon"}
    quest["ItemVisualIdentity"] = {"Id": "FragmentIcon"}
    context = item_context(normal, quest)
    path = tmp_path / "Metadata/Items/Test/Quest.it"
    _write_text(
        path,
        'version 1\nextends "nothing"\nBase\n{\n tag = "test"\n}\nQuest\n{\n grant_flag = "Held"\n}\n',
        encoding="utf-16",
    )
    for table in (
        "Words",
        "BlightCraftingItems",
        "Essences",
        "TieredCurrency",
        "AbyssBenchTicketTypes",
        "ClientStrings",
    ):
        expect_result(_tables(context).add(table + ".dat64"))
    expect_result(
        _tables(context).add(
            "CurrencyItems.dat64",
            {"BaseItemType": 0, "StackSize": 5, "CurrencyTab_StackSize": 5000},
            {"BaseItemType": 1, "StackSize": 5, "CurrencyTab_StackSize": 5000},
        )
    )
    expect_result(
        _tables(context).add(
            "QuestItems.dat64",
            {"BaseItemType": 1, "TriggeredQuestFlag": {"Id": "Held"}},
        )
    )
    source, args = next(release_jobs()).open(context, item_scope="items", english_file_link=False)
    assert isinstance(source, ItemsParser)
    source.lang = Language(language)
    pages = source.by_rowid(args)
    by_identity = {page.key.metadata: page for page in pages if page.key}
    assert by_identity[str(normal["Id"])].title == "Fragment"
    assert by_identity[str(quest["Id"])].title == "Fragment (quest item)"


@pytest.mark.parametrize("mod_key", ["Mod", "DisplayMod"])
@pytest.mark.shared_native
@pytest.mark.usefixtures("item_backend")
def test_essence_condition_injection_ignores_zero_stat_slots(
    item_context: Callable[..., DataContext], monkeypatch: pytest.MonkeyPatch, mod_key: str
) -> None:
    base = item_row("Fixture Essence", "Essence", "StackableCurrency")
    context = item_context(base, patch="1.0.0.2.8")
    for table in (
        "Words",
        "TieredCurrency",
        "BlightCraftingItems",
        "AbyssBenchTicketTypes",
        "ClientStrings",
    ):
        expect_result(_tables(context).add(table + ".dat64"))
    expect_result(
        _tables(context).add(
            "CurrencyItems.dat64",
            {
                "BaseItemType": 0,
                "StackSize": 10,
                "CurrencyTab_StackSize": 5000,
                "Description": "Intro",
            },
        )
    )
    _, essence = _tables(context).add("Essences.dat64", {"BaseItemType": 1}, {"BaseItemType": 0})
    bolt = {"Id": "base_number_of_crossbow_bolts"}
    flag = {"Id": "quality_display_base_number_of_crossbow_bolts_is_gem"}
    effect = {
        "ModType": {"Stat": [bolt, flag]},
        "Stat1": bolt,
        "Stat1Min": 1,
        "Stat1Max": 1,
        "Stat2": flag,
        "Stat2Min": 0,
        "Stat2Max": 0,
    }
    expect_result(
        _tables(context).add(
            "EssenceMods.dat64",
            {
                "Essence": essence,
                "TargetItemCategory": {"Text": "Crossbows"},
                "Text": "",
                mod_key: effect,
            },
        )
    )
    source, args = next(release_jobs()).open(context, item_scope="items")
    assert isinstance(source, ItemsParser)
    seen: dict[str, list[object]] = {}

    def get_stats(ids: Sequence[str], values: Sequence[int], **kwargs: object) -> list[str]:
        del kwargs
        seen["ids"] = list(ids)
        seen["values"] = list(values)
        return ["Effect"]

    monkeypatch.setattr(source, "_get_stats", get_stats)
    [page] = source.by_rowid(args)
    assert not page.hold
    assert "quality_display_base_number_of_crossbow_bolts_is_gem" in seen["ids"]
    assert seen["values"][-1] == 0
    assert article_fields(page.text)["description"] == "Intro<br>Crossbows: Effect"


@pytest.mark.shared_native
@pytest.mark.usefixtures("item_backend")
def test_omen_currency_join_is_optional_only_for_reviewed_item(
    item_context: Callable[..., DataContext],
) -> None:
    for metadata, expected_hold in (
        ("Metadata/Items/Test/Omen", True),
        ("Metadata/Items/Currency/OmenRecombination", False),
    ):
        item = item_row("Omen", "Omen", "Omen")
        item["Id"] = metadata
        context = item_context(item)
        _tables(context)["CurrencyItems.dat64"] = Table()
        [source] = _item_projections(context)
        assert ("No matching CurrencyItems.dat64 record" in source.hold) is expected_hold


@pytest.mark.shared_native
@pytest.mark.usefixtures("item_backend")
def test_augment_may_name_only_its_single_target_in_directions(
    item_context: Callable[..., DataContext], tmp_path: Path
) -> None:
    context = _augment(
        item_context,
        tmp_path,
        ["bolt"],
        [1],
        'description\n 1 bolt\n 1\n # "Bolt"\n',
        category={"Display": "Crossbows", "TargetItemClasses": [{"Id": "Crossbow"}]},
    )
    expect_result(_tables(context).add("Words.dat64"))
    expect_result(
        _tables(context).add(
            "CurrencyItems.dat64",
            {
                "BaseItemType": 0,
                "StackSize": 1,
                "CurrencyTab_StackSize": 5000,
                "Directions": "Place in a Weapon or Armour to apply.",
            },
        )
    )
    [source] = _item_projections(context)
    for name in ("Crossbow", "Bow"):
        review = TooltipReview()
        old = source.text.replace("Weapon or Armour", name)
        base = Snapshot(source.title, 5, 6, old, "now")
        assert merge(source, base, tooltips=review) == old
        assert ("help_text" in review.differences) == (name != "Crossbow")


@pytest.fixture
def item_backend(native: Native | None, monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    from .._projection import items

    if native is None:
        yield
    else:
        yield from items(native, monkeypatch)
