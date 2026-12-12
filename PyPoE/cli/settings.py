"""Load preferences on demand and preserve unrelated sections and comments."""

from __future__ import annotations

import argparse
from enum import IntEnum
from pathlib import Path
from typing import NamedTuple

from configobj import ConfigObj, ConfigObjError, Section

from PyPoE import _get_app_dir
from PyPoE.game.constants import DISTRIBUTOR, VERSION
from PyPoE.support.atomic import atomic_output

LANGUAGES = (
    "English",
    "French",
    "German",
    "Portuguese",
    "Russian",
    "Spanish",
    "Thai",
    "Simplified Chinese",
    "Traditional Chinese",
    "Korean",
)


class Setting(NamedTuple):
    description: str
    default: str = ""
    choices: tuple[str, ...] = ()


SETTINGS = {
    "language": Setting("Language for game data", "English", LANGUAGES),
    "poe2_data_dir": Setting("PoE 2 game or downloaded build folder"),
    "ggpk_path": Setting("PoE 1 game folder"),
    "version": Setting(
        "Default PoE 1 table schema",
        VERSION.GENERATED.name,
        ("STABLE", "GENERATED", "ALPHA", "BETA", "POE2"),
    ),
    "distributor": Setting(
        "Where to look for an installed PoE 1 client",
        DISTRIBUTOR.DEFAULT.name,
        tuple(d.name for d in DISTRIBUTOR),
    ),
}


def default_path() -> Path:
    return Path(_get_app_dir()) / "exporter.conf"


def _enum_name(enum: type[IntEnum], value: str) -> str:
    # Earlier releases saved numeric values or qualified names such as VERSION.STABLE.
    try:
        return (
            enum(int(value)).name
            if value.isdecimal()
            else enum[value.upper().removeprefix(enum.__name__ + ".")].name
        )
    except (ValueError, KeyError):
        return value


def _validate(key: str, raw: object) -> str:
    if not isinstance(raw, str):
        raise ValueError(f"Expected a single value for {key}.")
    value = raw.strip()
    choices = SETTINGS[key].choices
    if not choices:
        if not value:
            return ""
        folder = Path(value).expanduser().absolute()
        if not folder.is_dir():
            raise ValueError(f"Folder not found for {key}: {folder}")
        return str(folder)
    if key == "distributor":
        value = _enum_name(DISTRIBUTOR, value)
    elif key == "version":
        value = _enum_name(VERSION, value)
    for name in choices:
        if name.casefold() == value.casefold():
            return name
    raise ValueError(f"Invalid {key} {raw!r}. Choose from {', '.join(choices)}.")


class Settings:
    def __init__(self) -> None:
        self.filename: Path | None = None
        self.document = ConfigObj()

    @property
    def option(self) -> Section:
        return self.document.setdefault("Config", {})

    def load(self, path: Path | None = None) -> None:
        filename = path.expanduser().absolute() if path else default_path()
        try:
            if filename.exists() and not filename.is_file():
                raise ValueError("Choose a settings file instead of a folder.")
            document = ConfigObj(
                str(filename), encoding="utf-8", interpolation=False, raise_errors=True
            )
            if not isinstance(document.setdefault("Config", {}), Section):
                raise ValueError("Write [Config] on its own line.")
        except (OSError, ValueError, ConfigObjError) as exc:
            raise ValueError(
                f"Could not read config {filename}: {exc}\nUse --config PATH to select another file."
            ) from exc
        self.filename, self.document = filename, document

    def get(self, key: str) -> str:
        # Validate only the requested setting. An unused, stale game path is harmless.
        return _validate(key, self.option.get(key, SETTINGS[key].default))

    def save(self) -> None:
        if self.filename is None:
            raise ValueError("Choose a settings file with --config PATH.")
        path = self.filename.resolve()
        path.parent.mkdir(parents=True, exist_ok=True)
        with atomic_output(path) as temporary, temporary.open("wb") as handle:
            self.document.write(outfile=handle)


config = Settings()


def add_settings(commands: argparse._SubParsersAction) -> None:
    settings = commands.add_parser(
        "settings",
        help="View or change preferences",
        usage="pypoe settings [OPTIONS] [COMMAND ...]",
        description="Show your preferences and where they are saved. No setup is required.",
        epilog="Examples:\n  pypoe settings\n  pypoe settings set language French\n  pypoe settings unset language",
    )
    settings.set_defaults(func=_show, needs_config=True)
    actions = settings.commands()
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
            epilog=f"Example:\n  pypoe settings {name} {example}",
        )
        task.set_defaults(func=callback)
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
    for key, setting in SETTINGS.items():
        try:
            value = config.get(key) or "(auto)"
            source = "saved" if key in config.option else "default"
            print(f"  {key:<14} {value} [{source}]  — {setting.description}")
        except ValueError as exc:
            print(f"  {key:<14} {exc}\n  Reset with pypoe settings unset {key}")
    print("\nRun pypoe settings set --help for accepted values.")


def _get(args: argparse.Namespace) -> None:
    print(config.get(args.key))


def _set(args: argparse.Namespace) -> None:
    value = _validate(args.key, args.value)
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
