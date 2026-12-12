from argparse import Namespace
from types import SimpleNamespace

import pytest

from PyPoE.cli.frontend import main_cli
from PyPoE.cli.settings import config
from PyPoE.game.formats.dat import DatRecord
from PyPoE.game.formats.identity import Language
from PyPoE.game.formats.translations import TranslationQuantifier, TranslationQuantifierHandler
from PyPoE.game.schemas.fields import TableSpec
from PyPoE.game.storage.filesystem import FileSystem
from PyPoE.wiki.parser_base import get_language
from PyPoE.wiki.poe2 import batch as batch
from PyPoE.wiki.poe2 import parser
from PyPoE.wiki.poe2.builders import release_jobs
from PyPoE.wiki.poe2.page import PageCandidate, PageResult


class ItemRow(dict):
    rowid = 0


class Table(list):
    def __init__(self, rows=(), **indexes):
        super().__init__(rows)
        self.table_data = self
        self._index = indexes

    @property
    def index(self):
        return self._index

    def build_index(self, column):
        self._index[column] = {row[column]: [row] for row in self}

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
    effect = {"Id": "FixtureSpellPlayer"}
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
    assert cache.language == "French"
    assert context.translation_cache(language="French") is cache
    assert context.translation_cache(merge_with_custom_file=True).language == "French"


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
    monkeypatch.setattr(batch, "release_memory", lambda **kwargs: None)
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


def test_candidates_do_not_share_existing_template_fields():
    class Condition(parser.WikiCondition):
        NAME = "Item"
        COPY_KEYS = ("release_version",)

    cond = Condition({"name": "New"}, Namespace(format="template"))
    first = PageCandidate("First", cond)
    second = PageCandidate("Second", cond)
    result = PageResult(cond, candidates=(first, second))
    page_a = "A header\n{{Item\n|release_version = 1.0\n}}\nA footer"
    page_b = "B header\n{{Item\n|release_version = 2.0\n}}\nB footer"
    match_a = first.match(page_a)
    match_b = second.match(page_b)
    assert first.match("no template") is None
    rendered_a = result.render(match_a)
    rendered_b = result.render(match_b)
    assert rendered_a.startswith("A header") and rendered_a.endswith("A footer")
    assert "1.0" in rendered_a and "2.0" not in rendered_a
    assert "2.0" in rendered_b and "1.0" not in rendered_b
    assert "release_version" not in result.render()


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
