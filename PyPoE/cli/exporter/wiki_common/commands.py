"""Register wiki commands only when argparse enters the selected game."""

import argparse
from importlib import import_module
from pkgutil import iter_modules

from PyPoE.cli.handler import BaseHandler


class CommandParser(argparse.ArgumentParser):
    """An argparse subparser that can defer registration of its child commands."""

    populate = None

    def _ensure_commands(self):
        if self.populate is not None:
            self.populate()
            self.populate = None

    def parse_known_args(self, args=None, namespace=None):
        self._ensure_commands()
        return super().parse_known_args(args, namespace)

    def format_help(self):
        self._ensure_commands()
        return super().format_help()


def discover_handlers(package, base):
    """Find concrete handlers defined by a game, in deterministic module order."""
    handlers = []
    for module_info in iter_modules(package.__path__):
        if module_info.name.startswith("_") or module_info.ispkg:
            continue
        module = import_module(f"{package.__name__}.{module_info.name}")
        for name in sorted(vars(module)):
            if name.startswith("_") or not name.endswith("Handler"):
                continue
            handler = getattr(module, name)
            if (
                isinstance(handler, type)
                and handler.__module__ == module.__name__
                and issubclass(handler, base)
                and handler not in handlers
            ):
                handlers.append(handler)
    return handlers


class WikiCommand(BaseHandler):
    """A game-specific command group, including administrative commands."""

    def __init__(self, sub_parser):
        self.parser = sub_parser.add_parser(self.target.command, help=self.target.description)
        self.parser.set_defaults(func=self._help)
        if isinstance(self.parser, CommandParser):
            self.parser.populate = self._register_commands
        else:
            self._register_commands()

    def _register_commands(self):
        package = f"PyPoE.cli.exporter.{self.target.command}"
        parsers = import_module(f"{package}.parsers")
        admin = import_module(f"{package}.admin")
        commands = self.parser.add_subparsers()
        for handler in (*parsers.WIKI_HANDLERS, *admin.ADMIN_HANDLERS):
            handler(commands)
