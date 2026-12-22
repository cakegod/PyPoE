import os
import shutil
import sys
import urllib.request
from functools import cache
from io import BytesIO, StringIO, TextIOWrapper
from pathlib import Path
from typing import TYPE_CHECKING, BinaryIO, NamedTuple, NoReturn

import pytest
import requests

from pypoe.cli.frontend import main_cli
from pypoe.game.constants import DISTRIBUTOR, VERSION
from pypoe.game.formats import dat
from pypoe.game.formats.table_paths import find_table, table_is_64bit
from pypoe.game.installation import poe1_installation
from pypoe.game.schemas import load, load_for_poe2_patch
from pypoe.game.source import discovery
from pypoe.game.source.manifest import poe2_build
from pypoe.game.storage.bundle import Index
from pypoe.game.storage.filesystem import FileSystem
from pypoe.support.settings import Settings, config
from tests._exchange import Command
from tests._native import Native, compare_calls
from tests._process import run_process
lazy from pypoe.game.schemas.fields import Specification

if TYPE_CHECKING:
    from collections.abc import Callable, Iterator

__all__ = []
_argparse_versions = {
    "generated": VERSION.GENERATED,
    "poe2": VERSION.POE2,
}
_POE2_SEQUEL = 2


def write_text(
    path: Path,
    data: str,
    *,
    encoding: str | None = None,
    errors: str | None = None,
    newline: str | None = None,
) -> None:
    """Write text and verify that the complete string was written.

    Raises:
        OSError: Raised when the full text was not written.
    """
    written = path.write_text(data, encoding=encoding, errors=errors, newline=newline)
    if written != len(data):
        raise OSError(f"Wrote {written} of {len(data)} characters to {path}")


def write_bytes(path: Path, data: bytes) -> None:
    """Write bytes and verify that the complete buffer was written.

    Raises:
        OSError: Raised when the full buffer was not written.
    """
    written = path.write_bytes(data)
    if written != len(data):
        raise OSError(f"Wrote {written} of {len(data)} bytes to {path}")


def write_stream(stream: BinaryIO, data: bytes) -> None:
    """Write bytes to a binary stream and verify the full write.

    Raises:
        OSError: Raised when the full stream write was not completed.
    """
    written = stream.write(data)
    if written != len(data):
        raise OSError(f"Wrote {written} of {len(data)} bytes to stream")


@pytest.fixture(scope="session", autouse=True)
def offline_http() -> Iterator[None]:
    """Don't let a missing test double reach the wiki or the game CDN."""

    def unexpected_request(*_args: object, **_kwargs: object) -> NoReturn:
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
    """Prefer Scribunto's Lua version, with fallbacks for local development.

    Returns:
        Path to the selected Lua executable.
    """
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


def pytest_collection_finish(session: pytest.Session) -> None:
    """Report one bad explicit source, not a successful run of only skipped tests.

    Raises:
        pytest.UsageError: The explicit data source is invalid.
    """
    collectonly: object = getattr(session.config.option, "collectonly", False)
    if collectonly is True or not (root := os.environ.get("PYPOE_DATA_DIR")):
        return
    if not any(
        {"poe_path", "poe1_data"}.intersection(getattr(item, "fixturenames", ()))
        for item in session.items
    ):
        return
    if not (Path(root) / Index.PATH).is_file() and _loose_version(Path(root)) is None:
        message = f"PYPOE_DATA_DIR={root} has neither {Index.PATH} nor loose DAT tables under Data/ or Data/Balance/. Fix the path or unset it for offline tests."
        raise pytest.UsageError(message)


@cache
def get_version(config: pytest.Config) -> VERSION:
    option = str(config.getoption("--poe-version"))
    if option != "auto":
        return _argparse_versions[option]
    root = os.environ.get("PYPOE_DATA_DIR")
    if root and (index_path := Path(root) / Index.PATH).is_file():
        index = Index(sparse_lookup=True)
        index.read_local(str(index_path))
        try:
            assert index.get_file_record("Data/Balance/BaseItemTypes.datc64") is not None
        except FileNotFoundError:
            pass
        else:
            return VERSION.POE2
    elif root and (version := _loose_version(Path(root))) is not None:
        return version
    return VERSION.GENERATED


@cache
def get_specification(config: pytest.Config) -> Specification:
    version = get_version(config)
    if version == VERSION.POE2 and (root := os.environ.get("PYPOE_DATA_DIR")):
        return load_for_poe2_patch(poe2_build(Path(root)))
    return load(version=version)


def pytest_addoption(parser: pytest.Parser) -> None:
    parser.addoption(
        "--with-goose", action="store_true", help="Also exercise native shared CLI contracts"
    )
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


def pytest_generate_tests(metafunc: pytest.Metafunc) -> None:
    if metafunc.config.getoption("--with-goose") and (
        metafunc.definition.get_closest_marker("shared_cli") is not None
        or metafunc.definition.get_closest_marker("shared_native") is not None
    ):
        metafunc.parametrize("native_cli", ["python", "goose"], indirect=True, scope="session")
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
def poe_version(request: pytest.FixtureRequest) -> VERSION:
    return get_version(request.config)


@pytest.fixture(scope="session")
def game_specification(request: pytest.FixtureRequest) -> Specification:
    return get_specification(request.config)


@pytest.fixture(scope="session")
def game_build(poe_path: str) -> str | None:
    build = poe2_build(Path(poe_path))
    return build.value if build is not None else None


@pytest.fixture(scope="session")
def read_table(
    table_files: FileSystem, game_specification: Specification
) -> Callable[[str], dat.Table]:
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
        "Game data not found. Set PYPOE_DATA_DIR to a directory containing Bundles2/_.index.bin (for example .cache/pypoe2/1.0.0.5.2), or install Path of Exile."
    )


@pytest.fixture(scope="session")
def table_files(poe_path: str) -> FileSystem:
    return FileSystem(poe_path)


@pytest.fixture(scope="session")
def file_system(table_files: FileSystem) -> FileSystem:
    """Archive-wide tests still require a client index, unlike individual DAT reads.

    Returns:
        The shared file system fixture.
    """
    if (root := os.environ.get("PYPOE_DATA_DIR")) and not (Path(root) / Index.PATH).is_file():
        pytest.skip(f"This check requires {Index.PATH}, not just loose DAT tables.")
    return table_files


@pytest.fixture(scope="session")
def rr(file_system: FileSystem, game_specification: Specification) -> dat.RelationalReader:
    return dat.RelationalReader(
        path_or_file_system=file_system,
        specification=game_specification,
        read_options={
            "use_dat_value": False,
            "x64": game_specification.sequel == _POE2_SEQUEL,
        },
        raise_error_on_missing_relation=False,
    )


@pytest.fixture(scope="session")
def poe1_data(poe_version: VERSION) -> str:
    """Run the PoE 1 wiki checks on either a downloaded build or loose files.

    Returns:
        Data directory root.
    """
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


@pytest.fixture(scope="session")
def native_cli(request: pytest.FixtureRequest) -> Path | None:
    """Select the executable for a shared CLI test.

    Returns:
        The native binary path or None for the Python reference.
    """
    if getattr(request, "param", None) != "goose":
        return None
    binary = request.config.rootpath / ".cache/goose/pypoe"
    if not binary.is_file():
        pytest.fail("Build the native CLI with bash tools/ci/goose.sh before --with-goose")
    return binary


@pytest.fixture(scope="session")
def native(request: pytest.FixtureRequest, native_cli: Path | None) -> Native | None:
    if native_cli is None:
        return None
    program = request.config.rootpath / ".cache/goose/probe"
    if not program.is_file():
        pytest.fail("Build the library test driver with bash tools/ci/goose-tests.sh")
    return Native(program)


@pytest.fixture
def check_native_calls(
    request: pytest.FixtureRequest,
    monkeypatch: pytest.MonkeyPatch,
    native: Native | None,
) -> Iterator[None]:
    if native is None:
        yield
    else:
        yield from compare_calls(request, monkeypatch, native)


@pytest.fixture
def command_io() -> Command:
    return Command()


@pytest.fixture
def exporter_cli(
    command_io: Command,
    native_cli: Path | None,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> Callable[..., CliResult]:
    """Run the public CLI against synthetic paths and fresh settings.

    Returns:
        Callable that invokes the CLI with fresh settings.
    """
    home = tmp_path / "home"
    home.mkdir()
    for variable in ("HOME", "APPDATA", "USERPROFILE"):
        monkeypatch.setenv(variable, str(home))
    monkeypatch.delenv("PYPOE2_DATA_DIR", raising=False)
    monkeypatch.chdir(tmp_path)
    # Keep normal lookup order without seeing a developer's checkout-local cache.
    monkeypatch.setattr(discovery, "DIR", str(tmp_path / "checkout" / "PyPoE"))

    if native_cli is not None:
        binary = native_cli

        def native(*args: object) -> CliResult:
            # Scripted guides use the same stream for the reference and the child process.
            answers = sys.stdin.read().encode() if isinstance(sys.stdin, StringIO) else b""
            if command_io.prepare:
                command_io.prepare()
            if command_io.service and (
                not command_io.intercept or str(args[0]) in command_io.intercept
            ):
                driver = Native(binary.with_name("probe"))
                return CliResult(*command_io.run(driver, list(map(str, args)), answers.decode()))
            result = run_process(
                [binary, *map(str, args)],
                input_data=answers,
                capture_output=True,
                encoding="utf-8",
                check=False,
                timeout=30,
            )
            return CliResult(result.returncode, result.stdout, result.stderr)

        return native

    def run(*args: object) -> CliResult:
        assert isinstance(capsys.readouterr().out, str)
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
def ascii_pipe_cli(
    native_cli: Path | None, exporter_cli: Callable[..., CliResult], monkeypatch: pytest.MonkeyPatch
) -> Callable[..., tuple[CliResult, bytes]]:
    """Use a real legacy stdout codec without altering the test runner's streams.

    Returns:
        Callable returning the CLI result and encoded bytes.
    """

    def run(*args: object, errors: str = "strict") -> tuple[CliResult, bytes]:
        if native_cli is not None:
            with monkeypatch.context() as patch:
                patch.setenv("PYTHONIOENCODING", f"ascii:{errors}")
                result = exporter_cli(*args)
            return CliResult(result.returncode, "", result.stderr), result.stdout.encode("utf-8")
        buffer = BytesIO()
        with (
            TextIOWrapper(buffer, encoding="ascii", errors=errors) as pipe,
            monkeypatch.context() as patch,
        ):
            patch.setattr("sys.stdout", pipe)
            result = exporter_cli(*args)
            pipe.flush()
            return result, buffer.getvalue()

    return run


@pytest.fixture
def isolated_cli(
    request: pytest.FixtureRequest, monkeypatch: pytest.MonkeyPatch, native: Native | None
) -> Iterator[None]:
    """Run argv through the real executable, preserving capsys and usage exits."""
    calls: list[object] = []
    if native is None:
        yield
        return
    binary = native.program.with_name("pypoe")

    def main(args: Iterator[str]) -> int:
        calls.append(args)
        result = run_process([binary, *args], capture_output=True, encoding="utf-8", timeout=60)
        _ = sys.stdout.write(result.stdout)
        _ = sys.stderr.write(result.stderr)
        if result.returncode == 2:
            raise SystemExit(result.returncode)
        return result.returncode

    monkeypatch.setattr(request.module, "main_cli", main)
    yield
    assert calls, "No native command issued"


@pytest.fixture
def terminal_session(native: Native | None, monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    if native is None:
        yield
    else:
        from tests.unit.tui._native import replay

        yield from replay(native, monkeypatch)


@pytest.fixture
def inventory_backend(
    native: Native | None, monkeypatch: pytest.MonkeyPatch, request: pytest.FixtureRequest
) -> Iterator[None]:
    if native is None:
        yield
    else:
        from tests._inventory import check_inventory

        yield from check_inventory(
            native, monkeypatch, request.module, resolved="unit" in request.path.parts
        )
