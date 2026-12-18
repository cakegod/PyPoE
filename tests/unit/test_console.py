import sys
from argparse import ArgumentParser, Namespace
from pathlib import Path
from typing import NoReturn

import pytest

from PyPoE.cli.console import run
from PyPoE.cli.frontend import main_cli
from PyPoE.support import diagnostics
from PyPoE.support.exit_codes import ExitCode


def test_progress_uses_stderr_and_quiet_does_not_hide_errors(
    capsys: pytest.CaptureFixture[str],
) -> None:
    _ = diagnostics.console("Reading tables")
    with diagnostics.quiet_mode():
        _ = diagnostics.console("Hidden progress")
        _ = diagnostics.console("Missing file", msg=diagnostics.Msg.error)
    _ = diagnostics.console("Skipped table", msg=diagnostics.Msg.warning)
    output = capsys.readouterr()
    assert not output.out
    assert output.err == "Reading tables\nError: Missing file\nWarning: Skipped table\n"


def test_terminal_colors_respect_no_color(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    _ = monkeypatch.setattr(sys.stderr, "isatty", lambda: True)
    _ = monkeypatch.setenv("TERM", "xterm")
    _ = monkeypatch.setenv("NO_COLOR", "1")
    _ = diagnostics.console("Missing file", msg=diagnostics.Msg.error)
    assert capsys.readouterr().err == "Error: Missing file\n"


@pytest.mark.skipif(sys.platform != "linux", reason="--mem is only supported on Linux")
def test_memory_limit_restored_after_interruption(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    import resource

    assert isinstance(resource.RLIM_INFINITY, int)
    original: tuple[int, int] = (resource.RLIM_INFINITY, resource.RLIM_INFINITY)
    changes: list[tuple[int, int]] = []

    def getrlimit(_: int) -> tuple[int, int]:
        return original

    def setrlimit(_: int, values: tuple[int, int]) -> None:
        _ = changes.append(values)

    _ = monkeypatch.setattr(resource, "getrlimit", getrlimit)
    _ = monkeypatch.setattr(resource, "setrlimit", setrlimit)

    def stop(_: Namespace) -> NoReturn:
        raise KeyboardInterrupt

    def prepare() -> None:
        return None

    args = Namespace(quiet=False, mem=1024, func=stop)
    result = run(ArgumentParser(), args, prepare)
    assert result == ExitCode.INTERRUPTED
    assert changes == [(1024**3, original[1]), original]
    assert "Interrupted" in capsys.readouterr().err


def test_broken_pipe_at_shutdown_has_no_traceback(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], tmp_path: Path
) -> None:
    class ClosedReader:
        def write(self, text: str) -> int:
            return len(text)

        def flush(self) -> NoReturn:
            raise BrokenPipeError

        def close(self) -> NoReturn:
            raise BrokenPipeError

    with monkeypatch.context() as context:
        _ = context.setattr(sys, "stdout", ClosedReader())
        _ = context.setattr(sys, "argv", ["pypoe", "config", "get", "language"])
        _ = context.setenv("HOME", str(tmp_path))
        _ = context.setenv("APPDATA", str(tmp_path))
        assert main_cli() == 1
    assert not capsys.readouterr().err
