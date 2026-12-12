"""


Overview
===============================================================================

+----------+------------------------------------------------------------------+
| Path     | tests/conftest.py                                                |
+----------+------------------------------------------------------------------+
| Version  | 1.0.0a0                                                          |
+----------+------------------------------------------------------------------+
| Revision | $Id$                  |
+----------+------------------------------------------------------------------+
| Author   | Omega_K2                                                         |
+----------+------------------------------------------------------------------+

Description
===============================================================================



Agreement
===============================================================================

See PyPoE/LICENSE
"""

# =============================================================================
# Imports
# =============================================================================

# Python
from typing import List

# 3rd-party
import pytest

from PyPoE.cli.exporter.settings import create_config

# self
from PyPoE.poe.constants import DISTRIBUTOR, VERSION
from PyPoE.poe.file import dat
from PyPoE.poe.file.file_system import FileSystem
from PyPoE.poe.file.specification import load
from PyPoE.poe.game_data import GameData
from PyPoE.poe.path import PoEPath

# =============================================================================
# Globals
# =============================================================================

__all__ = []
_argparse_versions = {
    "stable": VERSION.STABLE,
    "beta": VERSION.BETA,
    "alpha": VERSION.ALPHA,
    "generated": VERSION.GENERATED,
}

# =============================================================================
# Classes
# =============================================================================

# =============================================================================
# Functions
# =============================================================================


def get_version(config):
    return _argparse_versions[config.getoption("--poe-version")]


# =============================================================================
# pytest generators
# =============================================================================


def pytest_addoption(parser):
    parser.addoption(
        "--poe-version",
        action="store",
        choices=list(_argparse_versions.keys()),
        default="generated",
        help=(
            "Target version of path of exile; different version will test "
            "against different specifications."
        ),
    )


def pytest_generate_tests(metafunc):
    if "dat_file_name" in metafunc.fixturenames:
        file_names = [fn for fn in load(version=get_version(metafunc.config))]

        metafunc.parametrize("dat_file_name", file_names)
    elif (
        "unique_dat_file_name" in metafunc.fixturenames
        and "unique_dat_field_name" in metafunc.fixturenames
    ):
        tests = []
        for file_name, file_section in load(version=get_version(metafunc.config)).items():
            for field_name, field_section in file_section["fields"].items():
                if not field_section["unique"]:
                    continue
                tests.append((file_name, field_name))

        metafunc.parametrize(
            ("unique_dat_file_name", "unique_dat_field_name"),
            tests,
        )


# =============================================================================
# Fixtures
# =============================================================================


@pytest.fixture(scope="session")
def poe_version(request) -> VERSION:
    v = get_version(request.config)
    return v


@pytest.fixture(scope="session")
def poe_path(poe_version: VERSION) -> List[str]:
    paths = PoEPath(
        version=poe_version, distributor=DISTRIBUTOR.INTERNATIONAL
    ).get_installation_paths(only_existing=True)

    if paths:
        return paths[0]
    else:
        pytest.skip("Path of Exile installation not found.")


@pytest.fixture(scope="session")
def file_system(poe_path) -> FileSystem:
    return FileSystem(poe_path)


@pytest.fixture(scope="session")
def rr(file_system: FileSystem) -> dat.RelationalReader:
    return dat.RelationalReader(
        path_or_file_system=file_system,
        read_options={
            # When we use this, speed > dat value features
            "use_dat_value": False,
            "x64": True,
        },
        raise_error_on_missing_relation=False,
    )


@pytest.fixture(scope="session")
def cli_config():
    config = create_config()
    config.set_option("language", "English")
    return config


@pytest.fixture(scope="session")
def wiki_game_data(request, poe_version, cli_config):
    root = cli_config.get_option("ggpk_path")
    files = FileSystem(root) if root else request.getfixturevalue("file_system")
    return GameData(files, load(version=poe_version))
