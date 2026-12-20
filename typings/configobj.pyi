from collections.abc import Mapping
from typing import BinaryIO

class ConfigObjError(Exception):
    def __init__(
        self, message: str = "", line_number: int | None = None, line: str = ""
    ) -> None: ...

class Section(dict[str, object]):
    def __init__(
        self,
        parent: Section,
        depth: int,
        main: ConfigObj,
        indict: Mapping[str, object] | None = None,
        name: str | None = None,
    ) -> None: ...

class ConfigObj(Section):
    def __init__(
        self,
        infile: str | None = None,
        options: dict[str, object] | None = None,
        configspec: str | None = None,
        encoding: str | None = None,
        interpolation: bool = True,
        raise_errors: bool = False,
        list_values: bool = True,
        create_empty: bool = False,
        file_error: bool = False,
        stringify: bool = True,
        indent_type: str | None = None,
        default_encoding: str | None = None,
        unrepr: bool = False,
        write_empty_values: bool = False,
        _inspec: bool = False,
    ) -> None: ...
    def write(
        self, outfile: BinaryIO | None = None, section: Section | None = None
    ) -> list[bytes] | list[str] | None: ...
