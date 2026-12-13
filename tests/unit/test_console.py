import sys
from argparse import ArgumentParser, Namespace

import pytest

from PyPoE.cli.console import run
from PyPoE.cli.frontend import main_cli
from PyPoE.support import diagnostics
from PyPoE.support.exit_codes import ExitCode


def test_progress_uses_stderr_and_quiet_does_not_hide_errors(capsys):
    diagnostics.console("Reading tables")
    with diagnostics.quiet_mode():
        diagnostics.console("Hidden progress")
        diagnostics.console("Missing file", msg=diagnostics.Msg.error)
    diagnostics.console("Skipped table", msg=diagnostics.Msg.warning)
    output = capsys.readouterr()
    assert not output.out
    assert output.err == "Reading tables\nError: Missing file\nWarning: Skipped table\n"


def test_terminal_colors_respect_no_color(monkeypatch, capsys):
    monkeypatch.setattr(sys.stderr, "isatty", lambda: True)
    monkeypatch.setenv("TERM", "xterm")
    monkeypatch.setenv("NO_COLOR", "1")
    diagnostics.console("Missing file", msg=diagnostics.Msg.error)
    assert capsys.readouterr().err == "Error: Missing file\n"


@pytest.mark.skipif(sys.platform != "linux", reason="--mem is only supported on Linux")
def test_memory_limit_restored_after_interruption(monkeypatch, capsys):
    import resource

    original = (resource.RLIM_INFINITY, resource.RLIM_INFINITY)
    changes = []
    monkeypatch.setattr(resource, "getrlimit", lambda _: original)
    monkeypatch.setattr(resource, "setrlimit", lambda _, values: changes.append(values))

    def stop(_):
        raise KeyboardInterrupt

    args = Namespace(quiet=False, mem=1024, func=stop)
    result = run(ArgumentParser(), args, lambda: None)
    assert result == ExitCode.INTERRUPTED
    assert changes == [(1024**3, original[1]), original]
    assert "Interrupted" in capsys.readouterr().err


def test_broken_pipe_at_shutdown_has_no_traceback(monkeypatch, capsys, tmp_path):
    class ClosedReader:
        def write(self, text):
            return len(text)

        def flush(self):
            raise BrokenPipeError

        def close(self):
            raise BrokenPipeError

    with monkeypatch.context() as context:
        context.setattr(sys, "stdout", ClosedReader())
        context.setattr(sys, "argv", ["pypoe", "settings", "get", "language"])
        context.setenv("HOME", str(tmp_path))
        context.setenv("APPDATA", str(tmp_path))
        assert main_cli() == 1
    assert not capsys.readouterr().err
