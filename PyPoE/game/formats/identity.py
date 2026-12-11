"""Identity types for tables and rows.

These are type-only names: at runtime they are still ``str`` and ``int``, so
they add no work to the hot read loop. They stop a row number and a table key
from being passed where the other is expected.
"""

from typing import NewType

TableName = NewType("TableName", str)
"""Normalized logical table name, for example ``BaseItemTypes.dat``."""

RowId = NewType("RowId", int)
"""Zero-based position of a row in its table."""

Language = NewType("Language", str)
"""Data subdirectory and translation key, for example ``English``."""

GameId = NewType("GameId", str)
"""Value of a table's ``Id`` column, for example a metadata path."""

TranslationId = NewType("TranslationId", str)
"""Identifier a translation record matches against stat ids."""
