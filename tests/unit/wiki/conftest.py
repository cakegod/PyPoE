"""Small schema-backed clients for the offline wiki builder tests."""

from collections import UserDict
lazy from collections.abc import Mapping

import pytest

from pypoe.game.formats.dat import DatCell, DatRecord, Table
lazy from pypoe.game.schemas.fields import Specification


class _Tables(UserDict[str, Table]):
    specification: Specification

    def __init__(self, specification: Specification) -> None:
        super().__init__()
        self.specification = specification

    def add(self, name: str, *rows: Mapping[str, DatCell]) -> Table:
        """Supply resolved cells, leaving physical order, aliases and indexes to the real schema.

        Returns:
            The newly added table.
        """
        table = Table(name, specification=self.specification, x64=True, use_dat_value=False)
        for index, values in enumerate(rows):
            assert values.keys() <= table.specification.fields.keys(), name
            row = DatRecord(table, index)
            row.extend(values.get(column) for column in table.specification.fields)
            table.table_data.append(row)
        table.table_rows = len(rows)
        table.build_index()
        self[name] = table
        return table


@pytest.fixture
def dat_tables() -> type[_Tables]:
    return _Tables
