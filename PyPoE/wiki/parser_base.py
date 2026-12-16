"""Table selection and presentation shared by both wiki parser families."""

import os
import re
import warnings
from collections.abc import Callable, Iterable, Mapping
from hashlib import md5
from operator import getitem
from pathlib import Path
from types import ModuleType
from typing import ClassVar

from PIL.Image import Image

from PyPoE.game.constants.shared import MOD_STATS_RANGE
from PyPoE.game.formats.dat import RelationalReader, RelationColumns
from PyPoE.game.formats.identity import Language
from PyPoE.game.formats.translations import (
    CUSTOM_HIDDEN,
    MissingIdentifierWarning,
    StatInput,
    StatRange,
    TranslationFileCache,
    TranslationResult,
)
from PyPoE.game.schemas.fields import Specification
from PyPoE.game.simulation.mods import get_mod_translation_file
from PyPoE.game.storage.filesystem import FileSystem
from PyPoE.support.diagnostics import console
from PyPoE.support.settings import config
from PyPoE.wiki.arguments import BuilderOptions
from PyPoE.wiki.game_id import GameIdSource, game_id
from PyPoE.wiki.images import decode_dds
from PyPoE.wiki.lua_tokens import format_template_module
from PyPoE.wiki.selection import Row
from PyPoE.wiki.wikitext import format_template

# A stat's (min, max) value pair as read from a DAT row.
StatValues = tuple[int, int]

DEFAULT_INDENT = 32
_STAT_COLUMNS = tuple(
    (f"StatsKey{i}", f"Stat{i}", f"Stat{i}Min", f"Stat{i}Max") for i in MOD_STATS_RANGE
)


def get_language() -> Language:
    """Return the configured language, defaulting to English when unset."""
    return Language(config.get("language"))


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
            "auto_build_index": True,
            "x64": True,
            "defer_cells": True,
        },
    )


class ParserPrimitives:
    """Shared table selection, stat rendering and image output for wiki builders."""

    rr: RelationalReader
    file_system: FileSystem
    base_path: str | os.PathLike[str]
    _img_path: Path
    _ICON_MAX_DIMENSION: ClassVar[int]
    _constants: ClassVar[ModuleType]
    _parsed_args: BuilderOptions | None
    lang: str
    tc: TranslationFileCache
    _merge_custom_translations: ClassVar[bool] = False
    page_issues: list[str] | None = None

    _INVERTED_STAT_SIGNS: ClassVar[Mapping[str, int]] = {
        "base_maximum_life": -1,
        "base_maximum_mana": -1,
        "base_maximum_energy_shield": -1,
        "base_cold_damage_resistance_%": -1,
        "base_fire_damage_resistance_%": -1,
        "base_lightning_damage_resistance_%": -1,
        "base_mana_cost_+_with_non_channelling_skills": +1,
        "base_mana_cost_+_with_channelling_skills": +1,
        "base_minimum_endurance_charges": -1,
        "base_minimum_frenzy_charges": -1,
        "base_minimum_power_charges": -1,
    }

    @property
    def parsed_args(self) -> BuilderOptions:
        """The CLI options for this run; accessible once parsing has started."""
        if self._parsed_args is None:
            raise RuntimeError("Parser options have not been initialized")
        return self._parsed_args

    @parsed_args.setter
    def parsed_args(self, value: BuilderOptions | None) -> None:
        self._parsed_args = value

    def _index_for(self, table_name: str, column: str):
        table = self.rr[table_name]
        table.ensure_index(column)
        return table.index[column]

    def _format_lines(self, lines: Iterable[str]) -> str:
        return "<br>".join(lines).replace("\n", "<br>").replace("\r", "")

    def _format_wiki_title(self, title: str) -> str:
        return title.replace("_", "~").replace("~~~", "_~~_~~_")

    def _read_mod_stats(
        self,
        mod: Row,
        excluded_stats: Iterable[object] = (),
        *,
        include_display: bool = False,
        read_stat: Callable[[Row, str], GameIdSource | None] = getitem,
    ) -> tuple[list[str], list[StatValues]]:
        """Read populated stat slots in order. PoE 2 renamed StatsKeyN to StatN."""
        columns = mod.keys()
        stats, values = [], []
        for poe1, poe2, low, high in _STAT_COLUMNS:
            key = poe1 if poe1 in columns else poe2
            if key not in columns or low not in columns:
                continue
            stat = read_stat(mod, key)
            if stat is None or stat in excluded_stats:
                continue
            name = game_id(stat)
            value = (mod[low], mod[high])
            if value != (0, 0) or (include_display and name.startswith("local_display_")):
                stats.append(name)
                values.append(value)
        return stats, values

    def _stat_markup(self, text: str, *, hidden: bool = False, veiled: str | None = None) -> str:
        """PoE 2 resolves keywords after combining the stat lines."""
        return text

    def _granted_effect(self, mod: Row, result: TranslationResult) -> str | None:
        """PoE 1 can supply an extra line for a zero-valued display stat."""
        return None

    def _check_partial_translation(self, result: TranslationResult) -> None:
        # A formatter warning is easy to miss in a batch. Preserve it on the
        # affected draft even when the caller has suppressed repeated warnings.
        if self.page_issues is None or not result.partial:
            return
        missing = sorted(
            {
                key
                for match in result.partial
                for key in match.ids
                if result.source_values.get(key) is None
            }
        )
        reason = "Translation assumed zero for missing inputs: " + ", ".join(missing)
        if reason not in self.page_issues:
            self.page_issues.append(reason)

    def _monster_lines(
        self, result: TranslationResult, suppressed: set[str], standalone: bool
    ) -> tuple[list[str], set[str]]:
        """Compare game and default wording once, keeping the default stat order."""
        default = self.tc["stat_descriptions.csd"].get_translation(
            result.source_ids,
            result.source_values,
            full_result=True,
            lang=self.lang,
            standalone=standalone,
        )
        self._check_partial_translation(default)
        current = list(zip(result.found_ids, result.found_lines, strict=True))
        ids, lines = [], []
        covered = set()
        for keys, text in zip(default.found_ids, default.found_lines, strict=True):
            if suppressed.intersection(keys):
                continue
            for other_keys, actual in current:
                if keys != other_keys:
                    continue
                ids.append(keys)
                if text and actual and text != actual:
                    lines.append(f'<span class="tooltip" title="{text}">{actual}</span>')
                elif actual:
                    lines.append(f"{self._stat_markup(actual, hidden=True)} (Hidden)")
                else:
                    lines.append("")
            if any(key in result.missing_ids for key in keys):
                covered.update(keys)
                if text:
                    ids.append(keys)
                    lines.append(f"{self._stat_markup(text, hidden=True)} (Hidden)")

        # Keep game-only entries next to the last matching line.
        position = 0
        for keys, text in current:
            if keys in ids:
                position = ids.index(keys)
            else:
                ids.insert(position, keys)
                lines.insert(position, self._stat_markup(text))
        return [line for line in lines if line], covered

    def _get_stats(
        self,
        stats: Iterable[str] | None = None,
        values: Iterable[int | StatValues] | None = None,
        mod: Row | None = None,
        translation_file: str | None = None,
        *,
        retained_private: frozenset[str] = frozenset(),
        standalone: bool = False,
    ) -> list[str]:
        if translation_file is None:
            if mod is None:
                raise ValueError("A mod or translation file is required")
            translation_file = get_mod_translation_file(mod, self._constants)
        if stats is None or values is None:
            if mod is None:
                raise ValueError("A mod or explicit stats and values are required")
            stats, values = self._read_mod_stats(mod)

        mod_id = game_id(mod) if mod is not None else "??"
        ids = list(stats)
        inputs: dict[str, StatInput] = {}
        for name, value in zip(ids, values, strict=False):
            if isinstance(value, tuple):
                low, high = value
                if "Inverted" in mod_id and name in self._INVERTED_STAT_SIGNS:
                    sign = self._INVERTED_STAT_SIGNS[name]
                    low, high = sign * abs(low), sign * abs(high)
                inputs[name] = StatRange(low, high)
            else:
                inputs[name] = value

        dictionary = self.tc[translation_file]
        result = dictionary.get_translation(
            ids, inputs, full_result=True, lang=self.lang, standalone=standalone
        )
        suppressed: set[str] = {key for key in result.missing_ids if dictionary.suppresses(key)}
        self._check_partial_translation(result)
        lines = []
        if mod and (effect := self._granted_effect(mod, result)):
            lines.append(effect)
        covered: set[str] = set()
        if mod and mod["Domain"] == self._constants.MOD_DOMAIN.MONSTER:
            monster, covered = self._monster_lines(result, suppressed, standalone)
            lines.extend(monster)
        else:
            for index, line in enumerate(result.lines):
                if not line:
                    continue
                # The client wraps coloured stat lines in double braces, which
                # the wiki would read as a template invocation.
                if line.startswith("<") and (span := re.fullmatch(r"<\w+>\{\{(.+)\}\}", line)):
                    line = span[1]
                if CUSTOM_HIDDEN in result.markers[index]:
                    line += " (Hidden)"
                veiled = result.extra_strings[index].get("custom_veiled")
                lines.append(self._stat_markup(line, veiled=veiled))

        missing = [
            (key, value)
            for key, value in zip(result.missing_ids, result.missing_values, strict=True)
            if key not in covered
            and key not in suppressed
            # A complete Mod stores every stat in the wiki's numeric slots.
            # An absent dictionary entry is not a missing numeric effect.
            and not ((standalone or key in retained_private) and not dictionary.describes(key))
        ]
        if missing:
            if self.page_issues is not None:
                self.page_issues.append(
                    "Missing translation for " + ", ".join(k for k, _ in missing)
                )
            else:
                warnings.warn(
                    f"Mod {mod_id}: Missing translations for ids {[key for key, _ in missing]}"
                    f" and values {[value for _, value in missing]}",
                    MissingIdentifierWarning,
                )
        return [line.replace("\n", "<br>") for line in lines]

    def _image_init(self, parsed_args: BuilderOptions) -> None:
        if parsed_args.store_images:
            self._img_path = Path(self.base_path, "img")
            self._img_path.mkdir(parents=True, exist_ok=True)

    def _write_dds(
        self,
        data: bytes,
        out_path: str | os.PathLike[str],
        parsed_args: BuilderOptions,
        process: Callable[[Image], Image] | None = None,
    ) -> None:
        path = Path(out_path)
        filename = path.name.replace('"', "'", 2).replace("\t", "").replace(":", "_")
        out_path = str(path.with_name(filename))
        if parsed_args.convert_images == "md5sum":
            with open(out_path.replace(".dds", ".md5sum"), "w") as f:
                f.write(md5(data, usedforsecurity=False).hexdigest())
        elif parsed_args.convert_images:
            out_img = decode_dds(self.file_system.extract_dds(data))
            if process:
                out_img = process(out_img)
            if out_img:
                out_img.save(out_path.replace(".dds", parsed_args.convert_images))
                console('Converted "%s" to png' % out_path)
        else:
            # A missing alias target or failed decompression must not truncate an old icon.
            texture = self.file_system.extract_dds(data)
            with open(out_path, "wb") as f:
                f.write(texture)
                console('Wrote "%s"' % out_path)


def format_result_rows(
    parsed_args: BuilderOptions,
    ordered_dict: Mapping[str, object],
    template_name: str,
    indent: int = DEFAULT_INDENT,
) -> str:
    """Format result rows as a wiki template or a Lua module."""
    if parsed_args.format == "template":
        return format_template(ordered_dict, template_name, indent)
    if parsed_args.format == "module":
        return format_template_module(ordered_dict)
    raise ValueError(f'Unknown output format "{parsed_args.format}"')
