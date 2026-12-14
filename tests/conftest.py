import os
import shutil
from functools import cache
from pathlib import Path
from typing import NamedTuple

import pytest

from PyPoE.game.constants import DISTRIBUTOR, VERSION
from PyPoE.game.formats import dat
from PyPoE.game.formats.table_paths import find_table, table_is_64bit
from PyPoE.game.installation import poe1_installation
from PyPoE.game.schemas import load, load_for_poe2_patch
from PyPoE.game.source.manifest import poe2_build
from PyPoE.game.storage.bundle import Index
from PyPoE.game.storage.filesystem import FileSystem

__all__ = []
_argparse_versions = {
    "generated": VERSION.GENERATED,
    "poe2": VERSION.POE2,
}


@pytest.fixture(scope="session", autouse=True)
def offline_http():
    """Don't let a missing test double reach the wiki or the game CDN."""
    import urllib.request

    import requests

    def unexpected_request(*args, **kwargs):
        # Unlike a transport exception, pytest.fail cannot become a CLI error code.
        pytest.fail("Unexpected HTTP request; provide a fake response in this test")

    with pytest.MonkeyPatch.context() as patch:
        patch.delenv("PYPOE_BOT_USER", raising=False)
        patch.delenv("PYPOE_BOT_PASSWORD", raising=False)
        patch.setattr(requests.Session, "request", unexpected_request)
        patch.setattr(urllib.request, "urlopen", unexpected_request)
        yield


@pytest.fixture(scope="session")
def lua() -> str:
    """Prefer Scribunto's Lua version, with fallbacks for local development."""
    for name in ("lua5.1", "luajit", "lua", "texlua"):
        if executable := shutil.which(name):
            return executable
    pytest.skip("Install Lua 5.1 to test the wiki modules")


def _loose_version(root: Path) -> VERSION | None:
    for folder, version in (("Data/Balance", VERSION.POE2), ("Data", VERSION.GENERATED)):
        if any(
            path.suffix in {".dat", ".dat64", ".datc64"} and path.is_file()
            for path in (root / folder).glob("*.dat*")
        ):
            return version
    return None


def pytest_collection_finish(session):
    """Report one bad explicit source, not a successful run of only skipped tests."""
    if session.config.option.collectonly or not (root := os.environ.get("PYPOE_DATA_DIR")):
        return
    if not any(
        {"poe_path", "poe1_data"}.intersection(getattr(item, "fixturenames", ()))
        for item in session.items
    ):
        return
    if not (Path(root) / Index.PATH).is_file() and _loose_version(Path(root)) is None:
        raise pytest.UsageError(
            f"PYPOE_DATA_DIR={root} has neither {Index.PATH} nor loose DAT tables "
            "under Data/ or Data/Balance/. Fix the path or unset it for offline tests."
        )


@cache
def get_version(config):
    option = config.getoption("--poe-version")
    if option != "auto":
        return _argparse_versions[option]
    root = os.environ.get("PYPOE_DATA_DIR")
    if root and (index_path := Path(root) / Index.PATH).is_file():
        index = Index(sparse_lookup=True)
        index.read_local(str(index_path))
        try:
            index.get_file_record("Data/Balance/BaseItemTypes.datc64")
        except FileNotFoundError:
            pass
        else:
            return VERSION.POE2
    elif root and (version := _loose_version(Path(root))) is not None:
        return version
    return VERSION.GENERATED


@cache
def get_specification(config):
    version = get_version(config)
    if version == VERSION.POE2 and (root := os.environ.get("PYPOE_DATA_DIR")):
        return load_for_poe2_patch(poe2_build(Path(root)))
    return load(version=version)


def pytest_addoption(parser):
    parser.addoption(
        "--poe-version",
        action="store",
        choices=[*_argparse_versions, "auto"],
        default="auto",
        help=(
            "Target version of path of exile; auto detects PoE 2 from a "
            "Data/Balance table in PYPOE_DATA_DIR."
        ),
    )


def pytest_generate_tests(metafunc):
    if "schema_table" not in metafunc.fixturenames:
        return

    schema = get_specification(metafunc.config)
    if "unique_field" in metafunc.fixturenames:
        metafunc.parametrize(
            ("unique_field", "schema_table"),
            [
                pytest.param(name, table, id=f"{table}.{name}")
                for table, spec in schema.items()
                for name, field in spec.fields.items()
                if field.unique
            ],
            indirect=["schema_table"],
            scope="module",
        )
    else:
        metafunc.parametrize("schema_table", list(schema), indirect=True, scope="module")


@pytest.fixture(scope="session")
def poe_version(request) -> VERSION:
    return get_version(request.config)


@pytest.fixture(scope="session")
def game_specification(request):
    return get_specification(request.config)


@pytest.fixture(scope="session")
def game_build(poe_path):
    build = poe2_build(Path(poe_path))
    return build.value if build else None


@pytest.fixture(scope="session")
def read_table(table_files, game_specification):
    def read(name: str) -> dat.Table:
        try:
            path, raw = find_table(name, table_files.get_file, sequel=game_specification.sequel)
        except FileNotFoundError as e:
            pytest.skip(f"{e} (data root: {table_files.root_path})")
        table = dat.DatFile(name, specification=game_specification)
        return table.read(file_path_or_raw=raw, use_dat_value=False, x64=table_is_64bit(path))

    return read


@pytest.fixture(scope="session")
def poe_path(poe_version: VERSION) -> str:
    data_dir = os.environ.get("PYPOE_DATA_DIR")
    if data_dir:
        return data_dir

    if poe_version != VERSION.POE2 and (path := poe1_installation(DISTRIBUTOR.INTERNATIONAL)):
        return str(path)

    pytest.skip(
        "Game data not found. Set PYPOE_DATA_DIR to a directory containing "
        "Bundles2/_.index.bin (for example .cache/pypoe2/1.0.0.2.8), or install "
        "Path of Exile."
    )


@pytest.fixture(scope="session")
def table_files(poe_path) -> FileSystem:
    return FileSystem(poe_path)


@pytest.fixture(scope="session")
def file_system(table_files: FileSystem) -> FileSystem:
    """Archive-wide tests still require a client index, unlike individual DAT reads."""
    if (root := os.environ.get("PYPOE_DATA_DIR")) and not (Path(root) / Index.PATH).is_file():
        pytest.skip(f"This check requires {Index.PATH}, not just loose DAT tables.")
    return table_files


@pytest.fixture(scope="session")
def rr(file_system: FileSystem, game_specification) -> dat.RelationalReader:
    return dat.RelationalReader(
        path_or_file_system=file_system,
        specification=game_specification,
        read_options={
            "use_dat_value": False,
            "x64": game_specification.sequel == 2,
        },
        raise_error_on_missing_relation=False,
    )


@pytest.fixture(scope="session")
def poe1_data(poe_version):
    """Run the PoE 1 wiki checks on either a downloaded build or loose files."""
    if poe_version == VERSION.POE2 or not (root := os.environ.get("PYPOE_DATA_DIR")):
        pytest.skip("Set PYPOE_DATA_DIR to a PoE 1 build.")
    if not (Path(root) / Index.PATH).is_file() and not any(
        (Path(root) / "Data").glob("BaseItemTypes.dat*")
    ):
        pytest.skip("No PoE 1 tables found.")
    return root


class CliResult(NamedTuple):
    returncode: int
    stdout: str
    stderr: str


@pytest.fixture
def exporter_cli(tmp_path, monkeypatch, capsys):
    """Run the public CLI against synthetic paths and fresh settings."""
    from PyPoE.cli.frontend import main_cli
    from PyPoE.game.source import discovery
    from PyPoE.support.settings import Settings, config

    home = tmp_path / "home"
    home.mkdir()
    for variable in ("HOME", "APPDATA", "USERPROFILE"):
        monkeypatch.setenv(variable, str(home))
    monkeypatch.delenv("PYPOE2_DATA_DIR", raising=False)
    monkeypatch.chdir(tmp_path)
    # Keep normal lookup order without seeing a developer's checkout-local cache.
    monkeypatch.setattr(discovery, "DIR", str(tmp_path / "checkout" / "PyPoE"))

    def run(*args):
        capsys.readouterr()
        with monkeypatch.context() as invocation:
            # Give each invocation the same settings state as a fresh process.
            # Reset fields rather than replacing the singleton imported by CLI modules.
            invocation.setattr(config, "filename", None)
            invocation.setattr(config, "document", Settings().document)
            try:
                status = main_cli(list(map(str, args)))
            except SystemExit as exc:
                if not isinstance(exc.code, int):
                    raise
                status = exc.code
        output = capsys.readouterr()
        return CliResult(status, output.out, output.err)

    return run


@pytest.fixture
def ascii_pipe_cli(exporter_cli, monkeypatch):
    """Use a real legacy stdout codec without altering the test runner's streams."""
    from io import BytesIO, TextIOWrapper

    def run(*args, errors="strict"):
        with (
            TextIOWrapper(BytesIO(), encoding="ascii", errors=errors) as pipe,
            monkeypatch.context() as patch,
        ):
            patch.setattr("sys.stdout", pipe)
            result = exporter_cli(*args)
            pipe.flush()
            return result, pipe.buffer.getvalue()

    return run
