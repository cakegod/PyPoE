from pathlib import Path
from types import TracebackType
from typing import Self

from pyarrow import RecordBatch, Schema, Table

class ParquetWriter:
    def __init__(
        self, where: str | Path, schema: Schema, *, compression: str | None = "snappy"
    ) -> None: ...
    def __enter__(self) -> Self: ...
    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        tb: TracebackType | None,
    ) -> None: ...
    def write_batch(self, batch: RecordBatch, row_group_size: int | None = None) -> None: ...

def read_table(source: str | Path) -> Table: ...
def read_schema(where: str | Path) -> Schema: ...
