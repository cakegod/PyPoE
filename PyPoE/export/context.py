"""Readers scoped to one game, source, build and language."""

from contextlib import contextmanager
from contextvars import ContextVar
from functools import cached_property
from pathlib import Path

from PyPoE.game.formats.dat import DatFile, RelationalReader, RelationColumns, Table
from PyPoE.game.formats.identity import Language
from PyPoE.game.formats.it import ITFileCache
from PyPoE.game.formats.ot import OTFileCache
from PyPoE.game.formats.table_paths import find_table, table_is_64bit
from PyPoE.game.formats.translation_quantifiers import install_data_dependant_quantifiers
from PyPoE.game.formats.translations import (
    TranslationFileCache,
    get_custom_translation_file,
    use_translation_quantifiers,
)
from PyPoE.game.schemas import load, load_for_poe2_patch
from PyPoE.game.schemas.fields import Specification
from PyPoE.game.source.builds import PatchVersion, Sequel
from PyPoE.game.source.manifest import poe2_build
from PyPoE.game.storage.filesystem import FileSystem
from PyPoE.support.names import checked_local_name

_ACTIVE_DATA_CONTEXT: ContextVar["DataContext | None"] = ContextVar("export_data", default=None)


def active_data() -> "DataContext | None":
    return _ACTIVE_DATA_CONTEXT.get()


def wiki_reader(
    files: FileSystem,
    specification: Specification,
    language: Language,
    relation_columns: RelationColumns | None = None,
) -> RelationalReader:
    """Resolve only the cells used by the current export, keeping raw index keys."""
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
        self.game = Sequel(game)
        self.base_path = base_path
        self.language = language
        self.patch = PatchVersion(patch) if isinstance(patch, str) else patch
        self._translations = {}

    @cached_property
    def specification(self):
        if self.game == 1:
            return load()
        return load_for_poe2_patch(poe2_build(Path(self.base_path), self.patch))

    @cached_property
    def file_system(self):
        return FileSystem(root_path=self.base_path, sparse_lookup=True)

    @cached_property
    def rr(self):
        return self.relational_reader()

    def table(self, name: str) -> Table:
        """Accept short or physical table names."""
        return self.rr[name if "." in name else name + ".dat"]

    def relational_reader(
        self,
        *,
        relation_columns: RelationColumns | None = None,
    ) -> RelationalReader:
        return wiki_reader(self.file_system, self.specification, self.language, relation_columns)

    @cached_property
    def ui_images(self):
        from PyPoE.game.formats.idl import IDLFile

        icons = IDLFile()
        icons.read(file_path_or_raw=self.file_system.get_file("Art/UIImages1.txt"))
        return icons.as_dict()

    @cached_property
    def poe2_inventory_icons(self):
        from PyPoE.wiki.poe2.assets import inventory_icons

        return inventory_icons(self.rr)

    @cached_property
    def quantifiers(self):
        overrides = {}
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
    def ot(self):
        return OTFileCache(path_or_file_system=self.file_system)

    @cached_property
    def it(self):
        return ITFileCache(path_or_file_system=self.file_system)

    @cached_property
    def custom(self):
        return get_custom_translation_file(sequel=self.game)

    @cached_property
    def keywords(self):
        if self.game != 2:
            raise ValueError("Keyword popups require PoE 2")
        return _read_keywords(self.file_system, self.specification)


def context_names(kind: str, data: DataContext) -> set[str]:
    """List the same labels for a CLI search or a live browser context."""
    if kind == "gems":
        from PyPoE.wiki.poe2.gems.source import gem_names

        return gem_names(data.rr)

    from PyPoE.wiki.poe2.items import item_choices

    choices = item_choices(data.rr, data.language)
    # A generated suffix such as "(drop level 8)" can disguise an otherwise blank name.
    for row in choices.values():
        checked_local_name(row["Name"])
    return set(choices)


@contextmanager
def use_data_context(context):
    token = _ACTIVE_DATA_CONTEXT.set(context)
    try:
        with use_translation_quantifiers(context.quantifiers if context else None):
            yield
    finally:
        _ACTIVE_DATA_CONTEXT.reset(token)


def _read_keywords(file_system: FileSystem, specification) -> Table:
    # The keyword renderer only needs one table, not a full relational read.
    path, raw = find_table("KeywordPopups.dat", file_system.get_file, sequel=2)
    dat_file = DatFile("KeywordPopups.dat", specification)
    dat_file.read(file_path_or_raw=raw, x64=table_is_64bit(path), use_dat_value=False)
    reader = dat_file.reader
    if reader is None:
        raise ValueError("KeywordPopups.dat has no parsed reader")
    reader.ensure_index("Id")
    return reader
