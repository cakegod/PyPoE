"""Check that the downloaded data cache can parse real tables.

The cache is built only when the index is missing. A second run reuses it.
"""

import os
import subprocess
import sys
from pathlib import Path

from PyPoE.poe import constants
from PyPoE.poe.file.dat import DatFile
from PyPoE.poe.file.file_system import FileSystem
from PyPoE.poe.file.specification import load

REPO = Path(__file__).resolve().parents[1]
CACHE = Path(os.environ.get("PYPOE_DATA_DIR", REPO / ".cache" / "pypoe" / "3.30.0.6"))
TABLES = {
    "BaseItemTypes.dat": ("Data/BaseItemTypes.datc64", 5670),
    "ItemClasses.dat": ("Data/ItemClasses.datc64", 105),
    "SkillGems.dat": ("Data/SkillGems.datc64", 860),
    "Stats.dat": ("Data/Stats.datc64", 23651),
}


def test_cache_parses_real_tables():
    if not (CACHE / "Bundles2" / "_.index.bin").is_file():
        subprocess.run(
            [
                sys.executable,
                str(REPO / "scripts" / "fetch_poe_data.py"),
                "--cache",
                str(CACHE.parent),
                "--patch",
                CACHE.name,
            ],
            check=True,
        )

    specification = load(version=constants.VERSION.GENERATED)
    file_system = FileSystem(str(CACHE))

    for name, (path, expected_rows) in TABLES.items():
        data_file = DatFile(name, specification)
        data_file.read(
            file_path_or_raw=file_system.get_file(path),
            use_dat_value=False,
            x64=True,
        )
        assert len(data_file.reader.table_data) == expected_rows, name
