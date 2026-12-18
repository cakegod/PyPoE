"""A marked change needs the same live readers and references when it is rebuilt."""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import replace
from unittest.mock import Mock

import pytest

from PyPoE.wiki.api import Snapshot
from PyPoE.wiki.release import dependencies as release_dependencies
from PyPoE.wiki.release.dependencies import dependency_issues
from PyPoE.wiki.release.log import Change
from PyPoE.wiki.sites import POE1
from PyPoE.wiki.snapshot import SnapshotWiki

GAME = release_dependencies.GAME
TAGS = release_dependencies.TAGS
_SNAPSHOT_CALL_COUNT = 2

GAME_PAGE = Snapshot(
    GAME,
    1,
    1,
    "game.constants.item.classes = {\n    ['Active Skill Gem'] = {\n        id = 1,\n    },\n}\n",
    "now",
    828,
    "Scribunto",
)
TAG_PAGE = Snapshot(
    TAGS, 2, 2, "local data = {\n\tdefault = {},\n}\nreturn data", "now", 828, "Scribunto"
)
SKILL = Snapshot(
    "Skill:Cold~Wave", 3, 3, "{{Skill|skill_id=Cold_Wave|level1=1|level2=3}}", "now", 10010
)
GEM = Change(
    "gems",
    Snapshot("Cold wave", 0, 0, "", "now"),
    "{{Item|metadata_id=Metadata/Cold|class_id=Active Skill Gem|tags=default|skill_id=Cold_Wave}}",
)


def wiki(*pages: Snapshot, cargo: Iterable[str] = ()) -> SnapshotWiki:
    api = SnapshotWiki(pages, site=POE1)
    api.snapshots = Mock(wraps=api.snapshots)
    api._request = Mock(return_value={"cargoquery": [{"title": {"mid": k}} for k in cargo]})
    return api


def test_gem_variants_and_granted_levels_need_verified_skill_articles() -> None:
    api = wiki(GAME_PAGE, TAG_PAGE, SKILL)
    mod = Change(
        "mods",
        Snapshot("Modifier:A", 4, 5, "{{Mod|id=A}}", "now", 10004),
        "{{Mod|id=A|granted_skill=Cold_Wave|granted_effect1_id=Cold_Wave|granted_effect1_level=3}}",
    )
    assert not dependency_issues(api, [mod, GEM])
    assert api.snapshots.call_count == _SNAPSHOT_CALL_COUNT
    assert list(api.snapshots.call_args.args[0]) == [SKILL.title]
    api._request.assert_not_called()
    wrong = replace(mod, text=mod.text.replace("level=3", "level=2"))
    issues = dependency_issues(api, [wrong, GEM])
    assert list(issues) == [mod.title]
    assert "Cold_Wave level 2" in issues[mod.title]


@pytest.mark.parametrize(
    "name",
    [
        "secondary_skill_id",
        "ruthless_skill_id",
        "ruthless_secondary_skill_id",
        "tattoo_skill_id",
        "graft_skill_id",
    ],
)
def test_secondary_grants_are_never_inferred_from_the_primary_skill(name: str) -> None:
    api = wiki(GAME_PAGE, TAG_PAGE, SKILL)
    draft = replace(GEM, text=GEM.text[:-2] + f"|{name}=Other" + "}}")
    assert "Other" in dependency_issues(api, [draft])[GEM.title]


@pytest.mark.parametrize(
    "damage",
    [
        {"text": "{{Skill|skill_id=Other|level1=1}}"},
        {"text": SKILL.text[:-2] + "|is_in_game=false}}"},
        {"text": "plain text"},
        {"redirect": True},
        {"namespace": 0},
    ],
)
def test_a_mismatched_skill_page_cannot_satisfy_a_grant(damage: dict[str, object]) -> None:
    api = wiki(GAME_PAGE, TAG_PAGE, replace(SKILL, **damage))
    assert "Cold_Wave" in dependency_issues(api, [GEM])[GEM.title]


def test_unknown_game_readers_and_missing_or_duplicate_modifiers_are_held() -> None:
    api = wiki(
        replace(GAME_PAGE, text="return load()"), TAG_PAGE, SKILL, cargo=["Dup", "Dup", "Found"]
    )
    gem = replace(GEM, text=GEM.text.replace("tags=default", "tags=unknown|enchantment1=Miss"))
    monster = Change(
        "monsters",
        Snapshot("Monster:Rat", 0, 0, "", "now", 10006),
        "{{Monster|metadata_id=Rat|part1_mod_ids=Dup, Found|skill_ids=Cold_Wave}}",
    )
    area = Change(
        "areas",
        Snapshot("Area:Hall", 0, 0, "", "now", 10012),
        "{{Area|id=Hall|modifier_ids=Found|spawn_weight1_tag=default}}",
    )
    room = Change(
        "incursion",
        Snapshot("Palace", 0, 0, "", "now"),
        "{{Incursion room|id=Palace2|modifier_ids=Found, Miss}}",
    )
    issues = dependency_issues(api, [gem, monster, area, room])
    assert "Miss" in issues[room.title]
    assert issues.keys() == {GEM.title, monster.title, room.title}
    assert all(v in issues[GEM.title] for v in ("Module:Game", "unknown", "Miss"))
    assert "Multiple modifier rows in Cargo: Dup" in issues[monster.title]
    api._request.assert_called_once()
    assert api._request.call_args.kwargs["where"] == 'mods.id IN ("Dup","Found","Miss")'
