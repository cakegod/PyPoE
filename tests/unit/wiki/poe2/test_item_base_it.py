"""The base .it file is read once per run, not once per item."""

import pytest

from PyPoE.wiki.poe2 import items


class _FileSystem:
    def __init__(self, path=None):
        self.path = path
        self.calls = []

    def get_file(self, name):
        self.calls.append(name)
        if self.path is None:
            raise FileNotFoundError(name)
        return str(self.path)


class _FakeIT:
    reads = []

    def __init__(self, parent_or_file_system=None):
        pass

    def read(self, path):
        self.reads.append(path)


def test_base_it_is_read_once_for_the_same_inherits(tmp_path, monkeypatch):
    source = tmp_path / "base.it"
    source.write_text('Base\n{\n\ttag = "test"\n}\n', encoding="utf-8")
    monkeypatch.setattr(items, "ITFile", _FakeIT)
    _FakeIT.reads = []
    file_system = _FileSystem(source)
    parser = object.__new__(items.ItemsParser)
    parser._base_it_by_inherits = {}
    monkeypatch.setattr(parser, "file_system", file_system, raising=False)

    first = parser._load_base_it("BaseType")
    second = parser._load_base_it("BaseType")

    assert first is second
    assert file_system.calls == ["BaseType.it"]
    assert _FakeIT.reads == [str(source)]


def test_base_it_reads_different_inherits(tmp_path, monkeypatch):
    source = tmp_path / "base.it"
    source.write_text('Base\n{\n	tag = "test"\n}\n', encoding="utf-8")
    monkeypatch.setattr(items, "ITFile", _FakeIT)
    _FakeIT.reads = []
    file_system = _FileSystem(source)
    parser = object.__new__(items.ItemsParser)
    parser._base_it_by_inherits = {}
    monkeypatch.setattr(parser, "file_system", file_system, raising=False)

    first = parser._load_base_it("One")
    second = parser._load_base_it("Two")

    assert first is not second
    assert file_system.calls == ["One.it", "Two.it"]


def test_missing_base_it_can_be_retried(tmp_path, monkeypatch):
    monkeypatch.setattr(items, "ITFile", _FakeIT)
    _FakeIT.reads = []
    file_system = _FileSystem()
    parser = object.__new__(items.ItemsParser)
    parser._base_it_by_inherits = {}
    monkeypatch.setattr(parser, "file_system", file_system, raising=False)

    with pytest.raises(FileNotFoundError):
        parser._load_base_it("Missing")
    file_system.path = tmp_path / "available.it"
    assert parser._load_base_it("Missing") is parser._load_base_it("Missing")
    assert file_system.calls == ["Missing.it", "Missing.it"]
    assert _FakeIT.reads == [str(file_system.path)]
