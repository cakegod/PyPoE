"""Tests for PyPoE.game.simulation.mods

TODO
===============================================================================

- Test for translation
"""

from types import SimpleNamespace

import pytest

from PyPoE.game.constants.poe1 import MOD_DOMAIN, MOD_GENERATION_TYPE
from PyPoE.game.formats.dat import DatRecord
from PyPoE.game.formats.identity import RowId
from PyPoE.game.simulation import mods


class DatRecordOverride(DatRecord):
    keys = {
        "Id": "",
        "Level": 1,
        "Domain": 0,
        "GenerationType": 0,
        "CorrectGroup": "",
        "TagsKeys": [],
        "SpawnWeight_TagsKeys": [{"Id": "default"}],
        "SpawnWeight_Values": [1000],
    }

    def __init__(self, **kwargs):
        self.data = {}

        self.data.update(self.keys)
        self.data.update(kwargs)
        self.parent = SimpleNamespace(file_name="TestMods.dat")
        try:
            raw_id = self.data["Id"]
            if not isinstance(raw_id, (str, int)):
                raise TypeError("Id must be a string or integer")
            self.rowid = RowId(int(raw_id))
        except (KeyError, TypeError, ValueError):
            self.rowid = RowId(id(self))

    def __getitem__(self, item):
        return self.data[item]

    def __repr__(self):
        return "DatRecordOverride(%r)" % self.data


class TestGetModFromId:
    mod_list = [
        DatRecordOverride(
            Id="0",
        ),
    ]

    def test(self):
        assert self.mod_list[0] == mods.get_mod_from_id("0", self.mod_list)
        assert mods.get_mod_from_id("does_not_exist", self.mod_list) is None


class TestGetSpawnChanceCalculator:
    mod_list = [
        DatRecordOverride(
            Id="0",
            CorrectGroup="A",
            Domain=MOD_DOMAIN.ITEM.value,
            GenerationType=MOD_GENERATION_TYPE.PREFIX.value,
        ),
        DatRecordOverride(
            Id="1",
            CorrectGroup="A",
            Domain=MOD_DOMAIN.ITEM.value,
            GenerationType=MOD_GENERATION_TYPE.PREFIX.value,
        ),
        DatRecordOverride(
            Id="2",
            CorrectGroup="A",
            Domain=MOD_DOMAIN.ITEM.value,
            GenerationType=MOD_GENERATION_TYPE.PREFIX.value,
        ),
        DatRecordOverride(
            Id="3",
            CorrectGroup="B",
            Domain=MOD_DOMAIN.ITEM.value,
            GenerationType=MOD_GENERATION_TYPE.PREFIX.value,
        ),
        DatRecordOverride(
            Id="4",
            CorrectGroup="B",
            Domain=MOD_DOMAIN.ITEM.value,
            GenerationType=MOD_GENERATION_TYPE.PREFIX.value,
            SpawnWeight_TagsKeys=[
                {"Id": "nope"},
                {"Id": "half"},
                {"Id": "default"},
            ],
            SpawnWeight_Values=[
                0,
                500,
                1000,
            ],
        ),
    ]

    @pytest.fixture
    def scc(self):
        return {
            "nope": mods.SpawnChanceCalculator(self.mod_list, tags=["default", "nope"]),
            "half": mods.SpawnChanceCalculator(self.mod_list, tags=["default", "half"]),
            "default": mods.SpawnChanceCalculator(self.mod_list, tags=["default"]),
        }

    def test_total_weight(self, scc):
        assert scc["default"].get_total_spawn_weight() == 5000
        assert scc["half"].get_total_spawn_weight() == 4500
        assert scc["nope"].get_total_spawn_weight() == 4000

    def test_spawn_chance_no_remove(self, scc):
        assert scc["default"].spawn_chance("0", remove=False) == 1000 / 5000
        assert scc["half"].spawn_chance("0", remove=False) == 1000 / 4500
        assert scc["half"].spawn_chance("4", remove=False) == 500 / 4500

    def test_spawn_chance_remove(self, scc):
        assert scc["default"].spawn_chance("0", remove=True) == 1000 / 5000
        assert scc["default"].spawn_chance("3", remove=True) == 1000 / 2000
        assert scc["default"].spawn_chance("0", remove=False) == 0


class TestGetSpawnWeight:
    data = DatRecordOverride(
        SpawnWeight_TagsKeys=[
            {"Id": "a"},
            {"Id": "b"},
            {"Id": "c"},
            {"Id": "default"},
        ],
        SpawnWeight_Values=[
            1,
            2,
            3,
            1000,
        ],
    )

    def test_basic(self):
        assert (
            mods.get_spawn_weight(
                self.data,
                [
                    "default",
                ],
            )
            == 1000
        )
        assert (
            mods.get_spawn_weight(
                self.data,
                [
                    "a",
                ],
            )
            == 1
        )

    def test_order(self):
        assert mods.get_spawn_weight(self.data, ["a", "default"]) == 1
        assert mods.get_spawn_weight(self.data, ["default", "a"]) == 1
        assert mods.get_spawn_weight(self.data, ["b", "c", "default"]) == 2


class TestGenerateSpawnableModList:
    mod_list = [
        DatRecordOverride(
            Id="0",
            CorrectGroup="0",
            Domain=MOD_DOMAIN.ITEM.value,
            GenerationType=MOD_GENERATION_TYPE.PREFIX.value,
        ),
        DatRecordOverride(
            Id="1",
            CorrectGroup="1",
            Domain=MOD_DOMAIN.ITEM.value,
            GenerationType=MOD_GENERATION_TYPE.SUFFIX.value,
        ),
        DatRecordOverride(
            Id="2",
            CorrectGroup="2",
            Level=50,
            Domain=MOD_DOMAIN.ITEM.value,
            GenerationType=MOD_GENERATION_TYPE.PREFIX.value,
        ),
        # should never appear in any of the lists
        DatRecordOverride(
            Id="3",
            CorrectGroup="3",
            Domain=MOD_DOMAIN.ITEM.value,
            GenerationType=MOD_GENERATION_TYPE.SUFFIX.value,
            SpawnWeight_Values=[0],
        ),
        # Should not appear unless specifically asked for
        DatRecordOverride(
            Id="4",
            CorrectGroup="4",
            Domain=MOD_DOMAIN.ITEM.value,
            GenerationType=MOD_GENERATION_TYPE.SUFFIX.value,
            SpawnWeight_TagsKeys=[{"Id": "different"}],
        ),
    ]

    def test_domain_and_generation_type(self):
        assert (
            mods.generate_spawnable_mod_list(
                self.mod_list,
                domain=MOD_DOMAIN.AREA,
                generation_type=MOD_GENERATION_TYPE.PREFIX,
            )
            == []
        ), "Got a list for something should not match anything"
        assert [self.mod_list[1]] == mods.generate_spawnable_mod_list(
            self.mod_list,
            domain=MOD_DOMAIN.ITEM,
            generation_type=MOD_GENERATION_TYPE.SUFFIX,
        ), "Should have found only one match"

    def test_level(self):
        assert [self.mod_list[0], self.mod_list[2]] == mods.generate_spawnable_mod_list(
            self.mod_list,
            domain=MOD_DOMAIN.ITEM,
            generation_type=MOD_GENERATION_TYPE.PREFIX,
            level=50,
        ), "Should have found both eligible prefixes"

    def test_tags(self):
        assert (
            mods.generate_spawnable_mod_list(
                self.mod_list,
                domain=MOD_DOMAIN.AREA,
                generation_type=MOD_GENERATION_TYPE.PREFIX,
                tags=["different"],
            )
            == []
        ), "Should have found only one match"
