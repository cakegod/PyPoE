"""Console handlers for local settings."""

from __future__ import annotations

import argparse
import os
from enum import Enum
from pathlib import Path

from validate import ValidateError

from PyPoE.cli.configuration import ConfigError, ConfigHelper, ConfigKey
from PyPoE.support.atomic import atomic_output
from PyPoE.support.exit_codes import ExitCode

__all__ = ["BaseHandler", "ConfigHandler"]


class BaseHandler:
    """Common state of a command group registered on the main parser."""

    parser: argparse.ArgumentParser

    def __init__(
        self,
        sub_parser: argparse._SubParsersAction[argparse.ArgumentParser],
        *args: object,
        **kwargs: object,
    ) -> None:
        pass

    def _help(self, args: argparse.Namespace) -> ExitCode:
        self.parser.print_help()
        return ExitCode.SUCCESS


def _config_filename(config: ConfigHelper) -> str:
    filename = config.filename
    if filename is None:
        raise ConfigError("Config has no file name; pass --config PATH")
    return filename


def _save_config(config: ConfigHelper) -> None:
    path = Path(_config_filename(config)).resolve()
    path.parent.mkdir(parents=True, exist_ok=True)
    with atomic_output(path) as temporary, temporary.open("wb") as handle:
        config.write(outfile=handle)


def _display_value(value: object) -> str:
    return value.name if isinstance(value, Enum) else str(value)


class ConfigHandler(BaseHandler):
    def __init__(
        self,
        sub_parser: argparse._SubParsersAction[argparse.ArgumentParser],
        config: ConfigHelper,
        descriptions: dict[ConfigKey, str] | None = None,
    ) -> None:
        self.config: ConfigHelper = config
        self.descriptions: dict[ConfigKey, str] = (
            descriptions if descriptions is not None else dict.fromkeys(config.optionspec, "")
        )
        self.parser = sub_parser.add_parser("settings", help="Inspect or change saved settings")
        program = self.parser.prog
        self.parser.formatter_class = argparse.RawDescriptionHelpFormatter
        self.parser.epilog = (
            f"Examples:\n  {program}\n  {program} set poe2_data_dir /data/1.0.0.1\n"
            f"  {program} unset poe2_data_dir"
        )
        self.parser.set_defaults(func=self.show, needs_config=True)
        config_sub = self.parser.add_subparsers(title="commands", metavar="COMMAND")
        actions = (
            ("get", "Print just the value of one setting", self.get),
            ("set", "Save a setting", self.set),
            ("unset", "Remove a saved setting and restore its default", self.unset),
        )
        for name, help_text, callback in actions:
            parser = config_sub.add_parser(name, help=help_text, description=help_text)
            parser.set_defaults(func=callback)
            example = {"get": "language", "set": "language French", "unset": "language"}[name]
            parser.epilog = f"Example:\n  {parser.prog} {example}"
            parser.add_argument(
                "variable",
                metavar="KEY",
                choices=self.descriptions,
                help="Setting name: " + ", ".join(self.descriptions),
            )
            if name == "set":
                parser.add_argument("value", metavar="VALUE", help="New value")

    def show(self, args: argparse.Namespace) -> ExitCode:
        path = _config_filename(self.config)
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
        return ExitCode.SUCCESS

    def get(self, args: argparse.Namespace) -> ExitCode:
        key = ConfigKey(args.variable)
        value = _display_value(self.config.get_option(key, safe=False))
        print(value)
        return ExitCode.SUCCESS

    def set(self, args: argparse.Namespace) -> ExitCode:
        key = ConfigKey(args.variable)
        try:
            self.config.set_option(key, args.value)
        except ValidateError as exc:
            raise ConfigError(f"Invalid {key}: {exc}") from exc
        _save_config(self.config)
        print(f"Saved {key} = {_display_value(self.config.option[key])}")
        return ExitCode.SUCCESS

    def unset(self, args: argparse.Namespace) -> ExitCode:
        key = ConfigKey(args.variable)
        if key not in self.config.option or key in self.config.option.defaults:
            print(f"{key} is not saved; nothing to unset.")
            return ExitCode.SUCCESS
        self.config.unset_option(key)
        _save_config(self.config)
        print(f"Removed saved value for {key}.")
        return ExitCode.SUCCESS
