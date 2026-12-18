"""Tests for PyPoE.game.formats.idl."""

import os
import pathlib
from itertools import starmap
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import TYPE_CHECKING, TypeAlias

import pytest

from PyPoE.game.formats.common import ParserWarning
from PyPoE.game.formats.idl import IDLFile, IDLRecord

if TYPE_CHECKING:
    from collections.abc import Iterable

cur_dir = os.path.split(os.path.realpath(__file__))[0]
idl_path = os.path.join(cur_dir, "fixtures", "test.idl")
idl_path_result = os.path.join(cur_dir, "fixtures", "test_write.idl")


Row: TypeAlias = tuple[str, str, int, int, int, int]

data: list[Row] = [
    ("Art/2DArt/Test1", "Art/Textures/Test.dds", 0, 0, 1, 1),
    ("Art/2DArt/Test2", "Art/Textures/Test.dds", 1, 0, 2, 1),
    ("Art/2DArt/Test3", "Art/Textures/Test.dds", 0, 1, 2, 2),
]


@pytest.fixture
def idl_file() -> IDLFile:
    return IDLFile()


@pytest.fixture
def idl_records() -> list[IDLRecord]:
    return list(starmap(IDLRecord, data))


@pytest.fixture(params=data)
def idl_record(request: pytest.FixtureRequest) -> tuple[IDLRecord, Row]:
    param: Row = request.param
    return IDLRecord(*param), param


@pytest.fixture
def idl_record_extra() -> IDLRecord:
    return IDLRecord("Art/2DArt/Extra", "Art/Textures/Test.dds", 0, 2, 3, 3)


class TestIDLRecord:
    def test_init(self, idl_record: tuple[IDLRecord, Row]) -> None:
        record, d = idl_record
        slots: Iterable[str] = record.__slots__
        for i, attr in enumerate(slots):
            assert getattr(record, attr) == d[i], f"Attribute {attr} mismatch"

    def test_eq(self, idl_record: tuple[IDLRecord, Row], idl_record_extra: IDLRecord) -> None:
        record, d = idl_record
        assert record == record, "Record should be equal to itself"
        assert record == IDLRecord(*d), (
            "Record should be equal to record initialized with the same data"
        )
        assert record != idl_record_extra, (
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

    def test_repr(self, idl_record: tuple[IDLRecord, Row]) -> None:
        record, values = idl_record
        arguments = ", ".join(
            f"{name}={value!r}" for name, value in zip(record.__slots__, values, strict=True)
        )
        assert repr(record) == f"IDLRecord({arguments})"


class TestIDLFile:
    def test_init(self, idl_file: IDLFile) -> None:
        assert isinstance(idl_file, IDLFile)

    def test_append(self, idl_file: IDLFile, idl_records: list[IDLRecord]) -> None:
        # Should work and not raise any errors
        for record in idl_records:
            idl_file.append(record)
        # Should raise type error
        for invalid in (5, "test", object()):
            with pytest.raises(TypeError):
                idl_file.append(invalid)

    def test_extend_iterator(
        self, idl_file: IDLFile, idl_records: list[IDLRecord], idl_record_extra: IDLRecord
    ) -> None:
        idl_file.append(idl_record_extra)
        idl_file.extend(iter(idl_records))
        assert idl_file == [idl_record_extra, *idl_records]

    def test_extend_failure_is_atomic(
        self, idl_file: IDLFile, idl_records: list[IDLRecord]
    ) -> None:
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

    def test_read(self, idl_file: IDLFile, idl_records: list[IDLRecord]) -> None:
        with pytest.warns(ParserWarning, match="Malformed IDL line"):
            idl_file.read(idl_path)

        assert idl_file == idl_records, "The records read should match the testing records."

    def test_write(self, idl_file: IDLFile, idl_records: list[IDLRecord]) -> None:
        for record in idl_records:
            idl_file.append(record)

        with TemporaryDirectory() as d:
            tmp_path = os.path.join(d, "test_write.idl")
            idl_file.write(tmp_path)

            assert (
                pathlib.Path(tmp_path).read_bytes() == pathlib.Path(idl_path_result).read_bytes()
            ), "Written file should be equal to the write test file."


def test_local_binary_stream_lifetime_and_invalid_mutation(
    tmp_path: Path, idl_records: list[IDLRecord]
) -> None:
    from io import BytesIO

    data = IDLFile()
    data.extend(idl_records)
    stream = BytesIO()
    data.write(stream)
    assert stream.seek(0) is not None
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
