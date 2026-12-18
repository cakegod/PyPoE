"""Tests for PyPoE.game.formats.idl."""

import os
import pathlib
from itertools import starmap
from tempfile import TemporaryDirectory

import pytest

from PyPoE.game.formats.common import ParserWarning
from PyPoE.game.formats.idl import IDLFile, IDLRecord

cur_dir = os.path.split(os.path.realpath(__file__))[0]
idl_path = os.path.join(cur_dir, "fixtures", "test.idl")
idl_path_result = os.path.join(cur_dir, "fixtures", "test_write.idl")


data = [
    ("Art/2DArt/Test1", "Art/Textures/Test.dds", 0, 0, 1, 1),
    ("Art/2DArt/Test2", "Art/Textures/Test.dds", 1, 0, 2, 1),
    ("Art/2DArt/Test3", "Art/Textures/Test.dds", 0, 1, 2, 2),
]


@pytest.fixture
def idl_file():
    return IDLFile()


@pytest.fixture
def idl_records():
    return list(starmap(IDLRecord, data))


@pytest.fixture(params=data)
def idl_record(request: pytest.FixtureRequest):
    return IDLRecord(*request.param), request.param


@pytest.fixture
def idl_record_extra():
    return IDLRecord("Art/2DArt/Extra", "Art/Textures/Test.dds", 0, 2, 3, 3)


class TestIDLRecord:
    def test_init(self, idl_record) -> None:
        record, d = idl_record

        for i, attr in enumerate(record.__slots__):
            assert getattr(record, attr) == d[i], "Attribute %s mismatch" % attr

    def test_eq(self, idl_record, idl_record_extra) -> None:
        record, d = idl_record
        assert record == record, "Record should be equal to itself"
        assert record == IDLRecord(*d), (
            "Record should be equal to record initialized with the same data"
        )
        assert not record == idl_record_extra, (
            "Record should not be equal to record initialized with different data"
        )
        assert not record == 5, "Record should not be equal to other data types"

    def test_ne(self) -> None:
        record = IDLRecord(*data[0])
        other = IDLRecord(*data[0])
        assert not (record != other)
        other.y2 += 1
        assert record != other
        assert record.__ne__(object()) is NotImplemented

    def test_repr(self, idl_record) -> None:
        record, values = idl_record
        arguments = ", ".join(
            f"{name}={value!r}" for name, value in zip(record.__slots__, values, strict=True)
        )
        assert repr(record) == f"IDLRecord({arguments})"


class TestIDLFile:
    def test_init(self, idl_file) -> None:
        pass

    def test_append(self, idl_file, idl_records) -> None:
        # Should work and not raise any errors
        for record in idl_records:
            idl_file.append(record)
        # Should raise type error
        for invalid in (5, "test", object()):
            with pytest.raises(TypeError):
                idl_file.append(invalid)

    def test_extend_iterator(self, idl_file, idl_records, idl_record_extra) -> None:
        idl_file.append(idl_record_extra)
        idl_file.extend(iter(idl_records))
        assert idl_file == [idl_record_extra, *idl_records]

    def test_extend_failure_is_atomic(self, idl_file, idl_records) -> None:
        first, second, third = idl_records
        idl_file.append(first)

        def interrupted(record):
            yield second
            yield record
            raise RuntimeError("read failed")

        with pytest.raises(TypeError, match="IDLRecord"):
            idl_file.extend(interrupted(None))
        assert idl_file == [first]
        with pytest.raises(RuntimeError, match="read failed"):
            idl_file.extend(interrupted(third))
        assert idl_file == [first]

    def test_read(self, idl_file, idl_records) -> None:
        with pytest.warns(ParserWarning, match="Malformed IDL line"):
            idl_file.read(idl_path)

        assert idl_file == idl_records, "The records read should match the testing records."

    def test_write(self, idl_file, idl_records) -> None:
        for record in idl_records:
            idl_file.append(record)

        with TemporaryDirectory() as d:
            tmp_path = os.path.join(d, "test_write.idl")
            idl_file.write(tmp_path)

            with pathlib.Path(tmp_path).open("rb") as f1:
                with pathlib.Path(idl_path_result).open("rb") as f2:
                    assert f1.read() == f2.read(), (
                        "Written file should be equal to the write test file."
                    )


def test_local_binary_stream_lifetime_and_invalid_mutation(tmp_path: Path, idl_records) -> None:
    from io import BytesIO

    data = IDLFile()
    data.extend(idl_records)
    stream = BytesIO()
    data.write(stream)
    stream.seek(0)
    data.read(stream)
    assert not stream.closed
    assert data == idl_records
    path = tmp_path / "atlas.idl"
    data.write(path)
    data.read(path)
    assert data == idl_records
    with pytest.raises(TypeError):
        data[:] = [idl_records[0], None]
    assert data == idl_records


def test_malformed_lines_warn_and_keep_valid_records() -> None:
    source = ('// comment\n"Art/A" "Tex/B.dds" 1 2 3 4\ngarbage\n').encode("utf-16")
    file = IDLFile()
    with pytest.warns(ParserWarning, match="Malformed IDL line 3"):
        file.read(source)
    assert file == [IDLRecord("Art/A", "Tex/B.dds", 1, 2, 3, 4)]
