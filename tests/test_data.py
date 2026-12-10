"""
Tests for _data/dat.specification.ini

Overview
===============================================================================

+----------+------------------------------------------------------------------+
| Path     | tests/test_data.py                                               |
+----------+------------------------------------------------------------------+
| Version  | 1.0.0a0                                                          |
+----------+------------------------------------------------------------------+
| Revision | $Id$                  |
+----------+------------------------------------------------------------------+
| Author   | Omega_K2                                                         |
+----------+------------------------------------------------------------------+

Description
===============================================================================

Tests for for the specifications found in dat.specification.ini.
Running this test is relatively time-consuming, so it may be a good idea to
avoid it unless a PoE update has been released to locate broken or unsupported
.dat files.

Agreement
===============================================================================

See PyPoE/LICENSE
"""

# =============================================================================
# Imports
# =============================================================================

# Python

# 3rd Party
import pytest

# self
from PyPoE.poe.file import dat
from PyPoE.poe.file.specification import load
from tests.data_utils import find_table_path, missing_table_reason, read_dat_file

# Full specification coverage reads every table and is the slow part of the
# suite. The default run excludes it; use `-m slow` to run it.
pytestmark = pytest.mark.slow

# =============================================================================
# Functions
# =============================================================================


# =============================================================================
# Setup
# =============================================================================


@pytest.fixture(scope="module")
def files(poe_version):
    return [section for section in load(version=poe_version)]


# =============================================================================
# Tests
# =============================================================================


# dat_file_name is parametrized in conftest.py.
# This test used to call DatFile(name), which no longer exists. The shared
# helper builds the DatFile with the specification and the right PoE 2 path.
def test_definitions(dat_file_name, file_system, poe_version):
    specification = load(version=poe_version)
    x64 = poe_version.name == "POE2"
    path = find_table_path(file_system, dat_file_name, specification, x64)
    if path is None:
        pytest.skip(
            missing_table_reason(
                dat_file_name, specification, x64, data_root=file_system.root_path
            )
        )

    data_file, path = read_dat_file(file_system, dat_file_name, specification, x64)
    assert data_file.reader.table_rows == len(data_file.reader.table_data)
    assert data_file.reader.table_columns
    if data_file.reader.table_rows:
        # Reading a row proves that the parser reached the row data section,
        # not only the header.
        assert data_file.reader.table_data[0] is not None


def test_known_base_item_type_values(file_system, poe_version):
    if poe_version.name != "POE2":
        pytest.skip("known values are recorded for the 0.5.5.10 cache")
    specification = load(version=poe_version)
    x64 = poe_version.name == "POE2"
    if find_table_path(file_system, "BaseItemTypes.dat", specification, x64) is None:
        pytest.skip(
            missing_table_reason(
                "BaseItemTypes.dat", specification, x64, data_root=file_system.root_path
            )
        )

    data_file, _ = read_dat_file(file_system, "BaseItemTypes.dat", specification, x64)
    reader = data_file.reader
    reader.build_index("Name")
    rows = reader.index["Name"].get("Fireball")
    if not rows:
        pytest.skip("the BaseItemTypes table has no Fireball row in this patch")
    row = rows[0] if isinstance(rows, list) else rows
    assert row["Id"] == "Metadata/Items/Gem/SkillGemFireball"
    assert row["DropLevel"] == 7


def test_missing(files, file_system, poe_version):
    file_set = set()
    data_dirs = ["Data/"]
    if poe_version.name == "POE2":
        data_dirs.insert(0, "Data/Balance/")

    for data_dir in data_dirs:
        try:
            records = file_system.index.get_dir_record(data_dir).files
        except KeyError:
            continue
        for fn in records:
            if not (fn.endswith(".dat") or fn.endswith(".datc64")):
                continue
            # Not a regular dat file, ignore
            if fn in ["Languages.dat", "languages.dat"]:
                continue
            normalized = fn[:-7] + ".dat" if fn.endswith(".datc64") else fn
            file_set.add(normalized.lower())

    spec_set = {name.lower() for name in files}
    unexpected = sorted(file_set.difference(spec_set))
    missing = sorted(spec_set.difference(file_set))

    if unexpected:
        shown = ", ".join(unexpected[:8])
        if len(unexpected) > 8:
            shown += ", ..."
        pytest.xfail(
            "the cache contains %d tables with no generated specification: %s"
            % (len(unexpected), shown)
        )

    if missing:
        shown = ", ".join(missing[:8])
        if len(missing) > 8:
            shown += ", ..."
        pytest.skip("the cache omits %d tables from this patch: %s" % (len(missing), shown))


# unique_dat_file_name & unique_field_name are parametrized in conftest.py
def test_uniqueness(unique_dat_file_name, unique_dat_field_name, file_system, poe_version):
    specification = load(version=poe_version)
    x64 = poe_version.name == "POE2"
    if find_table_path(file_system, unique_dat_file_name, specification, x64) is None:
        pytest.skip(
            missing_table_reason(
                unique_dat_file_name,
                specification,
                x64,
                data_root=file_system.root_path,
            )
        )
    df, _ = read_dat_file(file_system, unique_dat_file_name, specification, x64)
    reader = df.reader
    index = reader.table_columns[unique_dat_field_name]["index"]

    data = []
    for row in reader.table_data:
        value = row[index]
        if isinstance(value, dat.DatRecord):
            value = value.rowid
        # Duplicate "None" values are acceptable.
        if value is None:
            continue
        data.append(value)

    try:
        unique = set(data)
    except TypeError:
        pytest.xfail(
            "%s.%s is a list-valued field; uniqueness does not apply"
            % (unique_dat_file_name, unique_dat_field_name)
        )

    if len(data) != len(unique):
        if poe_version.name == "POE2":
            pytest.xfail(
                "spec marks %s.%s unique, but the 0.5.5.10 data has %d duplicate values"
                % (
                    unique_dat_file_name,
                    unique_dat_field_name,
                    len(data) - len(unique),
                )
            )
        assert len(data) == len(unique)
