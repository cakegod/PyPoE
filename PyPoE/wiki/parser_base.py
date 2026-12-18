"""Table selection and presentation shared by both wiki parser families."""

import os
import re
import warnings
from collections.abc import Callable, Iterable, Mapping
from functools import cached_property
from hashlib import md5
from pathlib import Path
from types import ModuleType
from typing import ClassVar

from PIL.Image import Image

from PyPoE.export.context import DataContext, active_data
from PyPoE.export.options import BuilderOptions
from PyPoE.game.constants.shared import MOD_STAT_COLUMNS
from PyPoE.game.formats.dat import IndexMap, RelationColumns, Table
from PyPoE.game.formats.identity import Language
from PyPoE.game.formats.translations import (
    CUSTOM_HIDDEN,
    MissingIdentifierWarning,
    StatInput,
    StatRange,
    TranslationFileCache,
    TranslationResult,
)
from PyPoE.game.simulation.mods import get_mod_translation_file
from PyPoE.support.diagnostics import console
from PyPoE.support.settings import config
from PyPoE.wiki.description_tags import DescriptionTags
from PyPoE.wiki.game_id import game_id
from PyPoE.wiki.images import decode_dds
from PyPoE.wiki.model import GameAdapter
from PyPoE.wiki.selection import Row

# A stat's (min, max) value pair as read from a DAT row.
StatValues = tuple[int, int]


def mod_slots(mod: Row, *, linked_only: bool = False):
    """Keep the physical ordinal, including holes, until the game validates its ranges."""
    columns = mod.keys()
    for i, (poe1, poe2, low, high) in enumerate(MOD_STAT_COLUMNS, 1):
        key = poe1 if poe1 in columns else poe2
        if key in columns and low in columns:
            stat = mod[key]
            if stat is not None or not linked_only:
                yield i, key, stat, (mod[low], mod[high])


def get_language() -> Language:
    """Return the configured language, defaulting to English when unset."""
    context = active_data()
    return context.language if context else Language(config.get("language"))


class WikiParser:
    """One export session. Game adapters choose the data source and markup."""

    schema: ClassVar[GameAdapter]
    _img_path: Path
    base_path: Path
    _constants: ClassVar[ModuleType]
    _parsed_args: BuilderOptions | None = None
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

    _RELATION_COLUMNS: ClassVar[RelationColumns | None] = None

    @property
    def game(self) -> int:
        return self.schema.game

    def __init__(
        self,
        base_path: str | os.PathLike[str],
        parsed_args: BuilderOptions | None = None,
        *,
        context: DataContext | None = None,
    ) -> None:
        self._parsed_args = parsed_args
        self.base_path = Path(base_path)
        if context is None:
            context = self._source(parsed_args)
        elif context.game != self.game:
            msg = f"PoE {self.game} exporter requires a PoE {self.game} source"
            raise ValueError(msg)
        self.data_context = context
        self.lang = context.language
        self.specification = context.specification
        self.file_system = context.file_system
        self.rr = (
            context.rr
            if self._RELATION_COLUMNS is None
            else context.relational_reader(relation_columns=self._RELATION_COLUMNS)
        )
        self.tc = context.translation_cache(merge_with_custom_file=self._merge_custom_translations)

    def _source(self, _options: BuilderOptions | None) -> DataContext:
        raise NotImplementedError

    def _format_tr(self, tr: TranslationResult) -> str:
        return self._format_lines(tr.lines)

    @cached_property
    def _tags(self) -> DescriptionTags:
        raise NotImplementedError

    def _format_description_tags(
        self, text: str, tag_handler: DescriptionTags | None = None
    ) -> str:
        return (tag_handler or self._tags).render(text)

    @property
    def parsed_args(self) -> BuilderOptions:
        """The CLI options for this run; accessible once parsing has started."""
        if self._parsed_args is None:
            msg = "Parser options have not been initialized"
            raise RuntimeError(msg)
        return self._parsed_args

    @parsed_args.setter
    def parsed_args(self, value: BuilderOptions) -> None:
        self._parsed_args = value

    def _index_for(self, table_name: str, column: str) -> IndexMap:
        table = self.rr[table_name]
        if isinstance(table, Table):
            table.ensure_readonly_relation_index(column)
        else:
            table.ensure_index(column)
        return table.index[column]

    def _format_lines(self, lines: Iterable[str]) -> str:
        return "<br>".join(lines).replace("\n", "<br>").replace("\r", "")

    def _read_mod_stats(
        self,
        mod: Row,
        excluded_stats: Iterable[object] = (),
        *,
        include_display: bool = False,
    ) -> tuple[list[str], list[StatValues]]:
        """Read populated stat slots in order. PoE 2 renamed StatsKeyN to StatN."""
        stats, values = [], []
        for _, _, stat, value in mod_slots(mod, linked_only=True):
            if stat in excluded_stats:
                continue
            name = game_id(stat)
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
        if self.page_issues is None:
            return
        missing = sorted({key for match in result.matches for key in match.omitted})
        if not missing:
            return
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
            lang=self.lang,
            standalone=standalone,
        )
        self._check_partial_translation(default)
        current = [(m.translation.ids, m.text) for m in result.matches]
        missing = {key for key, _ in result.missing}
        ids, lines = [], []
        covered = set()
        for match in default.matches:
            keys, text = match.translation.ids, match.text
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
            if missing.intersection(keys):
                covered.update(keys)
                if text:
                    ids.append(keys)
                    lines.append(f"{self._stat_markup(text, hidden=True)} (Hidden)")

        # Keep game-only entries next to the last matching line.
        position = 0
        for keys, text in current:
            if keys in ids:
                position = ids.index(keys) + 1
            else:
                ids.insert(position, keys)
                lines.insert(position, self._stat_markup(text))
                position += 1
        return [line for line in lines if line], covered

    def _get_stats(
        self,
        stats: Iterable[str] | None = None,
        values: Iterable[int | StatValues] | None = None,
        mod: Row | None = None,
        translation_file: str | None = None,
        *,
        retained_private: frozenset[str] | None = None,
        standalone: bool = False,
    ) -> list[str]:
        if retained_private is None:
            retained_private = frozenset()
        if translation_file is None:
            if mod is None:
                msg = "A mod or translation file is required"
                raise ValueError(msg)
            translation_file = get_mod_translation_file(mod, self._constants)
        if stats is None or values is None:
            if mod is None:
                msg = "A mod or explicit stats and values are required"
                raise ValueError(msg)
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
        result = dictionary.get_translation(ids, inputs, lang=self.lang, standalone=standalone)
        suppressed: set[str] = {key for key, _ in result.missing if dictionary.suppresses(key)}
        self._check_partial_translation(result)
        lines = []
        if mod and (effect := self._granted_effect(mod, result)):
            lines.append(effect)
        covered: set[str] = set()
        if mod and mod["Domain"] == self._constants.MOD_DOMAIN.MONSTER:
            monster, covered = self._monster_lines(result, suppressed, standalone)
            lines.extend(monster)
        else:
            for match in result.matches:
                if not match.output or not (line := match.text):
                    continue
                # The client wraps coloured stat lines in double braces, which
                # the wiki would read as a template invocation.
                if line.startswith("<") and (span := re.fullmatch(r"<\w+>\{\{(.+)\}\}", line)):
                    line = span[1]
                if CUSTOM_HIDDEN in match.output.markers:
                    line += " (Hidden)"
                veiled = match.output.extra_strings.get("custom_veiled")
                lines.append(self._stat_markup(line, veiled=veiled))

        missing = [
            (key, value)
            for key, value in result.missing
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
        image: Image | None = None,
    ) -> None:
        """Write a DDS or converted image. ``image`` is an already-processed decode."""
        path = Path(out_path)
        filename = path.name.replace('"', "'", 2).replace("\t", "").replace(":", "_")
        path = path.with_name(filename)
        if parsed_args.convert_images == "md5sum":
            Path(path.with_suffix(".md5sum")).write_text(
                md5(data, usedforsecurity=False).hexdigest()
            )
        elif parsed_args.convert_images:
            out_img = image
            if out_img is None:
                out_img = decode_dds(self.file_system.extract_dds(data))
                if process:
                    out_img = process(out_img)
            if out_img:
                suffix = parsed_args.convert_images
                out_img.save(path.with_suffix(suffix))
                console('Converted "%s" to %s' % (path, suffix.lstrip(".")))
        else:
            # A missing alias target or failed decompression must not truncate an old icon.
            texture = self.file_system.extract_dds(data)
            with Path(path).open("wb") as f:
                f.write(texture)
                console('Wrote "%s"' % path)
