from collections.abc import Mapping
from pathlib import Path
from typing import BinaryIO

from typing_extensions import override

class ConfigObjError(Exception): ...

class Section(dict[str, object]):
    def __init__(
        self,
        parent: ConfigObj | None = None,
        main: ConfigObj | None = None,
        indict: Mapping[str, object] | None = None,
    ) -> None: ...
    @override
    def __getitem__(self, key: str) -> Section: ...
    def write(
        self, outfile: BinaryIO | None = None, section: str | None = None
    ) -> None: ...

class ConfigObj(Section):
    def __init__(
        self,
        infile: str | Path | None = None,
        encoding: str | None = None,
        interpolation: bool = True,
        raise_errors: bool = False,
        **kwargs: object,
    ) -> None: ...
