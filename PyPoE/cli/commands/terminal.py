"""Launch optional terminal views without importing Textual during CLI discovery."""

import sys
from importlib.util import find_spec
from pathlib import Path

from PyPoE.support.arguments import TerminalArgs


def _interactive() -> bool:
    # Textual reads the original stdin and uses the original stderr on Linux
    # or stdout on Windows. Do not send control sequences into a redirected pipe.
    return all(
        stream is not None and stream.isatty()
        for stream in (
            sys.stdin,
            sys.stdout,
            sys.stderr,
            sys.__stdin__,
            sys.__stdout__,
            sys.__stderr__,
        )
    )


def launch(args: TerminalArgs) -> int:
    tables = args.view == "table"
    fallback = f"pypoe table find Item --game {args.game}" if tables else "pypoe unique find hail"
    if find_spec("textual") is None:
        view = f" table --game {args.game} --data-dir DIR" if tables else ""
        message = (
            "The terminal browser needs Textual. From the PyPoE checkout:\n"
            f"  Run once: uv run --locked --no-dev --extra tui pypoe tui{view}\n"
            '  uv tool: uv tool install --force ".[tui]"\n'
            '  pip (active virtual environment): python -m pip install ".[tui]"\n'
            f"Without the browser: {fallback}"
        )
        raise RuntimeError(message)
    if not _interactive():
        msg = (
            "The browser needs an interactive terminal for stdin, stdout and stderr. "
            f"For scripts or pipes, try: {fallback}"
        )
        raise RuntimeError(msg)

    from PyPoE.cli.commands import command_tree
    from PyPoE.tui.reference import configure_reference
    from PyPoE.tui.session import Session
    from PyPoE.tui.shell import Shell

    configure_reference(command_tree)

    session = None
    if tables:
        session = Session(args.config, offline=args.offline)
        session.discover(args.game, folder=args.data_dir, language=args.language)
    app = Shell(
        config_path=args.config,
        offline=args.offline,
        session=session,
        initial="table" if tables else None,
    )
    if not args.offline:
        app.prepare_graphics()
    app.run()
    return app.return_code or 0
