"""Canonical preference schema, migration, load and atomic save."""

from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING, NamedTuple

from configobj import ConfigObj, ConfigObjError, Section

from PyPoE import get_app_dir
from PyPoE.support.atomic import atomic_output
from PyPoE.support.distributor import DISTRIBUTOR

if TYPE_CHECKING:
    from enum import IntEnum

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
    "Japanese",
)

# Preferences shown and edited together in the TUI Settings screen.
PREFERENCE_KEYS = ("language", "theme", "icons", "artwork_bundles")
SETTING_LABELS = {
    "language": "Language",
    "theme": "High contrast",
    "icons": "Icons",
    "artwork_bundles": "Game bundles",
}
DEFAULT_LABELS = {
    "language": "English",
    "theme": "Off",
    "icons": "Nerd Font",
    "artwork_bundles": "Local bundles only",
}


class InvalidSettingError(ValueError, TypeError):
    """A settings value has the wrong shape for its configured type."""


class Setting(NamedTuple):
    description: str
    default: str = ""
    choices: tuple[str, ...] = ()
    kind: str = "path"


SETTINGS = {
    "language": Setting("Language for game data", "English", LANGUAGES, "choice"),
    "poe2_data_dir": Setting("PoE 2 game or downloaded build folder"),
    "ggpk_path": Setting("PoE 1 game folder"),
    "distributor": Setting(
        "Where to look for an installed PoE 1 client",
        DISTRIBUTOR.DEFAULT.name,
        tuple(d.name for d in DISTRIBUTOR),
        "choice",
    ),
    "theme": Setting(
        "TUI color theme",
        "wraeclast",
        ("wraeclast", "contrast"),
        "choice",
    ),
    "icons": Setting(
        "TUI icon set",
        "nerd",
        ("nerd", "unicode", "minimal"),
        "choice",
    ),
    "artwork_bundles": Setting(
        "TUI artwork bundle downloads",
        "local",
        ("local", "download"),
        "choice",
    ),
    "game": Setting("Last selected game", "2", ("1", "2"), "choice"),
    "recent": Setting("Recent TUI resources", kind="text"),
    "build1": Setting("Saved PoE 1 build", kind="text"),
    "build2": Setting("Saved PoE 2 build", kind="text"),
}

# Earlier TUI releases stored a subset of these keys in [Terminal].
_LEGACY_KEYS = {
    "language": "language",
    "theme": "theme",
    "icons": "icons",
    "artwork_bundles": "artwork_bundles",
    "game": "game",
    "recent": "recent",
}


def default_path() -> Path:
    return Path(get_app_dir()) / "exporter.conf"


def _enum_name(enum: type[IntEnum], value: str) -> str:
    # Earlier releases saved numeric values or qualified names such as DISTRIBUTOR.STEAM.
    try:
        return (
            enum(int(value)).name
            if value.isdecimal()
            else enum[value.upper().removeprefix(enum.__name__ + ".")].name
        )
    except (ValueError, KeyError):
        return value


def validate(key: str, raw: object) -> str:
    if not isinstance(raw, str):
        msg = f"Expected a single value for {key}."
        raise InvalidSettingError(msg)
    value = raw.strip()
    setting = SETTINGS[key]
    if setting.kind == "text":
        return value
    if setting.kind == "path":
        if not value:
            return ""
        folder = Path(value).expanduser().absolute()
        if not folder.is_dir():
            msg = f"Folder not found for {key}: {folder}"
            raise ValueError(msg)
        return str(folder)
    if key == "distributor":
        value = _enum_name(DISTRIBUTOR, value)
    for name in setting.choices:
        if name.casefold() == value.casefold():
            return name
    msg = f"Invalid {key} {raw!r}. Choose from {', '.join(setting.choices)}."
    raise ValueError(msg)


def _nonempty(raw: object) -> bool:
    return isinstance(raw, str) and bool(raw.strip())


def _migrate_legacy(document: ConfigObj) -> None:
    """Move recognized [Terminal] preferences into the canonical [Config] section.

    Raises:
        ValueError: Raised when the operation cannot complete.
    """
    if "Terminal" not in document:
        return
    legacy = document["Terminal"]
    if type(legacy) is not Section:
        msg = "Write [Terminal] on its own line."
        raise ValueError(msg)
    config = document["Config"]
    if type(config) is not Section:
        msg = "Write [Config] on its own line."
        raise ValueError(msg)

    for game, path_key in ((1, "ggpk_path"), (2, "poe2_data_dir")):
        _migrate_folder(legacy, config, game, path_key)

    for legacy_key, canonical_key in _LEGACY_KEYS.items():
        raw = legacy.pop(legacy_key, None)
        if _nonempty(raw) and not _nonempty(config.get(canonical_key)):
            config[canonical_key] = raw

    if not legacy:
        del document["Terminal"]


def _migrate_folder(legacy: Section, config: Section, game: int, path_key: str) -> None:
    folder_key = f"folder{game}"
    build_key = f"build{game}"
    legacy_folder = legacy.pop(folder_key, None)
    if _nonempty(legacy_folder) and not _nonempty(config.get(path_key)):
        config[path_key] = legacy_folder
    legacy_build = legacy.pop(build_key, None)
    if not _nonempty(config.get(build_key)) and _nonempty(legacy_build):
        # Keep a build only when it belonged to the folder that is now canonical.
        canonical_folder = config.get(path_key)
        if (
            _nonempty(legacy_folder)
            and _nonempty(canonical_folder)
            and str(canonical_folder).strip() == str(legacy_folder).strip()
        ):
            config[build_key] = legacy_build


def _read_document(filename: Path) -> ConfigObj:
    if filename.exists() and not filename.is_file():
        msg = "Choose a settings file instead of a folder."
        raise ValueError(msg)
    document = ConfigObj(str(filename), encoding="utf-8", interpolation=False, raise_errors=True)
    config = document.setdefault("Config", {})
    if not isinstance(config, Section):
        msg = "Write [Config] on its own line."
        raise InvalidSettingError(msg)
    _migrate_legacy(document)
    return document


class Settings:
    document: ConfigObj

    def __init__(self) -> None:
        self.filename: Path | None = None
        self.document = ConfigObj()

    @property
    def option(self) -> Section:
        config = self.document.setdefault("Config", {})
        if not isinstance(config, Section):
            msg = "Write [Config] on its own line."
            raise InvalidSettingError(msg)
        return config

    def load(self, path: Path | None = None) -> None:
        filename = path.expanduser().absolute() if path else default_path()
        try:
            document = _read_document(filename)
        except (OSError, ValueError, ConfigObjError) as exc:
            msg = f"Could not read config {filename}: {exc}\nUse --config PATH to select another file."
            raise ValueError(msg) from exc
        self.filename, self.document = filename, document

    def get(self, key: str) -> str:
        # Validate only the requested setting. An unused, stale game path is harmless.
        return validate(key, self.option.get(key, SETTINGS[key].default))

    def set(self, key: str, value: str) -> str:
        normalized = validate(key, value)
        if key in {"poe2_data_dir", "ggpk_path"}:
            previous = self.option.get(key)
            same = False
            if isinstance(previous, str) and normalized:
                try:
                    same = validate(key, previous) == normalized
                except ValueError:
                    same = False
            self.option[key] = normalized
            if not same:
                stale = "build2" if key == "poe2_data_dir" else "build1"
                if stale in self.option:
                    del self.option[stale]
        else:
            self.option[key] = normalized
        return normalized

    def unset(self, key: str) -> None:
        if key in self.option:
            del self.option[key]
        if key == "poe2_data_dir" and "build2" in self.option:
            del self.option["build2"]
        elif key == "ggpk_path" and "build1" in self.option:
            del self.option["build1"]

    def save(self) -> None:
        if self.filename is None:
            msg = "Choose a settings file with --config PATH."
            raise ValueError(msg)
        path = self.filename.resolve()
        path.parent.mkdir(parents=True, exist_ok=True)
        with atomic_output(path) as temporary, temporary.open("wb") as handle:
            self.document.write(outfile=handle)


config = Settings()
