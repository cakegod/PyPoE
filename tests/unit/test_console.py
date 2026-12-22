import csv
import sys
from argparse import ArgumentParser, Namespace
from typing import NoReturn
lazy from pathlib import Path

import pytest

from pypoe.cli.console import run
from pypoe.cli.frontend import main_cli
from pypoe.support import diagnostics
from pypoe.support.exit_codes import ExitCode
lazy from tests._native import Native


@pytest.mark.shared_native
def test_progress_uses_stderr_and_quiet_does_not_hide_errors(
    native: Native | None,
    capsys: pytest.CaptureFixture[str],
) -> None:
    diagnostics.console("Reading tables")
    with diagnostics.quiet_mode():
        diagnostics.console("Hidden progress")
        diagnostics.console("Missing file", msg=diagnostics.Msg.error)
    diagnostics.console("Skipped table", msg=diagnostics.Msg.warning)
    output = capsys.readouterr()
    assert not output.out
    assert output.err == "Reading tables\nError: Missing file\nWarning: Skipped table\n"
    if native is not None:
        assert (
            native(
                "terminal.messages",
                [
                    ["Reading tables", "info", False],
                    ["Hidden progress", "info", True],
                    ["Missing file", "error", True],
                    ["Skipped table", "warning", False],
                ],
                False,
            )
            == output.err
        )


@pytest.mark.shared_native
def test_terminal_colors_respect_no_color(
    native: Native | None, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr(sys.stderr, "isatty", lambda: True)
    monkeypatch.setenv("TERM", "xterm")
    monkeypatch.setenv("NO_COLOR", "1")
    diagnostics.console("Missing file", msg=diagnostics.Msg.error)
    assert capsys.readouterr().err == "Error: Missing file\n"
    if native is not None:
        assert (
            native("terminal.messages", [["Missing file", "error", False]], True)
            == "Error: Missing file\n"
        )


@pytest.mark.skipif(sys.platform != "linux", reason="--mem is only supported on Linux")
@pytest.mark.shared_native
def test_memory_limit_restored_after_interruption(
    native: Native | None, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    import resource

    assert isinstance(resource.RLIM_INFINITY, int)
    original: tuple[int, int] = (resource.RLIM_INFINITY, resource.RLIM_INFINITY)
    changes: list[tuple[int, int]] = []

    def getrlimit(_: int) -> tuple[int, int]:
        return original

    def setrlimit(_: int, values: tuple[int, int]) -> None:
        changes.append(values)

    monkeypatch.setattr(resource, "getrlimit", getrlimit)
    monkeypatch.setattr(resource, "setrlimit", setrlimit)

    def stop(_: Namespace) -> NoReturn:
        raise KeyboardInterrupt

    def prepare() -> None:
        return None

    args = Namespace(quiet=False, mem=1024, func=stop)
    result = run(ArgumentParser(), args, prepare)
    assert result == ExitCode.INTERRUPTED
    assert changes == [(1024**3, original[1]), original]
    assert "Interrupted" in capsys.readouterr().err
    if native is not None:
        assert native("terminal.interrupt", original, 1024**3) == [
            int(ExitCode.INTERRUPTED),
            [list(step) for step in changes],
        ]


@pytest.mark.shared_native
def test_broken_pipe_at_shutdown_has_no_traceback(
    native: Native | None,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    tmp_path: Path,
) -> None:
    class ClosedReader:
        @staticmethod
        def write(text: str) -> int:
            return len(text)

        @staticmethod
        def flush() -> NoReturn:
            raise BrokenPipeError

        @staticmethod
        def close() -> NoReturn:
            raise BrokenPipeError

    with monkeypatch.context() as context:
        context.setattr(sys, "stdout", ClosedReader())
        context.setattr(sys, "argv", ["pypoe", "config", "get", "language"])
        context.setenv("HOME", str(tmp_path))
        context.setenv("APPDATA", str(tmp_path))
        assert main_cli() == 1
    assert not capsys.readouterr().err
    if native is not None:
        assert native("terminal.pipe", "config", "list") == ""


@pytest.mark.obsolete(
    "Injection of Python csv.Error and Python traceback formatting in the argparse exception wrapper"
)
def test_unlisted_error_is_formatted(capsys: pytest.CaptureFixture[str]) -> None:
    def fail(_: Namespace) -> NoReturn:
        raise csv.Error("bad row")

    def prepare() -> None:
        return None

    args = Namespace(quiet=False, mem=None, func=fail, debug=False)
    assert run(ArgumentParser(), args, prepare) == ExitCode.FAILURE
    error = capsys.readouterr().err
    assert "bad row" in error
    assert "Run with --debug for a traceback." in error


@pytest.mark.obsolete(
    "Injection of Python csv.Error and Python traceback formatting in the argparse exception wrapper"
)
def test_debug_prints_traceback_for_unlisted_error(
    capsys: pytest.CaptureFixture[str],
) -> None:
    def fail(_: Namespace) -> NoReturn:
        raise csv.Error("bad row")

    def prepare() -> None:
        return None

    args = Namespace(quiet=False, mem=None, func=fail, debug=True)
    assert run(ArgumentParser(), args, prepare) == ExitCode.FAILURE
    error = capsys.readouterr().err
    assert "Traceback (most recent call last):" in error
    assert "csv.Error: bad row" in error
