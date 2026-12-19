"""Readers scoped to one game, source, build and language."""

from __future__ import annotations

from contextlib import contextmanager
from contextvars import ContextVar
from functools import cached_property
from pathlib import Path
from typing import TYPE_CHECKING

from pypoe.game.formats.dat import DatFile, RelationalReader, RelationColumns, Table
from pypoe.game.formats.identity import Language
from pypoe.game.formats.it import ITFileCache
from pypoe.game.formats.ot import OTFileCache
from pypoe.game.formats.table_paths import find_table, table_is_64bit
from pypoe.game.formats.translation_quantifiers import install_data_dependant_quantifiers
from pypoe.game.formats.translations import (
    TranslationFileCache,
    TranslationQuantifier,
    use_translation_quantifiers,
)
from pypoe.game.schemas import load, load_for_poe2_patch
from pypoe.game.source.builds import PatchVersion, Sequel
from pypoe.game.source.manifest import poe2_build
from pypoe.game.storage.filesystem import FileSystem
from pypoe.support.settings import config

if TYPE_CHECKING:
    from collections.abc import Callable, Generator

    from pypoe.game.formats.idl import IDLRecord
    from pypoe.game.schemas.fields import Specification

_ACTIVE_DATA_CONTEXT: ContextVar[DataContext | None] = ContextVar("export_data", default=None)
_DATA_CONTEXT_FACTORY: ContextVar[Callable[..., DataContext] | None] = ContextVar(
    "export_data_factory", default=None
)
_POE2 = 2


def active_data() -> DataContext | None:
    return _ACTIVE_DATA_CONTEXT.get()


def get_language() -> Language:
    """Return the configured language, defaulting to English when unset.

    Returns:
        The computed value.
    """
    context = active_data()
    return context.language if context else Language(config.get("language"))


def wiki_reader(
    files: FileSystem,
    specification: Specification,
    language: Language,
    relation_columns: RelationColumns | None = None,
) -> RelationalReader:
    """Resolve only the cells used by the current export, keeping raw index keys.

    Returns:
        The computed value.
    """
    return RelationalReader(
        path_or_file_system=files,
        specification=specification,
        language=language,
        relation_columns=relation_columns,
        defer_relations=True,
        read_options={
            "use_dat_value": False,
            "auto_build_index": "lazy",
            "x64": True,
            "defer_cells": True,
        },
    )


class DataContext:
    """Game data owned by one export invocation, loaded only when needed."""

    def __init__(
        self,
        base_path: str,
        language: Language,
        patch: PatchVersion | str | None = None,
        *,
        game: int = 2,
    ) -> None:
        self.game: Sequel = Sequel(game)
        self.base_path: str = base_path
        self.language: Language = language
        self.patch: PatchVersion | None = PatchVersion(patch) if isinstance(patch, str) else patch
        self._translations: dict[tuple[str, bool], TranslationFileCache] = {}
        self.inventory_icons: dict[str, object] | None = None

    @cached_property
    def specification(self) -> Specification:
        if self.game == 1:
            return load()
        return load_for_poe2_patch(poe2_build(Path(self.base_path), self.patch))

    @cached_property
    def file_system(self) -> FileSystem:
        return FileSystem(root_path=self.base_path, sparse_lookup=True)

    @cached_property
    def rr(self) -> RelationalReader:
        return self.relational_reader()

    def table(self, name: str) -> Table:
        """Accept short or physical table names.

        Returns:
            The computed value.
        """
        return self.rr[name if "." in name else name + ".dat"]

    def relational_reader(
        self,
        *,
        relation_columns: RelationColumns | None = None,
    ) -> RelationalReader:
        return wiki_reader(self.file_system, self.specification, self.language, relation_columns)

    @cached_property
    def ui_images(self) -> dict[str, IDLRecord]:
        from pypoe.game.formats.idl import IDLFile

        icons = IDLFile()
        icons.read(file_path_or_raw=self.file_system.get_file("Art/UIImages1.txt"))
        return icons.as_dict()

    @cached_property
    def quantifiers(self) -> dict[str, TranslationQuantifier]:
        overrides: dict[str, TranslationQuantifier] = {}
        with use_translation_quantifiers(overrides):
            install_data_dependant_quantifiers(self.rr)
        return overrides

    def translation_cache(
        self, *, language: str | None = None, merge_with_custom_file: bool = False
    ) -> TranslationFileCache:
        language = language or self.language
        key = (language, merge_with_custom_file)
        if key not in self._translations:
            self._translations[key] = TranslationFileCache(
                path_or_file_system=self.file_system,
                sequel=self.game,
                language=language,
                share_includes=True,
                merge_with_custom_file=merge_with_custom_file,
            )
        return self._translations[key]

    @cached_property
    def ot(self) -> OTFileCache:
        return OTFileCache(path_or_file_system=self.file_system)

    @cached_property
    def it(self) -> ITFileCache:
        return ITFileCache(path_or_file_system=self.file_system)

    @cached_property
    def keywords(self) -> Table:
        if self.game != _POE2:
            raise ValueError("Keyword popups require PoE 2")
        return _read_keywords(self.file_system, self.specification)


def new_data_context(
    base_path: str,
    language: Language,
    patch: PatchVersion | str | None = None,
    *,
    game: int = 2,
) -> DataContext:
    """Create a DataContext, honoring a context-local factory override.

    Returns:
        The new or overridden context.
    """
    factory = _DATA_CONTEXT_FACTORY.get()
    if factory is not None:
        return factory(base_path, language, patch, game=game)
    return DataContext(base_path, language, patch, game=game)


@contextmanager
def use_data_context_factory(factory: Callable[..., DataContext]) -> Generator[None]:
    """Return objects from a factory for DataContext construction in this context."""
    token = _DATA_CONTEXT_FACTORY.set(factory)
    try:
        yield
    finally:
        _DATA_CONTEXT_FACTORY.reset(token)


@contextmanager
def use_data_context(context: DataContext | None) -> Generator[None]:
    token = _ACTIVE_DATA_CONTEXT.set(context)
    try:
        with use_translation_quantifiers(context.quantifiers if context else None):
            yield
    finally:
        _ACTIVE_DATA_CONTEXT.reset(token)


def _read_keywords(file_system: FileSystem, specification: Specification) -> Table:
    # The keyword renderer only needs one table, not a full relational read.
    path, raw = find_table("KeywordPopups.dat", file_system.get_file, sequel=2)
    dat_file = DatFile("KeywordPopups.dat", specification)
    reader = dat_file.read(file_path_or_raw=raw, x64=table_is_64bit(path), use_dat_value=False)
    reader.ensure_index("Id")
    return reader
