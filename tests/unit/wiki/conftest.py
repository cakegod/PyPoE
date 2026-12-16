"""Small schema-backed clients for the offline wiki builder tests."""

import pytest

from PyPoE.game.formats.dat import DatRecord, Table


class _Tables(dict):
    def __init__(self, specification):
        super().__init__()
        self.specification = specification

    def add(self, name, *rows):
        """Supply resolved cells, leaving physical order, aliases and indexes to the real schema."""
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
def dat_tables():
    return _Tables
