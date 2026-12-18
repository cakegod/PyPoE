from pathlib import Path
from types import TracebackType
from typing import Self

from pyarrow import RecordBatch, Schema, Table

class ParquetWriter:
    def __init__(
        self, where: str | Path, schema: Schema, compression: str | None = None
    ) -> None: ...
    def __enter__(self) -> Self: ...
    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        tb: TracebackType | None,
    ) -> None: ...
    def write_batch(self, batch: RecordBatch) -> None: ...

def read_table(where: str | Path) -> Table: ...
def read_schema(where: str | Path) -> Schema: ...
