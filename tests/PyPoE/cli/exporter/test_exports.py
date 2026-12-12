"""Small offline examples of the shared export boundaries."""

import json
from functools import partial
from struct import pack
from types import SimpleNamespace
from unittest.mock import Mock

from PyPoE.cli.exporter.core import build_parser, create_config
from PyPoE.cli.exporter.poe2wiki.parser import BaseParser as SequelParser
from PyPoE.cli.exporter.wiki_common.columns import Column, positive, project
from PyPoE.cli.exporter.wiki_common.model import Action, Export, PublishPolicy
from PyPoE.cli.exporter.wiki_common.publishing import WikiPublisher
from PyPoE.cli.exporter.wiki_common.templates import WikiTemplate
from PyPoE.poe.file import specification
from PyPoE.poe.file.dat import DAT_FILE_MAGIC_NUMBER
from PyPoE.poe.file.specification.fields import Field, File, Specification
from PyPoE.poe.file.translations import TranslationFile
from PyPoE.poe.sim.skills import skill_progression


def test_one_profile_drives_wiki_and_json(tmp_path, monkeypatch):
    folder = tmp_path / "Data" / "Balance" / "French"
    folder.mkdir(parents=True)
    (folder / "Ranks.dat64").write_bytes(pack("<II", 1, 42) + DAT_FILE_MAGIC_NUMBER)
    schema = Specification(2, {"Ranks.dat": File(fields=(Field(name="Rank", type="int"),))})
    monkeypatch.setattr(specification, "load", lambda version: schema)

    config = create_config(tmp_path / "export.conf")
    config.set_option("ggpk_path", str(tmp_path))
    config.set_option("language", "French")
    command = build_parser(config)
    args = command.parse_args(["poe2wiki", "skill", "by_id", "Ranks"])
    parser = SequelParser(tmp_path, args)
    row = parser.rr["Ranks.dat"][0]
    assert project(row, [Column("Rank", "rank", when=positive)]) == {"rank": 42}
    assert parser.tc.sequel == 2

    output = tmp_path / "ranks.json"
    args = command.parse_args(
        ["dat", "json", str(output), "--files", "Ranks", "--use-object-format"]
    )
    args.func(args)
    assert json.loads(output.read_text())[0]["data"] == [{"Rank": 42}]


def test_preview_preserves_nested_markup_and_never_saves(tmp_path):
    class Template(WikiTemplate):
        NAME = "Info"
        COPY_KEYS = ("note",)

    export = Export("Other", "info.txt", Template({"rank": 2}), alternatives=("Page",))
    other, page = Mock(), Mock()
    other.text.return_value = "{{Unrelated}}"
    page.name = "Page"
    page.text.return_value = "Intro{{Info|rank=1|note={{link|a=b}}}}End"
    page.revisions.return_value = []
    site = SimpleNamespace(pages={"Other": other, "Page": page})
    policy = PublishPolicy(dry_run=True, diff=True)
    WikiPublisher(site, policy, diff_dir=tmp_path, workers=2).publish([export])
    diff = (tmp_path / "info.txt.patch").read_text()
    assert "+Intro{{Info" in diff and "{{link|a=b}}" in diff and "+}}End" in diff
    assert "note" not in export.render()
    other.save.assert_not_called()
    page.save.assert_not_called()
    assert policy.decide("manual", "previous", previous="previous") is Action.PROTECTED


def test_progression_keeps_constants_and_zero_endpoints():
    translations = TranslationFile(
        'description\n1 speed\n1\n# "Speed {0}"\ndescription\n1 rank\n1\n# "Rank {0}"\n'.encode(
            "utf-16"
        )
    )
    stat_set = {"ConstantStats": [{"Id": "rank"}], "ConstantStatsValues": [3], "ImplicitStats": []}
    rows = [
        (
            level,
            1,
            {"Cost": 4},
            {
                "FloatStats": [{"Id": "speed"}],
                "BaseResolvedValues": [value],
                "AdditionalStats": [],
                "AdditionalStatsValues": [],
            },
        )
        for level, value in enumerate((0, 10, 20), 1)
    ]
    progression = skill_progression(
        rows, stat_set, partial(translations.get_translation, lang="English"), 2
    )
    assert progression.summary.fields == {"Cost": 4}
    assert progression.summary.lines == ("Speed (0-10)", "Rank 3")
    assert progression.summary.values == (("rank", 3),)
    assert progression.levels[-1].stats.values == (("speed", 20),)
