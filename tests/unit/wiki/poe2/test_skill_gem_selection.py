from argparse import ArgumentParser

import pytest

from PyPoE.wiki.poe2.skills import SkillHandler, SkillParser


class Table:
    def __init__(self, rows):
        self.rows = rows
        self.index = {}

    def __iter__(self):
        return iter(self.rows)

    def build_index(self, column):
        index = self.index[column] = {}
        for row in self:
            index.setdefault(row[column], []).append(row)

    def ensure_index(self, column):
        if column not in self.index:
            self.build_index(column)


@pytest.fixture
def skill_command(monkeypatch):
    cli = ArgumentParser()
    SkillHandler(cli.add_subparsers())
    source = object.__new__(SkillParser)
    fireball = {"Id": "Fireball", "GrantedEffect": {"Id": "FireballPlayer"}}
    fire_attunement = {"Id": "AddedFireDamageSupport", "GrantedEffect": {"Id": "SupportFire"}}
    variant = {"Id": "FireAttunementVariant", "GrantedEffect": {"Id": "SupportFireVariant"}}
    tables = {
        "GemEffects.dat64": Table([fireball, fire_attunement, variant]),
        "SkillGems.dat64": Table(
            [
                {"BaseItemType": {"Name": "Fireball"}, "GemEffects": [fireball]},
                {
                    "BaseItemType": {"Name": "Fire Attunement"},
                    "GemEffects": [fire_attunement, None, variant],
                },
            ]
        ),
    }
    monkeypatch.setattr(source, "rr", tables, raising=False)
    return cli, source


@pytest.mark.parametrize(
    ("names", "expected"),
    [
        (["Fireball"], ["FireballPlayer"]),
        (["name", "Fireball"], ["FireballPlayer"]),
        (
            ["fire attunement", "AddedFireDamageSupport", "Fireball"],
            ["SupportFire", "SupportFireVariant", "FireballPlayer"],
        ),
        ([], ["FireballPlayer", "SupportFire", "SupportFireVariant"]),
    ],
)
def test_select_gems(skill_command, names, expected, capsys):
    cli, source = skill_command
    args = cli.parse_args(["skill", "by_gem", *names, "--print"])
    source.export = lambda _, rows: [row["Id"] for row in rows]
    assert args.builder_command.action(source, args) == expected
    assert args.allow_skill_gems
    assert not capsys.readouterr().err


def test_missing_gem_warns_without_loading_progression(skill_command, capsys):
    cli, source = skill_command
    args = cli.parse_args(["skill", "by_gem", "name", "Not a Gem", "--print"])
    assert not list(args.builder_command.action(source, args))
    assert "Gem names or effect IDs not found:\nNot a Gem" in capsys.readouterr().err
