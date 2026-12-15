"""Inspect and change PyPoE preferences from the command line."""

import argparse
import os
import shlex

from PyPoE.support.settings import SETTINGS, config, validate


def add_config(commands: argparse._SubParsersAction) -> None:
    settings = commands.add_parser(
        "config",
        help="View or change preferences",
        description="Show your preferences and where they are saved. No setup is required.",
        epilog="Examples:\n  pypoe config show\n  pypoe config set language French\n  pypoe config unset language",
    )
    actions = settings.commands("action")
    show = actions.add_parser(
        "show",
        help="Show preferences and the profile path",
        description="Show each preference, its source and the settings file location.",
        epilog="Example:\n  pypoe config show",
    )
    show.set_defaults(func=_show, needs_config=True)
    for name, description, callback in (
        ("get", "Print the value of one setting", _get),
        ("set", "Save a setting", _set),
        ("unset", "Restore the default for one setting", _unset),
    ):
        example = "language French" if name == "set" else "language"
        task = actions.add_parser(
            name,
            help=description,
            description=description,
            epilog=f"Example:\n  pypoe config {name} {example}",
        )
        task.set_defaults(func=callback, needs_config=True)
        task.add_argument("key", metavar="KEY", choices=tuple(SETTINGS), help=", ".join(SETTINGS))
        if name == "set":
            task.add_argument("value", metavar="VALUE", help="New value")
            task.epilog += "\n\nAccepted values:\n" + "\n".join(
                f"  {key}: {', '.join(setting.choices) or 'Existing folder'}"
                for key, setting in SETTINGS.items()
            )


def _show(args: argparse.Namespace) -> None:
    saved = config.filename and config.filename.exists()
    print(f"Config file: {config.filename}" + ("" if saved else " (using defaults)"))
    print()
    command = "pypoe"
    if args.config is not None:
        path = str(config.filename)
        command += " --config " + (f'"{path}"' if os.name == "nt" else shlex.quote(path))
    for key, setting in SETTINGS.items():
        try:
            value = config.get(key) or "(auto)"
            source = "saved" if key in config.option else "default"
            print(f"  {key:<14} {value} [{source}]  — {setting.description}")
        except ValueError as exc:
            print(f"  {key:<14} {exc}\n  Reset with {command} config unset {key}")
    print("\nRun pypoe config set --help for accepted values.")


def _get(args: argparse.Namespace) -> None:
    print(config.get(args.key))


def _set(args: argparse.Namespace) -> None:
    value = validate(args.key, args.value)
    config.option[args.key] = value
    config.save()
    print(f"Saved {args.key} = {value}")


def _unset(args: argparse.Namespace) -> None:
    if args.key not in config.option:
        print(f"{args.key} already uses its default.")
        return
    del config.option[args.key]
    config.save()
    print(f"Restored {args.key} to {config.get(args.key) or '(auto)'}.")
