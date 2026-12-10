"""Console handlers for config and legacy setup commands."""

import argparse
import os
from enum import Enum
from pathlib import Path

from validate import ValidateError

from PyPoE.cli.configuration import ConfigError
from PyPoE.cli.console import console
from PyPoE.support.atomic import atomic_output

__all__ = ["BaseHandler", "ConfigHandler", "SetupHandler"]


class BaseHandler:
    def __init__(self, sub_parser, *args, **kwargs):
        pass

    def _help(self, *args):
        self.parser.print_help()
        return 0


def _save_config(config):
    path = Path(config.filename).resolve()
    path.parent.mkdir(parents=True, exist_ok=True)
    with atomic_output(path) as temporary, temporary.open("wb") as handle:
        config.write(outfile=handle)


def _display_value(value):
    return value.name if isinstance(value, Enum) else str(value)


class ConfigHandler(BaseHandler):
    def __init__(self, sub_parser, config, descriptions=None):
        self.config = config
        self.descriptions = (
            descriptions if descriptions is not None else dict.fromkeys(config.optionspec, "")
        )
        self.parser = sub_parser.add_parser("config", help="Inspect or change saved settings")
        program = self.parser.prog
        self.parser.formatter_class = argparse.RawDescriptionHelpFormatter
        self.parser.epilog = (
            f"Examples:\n  {program} show\n  {program} set poe2_data_dir /data/0.5.5.10\n"
            f"  {program} unset poe2_data_dir"
        )
        self.parser.set_defaults(func=self.show)
        config_sub = self.parser.add_subparsers()
        actions = (
            ("show", "Show current values, defaults and invalid settings", self.show),
            ("print_all", "List all known settings (same as show)", self.show),
            ("print_debug", "Print config internals for debugging", self.print_debug),
            ("get", "Read one setting", self.get),
            ("set", "Save a setting", self.set),
            ("unset", "Remove a saved setting and restore its default", self.unset),
        )
        for name, help_text, callback in actions:
            parser = config_sub.add_parser(name, help=help_text, description=help_text)
            parser.set_defaults(func=callback)
            if name in {"get", "set", "unset"}:
                parser.add_argument("variable", choices=self.descriptions, help="Setting name")
            if name == "set":
                parser.add_argument("value", help="New value")
            elif name == "get":
                parser.add_argument("--raw", action="store_true", help="Print only the value")

    def show(self, args):
        path = self.config.filename
        print(
            f"Config file: {path} {'(not created; using defaults)' if not os.path.isfile(path) else ''}".rstrip()
        )
        print()
        for key, description in self.descriptions.items():
            if key not in self.config.option:
                display = "(not set)"
            else:
                try:
                    value = self.config.get_option(key, safe=False)
                except ConfigError as exc:
                    display = f"{self.config.option[key]} ({exc})"
                else:
                    display = _display_value(value) if value != "" else "(auto)"
                    display += " [default]" if key in self.config.option.defaults else " [saved]"
            print(f"  {key:<14} {display}  — {description}".rstrip())
        print(
            f"\nChange with `{self.parser.prog} set KEY VALUE`; reset with `{self.parser.prog} unset KEY`."
        )
        return 0

    def print_debug(self, args):
        print(str(self.config))
        return 0

    def get(self, args):
        value = _display_value(self.config.get_option(args.variable, safe=False))
        print(value if args.raw else f"{args.variable} = {value}")
        return 0

    def set(self, args):
        try:
            self.config.set_option(args.variable, args.value)
        except ValidateError as exc:
            raise ConfigError(f"Invalid {args.variable}: {exc}") from exc
        _save_config(self.config)
        print(f"Saved {args.variable} = {_display_value(self.config.option[args.variable])}")
        if self.config.needs_setup(args.variable) and not self.config.is_setup(args.variable):
            print("Legacy PoE 1 wiki workspace: run pypoe setup perform before using it.")
        return 0

    def unset(self, args):
        key = args.variable
        if key not in self.config.option or key in self.config.option.defaults:
            print(f"{key} is not saved; nothing to unset.")
            return 0
        self.config.unset_option(key)
        _save_config(self.config)
        print(f"Removed saved value for {key}.")
        return 0


class SetupHandler(BaseHandler):
    def __init__(self, sub_parser, config):
        self.config = config
        self.parser = sub_parser.add_parser("setup", help="Prepare the legacy PoE 1 wiki workspace")
        self.parser.set_defaults(func=self._help, needs_config=False)
        setup_sub = self.parser.add_subparsers()
        setup_sub.add_parser("perform", help="Prepare the configured temp_dir").set_defaults(
            func=self.setup, needs_config=True
        )

    def setup(self, args):
        changed = False
        for key in self.config.setupspec:
            section = self.config.setup[key]
            if section["performed"] is True:
                continue
            console(f"Setting up {key}...")
            for func in section.functions:
                func(args)
            section["performed"] = True
            changed = True
        if changed:
            _save_config(self.config)
        print("Legacy workspace setup complete.")
        return 0
