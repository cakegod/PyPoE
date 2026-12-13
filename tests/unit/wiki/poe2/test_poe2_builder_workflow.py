from argparse import Namespace
from types import SimpleNamespace

import pytest

from PyPoE.cli.frontend import main_cli
from PyPoE.game.formats.dat import DatRecord
from PyPoE.game.formats.identity import Language
from PyPoE.game.formats.translations import TranslationQuantifier, TranslationQuantifierHandler
from PyPoE.game.schemas.fields import TableSpec
from PyPoE.game.storage.filesystem import FileSystem
from PyPoE.support.settings import config
from PyPoE.wiki.items import ItemTitles
from PyPoE.wiki.parser_base import get_language
from PyPoE.wiki.poe2 import batch as batch
from PyPoE.wiki.poe2 import parser
from PyPoE.wiki.poe2.builders import release_jobs
from PyPoE.wiki.poe2.page_results import PageResult


class ItemRow(dict):
    rowid = 0

    def __hash__(self):
        return hash(self["Id"])


class Table(list):
    def __init__(self, rows=(), **indexes):
        super().__init__(rows)
        self.specification = TableSpec()
        self.table_data = self
        self._index = indexes

    @property
    def index(self):
        return self._index

    def build_index(self, column):
        groups = {}
        for row in self:
            groups.setdefault(row[column], []).append(row)
        self._index[column] = groups

    def ensure_index(self, column):
        if column not in self._index:
            self.build_index(column)


@pytest.fixture
def item_data(tmp_path):
    item = ItemRow(
        Name="Fixture Sceptre",
        Id="Metadata/Items/Test/Sceptre",
        ItemClass={"Id": "Sceptre"},
        Width=1,
        Height=3,
        FlavourText=None,
        DropLevel=14,
        InheritsFrom="Metadata/Items/Test/SceptreBase",
        TagsKeys=[],
        Implicit_Mods=[],
    )
    effect = ItemRow(Id="FixtureSpellPlayer")
    spirit = DatRecord(
        SimpleNamespace(
            file_name="ItemSpirit.dat64",
            table_columns={"SpiritGranted": {"index": 0}},
            specification=TableSpec(),
        ),
        0,
    )
    spirit.append(0)
    context = parser.DataContext(str(tmp_path), Language("English"))
    context.file_system = FileSystem(str(tmp_path))
    context.rr = {
        "BaseItemTypes.dat64": Table([item]),
        "ItemSpirit.dat64": Table(BaseItemType={0: [spirit]}),
        "ItemInherentSkills.dat64": Table(
            BaseItemType={0: [{"SkillsGranted": [{"GemEffects": [{"GrantedEffect": effect}]}]}]}
        ),
        "GrantedEffectsPerLevel.dat64": Table([{"GrantedEffect": effect, "Level": 40}]),
    }
    context.it = {item["Id"] + ".it": {}}
    context.quantifiers = {}
    return context


def test_language_defaults_to_english_when_unset(monkeypatch):
    monkeypatch.delitem(config.option, "language", raising=False)
    assert get_language() == "English"


def test_wiki_builders_share_translations_in_the_selected_language(tmp_path):
    context = parser.DataContext(str(tmp_path), Language("French"))
    cache = context.translation_cache()
    assert cache.language == "French" and cache.share_includes
    assert context.translation_cache(language="French") is cache
    custom = context.translation_cache(merge_with_custom_file=True)
    assert custom.language == "French" and custom.share_includes and custom is not cache


def test_ascendancy_export_only_needs_its_own_table(tmp_path, monkeypatch, capsys):
    context = parser.DataContext(str(tmp_path), Language("English"), "1.0.0.1")
    context.quantifiers = {}
    context.rr = {
        "Ascendancy.dat": Table(
            [{"Name": "Deadeye", "Id": "Ranger1", "Disabled": False, "FlavourText": "Aim true."}]
        )
    }
    monkeypatch.setattr(parser, "DataContext", lambda *_: context)
    assert main_cli(["export", "ascendancy", "--all", "--data-dir", str(tmp_path)]) == 0
    result = capsys.readouterr().out
    assert "|name = Deadeye" in result
    assert "|flavour_text = ''Aim true.''" in result


def test_single_and_batch_item_builders_render_same_page(item_data, tmp_path, monkeypatch):
    job = release_jobs()[0]
    command = batch.AllCommandHandler([job])
    monkeypatch.setenv("PYPOE2_DATA_DIR", str(tmp_path))
    monkeypatch.setattr(parser, "DataContext", lambda *_: item_data)
    # The fixture exposes both spellings read by the two layers, as the real
    # RelationalReader would via its table resolver.
    item_data.rr["BaseItemTypes.datc64"] = item_data.rr["BaseItemTypes.dat64"]
    item_data.rr["BaseItemTypes.dat"] = item_data.rr["BaseItemTypes.dat64"]
    target = tmp_path / "item.wiki"
    assert main_cli(["export", "item", "--rows", "0", "1", "-o", str(target)]) == 0
    single = target.read_text().rstrip("\n")

    rendered = []
    original_render = PageResult.render

    def record_render(result, *args, **kwargs):
        text = original_render(result, *args, **kwargs)
        rendered.append(text)
        return text

    monkeypatch.setattr(PageResult, "render", record_render)
    assert command.run(Namespace(wiki_titles=None, fail_fast=True)) == 0
    assert rendered == [single]
    normalized = " ".join(single.split())
    assert "|spirit = 0" in normalized
    assert "|inherent_skill1_id = FixtureSpellPlayer" in normalized
    assert "|inherent_skill1_max_level = 20" in normalized
    assert "inherent_skill1_min_level" not in normalized


@pytest.mark.parametrize(("english", "icon"), [(True, "StarStaff"), (False, "SceptreÉtoilé")])
def test_localized_item_icon_matches_exported_filename(item_data, tmp_path, english, icon):
    source, args = release_jobs()[0].open(item_data, english_file_link=english)
    source.lang = Language("French")
    item = item_data.rr[source.table_name][0]
    art = {"DDSFile": "icon.dds", "Composition": None}
    item.update(Name="Sceptre:Étoilé", ItemVisualIdentity=art, ItemVisualIdentityKey=art)
    source.english_reader = {source.table_name: Table([ItemRow(item, Name="Staff")])}
    source._titles = ItemTitles(suffixes={}, pages={"English": {item["Id"]: "Star:Staff"}})
    (tmp_path / "icon.dds").write_bytes(b"fixture")
    args.store_images = True
    args.convert_images = "md5sum"

    [page] = source.export(args, [item])
    assert page.candidates[0].title == "Sceptre:Étoilé"
    assert f"|inventory_icon = {icon}" in page.render()
    assert (tmp_path / "img" / f"{icon} inventory icon.md5sum").is_file()


def test_standalone_uniques_needs_no_game_data(exporter_cli):
    result = exporter_cli("export", "unique", "Widowhail")
    assert result.returncode == 0, result.stdout + result.stderr
    assert "|name" in result.stdout and "Widowhail" in result.stdout


def test_exports_keep_data_dependent_quantifiers_in_their_own_context(tmp_path):
    first = parser.DataContext(str(tmp_path / "first"), Language("English"))
    second = parser.DataContext(str(tmp_path / "second"), Language("English"))
    first.quantifiers = {}
    second.quantifiers = {}
    handler = TranslationQuantifierHandler()
    name = "passive_hash"
    global_quantifier = handler.handlers[name]

    with parser.use_data_context(first):
        first_quantifier = TranslationQuantifier(id=name, handler=lambda value: "first")
        with parser.use_data_context(second):
            second_quantifier = TranslationQuantifier(id=name, handler=lambda value: "second")
            assert handler._get_handler_func(name) is second_quantifier
        assert handler._get_handler_func(name) is first_quantifier
    assert handler.handlers[name] is global_quantifier


def test_wiki_data_context_uses_the_manifest_even_in_a_renamed_folder(tmp_path):
    import json

    root = tmp_path / "1.0.0.1"
    root.mkdir()

    def fields():
        context = parser.DataContext(str(root), Language("English"))
        return context.specification["GrantedEffects.dat"].fields

    assert "Unknown7" in fields()
    (root / "manifest.json").write_text(
        json.dumps({"patch": "0.5.5.10", "files": {}, "tables": {}})
    )
    assert "Unknown7" not in fields()


def test_uncut_gem_inventory_round_trips_without_progression(item_data):
    from PyPoE.wiki.poe2.article import article_fields
    from PyPoE.wiki.poe2.gems.infobox import GEM_FORMAT, GEM_TABLES
    from PyPoE.wiki.poe2.publishing.article_review import review_article

    base = item_data.rr["BaseItemTypes.dat64"][0]
    base.update(
        Name="Uncut Skill Gem (Level 2)",
        Id="Metadata/Items/Gems/SkillGemUncut2",
        ItemClass={"Id": "UncutSkillGemStackable"},
    )
    item_data.it[base["Id"] + ".it"] = {}
    item_data.rr["ClientStrings.dat64"] = Table(
        Id={
            "ItemDescriptionUncutSkillGem": {"Text": "Choose a skill."},
            "SkillGemBlueText": {"Text": "Grants a level {0} gem."},
        }
    )
    job = release_jobs()[0]
    source, args = job.open(item_data, english_file_link=False)
    args.gem_inventory = True
    args.include_gems = True
    [page] = source.export(args, [base])
    fields = article_fields(page.render())
    assert fields["gem_format"] == str(GEM_FORMAT)
    assert fields["description"] == "Grants a level # gem."
    assert fields["help_text"] == "Choose a skill."
    assert not fields.keys() & (GEM_TABLES | {"skill_id", "gem_level_count"})
    assert not review_article(page.render(), fields, base["Id"]).diff

    args.exclude_gems = True
    assert not source.export(args, [base])


def test_find_and_export_an_item_without_exact_case_or_quotes(
    item_data, tmp_path, monkeypatch, capsys
):
    monkeypatch.setattr(parser, "DataContext", lambda *_: item_data)
    options = ["--data-dir", str(tmp_path), "--quiet"]
    assert main_cli(["data", "items", "FIXTURE", "scep", *options]) == 0
    assert capsys.readouterr().out == "Fixture Sceptre\n"
    assert main_cli(["export", "item", "fixture", "SCEPTRE", *options]) == 0
    assert "Fixture Sceptre" in capsys.readouterr().out

    target = tmp_path / "existing.wiki"
    target.write_text("unchanged", encoding="utf-8")
    assert (
        main_cli(
            ["export", "item", "Fixture Sceptre", "Fixtur Sceptre", "-o", str(target), *options]
        )
        == 1
    )
    assert "Did you mean Fixture Sceptre?" in capsys.readouterr().err
    assert target.read_text(encoding="utf-8") == "unchanged"


def test_item_picker_distinguishes_local_variants_and_skips_missing_quests(
    item_data, tmp_path, monkeypatch, capsys
):
    monkeypatch.setattr(parser, "DataContext", lambda *_: item_data)
    items = item_data.rr["BaseItemTypes.dat64"]
    items[0].update(Name="Two-Stone Ring", ItemClass={"Id": "Ring"}, DropLevel=35)
    items.extend(
        [ItemRow(items[0]), ItemRow(items[0], Name="Lost Key", ItemClass={"Id": "QuestItem"})]
    )
    item_data.rr["QuestItems.dat64"] = Table()
    for i, item in enumerate(items):
        item.rowid = i
        item["Id"] = "Metadata/Items/Rings/FourRing13" + "abc"[i]
        item_data.it[item["Id"] + ".it"] = {}
    options = ["--data-dir", str(tmp_path), "--quiet"]
    assert main_cli(["data", "items", *options]) == 0
    names = ["Two-Stone Ring (Fire and Cold)", "Two-Stone Ring (Fire and Lightning)"]
    assert capsys.readouterr().out.splitlines() == names
    assert main_cli(["export", "item", "Two-Stone Ring", *options]) == 1
    message = capsys.readouterr().err
    assert all(name in message for name in names)
    assert main_cli(["export", "item", names[1], *options]) == 0
    draft = capsys.readouterr().out
    assert "|name = Two-Stone Ring\n" in draft
    assert "FourRing13b" in draft and "FourRing13a" not in draft
    # A local choice must never become an automatic wiki page title.
    assert main_cli(["export", "item", "--all", *options]) == 1
    assert not capsys.readouterr().out
