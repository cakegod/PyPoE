"""Launch optional terminal views without importing Textual during CLI discovery."""

import argparse
import sys
from dataclasses import replace
from importlib.util import find_spec

from PyPoE.cli.arguments import nonblank
from PyPoE.cli.commands.data import add_game


def _display_value(value: str) -> str:
    if not value.isprintable():
        raise argparse.ArgumentTypeError("choose a value without control characters")
    return nonblank(value)


def add_tui(commands: argparse._SubParsersAction) -> None:
    example = "  pypoe tui table --game 1 --data-dir tests/fixtures/minimal_data"
    tui = commands.add_parser(
        "tui",
        usage="%(prog)s [table --data-dir DIR [OPTIONS]]",
        help="Browse gems, items, uniques and tables in a terminal",
        description=(
            "Browse local data or bundled uniques. Graphics terminals load wiki cards and gem artwork online; use --offline for local previews only. Choose Game data on Home to manage builds. "
            "Esc goes back, Ctrl+Q quits. "
            "Requires the optional tui extra."
        ),
        epilog=f"Examples (second from the checkout):\n  pypoe tui\n{example}",
    )
    tui.set_defaults(func=launch)
    table = tui.commands("view").add_parser(
        "table",
        help="Preview local DAT rows or save a new JSON file",
        description=(
            "Search bundled schema names, then preview a table from the directory you supply. "
            "No saved settings, installation discovery or downloads. Not all tables may be present. "
            "Esc returns to Home."
        ),
        epilog=f"Example from the checkout:\n{example}",
    )
    add_game(table)
    table.add_argument(
        "--data-dir",
        type=_display_value,
        required=True,
        metavar="DIR",
        help="Local game or build folder",
    )
    table.add_argument(
        "--language",
        type=_display_value,
        default="English",
        metavar="NAME",
        help="Table language (default: %(default)s)",
    )
    table.set_defaults(func=launch)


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


def launch(args: argparse.Namespace) -> int:
    tables = args.view == "table"
    fallback = f"pypoe table find Item --game {args.game}" if tables else "pypoe unique find hail"
    if find_spec("textual") is None:
        view = f" table --game {args.game} --data-dir DIR" if tables else ""
        raise RuntimeError(
            "The terminal browser needs Textual. From the PyPoE checkout:\n"
            f"  Run once: uv run --locked --no-dev --extra tui pypoe tui{view}\n"
            '  uv tool: uv tool install --force ".[tui]"\n'
            '  pip (active virtual environment): python -m pip install ".[tui]"\n'
            f"Without the browser: {fallback}"
        )
    if not _interactive():
        raise RuntimeError(
            "The browser needs an interactive terminal for stdin, stdout and stderr. "
            f"For scripts or pipes, try: {fallback}"
        )

    from PyPoE.tui.session import Session
    from PyPoE.tui.shell import Shell

    session = None
    if tables:
        from PyPoE.cli.commands.tables import table_language
        from PyPoE.tui.session import Source

        session = Session(args.config, offline=args.offline)
        session.source = Source(game=args.game)
        session.select(args.data_dir)
        root = session.source.directory()
        language = table_language(root, args.game, args.language)

        session.source = replace(session.source, language=language)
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
