"""The base .it file is read once per run, not once per item."""

from PyPoE.wiki.poe2 import items


class _FileSystem:
    def __init__(self, path):
        self.path = path
        self.calls = []

    def get_file(self, name):
        self.calls.append(name)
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
    monkeypatch.setattr(parser, "file_system", file_system, raising=False)

    first = parser._load_base_it("BaseType")
    second = parser._load_base_it("BaseType")

    assert first is second
    assert file_system.calls == ["BaseType.it"]
    assert _FakeIT.reads == [str(source)]
