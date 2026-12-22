"""PoE 1 wiki comparisons must use the same local builders as offline exports."""

from struct import pack
from typing import TYPE_CHECKING, Protocol, cast

import pytest

from pypoe.cli.frontend import main_cli
from pypoe.export.context import DataContext
from pypoe.game.constants.poe1 import GemStyles
from pypoe.game.formats.dat import DAT_FILE_MAGIC_NUMBER
from pypoe.game.formats.identity import Language
from pypoe.game.schemas.fields import UNIQUE_ID, Specification
from pypoe.game.schemas.fields import table as schema_table
from pypoe.wiki.contract import bulk_export
from pypoe.wiki.inventory import build_inventory
from pypoe.wiki.poe1.skills import SkillParser
from pypoe.wiki.poe2.article import ArticleTemplate, article_fields
from tests.conftest import write_bytes, write_text
lazy from tests._native import Native

if TYPE_CHECKING:
    from collections.abc import Callable, Mapping
    from pathlib import Path

    from pypoe.game.formats.dat import DatRecord, Table


class _TestTables(Protocol):
    def add(self, name: str, *rows: Mapping[str, object]) -> Table: ...
    def __getitem__(self, key: str) -> Table: ...
    def __setitem__(self, key: str, value: Table) -> None: ...


def _context_factory(data: DataContext) -> Callable[..., DataContext]:
    def factory(*_args: object, **_kwargs: object) -> DataContext:
        return data

    return factory


def _gem_item_row(
    name: str, key: str, classes: Table, kind: str = "Active Skill Gem"
) -> dict[str, object]:
    return {
        "Id": key,
        "Name": name,
        "ItemClassesKey": classes.index["Id"][kind][0],
        "Width": 1,
        "Height": 1,
        "InheritsFrom": "Base",
        "DropLevel": 1,
        "TagsKeys": [],
        "Implicit_ModsKeys": [],
        "TalismanEnchants": [],
        "ItemVisualIdentity": {"DDSFile": ""},
    }


def _add_gem_base_items(rows: _TestTables) -> tuple[str, str]:
    ordinary = "Metadata/Items/Gems/SkillGemPrism"
    vaal = "Metadata/Items/Gems/SkillGemVaalPrism"
    classes = rows.add(
        "ItemClasses.dat64",
        *({"Id": name} for name in ("Active Skill Gem", "Support Skill Gem", "Other")),
    )
    assert (
        rows.add(
            "BaseItemTypes.dat64",
            _gem_item_row("Prism", ordinary, classes),
            _gem_item_row("Vaal Prism", vaal, classes),
            _gem_item_row("Other", "Metadata/Other", classes, "Other"),
        )
        is not None
    )
    return ordinary, vaal


def _add_gem_variants(rows: _TestTables, vaal: str) -> None:
    effects = rows.add(
        "GrantedEffects.dat64", *({"Id": key} for key in ("Prism", "Split", "VaalPrism"))
    )
    primary, split, vaal_skill = effects
    assert (
        rows.add(
            "GrantedEffectsPerLevel.dat64",
            *(
                {"GrantedEffect": skill, "Level": level, "PlayerLevelReq": level}
                for skill in effects
                for level in [1, 2]
            ),
        )
        is not None
    )
    assert (
        rows.add(
            "ItemExperiencePerLevel.dat64",
            {"ItemExperienceType": 1, "Experience": 5, "ItemCurrentLevel": 1},
        )
        is not None
    )
    base: dict[str, object] = {
        "Name": "",
        "GemTags": [],
        "GrantedEffect": primary,
        "GrantedEffectHardmode": {"Id": "PrismHard"},
        "GrantedEffect2": None,
        "GrantedEffect2Hardmode": None,
        "ItemColor": GemStyles.DEFAULT,
    }
    variants = rows.add(
        "GemEffects.dat64",
        base,
        dict(
            base,
            Name="Prism of Splitting",
            GrantedEffect=split,
            ItemColor=GemStyles.TRANSFIGURED_X,
        ),
        dict(base, GrantedEffect=vaal_skill, GrantedEffect2=primary),
    )
    gem: dict[str, object] = {
        "StrengthRequirementPercent": 40,
        "DexterityRequirementPercent": 60,
        "IntelligenceRequirementPercent": 100,
        "ItemExperienceType": 1,
    }
    assert (
        rows.add(
            "SkillGems.dat64",
            dict(
                gem,
                BaseItemTypesKey=0,
                GemVariants=variants[:2],
                VaalVariant_BaseItemTypesKey={"Id": vaal},
            ),
            dict(gem, BaseItemTypesKey=1, GemVariants=variants[1:][::-1], IsVaalVariant=True),
        )
        is not None
    )


@pytest.mark.shared_native
@pytest.mark.usefixtures("inventory_backend")
def test_gems_share_the_item_pass_but_keep_their_own_ids(
    tmp_path: Path,
    dat_tables: Callable[[Specification], _TestTables],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    data = DataContext(str(tmp_path), Language("English"), "3.30.0.9.2", game=1)
    data.quantifiers = {}
    rows = dat_tables(data.specification)
    monkeypatch.setattr(data, "rr", rows)
    write_text(
        tmp_path / "Base.it",
        'version 1\nextends "nothing"\nBase\n{\n tag = "test"\n}\n',
        encoding="utf-16",
    )
    ordinary, vaal = _add_gem_base_items(rows)
    _add_gem_variants(rows, vaal)
    inventory = build_inventory(data, {"items", "gems"}, tmp_path, "", debug=True)
    assert not inventory.failures
    assert [page.title for page in inventory.pages["items"]] == ["Other"]
    gems = inventory.pages["gems"]
    assert [(page.title, page.identity[1]) for page in gems] == [
        ("Prism", ordinary + "#Prism"),
        ("Prism of Splitting", ordinary + "#Split"),
        ("Vaal Prism", vaal + "#VaalPrism"),
    ]
    assert article_fields(gems[1].text)["base_item_id"] == ordinary
    assert article_fields(gems[0].text)["ruthless_skill_id"] == "PrismHard"
    assert article_fields(gems[2].text)["secondary_skill_id"] == "Prism"
    selected = build_inventory(
        data, {"gems"}, tmp_path, "", targets={"gems": {ordinary + "#Split"}}
    )
    assert not selected.failures
    assert selected.pages == {"gems": [gems[1]]}
    missing = ordinary + "#Gone"
    partial = build_inventory(
        data, {"gems"}, tmp_path, "", targets={"gems": {ordinary + "#Split", missing}}
    )
    assert partial.pages == selected.pages
    assert [key for _, key, _ in partial.failures] == [missing]
    monkeypatch.setattr("pypoe.export.context.DataContext", _context_factory(data))
    for topic in ("gem", "item"):
        request = bulk_export(
            topic,
            game=1,
            data_dir=tmp_path,
            language="English",
            patch=None,
            output_dir=tmp_path / topic,
        )
        assert main_cli(request.argv) == 0
        assert sorted(path.read_bytes() for path in request.directory.iterdir()) == sorted(
            page.text.encode() for page in inventory.pages[topic + "s"]
        )


@pytest.mark.shared_native
@pytest.mark.usefixtures("inventory_backend")
def test_passive_drafts_match_both_wiki_trees_including_ruthless_and_zero(
    tmp_path: Path,
    dat_tables: Callable[[Specification], _TestTables],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    data = DataContext(str(tmp_path), Language("English"), game=1)
    data.quantifiers = {}
    rows = dat_tables(data.specification)
    monkeypatch.setattr(data, "rr", rows)
    folder = tmp_path / "Metadata" / "StatDescriptions"
    folder.mkdir(parents=True)
    write_text(
        folder / "passive_skill_stat_descriptions.csd",
        'description\n 1 cold\n 1\n # "{0} cold"\n',
        encoding="utf-16",
    )
    cold = [{"Id": "cold"}]
    assert rows.add("PassiveSkillTrees.dat64") is not None
    assert (
        rows.add(
            "PassiveSkills.datc64",
            {
                "Id": "Main",
                "Name": "Winter",
                "Stats": cold,
                "StatsHardmode": cold,
                "Stat1Value": 10,
                "Stat1ValueHardmode": 0,
                "PassiveSkillGraphId": 1,
                "HasHardmodeAlternate": True,
                "SkillPointsGranted": 0,
                "SkillPointsGrantedHardmode": 0,
                "Icon_DDSFile": "Art/Snow.dds",
                "PassiveSkillBuffs": [],
                "BuffsHardmode": [],
            },
        )
        is not None
    )
    assert (
        rows.add(
            "AlternatePassiveSkills.datc64",
            {
                "Id": "Alt",
                "Name": "Frost",
                "StatsKeys": cold,
                "Stat1Min": 0,
                "Stat1Max": 7,
                "AlternateTreeVersionsKey": {"Id": "Old"},
                "DDSIcon": "Art/Frost.dds",
                "PassiveType": [],
                "RandomMin": 0,
                "RandomMax": 0,
            },
        )
        is not None
    )
    inventory = build_inventory(data, {"passives"}, tmp_path, "", debug=True)
    assert not inventory.failures
    main, alternate = inventory.pages["passives"]
    assert ArticleTemplate.read(main.text, "Passive skill").fields["ruthless_stat1_value"] == "0"
    assert (
        ArticleTemplate.read(alternate.text, "Passive skill").fields.items()
        >= {"alternate_tree": "Old", "stat1_min": "0", "stat1_max": "7"}.items()
    )
    monkeypatch.setattr("pypoe.export.context.DataContext", _context_factory(data))
    for page in (main, alternate):
        job = bulk_export(
            "passive",
            game=1,
            data_dir=tmp_path,
            language="English",
            patch=None,
            output_dir=tmp_path / page.title.split(":")[1],
            alternate=page == alternate,
        )
        assert main_cli(job.argv) == 0
        [draft] = job.directory.iterdir()
        assert draft.read_bytes() == page.text.encode()


@pytest.mark.shared_native
def test_single_passive_only_opens_requested_and_connected_dat_rows(
    native: Native | None, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    data = DataContext(str(tmp_path), Language("English"), game=1)
    data.quantifiers = {}
    folder = tmp_path / "Data"
    folder.mkdir()
    scripts = tmp_path / "Metadata" / "StatDescriptions"
    scripts.mkdir(parents=True)
    write_text(scripts / "passive_skill_stat_descriptions.csd", "", encoding="utf-16")
    paths = schema_table(("ref|string", "Id", "PassiveSkillGraph"))
    stats = schema_table(
        UNIQUE_ID,
        ("ref|string", "Name", "Icon_DDSFile"),
        ("ushort", "PassiveSkillGraphId"),
        ("bool", "IsNotable"),
        (
            "int",
            "IsProxyPassive",
            "SkillType",
            "Stats",
            "StatsHardmode",
            "PassiveSkillBuffs",
            "BuffsHardmode",
        ),
    )
    schema = Specification(1, {"PassiveSkillTrees.dat": paths, "PassiveSkills.dat": stats})
    monkeypatch.setattr(data, "specification", schema)
    monkeypatch.setattr("pypoe.export.context.DataContext", _context_factory(data))

    def store(name: str, fmt: str, rows: list[tuple[str | int, ...]]) -> None:
        payload = bytearray(DAT_FILE_MAGIC_NUMBER)

        def field(value: str | int) -> int:
            if isinstance(value, int):
                return value
            offset = len(payload)
            payload.extend(value.encode("utf-16-le") + bytes(4))
            return offset

        packed = b"".join(pack(fmt, *map(field, row)) for row in rows)
        write_bytes(folder / name, pack("<I", len(rows)) + packed + payload)

    store("PassiveSkillTrees.dat64", "<QQ", [("Default", "Data/Tree")])
    store(
        "PassiveSkills.datc64",
        "<QQQH?6i",
        [
            (identity, f"Passive {node}", "Art/Snow.dds", node, 1, *([0] * 6))
            for identity, node in (("Main", 1), ("", 2), ("Connected", 2), ("Unrelated", 3))
        ],
    )
    write_bytes(
        folder / "Tree.psg",
        bytes((7, 8, 0))
        + pack("<IIffI5xI", 0, 1, 0, 0, 0, 2)
        + pack("<IIIIIi", 1, 0, 0, 1, 2, 0)
        + pack("<IIII", 2, 0, 0, 0),
    )
    output = tmp_path / "draft"
    args = ["passive", "export", "--offline", "--game", "1", "--id", "Main"]
    assert main_cli([*args, "--data-dir", str(tmp_path), "--output-dir", str(output)]) == 0
    (draft,) = output.iterdir()
    assert (
        ArticleTemplate.read(draft.read_text(), "Passive skill").fields.items()
        >= {
            "tree1_id": "Default",
            "tree1_connections": "Connected",
            "connections": "Connected",
        }.items()
    )
    passives = data.rr["PassiveSkills.datc64"]
    assert cast("list[object]", vars(passives)["_rows"])[-1] is None
    passives[-1][passives.table_columns["PassiveSkillGraphId"]] = 2
    passives.build_index("PassiveSkillGraphId")
    assert [int(row.rowid) for row in passives.index["PassiveSkillGraphId"][2]] == [1, 2, 3]
    if native is not None:
        assert native("client.passive", str(tmp_path), schema.as_dict(), "Main", 3, 2) == [
            draft.read_text(),
            [0, 1, 2],
            [1, 2, 3],
        ]


@pytest.mark.shared_native
def test_mastery_export_keeps_named_drafts_without_icons_and_skips_orphans(
    native: Native | None,
    tmp_path: Path,
    dat_tables: Callable[[Specification], _TestTables],
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    data = DataContext(str(tmp_path), Language("English"), game=1)
    data.quantifiers = {}
    rows = dat_tables(data.specification)
    monkeypatch.setattr(data, "rr", rows)
    groups = rows.add(
        "PassiveSkillMasteryGroups.datc64",
        {"Id": "Missing", "Art": None, "MasteryEffects": []},
        {"Id": "Empty", "Art": {"InactiveIcon": ""}, "MasteryEffects": []},
        {"Id": "Orphan", "Art": None, "MasteryEffects": []},
        {"Id": "Valid", "Art": {"InactiveIcon": "Art/Snow.dds"}, "MasteryEffects": []},
    )
    assert (
        rows.add(
            "PassiveSkills.datc64",
            *(
                {"Id": group["Id"], "Name": "Winter", "MasteryGroup": group}
                for group in groups
                if group["Id"] != "Orphan"
            ),
        )
        is not None
    )
    monkeypatch.setattr("pypoe.export.context.DataContext", _context_factory(data))
    job = bulk_export(
        "mastery",
        game=1,
        data_dir=tmp_path,
        language="English",
        patch=None,
        output_dir=tmp_path / "masteries",
    )
    with pytest.warns(UserWarning, match="icon") as warnings:
        assert main_cli(job.argv) == 0
    assert {str(w.message) for w in warnings} == {
        "Missing mastery icon for Missing (Winter)",
        "Missing mastery icon for Empty (Winter)",
    }
    assert "Orphan · No linked passive skill" in capsys.readouterr().err
    fields = {
        path.name: ArticleTemplate.read(path.read_text(), "Mastery").fields
        for path in job.directory.iterdir()
    }
    assert fields == {
        "mastery_Missing.txt": {"id": "Missing", "name": "Winter"},
        "mastery_Empty.txt": {"id": "Empty", "name": "Winter"},
        "mastery_Valid.txt": {"id": "Valid", "name": "Winter", "icon": "Snow"},
    }
    if native is not None:
        from tests._native import _transport
        from tests.unit.wiki._projection import client

        assert native("client.masteries", _transport(client(data))) == [
            fields,
            sorted(str(w.message) for w in warnings),
            ["Orphan · No linked passive skill"],
        ]


@pytest.mark.shared_native
def test_partial_skill_is_held_even_if_an_id_was_already_rendered(
    native: Native | None,
    tmp_path: Path,
    dat_tables: Callable[[Specification], _TestTables],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    data = DataContext(str(tmp_path), Language("English"), game=1)
    data.quantifiers = {}
    rows = dat_tables(data.specification)
    monkeypatch.setattr(data, "rr", rows)
    assert rows.add("GrantedEffects.dat64", {"Id": "First"}, {"Id": "Next"}) is not None
    for table in ("SkillGems", "GemEffects", "ItemExperiencePerLevel"):
        assert rows.add(table + ".dat64") is not None

    def incomplete(
        _self: SkillParser, gra_eff: DatRecord, infobox: dict[str, object], **_kwargs: object
    ) -> None:
        if gra_eff["Id"] == "First":
            infobox["skill_id"] = "First"
        raise ValueError("Unresolved stats")

    monkeypatch.setattr(SkillParser, "_skill", incomplete)
    inventory = build_inventory(data, {"skills"}, tmp_path, "", debug=True)
    [page] = inventory.pages["skills"]
    assert page.hold
    assert "Unresolved stats" in page.hold
    assert inventory.skipped == [("skills", "Next", "Incomplete skill Next: Unresolved stats")]
    if native is not None:
        assert native(
            "client.partial",
            ["First", "Next"],
            {"First": {"skill_id": "First"}},
            "Unresolved stats",
        ) == [page.hold, [list(row) for row in inventory.skipped]]


@pytest.mark.shared_native
@pytest.mark.usefixtures("inventory_backend")
def test_named_lua_job_ignores_tables_required_only_by_other_groups(
    tmp_path: Path,
    dat_tables: Callable[[Specification], _TestTables],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    data = DataContext(str(tmp_path), Language("English"), "3.30.0.9.2", game=1)
    rows = dat_tables(data.specification)
    monkeypatch.setattr(data, "rr", rows)
    assert rows.add("MinimapIcons.dat64", {"Id": "Cave"}) is not None
    inventory = build_inventory(data, {"modules"}, tmp_path, "", modules=("minimap",), debug=True)
    assert not inventory.failures
    first, lookup = inventory.pages["modules"]
    assert first.title == "Module:Minimap/minimap_icons"
    assert lookup.title == "Module:Minimap/minimap_icons_lookup"
    assert 'id = "Cave"' in first.text
    assert "Cave = 1" in lookup.text
    selected = build_inventory(
        data,
        {"modules"},
        tmp_path,
        "",
        modules=("minimap",),
        targets={"modules": {lookup.identity[1]}},
        debug=True,
    )
    assert selected.pages["modules"] == [lookup]
