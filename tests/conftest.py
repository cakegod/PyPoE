import os
import subprocess
import sys
from pathlib import Path

import pytest

from PyPoE.cli.configuration import ConfigKey
from PyPoE.cli.export import setup_config
from PyPoE.cli.export_config import CONFIG_PATH, config, load_config
from PyPoE.game.constants import DISTRIBUTOR, VERSION
from PyPoE.game.formats import dat
from PyPoE.game.installation import PoEPath
from PyPoE.game.schemas import load
from PyPoE.game.storage.bundle import Index
from PyPoE.game.storage.filesystem import FileSystem

__all__ = []
_argparse_versions = {
    "stable": VERSION.STABLE,
    "beta": VERSION.BETA,
    "alpha": VERSION.ALPHA,
    "generated": VERSION.GENERATED,
    "poe2": VERSION.POE2,
}
_detected_version = None


def get_version(config):
    global _detected_version
    option = config.getoption("--poe-version")
    if option != "auto":
        return _argparse_versions[option]
    if _detected_version is not None:
        return _detected_version

    data_dir = os.environ.get("PYPOE_DATA_DIR")
    _detected_version = VERSION.GENERATED
    if data_dir:
        index_path = os.path.join(data_dir, "Bundles2", "_.index.bin")
        if os.path.isfile(index_path):
            index = Index()
            index.read(index_path)
            try:
                index.get_file_record("Data/Balance/BaseItemTypes.datc64")
            except FileNotFoundError:
                pass
            else:
                _detected_version = VERSION.POE2
    return _detected_version


# pytest generators


def pytest_addoption(parser):
    parser.addoption(
        "--poe-version",
        action="store",
        choices=[*list(_argparse_versions), "auto"],
        default="auto",
        help=(
            "Target version of path of exile; auto detects PoE 2 from a "
            "Data/Balance table in PYPOE_DATA_DIR."
        ),
    )


def pytest_generate_tests(metafunc):
    if "dat_file_name" in metafunc.fixturenames:
        file_names = list(load(version=get_version(metafunc.config)))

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


@pytest.fixture(scope="session")
def poe_version(request) -> VERSION:
    v = get_version(request.config)
    return v


@pytest.fixture(scope="session")
def poe_path(poe_version: VERSION) -> str:
    data_dir = os.environ.get("PYPOE_DATA_DIR")
    if data_dir:
        index_path = os.path.join(data_dir, "Bundles2", "_.index.bin")
        if not os.path.isfile(index_path):
            pytest.skip(
                "PYPOE_DATA_DIR=%s does not contain Bundles2/_.index.bin. "
                "Set PYPOE_DATA_DIR to a directory containing Bundles2/_.index.bin." % data_dir
            )
        return data_dir

    paths = PoEPath(
        version=poe_version, distributor=DISTRIBUTOR.INTERNATIONAL
    ).get_installation_paths(only_existing=True)

    if paths:
        return paths[0]

    pytest.skip(
        "Game data not found. Set PYPOE_DATA_DIR to a directory containing "
        "Bundles2/_.index.bin (for example .cache/pypoe2/0.5.5.10), or install "
        "Path of Exile."
    )


@pytest.fixture(scope="session")
def file_system(poe_path) -> FileSystem:
    return FileSystem(poe_path)


@pytest.fixture(scope="session")
def rr(file_system: FileSystem, poe_version: VERSION) -> dat.RelationalReader:
    return dat.RelationalReader(
        path_or_file_system=file_system,
        specification=load(version=poe_version),
        read_options={
            # When we use this, speed > dat value features
            "use_dat_value": False,
            "x64": poe_version == VERSION.POE2,
        },
        raise_error_on_missing_relation=False,
    )


@pytest.fixture(scope="session")
def cli_config(poe_version):
    # The legacy game-data tests opt into the user's extracted table setup.
    if poe_version != VERSION.POE2 and Path(CONFIG_PATH).is_file():
        load_config()
    setup_config()
    config.set_option(ConfigKey.LANGUAGE, "English")


@pytest.fixture
def exporter_cli(tmp_path):
    """Run the actual exporter CLI with a fresh, writable application directory."""
    home = tmp_path / "home"
    home.mkdir()
    env = dict(os.environ, HOME=str(home), APPDATA=str(home))
    env.pop("PYPOE2_DATA_DIR", None)

    def run(*args):
        return subprocess.run(
            [sys.executable, "-m", "PyPoE.cli.export", *map(str, args)],
            cwd=Path(__file__).resolve().parents[1],
            env=env,
            capture_output=True,
            text=True,
        )

    return run
