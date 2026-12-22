from collections import UserDict, UserString
from collections.abc import Sequence
from types import SimpleNamespace
from typing import SupportsIndex, overload, override

import pytest

from pypoe.export.options import BuilderOptions
from pypoe.game.constants.poe1 import LifeforceTypes
from pypoe.wiki.poe1.lua import Lua, LuaFormatter
lazy from tests._native import Native

_TWO_NPCS = 2
_THIRD_READ = 3


class Row(UserDict[str, object]):
    rowid: int = 4


class _FailingIcon(UserString):
    _failure: str | None = None

    def __init__(self, seq: str | UserString = "") -> None:
        super().__init__(seq)

    # Keep the subtype through extension removal and basename extraction.
    @override
    def replace(
        self, old: str | UserString, new: str | UserString, maxsplit: SupportsIndex = -1
    ) -> _FailingIcon:
        old_text = old.data if isinstance(old, UserString) else old
        new_text = new.data if isinstance(new, UserString) else new
        return type(self)(self.data.replace(old_text, new_text, maxsplit))

    @override
    def __getitem__(
        self,
        index: SupportsIndex
        | slice[SupportsIndex | None, SupportsIndex | None, SupportsIndex | None],
    ) -> _FailingIcon:
        return type(self)(self.data[index])

    @override
    def __str__(self) -> str:
        if self._failure == "conversion":
            raise OSError("conversion")
        return self.data

    @override
    def __format__(self, spec: str) -> str:
        del spec
        return "wrong filename"


def _failing_icon_type(failure: str | None) -> type[_FailingIcon]:
    class FailingIcon(_FailingIcon):
        _failure: str | None = failure

    return FailingIcon


class _LazyIcon(Row):
    reads: int
    column: str
    failure: str | None
    icon_type: type[_FailingIcon]

    def __init__(self, *, column: str, failure: str | None, **values: object) -> None:
        super().__init__(values)
        self.reads = 0
        self.column = column
        self.failure = failure
        self.icon_type = _failing_icon_type(failure)

    @override
    def __getitem__(self, key: str) -> object:
        if key != self.column:
            return super().__getitem__(key)
        self.reads += 1
        if self.reads == _THIRD_READ and self.failure == "lookup":
            raise OSError("lookup")
        return self.icon_type("Art/Icon.dds") if self.reads == 1 else "Art/Fresh.dds"


class PackRow(UserDict[str, object]):
    @override
    def __hash__(self) -> int:
        return id(self)


@pytest.mark.shared_native("Lua.minimap")
@pytest.mark.usefixtures("compare_builders")
def test_minimap_modules_keep_file_and_result_order(monkeypatch: pytest.MonkeyPatch) -> None:
    parser = object.__new__(Lua)
    monkeypatch.setattr(
        parser,
        "rr",
        {"MinimapIcons.dat64": [Row(Id="portal"), Row(Id="new-waypoint")]},
        raising=False,
    )

    rows, lookup = parser.minimap(BuilderOptions())

    assert rows.out_file == "minimap_icons.lua"
    assert lookup.text == 'local data = {\n\tportal = 5, \n\t["new-waypoint"] = 5, \n}\nreturn data'
    assert lookup.out_file == "minimap_icons_lookup.lua"
    assert lookup.titles == ("Module:Minimap/minimap_icons_lookup",)
    assert lookup.game == 1
    assert not lookup.related


@pytest.mark.shared_native("Lua.delve")
@pytest.mark.usefixtures("compare_builders")
def test_delve_radius_has_one_stat_for_two_amounts(monkeypatch: pytest.MonkeyPatch) -> None:
    row = Row(
        DelveUpgradeTypeKey=SimpleNamespace(name="DYNAMITE_RADIUS"),
        UpgradeLevel=1,
        Cost=110,
        StatsKeys=[Row(Id="delve_dynamite_radius_+%")],
        StatValues=[25, 1],
    )
    parser = object.__new__(Lua)
    tables = {
        "DelveLevelScaling.dat64": [],
        "DelveResourcePerLevel.dat64": [],
        "DelveUpgrades.dat64": [row],
        "DelveCraftingModifiers.dat64": [],
    }
    monkeypatch.setattr(parser, "rr", tables, raising=False)
    modules = {draft.out_file: draft.text for draft in parser.delve(BuilderOptions())}
    stats = modules["delve_upgrade_stats.lua"]
    assert stats.count("delve_dynamite_radius_+%") == 1
    assert "value = 25" in stats
    assert "cost" not in stats
    assert "cost = 110" in modules["delve_upgrades.lua"]

    row["StatsKeys"] = [Row(Id="other")]
    with pytest.raises(ValueError, match="longer"):
        pytest.fail(str(parser.delve(BuilderOptions())))


@pytest.mark.shared_native("Lua.delve")
@pytest.mark.usefixtures("compare_builders")
def test_fossil_restrictions_follow_the_crafting_tag_link(monkeypatch: pytest.MonkeyPatch) -> None:
    fossil = Row(
        BaseItemTypesKey=Row(Id="Fossil"),
        ForbiddenDelveCraftingTagsKeys=[Row(TagsKey=Row(Id="fire"))],
        AllowedDelveCraftingTagsKeys=[Row(TagsKey=Row(Id="cold"))],
        NegativeWeight_TagsKeys=[],
        NegativeWeight_Values=[],
        Weight_TagsKeys=[Row(Id="attack")],
        Weight_Values=[100],
    )
    tables = {
        "DelveLevelScaling.dat64": [],
        "DelveResourcePerLevel.dat64": [],
        "DelveUpgrades.dat64": [],
        "DelveCraftingModifiers.dat64": [fossil],
    }
    parser = object.__new__(Lua)
    monkeypatch.setattr(parser, "rr", tables, raising=False)
    modules = {draft.out_file: draft.text for draft in parser.delve(BuilderOptions())}
    assert 'forbidden_tags = {"fire"}' in modules["fossils.lua"]
    assert 'allowed_tags = {"cold"}' in modules["fossils.lua"]
    assert 'tag = "attack"' in modules["fossil_weights.lua"]


@pytest.mark.shared_native("Lua.harvest")
@pytest.mark.usefixtures("compare_builders")
def test_harvest_extra_page_is_nested_under_module_target(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def ensure_index(_name: str) -> None:
        return None

    indexable = SimpleNamespace(ensure_index=ensure_index)
    parser = object.__new__(Lua)
    monkeypatch.setattr(
        parser,
        "rr",
        {
            "BaseItemTypes.dat64": indexable,
            "Words.dat64": indexable,
            "HarvestCraftOptions.dat64": [
                Row(
                    Id="harvest",
                    Text="Effect",
                    Lifeforce=zip(
                        [LifeforceTypes.WILD, LifeforceTypes.SACRED], [50, 1], strict=True
                    ),
                )
            ],
        },
        raising=False,
    )

    (result,) = parser.harvest(BuilderOptions())

    assert "cost_wild = 50," in result.text
    assert "cost_sacred = 1," in result.text
    assert result.titles == ("Module:Harvest/harvest_crafting_options",)
    assert result.related == ("Template:Harvest/cargo/harvest_crafting_options/store_data_1",)


@pytest.mark.parametrize(
    ("weights", "expected"), [([], []), ([1, 2, 3], []), ([0], [0, 0]), ([100, 50], [100, 50])]
)
@pytest.mark.shared_native("Lua.packs")
@pytest.mark.usefixtures("compare_builders")
def test_monster_pack_area_weights(
    monkeypatch: pytest.MonkeyPatch, weights: list[int], expected: list[int]
) -> None:
    pack = PackRow(
        Id="pack",
        Unknown1=0,
        Unknown2=0,
        Unknown0=0,
        BossMonsterCount=0,
        BossMonsterSpawnChance=0,
        WorldAreasKeys=[Row(Id="A", Name="First"), Row(Id="B", Name="Last")],
        Data0=weights,
        BossMonster_MonsterVarietiesKeys=[],
    )
    parser = object.__new__(Lua)
    monkeypatch.setattr(
        parser,
        "rr",
        {
            "MonsterPacks.dat64": [pack],
            "NecropolisPacks.dat64": [],
            "CorpseTypeTags.dat64": [],
            "ItemisedNecropolisPacks.dat64": [],
        },
        raising=False,
    )

    def index_for(_table: str, _column: str) -> dict[object, list[object]]:
        return {}

    monkeypatch.setattr(parser, "_index_for", index_for)
    if not expected:
        with pytest.raises(ValueError, match="zip"):
            pytest.fail(str(parser.packs(BuilderOptions())))
        return
    before = weights.copy()
    text = parser.packs(BuilderOptions())[0].text
    first, last = text.split('area_id = "B"')
    assert 'area_id = "A"' in first
    assert f"weight = {expected[0]}," in first
    assert f"weight = {expected[1]}," in last
    assert weights == before


@pytest.mark.shared_native("Lua.packs")
@pytest.mark.usefixtures("compare_builders")
def test_monster_pack_module_keeps_custom_titles_and_lua_newlines(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    pack = PackRow(Id="pack", Name="Pack", Description="One\nTwo", PackLeader2="", Mod=None)
    parser = object.__new__(Lua)
    monkeypatch.setattr(
        parser,
        "rr",
        {
            "MonsterPacks.dat64": [],
            "NecropolisPacks.dat64": [pack],
            "CorpseTypeTags.dat64": [],
            "ItemisedNecropolisPacks.dat64": [],
        },
        raising=False,
    )

    def index_for(_table: str, _column: str) -> dict[object, list[object]]:
        return {pack: []}

    monkeypatch.setattr(parser, "_index_for", index_for)

    results = parser.packs(BuilderOptions())

    assert [r.out_file for r in results] == [
        "monster_packs.lua",
        "necropolis_packs.lua",
        "necropolis_pack_lookup.lua",
    ]
    assert results[1].titles == ("Module:Necropolis_packs/data",)
    assert 'description = "One\\n* Two"' in results[1].text
    assert "leader =" not in results[1].text
    pack["PackLeader2"] = "One\n<white>{Heading}\nPack Leader\n\nDetail\n<red>{Last}"
    assert (
        'leader = "One\\n* {{c|white|Heading}}\\nPack Leader\\n\\n** Detail\\n** {{c|red|Last}}"'
        in parser.packs(BuilderOptions())[1].text
    )


@pytest.mark.parametrize("costs", [[], [3, 5]])
@pytest.mark.shared_native("Lua.crafting_bench")
@pytest.mark.usefixtures("compare_builders")
def test_bench_recipe_rejects_unpaired_costs(
    monkeypatch: pytest.MonkeyPatch, costs: list[int]
) -> None:
    row = Row(Cost_BaseItemTypes=[Row(Name="Orb")], Cost_Values=costs)
    parser = object.__new__(Lua)
    monkeypatch.setattr(parser, "rr", {"CraftingBenchOptions.dat64": [row]}, raising=False)
    with pytest.raises(ValueError, match="zip"):
        pytest.fail(str(parser.crafting_bench(BuilderOptions())))


@pytest.mark.shared_native
def test_heist_preserves_raw_stat_values_but_translates_every_integer(
    native: Native | None,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def translate(stats: list[str], values: list[int | float]) -> SimpleNamespace:
        assert stats == ["a", "b"]
        assert values == [2, -3, 5]
        return SimpleNamespace(lines=["example"])

    class Values(Sequence[float]):
        _values: list[float]

        def __init__(self, values: list[float]) -> None:
            self._values = values

        @override
        def __len__(self) -> int:
            return len(self._values)

        @overload
        def __getitem__(self, key: SupportsIndex, /) -> float: ...

        @overload
        def __getitem__(
            self,
            key: slice[SupportsIndex | None, SupportsIndex | None, SupportsIndex | None],
            /,
        ) -> list[float]: ...

        @override
        def __getitem__(
            self,
            key: SupportsIndex
            | slice[SupportsIndex | None, SupportsIndex | None, SupportsIndex | None],
            /,
        ) -> float | list[float]:
            # A later lookup must observe the replacement, not a cached value list.
            npc["StatValues"] = [2.5, -3.25, 5]
            if isinstance(key, slice):
                return self._values[key]
            return self._values[key]

    npc = Row(
        MonsterVarietiesKey=Row(Id="Npc"),
        SkillLevel_HeistJobsKeys=[],
        HeistNPCStatsKeys=[Row(StatsKey=Row(Id="a")), Row(StatsKey=Row(Id="b"))],
        StatValues=Values([2.5]),
    )
    parser = object.__new__(Lua)
    tables = {"HeistAreas.dat64": [], "HeistJobs.dat64": [], "HeistNPCs.dat64": [npc]}
    cache = {"stat_descriptions.csd": SimpleNamespace(get_translation=translate)}
    monkeypatch.setattr(parser, "tc", cache, raising=False)
    monkeypatch.setattr(parser, "rr", tables, raising=False)
    modules = {page.out_file: page.text for page in parser.heist(BuilderOptions())}
    assert 'stat_text = "example"' in modules["heist_npcs.lua"]
    stats = " ".join(modules["heist_npc_stats.lua"].split())
    assert stats.count('npc_id = "Npc"') == _TWO_NPCS
    assert 'stat_id = "a", value = 2.5' in stats
    assert 'stat_id = "b", value = -3.25' in stats

    npc["StatValues"] = [1]
    with pytest.raises(IndexError):
        pytest.fail(str(parser.heist(BuilderOptions())))
    if native is not None:
        assert native("render.heist", "Npc", ["a", "b"], [2.5, -3.25, 5], "example") == [
            [2, -3, 5],
            modules["heist_npcs.lua"],
            modules["heist_npc_stats.lua"],
        ]
        assert native.reject("render.heist", "Npc", ["a", "b"], [1], "example")


@pytest.mark.parametrize(
    ("table", "column", "role"),
    [("Skills", "HouseIcon", "skill"), ("Supports", "GemIcon", "support")],
)
@pytest.mark.parametrize("failure", ["lookup", "conversion", None])
@pytest.mark.shared_native
def test_mercenary_icon_read_conversion_and_write_order(
    native: Native | None,
    monkeypatch: pytest.MonkeyPatch,
    table: str,
    column: str,
    role: str,
    failure: str | None,
) -> None:
    parser = object.__new__(Lua)
    tables: dict[str, list[object]] = {
        f"Mercenary{name}.dat64": []
        for name in ("Classes", "Builds", "BuildExtraStats", "Skills", "Supports")
    }
    tables[f"Mercenary{table}.dat64"].append(
        _LazyIcon(Id="support", Stats=[], column=column, failure=failure)
    )
    events: list[object] = []

    def get_file(path: str) -> bytes:
        events.append(path)
        return b"icon"

    def image_init(_args: BuilderOptions) -> None:
        return None

    def write_dds(**values: object) -> None:
        events.append(values["out_path"])

    source = SimpleNamespace(get_file=get_file)
    monkeypatch.setattr(parser, "rr", tables, raising=False)
    monkeypatch.setattr(parser, "_image_init", image_init)
    monkeypatch.setattr(parser, "_img_path", "", raising=False)
    monkeypatch.setattr(parser, "file_system", source, raising=False)
    monkeypatch.setattr(parser, "_write_dds", write_dds)

    args = BuilderOptions(store_images=True)
    if failure:
        with pytest.raises(OSError, match=failure):
            pytest.fail(str(parser.mercenaries(args)))
        assert events == ([] if failure == "lookup" else ["Art/Fresh.dds"])
    else:
        modules = parser.mercenaries(args)
        assert events == ["Art/Fresh.dds", f"Icon mercenary {role} icon.dds"]
        [owner] = [page for page in modules if page.files]
        assert owner.title == "Module:Mercenaries/" + table.lower()
        assert owner.files == ((f"Icon mercenary {role} icon.png", "Art/Fresh.dds"),)
    if native is not None:
        assert native(
            "maps.mercenary",
            table,
            column,
            ["Art/Icon.dds", "Art/Fresh.dds", "Art/Fresh.dds"],
            failure,
        ) == [
            failure,
            events,
            []
            if failure
            else [
                "Module:Mercenaries/" + table.lower(),
                [[f"Icon mercenary {role} icon.png", "Art/Fresh.dds"]],
            ],
        ]


@pytest.mark.shared_native
def test_compact_lua_preserves_legacy_separators_and_escaping(native: Native | None) -> None:
    data = {"tags": [False, 'a"\r\nb'], 2: True}
    assert LuaFormatter.format_value(data, newline=False) == (
        '{tags = {false, "a\\"<br>b"}["2"] = true}'
    )
    if native is not None:
        assert native("render.compact", 1, data) == LuaFormatter.format_value(data, newline=False)
