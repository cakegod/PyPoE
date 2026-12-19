"""Run the PyPoE command line with ``python -m pypoe``."""

from pypoe.cli.frontend import main_cli


def main() -> int:
    """Run the CLI and return its process exit status.

    Returns:
        The process exit status.
    """
    return main_cli()


if __name__ == "__main__":
    raise SystemExit(main())
