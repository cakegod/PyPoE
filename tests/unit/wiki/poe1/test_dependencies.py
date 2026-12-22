"""A marked change needs the same live readers and references when it is rebuilt."""

from dataclasses import replace
from typing import TYPE_CHECKING, override

import pytest

if TYPE_CHECKING:
    from collections.abc import Iterable

from pypoe.wiki.api import Snapshot
from pypoe.wiki.poe2.site.tags import TITLE as TAGS
from pypoe.wiki.release import dependencies as release_dependencies
from pypoe.wiki.release.dependencies import dependency_issues
from pypoe.wiki.release.log import Change
from pypoe.wiki.sites import POE1
from pypoe.wiki.snapshot import SnapshotWiki

GAME = release_dependencies.GAME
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


class _Wiki(SnapshotWiki):
    def __init__(self, pages: Iterable[Snapshot], *, cargo: Iterable[str] = ()) -> None:
        super().__init__(pages, site=POE1)
        self.snapshot_calls: list[tuple[str, ...]] = []
        self.cargo_calls: list[dict[str, object]] = []
        self._cargo: tuple[str, ...] = tuple(cargo)

    @override
    def snapshots(
        self,
        titles: Iterable[str],
        *,
        images: set[tuple[str, str]] | None = None,
        script_errors: set[str] | None = None,
    ) -> dict[str, Snapshot | None]:
        calls = tuple(titles)
        self.snapshot_calls.append(calls)
        return super().snapshots(calls, images=images, script_errors=script_errors)

    @override
    def _request(
        self, method: str, upload: bytes | None = None, /, **values: str | int
    ) -> dict[str, object]:
        del upload
        self.cargo_calls.append({"method": method, **values})
        return {"cargoquery": [{"title": {"mid": key}} for key in self._cargo]}


def wiki(*pages: Snapshot, cargo: Iterable[str] = ()) -> _Wiki:
    return _Wiki(pages, cargo=cargo)


@pytest.mark.shared_native("wiki.dependency_issues")
@pytest.mark.usefixtures("check_native_calls")
def test_gem_variants_and_granted_levels_need_verified_skill_articles() -> None:
    api = wiki(GAME_PAGE, TAG_PAGE, SKILL)
    mod = Change(
        "mods",
        Snapshot("Modifier:A", 4, 5, "{{Mod|id=A}}", "now", 10004),
        "{{Mod|id=A|granted_skill=Cold_Wave|granted_effect1_id=Cold_Wave|granted_effect1_level=3}}",
    )
    assert not dependency_issues(api, [mod, GEM])
    assert len(api.snapshot_calls) == _SNAPSHOT_CALL_COUNT
    assert list(api.snapshot_calls[-1]) == [SKILL.title]
    assert not api.cargo_calls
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
@pytest.mark.shared_native("wiki.dependency_issues")
@pytest.mark.usefixtures("check_native_calls")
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
@pytest.mark.shared_native("wiki.dependency_issues")
@pytest.mark.usefixtures("check_native_calls")
def test_a_mismatched_skill_page_cannot_satisfy_a_grant(damage: dict[str, object]) -> None:
    api = wiki(GAME_PAGE, TAG_PAGE, replace(SKILL, **damage))
    assert "Cold_Wave" in dependency_issues(api, [GEM])[GEM.title]


@pytest.mark.shared_native("wiki.dependency_issues")
@pytest.mark.usefixtures("check_native_calls")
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
    assert len(api.cargo_calls) == 1
    assert api.cargo_calls[0]["where"] == 'mods.id IN ("Dup","Found","Miss")'
