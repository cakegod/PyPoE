"""Check that the local data cache parses real PoE tables.

The cache is produced by ``scripts/fetch_poe_data.py``. This test does not
download anything; the small no-download fixture lives in
``tests/fixtures/minimal_data``.
"""

import os
from pathlib import Path

import pytest

from PyPoE.poe import constants
from PyPoE.poe.file.file_system import FileSystem
from PyPoE.poe.file.specification import load
from tests.data_utils import find_table_path, missing_table_reason, read_dat_file

REPO = Path(__file__).resolve().parents[1]
CACHE = Path(os.environ.get("PYPOE_DATA_DIR", REPO / ".cache" / "pypoe2" / "0.5.5.10"))
TABLES_POE2 = {
    "BaseItemTypes.dat": 5496,
    "ItemClasses.dat": 118,
    "SkillGems.dat": 1191,
    "Stats.dat": 27299,
}
TABLES_POE1 = {
    "BaseItemTypes.dat": 5670,
    "ItemClasses.dat": 105,
    "SkillGems.dat": 860,
    "Stats.dat": 23651,
}


def test_cache_parses_real_tables(poe_version):
    if not (CACHE / "Bundles2" / "_.index.bin").is_file():
        pytest.skip(
            "data cache not found at %s; run pypoe_fetch --poe2 --patch 0.5.5.10" % CACHE
        )

    specification = load(version=poe_version)
    x64 = poe_version == constants.VERSION.POE2
    file_system = FileSystem(str(CACHE))
    tables = TABLES_POE2 if x64 else TABLES_POE1

    for name, expected_rows in tables.items():
        if find_table_path(file_system, name, specification, x64) is None:
            pytest.skip(
                missing_table_reason(
                    name, specification, x64, data_root=file_system.root_path
                )
            )
        data_file, _ = read_dat_file(file_system, name, specification, x64)
        assert data_file.reader.table_rows == expected_rows, name
