"""Tests for pypoe.game.formats.idl."""

from itertools import starmap
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import TYPE_CHECKING, cast, override

import pytest

from pypoe.game.formats.idl import IDLFile, IDLRecord
from pypoe.game.storage.common import ParserWarning

if TYPE_CHECKING:
    from collections.abc import Callable, Iterable, Iterator

cur_dir = Path(__file__).resolve().parent
idl_path = cur_dir / "fixtures" / "test.idl"
idl_path_result = cur_dir / "fixtures" / "test_write.idl"


type Row = tuple[str, str, int, int, int, int]

data: list[Row] = [
    ("Art/2DArt/Test1", "Art/Textures/Test.dds", 0, 0, 1, 1),
    ("Art/2DArt/Test2", "Art/Textures/Test.dds", 1, 0, 2, 1),
    ("Art/2DArt/Test3", "Art/Textures/Test.dds", 0, 1, 2, 2),
]


def _private_attribute(obj: object, name: str) -> object:
    return cast("object", getattr(obj, name))


@pytest.fixture
def idl_file() -> IDLFile:
    return IDLFile()


@pytest.fixture
def idl_records() -> list[IDLRecord]:
    return list(starmap(IDLRecord, data))


@pytest.fixture(params=data)
def idl_record(request: pytest.FixtureRequest) -> tuple[IDLRecord, Row]:
    param = cast("Row", request.param)
    return IDLRecord(*param), param


@pytest.fixture
def idl_record_extra() -> IDLRecord:
    return IDLRecord("Art/2DArt/Extra", "Art/Textures/Test.dds", 0, 2, 3, 3)


class TestIDLRecord:
    @staticmethod
    @pytest.mark.ported("idl.goose")
    def test_init(idl_record: tuple[IDLRecord, Row]) -> None:
        record, d = idl_record
        slots: Iterable[str] = record.__slots__
        for i, attr in enumerate(slots):
            assert getattr(record, attr) == d[i], f"Attribute {attr} mismatch"

    @staticmethod
    @pytest.mark.ported("idl.goose")
    def test_eq(idl_record: tuple[IDLRecord, Row], idl_record_extra: IDLRecord) -> None:
        record, d = idl_record
        same = record
        assert record == same, "Record should be equal to itself"
        assert record == IDLRecord(*d), (
            "Record should be equal to record initialized with the same data"
        )
        assert record != idl_record_extra, (
            "Record should not be equal to record initialized with different data"
        )
        assert record != "other", "Record should not be equal to other data types"

    @staticmethod
    @pytest.mark.ported("idl.goose")
    def test_ne() -> None:
        record = IDLRecord(*data[0])
        other = IDLRecord(*data[0])
        assert record == other
        other.y2 += 1
        assert record != other
        assert (
            cast("Callable[[object], object]", _private_attribute(record, "__ne__"))(object())
            is NotImplemented
        )

    @staticmethod
    @pytest.mark.obsolete(
        "Python repr and attribute slot names are not part of the binary IDL format"
    )
    def test_repr(idl_record: tuple[IDLRecord, Row]) -> None:
        record, values = idl_record
        arguments = ", ".join(
            f"{name}={value!r}" for name, value in zip(record.__slots__, values, strict=True)
        )
        assert repr(record) == f"IDLRecord({arguments})"


class TestIDLFile:
    @staticmethod
    @pytest.mark.ported("idl.goose")
    def test_init(idl_file: IDLFile) -> None:
        assert isinstance(idl_file, IDLFile)

    @staticmethod
    @pytest.mark.ported("idl.goose")
    def test_append(idl_file: IDLFile, idl_records: list[IDLRecord]) -> None:
        # Should work and not raise any errors
        for record in idl_records:
            idl_file.append(record)
        # Should raise type error
        for invalid in (5, "test", object()):
            with pytest.raises(TypeError):
                idl_file.append(invalid)

    @staticmethod
    @pytest.mark.ported("idl.goose")
    def test_extend_iterator(
        idl_file: IDLFile, idl_records: list[IDLRecord], idl_record_extra: IDLRecord
    ) -> None:
        idl_file.append(idl_record_extra)
        idl_file.extend(iter(idl_records))
        assert idl_file == [idl_record_extra, *idl_records]

    @staticmethod
    @pytest.mark.ported("idl.goose")
    def test_extend_failure_is_atomic(idl_file: IDLFile, idl_records: list[IDLRecord]) -> None:
        first, second, third = idl_records
        idl_file.append(first)

        def interrupted(record: IDLRecord | None) -> Iterator[IDLRecord]:
            yield second
            yield cast("IDLRecord", record)
            raise RuntimeError("read failed")

        with pytest.raises(TypeError, match="IDLRecord"):
            idl_file.extend(interrupted(None))
        assert idl_file == [first]
        with pytest.raises(RuntimeError, match="read failed"):
            idl_file.extend(interrupted(third))
        assert idl_file == [first]

    @staticmethod
    @pytest.mark.ported("idl.goose")
    def test_read(idl_file: IDLFile, idl_records: list[IDLRecord]) -> None:
        with pytest.warns(ParserWarning, match="Malformed IDL line"):
            idl_file.read(idl_path)

        assert idl_file == idl_records, "The records read should match the testing records."
        assert idl_file[0].source is idl_file[1].source is idl_file[2].source

    @staticmethod
    @pytest.mark.ported("idl.goose")
    def test_write(idl_file: IDLFile, idl_records: list[IDLRecord]) -> None:
        for record in idl_records:
            idl_file.append(record)

        with TemporaryDirectory() as d:
            tmp_path = Path(d) / "test_write.idl"
            idl_file.write(tmp_path)

            assert tmp_path.read_bytes() == idl_path_result.read_bytes(), (
                "Written file should be equal to the write test file."
            )


@pytest.mark.ported("idl.goose")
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
    missing: object = None
    with pytest.raises(TypeError):
        data[:] = [idl_records[0], cast("IDLRecord", cast("object", missing))]
    assert data == idl_records


@pytest.mark.ported("idl.goose")
def test_malformed_lines_warn_and_keep_valid_records() -> None:
    source = ('// comment\n"Art/A" "Tex/B.dds" 1 2 3 4\ngarbage\n').encode("utf-16")
    file = IDLFile()
    with pytest.warns(ParserWarning, match="Malformed IDL line 3"):
        file.read(source)
    assert file == [IDLRecord("Art/A", "Tex/B.dds", 1, 2, 3, 4)]


@pytest.mark.obsolete(
    "The IDL container is a concrete typed value with no Python subclass mutation hook"
)
def test_read_retains_subclass_slice_validation() -> None:
    class CheckedIDLFile(IDLFile):
        @override
        def __setitem__(self, _key: object, _value: object, /) -> None:
            raise ValueError("Rejected IDL")

    file = CheckedIDLFile()
    existing = IDLRecord("Art/Existing", "Art/Atlas.dds", 1, 2, 3, 4)
    file.append(existing)
    payload = '"Art/New" "Art/Atlas.dds" 5 6 7 8'.encode("utf-16")
    with pytest.raises(ValueError, match="Rejected IDL"):
        file.read(payload)
    assert file == [existing]
