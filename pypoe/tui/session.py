"""Game sources, appearance preferences and verified Wiki session ownership."""

from __future__ import annotations

import os
from contextlib import contextmanager
from dataclasses import dataclass, field, replace
from pathlib import Path
from threading import Lock
from typing import TYPE_CHECKING, Literal, final

from pypoe.export.resources import RESOURCES
from pypoe.game.source.builds import (
    DEFAULT_BUILDS,
    DEFAULT_CACHE_POE1,
    DEFAULT_CACHE_POE2,
    PatchVersion,
)
from pypoe.game.source.discovery import cached_roots, resolve_data_root
from pypoe.game.source.manifest import client_build
from pypoe.support.settings import (
    DEFAULT_LABELS,
    LANGUAGES,
    PREFERENCE_KEYS,
    SETTING_LABELS,
    SETTINGS,
    Settings,
    validate,
)
from pypoe.wiki import contract
from pypoe.wiki.api import WikiAPI, WikiRefusalError, read_stop
from pypoe.wiki.request_api import send_request
from pypoe.wiki.sites import SITES, Site

if TYPE_CHECKING:
    from collections.abc import Generator, Mapping


_POE2 = 2


def _set_setting(profile: Settings, key: str, value: str) -> None:
    """Set one validated preference and confirm the profile stored it.

    Raises:
        RuntimeError: The profile stored a value different from the normalized one.
    """
    normalized = profile.set(key, value)
    if profile.option.get(key) != normalized:
        raise RuntimeError(f"Profile did not store the normalized value for {key}.")


_EXPIRED = {"assertuserfailed", "assertnameduserfailed", "notloggedin"}
ICON_STYLES = {"nerd": "Nerd Font", "unicode": "Unicode", "minimal": "Minimal"}


@final
@dataclass(frozen=True)
class Source:
    game: int = 2
    root: Path | None = None
    build: str | None = None
    language: str = "English"
    selected: Path | None = None

    @property
    def site(self) -> Site:
        return SITES[self.game]

    @property
    def build_label(self) -> str:
        value = (self.build or "Unknown build") if bool(self.root) else "No local data"
        return f"PoE {self.game} · {value}"

    @property
    def summary(self) -> str:
        return f"{self.build_label} · {self.language}"

    @property
    def label(self) -> str:
        return f"{self.summary} · {self.root}" if self.root else self.summary

    def directory(self) -> Path:
        if not bool(self.root):
            raise ValueError("Choose a game folder or cached build in Game data.")
        if (self.selected or self.root).resolve() != self.root or not self.root.is_dir():
            raise ValueError("The game folder changed. Select it again in Game data.")
        return self.root

    def find(self, kind: str) -> tuple[str, ...]:
        if kind == "unique":
            return contract.unique_find("").argv
        if kind == "table":
            return contract.table_find(
                "", game=self.game, patch=self.build if self.game == _POE2 else None
            ).argv
        return self._request(kind, "find", "").argv

    def _request(
        self,
        kind: str,
        action: Literal["find", "inspect", "export"],
        name: str,
        output: Path | None = None,
    ) -> contract.LocalRequest:
        if self.game != _POE2 or kind not in {"item", "gem"}:
            raise ValueError("Choose a PoE 2 base item or gem.")
        if kind == "gem" and action != "find" and not bool(self.build):
            raise ValueError(
                "Gem details need a known build. Use Game data to select a build or identify this folder."
            )
        by_id = name.startswith("Metadata/")
        resource: Literal["item", "gem"] = "gem" if kind == "gem" else "item"
        return contract.local_request(
            resource,
            action,
            None if by_id else name,
            self.directory(),
            self.language,
            self.build,
            metadata_id=name if by_id else None,
            output=output,
        )

    def gem_report(self, name: str) -> contract.LocalRequest:
        return self._request("gem", "inspect", name)

    def export(self, kind: str, name: str, output: Path | None = None) -> tuple[str, ...]:
        if kind == "unique":
            return contract.unique_export(name, output=output).argv
        if kind == "table":
            return contract.table_export(
                name,
                game=self.game,
                data_dir=self.directory(),
                language=self.language,
                patch=self.build if self.game == _POE2 else None,
                compact=True,
                output=output,
            ).argv
        return self._request(kind, "export", name, output).argv


@dataclass(slots=True, eq=False)
@final
class ReaderLogin:
    """One verified identity and its connection pool for the lifetime of the login."""

    user: str
    password: str = field(repr=False)
    title_limit: int
    rights: frozenset[str] = frozenset()
    api: WikiAPI | None = field(default=None, repr=False)
    game: int = 2
    _lock: Lock = field(default_factory=Lock, init=False, repr=False)
    closed: bool = field(default=False, init=False)

    @classmethod
    def connect(cls, user: str, password: str, game: int = 2) -> ReaderLogin:
        api = WikiAPI(game)
        if api.site != SITES[game]:
            api.session.close()
            raise ValueError("This connection belongs to another wiki.")
        try:
            rights = api.login_reader(user, password)
            return cls(user, password, api.title_limit, rights, api, game)
        except BaseException:
            api.session.close()
            raise

    def close(self) -> None:
        # A cancelled child may still have one HTTP call finishing in a thread.
        self.closed = True
        if self._lock.acquire(blocking=False):
            try:
                self._dispose()
            finally:
                self._lock.release()

    def _dispose(self) -> None:
        if self.api is not None:
            self.api.session.close()
            self.api = None
        self.password = ""

    @contextmanager
    def asset_session(self) -> Generator[WikiAPI]:
        """Hold the verified connection for a batch, including multipart uploads.

        Yields:
            The verified Wiki API connection.

        Raises:
            ValueError: Raised for invalid or unsupported input.
            WikiRefusalError: Raised for invalid or unsupported input.
        """
        try:
            with self._lock:
                if self.closed or not bool(self.api) or not bool(self.api.reader_name):
                    raise ValueError(
                        "Wiki session ended. Sign in again in Settings → Wiki account."
                    )
                try:
                    yield self.api
                except WikiRefusalError as exc:
                    if exc.code in _EXPIRED:
                        self.closed = True
                    raise
        finally:
            if self.closed:
                self.close()

    def request(
        self, method: str, values: Mapping[str, object], *, publishing: bool
    ) -> dict[str, object]:
        """Serialize use of requests.Session. Never replay a publication request.

        Returns:
            The computed value.

        Raises:
            TypeError: Raised for invalid or unsupported input.
            ValueError: Raised for invalid or unsupported input.
        """
        params: dict[str, str | int] = {}
        for key, value in values.items():
            if isinstance(value, str) or type(value) is int:
                params[key] = value
            else:
                msg = f"Unsupported Wiki parameter {key!r}."
                raise TypeError(msg)
        try:
            with self._lock:
                api = self.api
                if self.closed or api is None or not bool(api.reader_name):
                    msg = "Wiki session ended. Sign in again in Settings → Wiki account."
                    raise ValueError(msg)
                return self._send_request(api, method, params, publishing=publishing)
        finally:
            if self.closed:
                self.close()

    def _send_request(
        self,
        api: WikiAPI,
        method: str,
        params: dict[str, str | int],
        *,
        publishing: bool,
    ) -> dict[str, object]:
        try:
            return send_request(api, method, **params)
        except WikiRefusalError as exc:
            if exc.code not in _EXPIRED:
                raise
            if publishing or method != "GET" or self.closed:
                self.closed = True
                raise
        if (stop := read_stop.get()) is not None and stop.is_set():
            msg = "Wiki read stopped."
            raise ValueError(msg)
        self._renew(api)
        try:
            return send_request(api, method, **params)
        except WikiRefusalError as exc:
            if exc.code in _EXPIRED:
                self.closed = True
            raise

    def _renew(self, api: WikiAPI) -> None:
        name = api.reader_name
        try:
            api.session.cookies.clear()
            rights = api.login_reader(self.user, self.password)
        except KeyError, ValueError, OSError:
            self.closed = True
            raise ValueError(
                "Wiki session expired. Sign in again in Settings → Wiki account."
            ) from None
        if self.closed or name != api.reader_name or rights != self.rights:
            self.closed = True
            raise ValueError("Wiki session expired. Sign in again in Settings → Wiki account.")


@dataclass(frozen=True, slots=True)
@final
class PublisherLogin:
    reader: ReaderLogin = field(repr=False)

    @property
    def user(self) -> str:
        return self.reader.user

    @classmethod
    def resolve(
        cls, reader: ReaderLogin | None, *, create: bool, upload: bool = False
    ) -> PublisherLogin:
        if reader is None or reader.closed:
            raise ValueError("Not signed in. Open Settings → Wiki account.")
        if "edit" not in reader.rights:
            raise ValueError(f"{reader.user} cannot edit. Check Settings → Wiki account.")
        if create and "createpage" not in reader.rights:
            raise ValueError(f"{reader.user} cannot create pages. Check Settings → Wiki account.")
        if upload and "upload" not in reader.rights:
            raise ValueError("Account lacks upload rights. Check Settings → Wiki account.")
        return cls(reader)


@final
class Session:
    theme: str
    icons: str

    def __init__(self, path: Path | None = None, *, offline: bool = False) -> None:
        self.path = path
        self.offline = offline
        self.artwork_download = False
        self._copies: dict[int, Path | None] = {}
        self._default_wiki_cache = Path("wiki-copies/revisions.sqlite").absolute()
        self._wiki_cache: Path | None = None
        self._readers: dict[int, ReaderLogin] = {}
        self.reports = Path("releases").absolute()
        self.source = Source()
        self.source_warning = ""
        self.setting_warnings: dict[str, str] = {}
        self.repair_settings: set[str] = set()
        self.names: dict[tuple[Source, str], list[str]] = {}
        self.recent: list[str] = []
        self.theme = "wraeclast"
        self.icons = "nerd"
        self._saved = self.preferences()
        self.aliases: dict[str, str] = {}
        self.positions: dict[tuple[Source, str], tuple[str, int]] = {}

    @property
    def wiki_cache(self) -> Path:
        if self._wiki_cache is not None:
            return self._wiki_cache
        return (
            self.source.site.state(self._default_wiki_cache.parent) / self._default_wiki_cache.name
        )

    @wiki_cache.setter
    def wiki_cache(self, path: Path) -> None:
        self._wiki_cache = path

    @property
    def copies_root(self) -> Path:
        return self.wiki_cache.parent

    @property
    def wiki_copy(self) -> Path | None:
        return self._copies.get(self.source.game)

    @wiki_copy.setter
    def wiki_copy(self, path: Path | None) -> None:
        self._copies[self.source.game] = path

    @property
    def reader(self) -> ReaderLogin | None:
        reader = self._readers.get(self.source.game)
        return reader if (bool(reader) and not reader.closed) else None

    @reader.setter
    def reader(self, value: ReaderLogin | None) -> None:
        game = self.source.game
        if bool(value) and game != value.game:
            raise ValueError("Choose the account for the selected wiki.")
        previous = self._readers.pop(game, None)
        if bool(previous) and previous is not value:
            previous.close()
        if bool(value):
            self._readers[game] = value

    def close_readers(self) -> None:
        for reader in self._readers.values():
            reader.close()
        self._readers.clear()

    @property
    def language_warning(self) -> str:
        return self.setting_warnings.get("language", "")

    @language_warning.setter
    def language_warning(self, value: str) -> None:
        if bool(value):
            self.setting_warnings["language"] = value
        elif "language" in self.setting_warnings:
            del self.setting_warnings["language"]

    @property
    def settings_repair_warning(self) -> str:
        keys = [key for key in PREFERENCE_KEYS if key in self.repair_settings]
        if not bool(keys):
            return ""
        labels = ", ".join(SETTING_LABELS[key] for key in keys)
        return (
            f"Saved preferences need repair: {labels}. Save changes to use the values shown here."
        )

    @property
    def warning(self) -> str:
        others = [
            SETTING_LABELS[key]
            for key in PREFERENCE_KEYS
            if key != "language" and key in self.repair_settings
        ]
        repair = (
            f"Saved preferences need repair: {', '.join(others)}. Save changes in Settings."
            if bool(others)
            else ""
        )
        return "\n".join(filter(None, (self.language_warning, repair, self.source_warning)))

    def preferences(self) -> dict[str, object]:
        source = self.source
        return {
            "game": source.game,
            "folder": source.root,
            "build": source.build,
            "recent": tuple(self.recent),
            **self.settings(),
        }

    def settings(self) -> dict[str, str]:
        """Only these preferences participate in Settings → Save changes.

        Returns:
            The computed value.
        """
        return {
            "language": self.source.language,
            "theme": self.theme,
            "icons": self.icons,
            "artwork_bundles": "download" if self.artwork_download else "local",
        }

    def _load_preference(self, config: Settings, key: str) -> str:
        try:
            return validate(key, config.option.get(key, SETTINGS[key].default))
        except ValueError:
            label = {
                "language": "language",
                "theme": "high-contrast setting",
                "icons": "icons setting",
                "artwork_bundles": "game-bundles setting",
            }[key]
            self.setting_warnings[key] = (
                f"Invalid saved {label}. Using {DEFAULT_LABELS[key]}. "
                "Save changes in Settings to repair."
            )
            self.repair_settings.add(key)
            return SETTINGS[key].default

    def _resolve_language(self, config: Settings, game: int, language: str) -> str:
        from pypoe.table_export.plan import table_language

        try:
            actual = table_language(self.source.directory(), game, language)
        except ValueError:
            return self._load_preference(config, "language")
        if "language" in self.setting_warnings:
            del self.setting_warnings["language"]
        self.repair_settings.discard("language")
        return actual

    def changed_preferences(self) -> list[str]:
        return [k for k, value in self.preferences().items() if value != self._saved[k]]

    @property
    def cache(self) -> Path:
        return (DEFAULT_CACHE_POE2 if self.source.game == _POE2 else DEFAULT_CACHE_POE1).absolute()

    @property
    def default(self) -> str:
        return DEFAULT_BUILDS[self.source.game].value

    def select(self, path: str, build: str | None = None) -> None:
        if (
            not bool(path.strip())
            or not contract.is_local_literal(path)
            or path.replace("\\", "/").startswith("//")
        ):
            raise ValueError("Choose a local folder.")
        game = self.source.game
        selected = resolve_data_root(poe2=game == _POE2, data_dir=path)
        root = selected.resolve()
        detected = client_build(root)
        if bool(build):
            if bool(detected) and detected.value != build:
                raise ValueError(f"This folder identifies build {detected.value}, not {build}.")
            detected = PatchVersion(build)
        self.source = Source(
            game, root, detected.value if bool(detected) else None, self.source.language, selected
        )
        self.source_warning = ""

    def _load_preferences(
        self, config: Settings, language: str | None
    ) -> tuple[str | None, str | None]:
        pending_language: str | None = None
        self.setting_warnings = {}
        self.repair_settings = set()
        self.theme = self._load_preference(config, "theme")
        self.icons = self._load_preference(config, "icons")
        self.artwork_download = self._load_preference(config, "artwork_bundles") == "download"
        raw_recent = config.option.get("recent", "")
        recent_tokens = raw_recent.split() if isinstance(raw_recent, str) else []
        self.recent = (
            self.recent or [key for key in recent_tokens if key in RESOURCES or key == "all"][:3]
        )
        if language is None:
            raw_language = config.option.get("language", SETTINGS["language"].default)
            try:
                language = validate("language", raw_language)
            except ValueError:
                pending_language = (
                    raw_language.strip()
                    if bool(isinstance(raw_language, str) and raw_language.strip())
                    else SETTINGS["language"].default
                )
                language = SETTINGS["language"].default
        else:
            if "language" in self.setting_warnings:
                del self.setting_warnings["language"]
            self.repair_settings.discard("language")
        return language, pending_language

    @staticmethod
    def _configured_game(config: Settings) -> int:
        try:
            return int(validate("game", config.option.get("game", "2")))
        except ValueError:
            return 2

    def _apply_folder_location(
        self, config: Settings, game: int, folder: str, pending_language: str | None
    ) -> None:
        from pypoe.table_export.plan import table_language

        warning = self.source_warning
        self.select(folder)
        self.source_warning = warning
        if pending_language is not None:
            actual = self._resolve_language(config, game, pending_language)
        else:
            actual = table_language(self.source.directory(), game, self.source.language)
        self.source = replace(self.source, language=actual)
        self._saved = self.preferences()

    def discover(
        self, game: int | None = None, *, folder: str | None = None, language: str | None = None
    ) -> None:
        """Keep the CLI's priorities. Never silently replace an explicit broken path."""
        switching = game is not None and folder is None
        pending_language: str | None = None
        config = Settings()
        self.source_warning = ""
        try:
            config.load(self.path)
        except (ValueError, RuntimeError, OSError) as exc:
            self.source_warning = str(exc)
            if folder is None:
                return
        if not switching:
            language, pending_language = self._load_preferences(config, language)
        if game is None:
            game = self._configured_game(config)
        self.source = Source(game, language=language or self.source.language)
        if folder is not None:
            # Command-line locations must never silently fall back to a saved source.
            self._apply_folder_location(config, game, folder, pending_language)
            return
        try:
            self._apply_configured_folder(config, game, pending_language)
        except (ValueError, RuntimeError, OSError) as exc:
            self.source_warning = str(exc)
            if pending_language is not None:
                self.source = replace(
                    self.source,
                    language=self._load_preference(config, "language"),
                )
        finally:
            if not switching:
                self._saved = self.preferences()

    def _apply_configured_folder(
        self, config: Settings, game: int, pending_language: str | None
    ) -> None:
        folder_key = "poe2_data_dir" if game == _POE2 else "ggpk_path"
        configured = config.option.get(folder_key, "")
        if bool(isinstance(configured, str) and configured.strip()):
            folder = configured
            raw_build = config.option.get(f"build{game}", "")
            build = (
                str(raw_build) if bool(isinstance(raw_build, str) and raw_build.strip()) else None
            )
        else:
            folder = None
            build = None
        if bool((game != _POE2 or not bool(os.getenv("PYPOE2_DATA_DIR"))) and folder):
            self.select(str(folder), build)
            if pending_language is not None:
                self.source = replace(
                    self.source,
                    language=self._resolve_language(config, game, pending_language),
                )
            return
        try:
            root = resolve_data_root(poe2=game == _POE2, settings=config)
        except FileNotFoundError:
            if bool(game == _POE2 and os.getenv("PYPOE2_DATA_DIR")):
                raise
            roots = cached_roots(poe2=game == _POE2)
            root = next(
                (
                    p
                    for p in roots
                    if (p / "Bundles2/_.index.bin").is_file() or (p / "Data/Balance").is_dir()
                ),
                None,
            )
            if not bool(root):
                self.source_warning = (
                    "No game data found. Open Game data to add a folder or download a build."
                )
                if pending_language is not None:
                    self.source = replace(
                        self.source,
                        language=self._load_preference(config, "language"),
                    )
                return
        self.select(str(root))
        if pending_language is not None:
            self.source = replace(
                self.source,
                language=self._resolve_language(config, game, pending_language),
            )

    @property
    def artwork_bundle_label(self) -> str:
        return "Download missing bundles" if self.artwork_download else "Local bundles only"

    @property
    def artwork_action(self) -> str:
        return f"Check artwork online · {self.artwork_bundle_label}"

    def persist(self, *, only: set[str] | None = None) -> None:
        """Save the complete profile or just the named Settings fields."""
        profile = Settings()
        profile.load(self.path)
        source = self.source
        if only is None:
            _set_setting(profile, "game", str(source.game))
            _set_setting(profile, "recent", " ".join(self.recent))
            folder_key = "poe2_data_dir" if source.game == _POE2 else "ggpk_path"
            _set_setting(profile, folder_key, str(source.directory()) if bool(source.root) else "")
            _set_setting(profile, f"build{source.game}", source.build or "")
        settings = self.settings()
        edited = settings if only is None else {key: settings[key] for key in only}
        for key, value in edited.items():
            if key == "language" and value not in LANGUAGES:
                from pypoe.table_export.plan import table_language

                if source.root is None:
                    _set_setting(profile, key, value)
                else:
                    actual = table_language(source.directory(), source.game, value)
                    if actual in LANGUAGES:
                        _set_setting(profile, key, actual)
                    else:
                        profile.option[key] = actual
                continue
            _set_setting(profile, key, value)
        profile.save()
        for key in edited:
            if key in self.setting_warnings:
                del self.setting_warnings[key]
            self.repair_settings.discard(key)
        self._saved.update(self.preferences() if only is None else edited)
