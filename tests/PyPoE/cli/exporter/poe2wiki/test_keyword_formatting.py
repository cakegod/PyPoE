import struct
from unittest.mock import Mock, call

import pytest

from PyPoE.cli.exporter.poe2wiki.parser import BaseParser
from PyPoE.poe.file.dat import DAT_FILE_MAGIC_NUMBER, RelationalReader
from PyPoE.poe.file.file_system import FileSystem
from PyPoE.poe.file.specification.fields import Field, File, Specification


@pytest.mark.parametrize("localized", [True, False])
def test_keyword_links_read_only_the_active_keyword_table(tmp_path, monkeypatch, localized):
    specification = Specification(
        2,
        {
            "KeywordPopups.dat": File(
                fields=(
                    Field(name="Id", type="ref|string", unique=True),
                    Field(name="Term", type="ref|string"),
                    Field(
                        name="ItemReference", type="ref|out", key="KeywordPopupItemReference.dat"
                    ),
                )
            ),
        },
    )
    keyword_id = "FixtureKeyword".encode("utf-16le") + b"\0" * 4
    keyword_term = "Terme" if localized else "Term"
    term = keyword_term.encode("utf-16le") + b"\0" * 4
    table_path = "Data/Balance/KeywordPopups.datc64"
    localized_path = "Data/Balance/French/KeywordPopups.datc64"
    table_file = tmp_path / (localized_path if localized else table_path)
    table_file.parent.mkdir(parents=True)
    table_file.write_bytes(
        struct.pack(
            "<IQQQQ",
            1,
            len(DAT_FILE_MAGIC_NUMBER),
            len(DAT_FILE_MAGIC_NUMBER) + len(keyword_id),
            0,
            0,
        )
        + DAT_FILE_MAGIC_NUMBER
        + keyword_id
        + term
    )

    file_system = FileSystem(str(tmp_path))
    get_file = Mock(wraps=file_system.get_file)
    monkeypatch.setattr(file_system, "get_file", get_file)
    parser = BaseParser.__new__(BaseParser)
    parser.rr = RelationalReader(
        path_or_file_system=file_system,
        read_options={"use_dat_value": False, "auto_build_index": True, "x64": True},
        specification=specification,
        raise_error_on_missing_relation=True,
        language="French",
    )

    assert parser._format_keywords("No keywords here.") == "No keywords here."
    get_file.assert_not_called()
    assert parser._format_keywords("[FixtureKeyword|display]") == f"[[{keyword_term}|display]]"
    assert parser._format_keywords("[MissingKeyword|display]") == "[[MissingKeyword|display]]"

    expected_reads = (
        [call(localized_path)] if localized else [call(localized_path), call(table_path)]
    )
    assert get_file.call_args_list == expected_reads
