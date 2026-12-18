"""Tests for PyPoE.game.formats.common.keyvalues"""

import os
from collections import OrderedDict
from tempfile import TemporaryDirectory

import pytest

from PyPoE.game.formats.common import keyvalues
from PyPoE.game.storage.filesystem import FileSystem

data_dir = os.path.join(os.path.split(os.path.split(os.path.realpath(__file__))[0])[0], "fixtures")

data = {
    "Append": {
        "key": [1, 2, 3],
    },
    "Override": {
        "key": 42,
        "warning": 42,
    },
    "OverrideGeneric": {
        "key": 42,
        "no_warning": 42,
    },
    "Extra": {
        "key": -42,
        "key_+": 42,
        "key_-": 42,
        "key_%": 42,
        "key_inherited": 1337,
    },
    "Hash": {
        "key": OrderedDict(((1, True), (2, True), (3, True))),
    },
}


class KeyValuesFile(keyvalues.KeyValueFile):
    EXTENSION = ".kv"
    ORDERED = {("Hash", "key")}
    APPEND = {("Append", "key")}


class KeyValuesFileCache(keyvalues.KeyValueCache[KeyValuesFile]):
    FILE_TYPE = KeyValuesFile


_read_file_name = "keyvalues.kv"
_write_file_name = "keyvalues_write.kv"


class TestKeyValuesFile:
    data = [
        (section, key, value)
        for section, keyvalues in data.items()
        for key, value in keyvalues.items()
    ]

    @pytest.fixture
    def kf_file(self):
        kf = KeyValuesFile(parent_or_file_system=FileSystem(root_path=data_dir))
        kf.read(os.path.join(data_dir, _read_file_name))
        return kf

    @pytest.fixture
    def kf_memory_file(self):
        kf = KeyValuesFile()
        kf.version = 2
        kf.extends = None
        kf["Section1"]["key"] = 42
        kf["Section2"]["key"] = 42

        return kf

    def test_read_attrs(self, kf_file) -> None:
        assert kf_file.version == 2
        assert kf_file.extends == "keyvalues_base"

    @pytest.mark.parametrize(("section", "key", "value"), data)
    def test_read_keyvalues(self, kf_file, section, key, value) -> None:
        assert kf_file[section][key] == value

    def test_write(self, kf_memory_file) -> None:
        with TemporaryDirectory() as d:
            tmp_path = os.path.join(d, _write_file_name)
            kf_memory_file.write(tmp_path)

            kf_should = KeyValuesFile()
            kf_should.read(os.path.join(data_dir, _write_file_name))

            kf_target = KeyValuesFile()
            kf_target.read(tmp_path)

            assert kf_target == kf_should


class TestKeyValuesFileCache:
    @pytest.fixture
    def kf_cache(self):
        kfc = KeyValuesFileCache(path_or_file_system=data_dir)

        return kfc

    def test_cache_get_file(self, kf_cache) -> None:
        kf = kf_cache.get_file(_read_file_name)
        assert kf is kf_cache.get_file(_read_file_name)


def test_inherited_repeated_values_do_not_alias_parent() -> None:
    parent = KeyValuesFile()
    parent["Append"]["key"] = 1
    parent["Hash"]["key"] = 1
    child = KeyValuesFile()
    child["Append"]["key"] = 2
    child.merge(parent)
    child["Hash"]["key"] = 2
    assert parent["Append"]["key"] == [1]
    assert child["Append"]["key"] == [1, 2]
    assert list(parent["Hash"]["key"]) == [1]
    assert list(child["Hash"]["key"]) == [1, 2]


def test_object_template_repeated_keys_and_boolean_round_trip(tmp_path) -> None:
    from PyPoE.game.formats.it import ITFile
    from PyPoE.game.formats.ot import OTFile

    for cls in (OTFile, ITFile):
        source = cls(version=2)
        for tag in ("b", "a", "b"):
            source["Base"]["tag"] = tag
        source["Mods"]["enable_rarity"] = "Rare"
        source["Unknown"]["active"] = False
        path = tmp_path / "output"
        source.write(str(path))
        result = cls()
        result.read(str(path))
        assert list(result["Base"]["tag"]) == ["b", "a"]
        assert result["Unknown"]["active"] is False
        assert source == result


def test_cyclic_parent_is_rejected(tmp_path) -> None:
    text = 'version 2\nextends "self"'.encode("utf-16")
    (tmp_path / "self.kv").write_bytes(text)
    with pytest.raises(keyvalues.ParserError, match="Cyclic inheritance"):
        KeyValuesFile(FileSystem(root_path=str(tmp_path))).read(text)


def test_effective_write_does_not_duplicate_inherited_appends(tmp_path) -> None:
    file_system = FileSystem(root_path=data_dir)
    source = KeyValuesFile(parent_or_file_system=file_system)
    source.read(os.path.join(data_dir, _read_file_name))
    assert source.extends == "keyvalues_base"
    assert source["Append"]["key"] == [1, 2, 3]

    output = tmp_path / "output.kv"
    source.write(output)
    text = output.read_bytes().decode("utf-16")
    assert text.startswith('version 2\nextends "nothing"')
    assert "keyvalues_base" not in text

    result = KeyValuesFile(parent_or_file_system=file_system)
    result.read(output)
    assert result.extends is None
    assert result == source


def test_abstract_flag_round_trips(tmp_path) -> None:
    source = KeyValuesFile(version=2, abstract=True)
    source["Section"]["key"] = 42
    output = tmp_path / "abstract.kv"
    source.write(output)
    assert output.read_bytes().decode("utf-16").startswith('version 2\nabstract\nextends "nothing"')
    result = KeyValuesFile()
    result.read(output)
    assert result.abstract is True
    assert result.extends is None
    assert result == source
