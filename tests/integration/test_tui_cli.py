"""Public terminal entry points, including a real terminal and CLI children on Linux."""

import os
import re
import select
import sys
import time
from pathlib import Path
from shutil import copytree
from types import SimpleNamespace
from typing import TYPE_CHECKING, Protocol, cast
from unittest.mock import Mock

import pytest

from pypoe.cli.commands import terminal
from tests._process import Process
from tests.conftest import write_text
lazy from tests._native import Native

from ._typing import ExporterCli, attr

if TYPE_CHECKING:
    from collections.abc import Callable

    from pypoe.tui.session import Session

REPO = Path(__file__).resolve().parents[2]


_USAGE_ERROR = 2
_CONFIG_ERROR = 7


class _Call(Protocol):
    kwargs: dict[str, object]


class _RunCall(Protocol):
    def __call__(self) -> None: ...
    def assert_called_once_with(self) -> None: ...


class _ShellInstance(Protocol):
    return_code: int | None
    run: _RunCall


class _ShellStub(Protocol):
    return_value: _ShellInstance
    call_args: _Call
    side_effect: BaseException | None

    def assert_called_once_with(self, *args: object, **kwargs: object) -> None: ...
    def assert_not_called(self) -> None: ...


@pytest.mark.parametrize(
    ("words", "hint"),
    [
        (["table"], "--data-dir"),
        (["table", "--data-dir", ""], "--data-dir"),
        (["table", "--data-dir", "folder\x1b[2J"], "--data-dir"),
        (["table", "--data-dir", ".", "--language", " \t"], "--language"),
        (["table", "--data-dir", ".", "--game", "3"], "--game"),
        (["table", "--data-dir", ".", "--data-dir", "other"], "only be supplied once"),
        (["table", "--data-dir", ".", "--output", "file"], "unrecognized arguments"),
        (["unique"], "invalid choice"),
    ],
)
@pytest.mark.shared_cli
def test_invalid_views_never_probe_the_extra(
    exporter_cli: ExporterCli,
    monkeypatch: pytest.MonkeyPatch,
    words: list[str],
    hint: str,
) -> None:
    def fail_spec(name: str) -> None:
        del name
        pytest.fail("unexpected launch")

    monkeypatch.setattr(terminal, "find_spec", fail_spec)
    result = exporter_cli("tui", *words)
    assert result.returncode == _USAGE_ERROR
    assert not result.stdout
    assert hint in result.stderr
    assert "\x1b" not in result.stderr


@pytest.mark.parametrize(
    ("words", "example"),
    [
        ([], "pypoe unique find hail"),
        (["table", "--data-dir", "."], "pypoe table find Item --game 2"),
        (["table", "--game", "1", "--data-dir", "."], "pypoe table find Item --game 1"),
    ],
)
@pytest.mark.parametrize("installed", [False, True])
@pytest.mark.shared_cli
def test_unavailable_browser_offers_a_direct_command(
    native_cli: Path | None,
    exporter_cli: ExporterCli,
    monkeypatch: pytest.MonkeyPatch,
    words: list[str],
    example: str,
    *,
    installed: bool,
) -> None:
    def spec(name: str) -> object | None:
        del name
        return object() if installed else None

    monkeypatch.setattr(terminal, "find_spec", spec)
    result = exporter_cli("tui", *words)
    assert result.returncode == 1
    assert not result.stdout
    assert example in result.stderr
    assert "\x1b" not in result.stderr
    if native_cli is not None:
        # The native executable has no optional Python packages.
        assert "interactive terminal" in result.stderr
        assert "pip install" not in result.stderr
    elif installed:
        assert "interactive terminal" in result.stderr
    else:
        assert "--extra tui pypoe tui" in result.stderr
        assert 'pip install ".[tui]"' in result.stderr


@pytest.mark.parametrize(
    "pipe", ["stdin", "stdout", "stderr", "__stdin__", "__stdout__", "__stderr__"]
)
@pytest.mark.shared_native
def test_any_redirected_terminal_stream_disables_the_browser(
    native: Native | None, monkeypatch: pytest.MonkeyPatch, pipe: str
) -> None:
    with monkeypatch.context() as streams:
        for name in ("stdin", "stdout", "stderr", "__stdin__", "__stdout__", "__stderr__"):

            def isatty(_: str = "", *, selected: str = name) -> bool:
                return selected != pipe

            streams.setattr(sys, name, SimpleNamespace(isatty=isatty))
        interactive = cast("Callable[[], bool]", attr(terminal, "_interactive"))
        ready = interactive()
    assert not ready
    if native is not None:
        assert (
            native(
                "terminal.available",
                [
                    name != pipe
                    for name in (
                        "stdin",
                        "stdout",
                        "stderr",
                        "__stdin__",
                        "__stdout__",
                        "__stderr__",
                    )
                ],
            )
            == False
        )


@pytest.fixture
def apps(monkeypatch: pytest.MonkeyPatch) -> _ShellStub:
    def find_tui(name: str) -> object:
        del name
        return object()

    def interactive() -> bool:
        return True

    monkeypatch.setattr(terminal, "find_spec", find_tui)
    monkeypatch.setattr(terminal, "_interactive", interactive)
    shell = Mock()
    monkeypatch.setitem(sys.modules, "pypoe.tui.shell", SimpleNamespace(Shell=shell))
    return cast("_ShellStub", shell)


@pytest.mark.shared_native
def test_default_opens_home_and_propagates_textual_failure(
    native: Native | None, exporter_cli: ExporterCli, apps: _ShellStub
) -> None:
    if native is not None:
        assert native("terminal.launch", ["--offline", "tui", "--config", "."], 7) == [
            _CONFIG_ERROR,
            ".",
            True,
            None,
            None,
        ]
        return
    apps.return_value.return_code = 7
    result = exporter_cli("--offline", "tui", "--config", ".")
    assert result.returncode == _CONFIG_ERROR
    assert not result.stdout
    assert not result.stderr
    apps.assert_called_once_with(config_path=Path(), offline=True, session=None, initial=None)
    apps.return_value.run.assert_called_once_with()


@pytest.mark.parametrize(
    "case",
    [
        pytest.param((cast("list[str]", []), None, 2, "English")),
        pytest.param((cast("list[str]", []), "French", 2, "French")),
        pytest.param((cast("list[str]", []), "Invalid", 2, "English")),
        pytest.param((["--game", "1", "--language", "fReNcH"], "German", 1, "French")),
    ],
)
@pytest.mark.shared_native
def test_table_launch_uses_explicit_directory_and_resolves_language(
    native: Native | None,
    exporter_cli: ExporterCli,
    apps: _ShellStub,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    case: tuple[list[str], str | None, int, str],
) -> None:
    flags, saved, game, language = case
    apps.return_value.return_code = None
    monkeypatch.setenv("PYPOE2_DATA_DIR", "absent")
    root = tmp_path / "Fábio's game data"
    root.mkdir()
    profile = tmp_path / "settings.conf"
    if saved is not None:
        write_text(profile, f"[Terminal]\nlanguage = {saved}\nfolder{game} = saved-folder\n")
    if native is not None:
        assert native(
            "terminal.launch",
            ["--config", str(profile), "tui", "table", "--data-dir", root.name, *flags],
            None,
        ) == [0, str(profile), False, "table", [game, str(root), language]]
        return
    result = exporter_cli("--config", profile, "tui", "table", "--data-dir", root.name, *flags)
    assert result.returncode == 0
    assert not result.stdout
    assert not result.stderr
    kwargs = apps.call_args.kwargs
    assert kwargs["initial"] == "table"
    source = cast("Session", kwargs["session"]).source
    assert (source.game, source.root, source.language) == (game, root, language)
    apps.return_value.run.assert_called_once_with()


@pytest.mark.shared_cli
def test_a_missing_root_never_opens_a_different_source(
    exporter_cli: ExporterCli,
    apps: _ShellStub,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    monkeypatch.setenv("PYPOE2_DATA_DIR", str(tmp_path))
    result = exporter_cli("tui", "table", "--data-dir", "missing")
    assert result.returncode == 1
    assert "missing" in result.stderr
    assert not result.stdout
    apps.assert_not_called()


@pytest.mark.obsolete("Imports an unrelated Python module through the optional Textual extra")
def test_an_unrelated_import_error_is_not_a_missing_extra(
    exporter_cli: ExporterCli, apps: _ShellStub
) -> None:
    apps.side_effect = ModuleNotFoundError("other dependency", name="other")
    result = exporter_cli("tui")
    assert result.returncode == 1
    assert "other dependency" in result.stderr
    assert "--extra tui" not in result.stderr


@pytest.mark.skipif(sys.platform != "linux", reason="Native Linux PTY")
def _send(fd: int, data: bytes) -> None:
    written = os.write(fd, data)
    if written != len(data):
        raise OSError(f"Wrote {written} of {len(data)} bytes to terminal")


@pytest.mark.parametrize("tables", [False, True], ids=["uniques", "tables"])
@pytest.mark.shared_native
def test_linux_tty_interactive_preview_and_restore(
    native: Native | None, *, tables: bool, tmp_path: Path
) -> None:
    pytest.importorskip("textual")
    import termios

    command = [sys.executable, "-B", "-m", "pypoe", "--offline", "tui"]
    if native is not None:
        command = [str(native.program.with_name("pypoe")), "--offline", "tui"]
    if tables:
        root = tmp_path / "Fábio's game data"
        copied = copytree(REPO / "tests" / "fixtures" / "minimal_data", root)
        assert copied.is_dir()
        command += ["table", "--game", "1", "--data-dir", root.name]
    env = {
        "PATH": os.environ["PATH"],
        "TERM": "xterm-256color",
        "HOME": str(tmp_path),
        "PYTHONUTF8": "1",
        "PYTHONPATH": str(REPO),
    }
    host, tty = os.openpty()
    termios.tcsetwinsize(tty, (30, 120))
    before = termios.tcgetattr(tty)
    process = Process(command, cwd=tmp_path, env=env, stdin=tty, stdout=tty, stderr=tty)

    def expect(marker: bytes) -> None:
        # Wait on the terminal, not a sleep, so slow CI machines don't lose keystrokes.
        data = bytearray()
        deadline = time.monotonic() + 15
        while marker not in data and marker not in re.sub(rb"\x1b\[[0-?]*[ -/]*[@-~]", b"", data):
            if time.monotonic() > deadline:
                pytest.fail(f"Timed out waiting for {marker!r}: {data[-500:]!r}")
            if select.select([host], [], [], 0.1)[0]:
                data.extend(os.read(host, 65536))
            elif process.poll() is not None:
                pytest.fail(f"Browser exited before {marker!r}: {data[-500:]!r}")

    try:
        if not tables:
            expect(b"Local game resources")
            _send(host, b"uniques\r")
        expect(b"Find a bundled schema name" if tables else b"Included snapshot")
        _send(host, b"ItemClasses\r" if tables else b"Widowhail\r")
        expect(b"Row 1 of 105" if tables else b"Save as")
        if tables:
            _send(host, b"\x1b[C")
            expect(b"Row 2 of 105")
        _send(host, b"\r")
        expect(b"File name or path")
        _send(host, b"\x11")  # Ctrl+Q
        expect(b"\x1b[?1049l")  # Leave the alternate screen.
        assert process.wait(timeout=5) == 0
        assert termios.tcgetattr(tty) == before
    finally:
        if process.poll() is None:
            process.kill()
            assert process.wait(timeout=5) is not None
        process.close()
        os.close(tty)
        os.close(host)
