"""Tests for pypoe.game.formats.common.keyvalues"""

from collections import OrderedDict
from collections.abc import Iterable
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import ClassVar

import pytest

from pypoe.game.formats.it import ITFile
from pypoe.game.formats.ot import OTFile
from pypoe.game.storage import keyvalues
from pypoe.game.storage.common import ParserError
from pypoe.game.storage.filesystem import FileSystem
lazy from tests._native import Native

data_dir = Path(__file__).resolve().parents[1] / "fixtures"

data: dict[str, dict[str, object]] = {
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
    EXTENSION: ClassVar[str] = ".kv"
    ORDERED: ClassVar[set[tuple[str, str]]] = {("Hash", "key")}
    APPEND: ClassVar[set[tuple[str, str]]] = {("Append", "key")}


class KeyValuesFileCache(keyvalues.KeyValueCache[KeyValuesFile]):
    FILE_TYPE: type[KeyValuesFile] | None = KeyValuesFile


_FILE_VERSION = 2
_read_file_name = "keyvalues.kv"
_write_file_name = "keyvalues_write.kv"


@pytest.fixture
def kf_file() -> KeyValuesFile:
    kf = KeyValuesFile(parent_or_file_system=FileSystem(root_path=str(data_dir)))
    kf.read(data_dir / _read_file_name)
    return kf


@pytest.fixture
def kf_memory_file() -> KeyValuesFile:
    kf = KeyValuesFile()
    kf.version = _FILE_VERSION
    kf.extends = None
    kf["Section1"]["key"] = 42
    kf["Section2"]["key"] = 42
    return kf


@pytest.fixture
def kf_cache() -> KeyValuesFileCache:
    return KeyValuesFileCache(path_or_file_system=str(data_dir))


class TestKeyValuesFile:
    data: ClassVar[list[tuple[str, str, object]]] = [
        (section, key, value)
        for section, keyvalues in data.items()
        for key, value in keyvalues.items()
    ]

    @staticmethod
    @pytest.mark.ported("keyvalues.goose")
    def test_read_attrs(kf_file: KeyValuesFile) -> None:
        assert kf_file.version == _FILE_VERSION
        assert kf_file.extends == "keyvalues_base"

    @pytest.mark.parametrize(("section", "key", "value"), data)
    @staticmethod
    @pytest.mark.ported("keyvalues.goose")
    def test_read_keyvalues(kf_file: KeyValuesFile, section: str, key: str, value: object) -> None:
        assert kf_file[section][key] == value

    @staticmethod
    @pytest.mark.ported("keyvalues.goose")
    def test_write(kf_memory_file: KeyValuesFile) -> None:
        with TemporaryDirectory() as d:
            tmp_path = Path(d) / _write_file_name
            kf_memory_file.write(tmp_path)

            kf_should = KeyValuesFile()
            kf_should.read(data_dir / _write_file_name)

            kf_target = KeyValuesFile()
            kf_target.read(tmp_path)

            assert kf_target == kf_should


class TestKeyValuesFileCache:
    @staticmethod
    @pytest.mark.shared_native
    def test_cache_get_file(native: Native | None, kf_cache: KeyValuesFileCache) -> None:
        kf = kf_cache.get_file(_read_file_name)
        assert kf is kf_cache.get_file(_read_file_name)
        if native is not None:
            assert native("kv.cache", str(data_dir / _read_file_name), 2) == [1, True]


def _items(value: object) -> list[object]:
    assert isinstance(value, Iterable)
    assert not isinstance(value, (str, bytes))
    return list(value)


@pytest.mark.ported("keyvalues.goose")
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
    assert _items(parent["Hash"]["key"]) == [1]
    assert _items(child["Hash"]["key"]) == [1, 2]


@pytest.mark.ported("keyvalues.goose")
def test_object_template_repeated_keys_and_boolean_round_trip(tmp_path: Path) -> None:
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
        assert _items(result["Base"]["tag"]) == ["b", "a"]
        assert result["Unknown"]["active"] is False
        assert source == result


@pytest.mark.ported("keyvalues.goose")
def test_cyclic_parent_is_rejected(tmp_path: Path) -> None:
    text = 'version 2\nextends "self"'.encode("utf-16")
    assert (tmp_path / "self.kv").write_bytes(text) is not None
    with pytest.raises(ParserError, match="Cyclic inheritance"):
        KeyValuesFile(FileSystem(root_path=str(tmp_path))).read(text)


@pytest.mark.ported("keyvalues.goose")
def test_effective_write_does_not_duplicate_inherited_appends(tmp_path: Path) -> None:
    file_system = FileSystem(root_path=str(data_dir))
    source = KeyValuesFile(parent_or_file_system=file_system)
    source.read(data_dir / _read_file_name)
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


@pytest.mark.ported("keyvalues.goose")
def test_abstract_flag_round_trips(tmp_path: Path) -> None:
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
