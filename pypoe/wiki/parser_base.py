"""Table selection and presentation shared by both wiki parser families."""

import os
import re
import warnings
from collections.abc import Callable, Iterable, Iterator, Mapping
from dataclasses import dataclass
from functools import cached_property
from hashlib import md5
from pathlib import Path
from typing import ClassVar, Protocol, TypedDict, Unpack

from PIL.Image import Image

from pypoe.export.context import DataContext
from pypoe.export.options import BuilderOptions
from pypoe.game.constants.shared import MOD_STAT_COLUMNS
from pypoe.game.formats.dat import (
    DatRecord,
    IndexMap,
    IndexResult,
    RelationalReader,
    RelationColumns,
)
from pypoe.game.formats.identity import TranslationId
from pypoe.game.formats.translations import (
    CUSTOM_HIDDEN,
    MissingIdentifierWarning,
    StatInput,
    StatRange,
    TranslationFile,
    TranslationFileCache,
    TranslationResult,
)
from pypoe.game.schemas.fields import Specification
from pypoe.game.storage.filesystem import FileSystem
from pypoe.support.diagnostics import console
from pypoe.support.options import validate_options
from pypoe.wiki.description_tags import DescriptionTags
from pypoe.wiki.game_id import game_id
from pypoe.wiki.images import decode_dds
from pypoe.wiki.model import POE2, GameAdapter
from pypoe.wiki.selection import Row

# A stat's (min, max) value pair as read from a DAT row.
StatValues = tuple[int, int]


class _StatsOptions(TypedDict, total=False):
    retained_private: frozenset[str] | None
    standalone: bool


@dataclass(frozen=True, slots=True)
class _StatsVisibility:
    retained_private: frozenset[str]
    standalone: bool


@dataclass(frozen=True, slots=True)
class _PreparedStats:
    stats: Iterable[str]
    values: Iterable[int | StatValues]
    mod: Row | Mapping[str, object] | None
    translation_file: str
    mod_id: str


@dataclass(slots=True)
class _StatTranslation:
    lines: list[str]
    covered: set[TranslationId]
    suppressed: set[TranslationId]
    dictionary: TranslationFile
    result: TranslationResult


class _PassiveSkillSizes(Protocol):
    KEYSTONE: object
    NOTABLE: object


class ParserConstants(Protocol):
    MOD_TRANSLATION_MAP: Mapping[str, str]
    PassiveSkillSizes: _PassiveSkillSizes


def mod_slots(
    mod: Row | Mapping[str, object], *, linked_only: bool = False
) -> Iterator[tuple[int, str, object, tuple[object, object]]]:
    """Keep the physical ordinal, including holes, until the game validates its ranges.

    Yields:
        The generated values."""
    columns: Iterable[str] = ()
    if isinstance(mod, (DatRecord, Mapping)):
        columns = mod.keys()
    elif len(mod) == 1:
        mod = mod.only()
        columns = mod.keys()
    for i, (poe1, poe2, low, high) in enumerate(MOD_STAT_COLUMNS, 1):
        key = poe1 if poe1 in columns else poe2
        if key in columns and low in columns and isinstance(mod, (DatRecord, Mapping)):
            stat = mod[key]
            if stat is not None or not linked_only:
                yield i, key, stat, (mod[low], mod[high])


def _mod_translation_file(mod: DatRecord | Mapping[str, object], constants: ParserConstants) -> str:
    domain = getattr(mod["Domain"], "name", None)
    if domain == "DEEPWATER_CHART" and getattr(mod["GenerationType"], "name", None) == (
        "DEEPWATER_VOYAGE_PLANNER"
    ):
        return "deepwater_implicit_stat_descriptions.csd"
    if isinstance(domain, str):
        return constants.MOD_TRANSLATION_MAP.get(domain, "stat_descriptions.csd")
    return "stat_descriptions.csd"


class WikiParser:
    """One export session. Game adapters choose the data source and markup."""

    schema: ClassVar[GameAdapter]
    _img_path: Path
    base_path: Path
    _constants: ClassVar[ParserConstants]
    _parsed_args: BuilderOptions | None = None
    lang: str
    tc: TranslationFileCache
    data_context: DataContext
    specification: Specification
    file_system: FileSystem
    rr: RelationalReader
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
            raise ValueError(f"PoE {self.game} exporter requires a PoE {self.game} source")
        self._img_path = self.base_path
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

    def format_translation(self, tr: TranslationResult) -> str:
        """Format one translation result as wiki stat text.

        Returns:
            The computed value."""
        return self._format_tr(tr)

    @cached_property
    def _tags(self) -> DescriptionTags:
        raise NotImplementedError

    def _format_description_tags(
        self, text: str, tag_handler: DescriptionTags | None = None
    ) -> str:
        return (tag_handler or self._tags).render(text)

    @property
    def parsed_args(self) -> BuilderOptions:
        """The CLI options for this run; accessible once parsing has started.

        Raises:
            RuntimeError: Raised for invalid or unsupported input."""
        if self._parsed_args is None:
            raise RuntimeError("Parser options have not been initialized")
        return self._parsed_args

    @parsed_args.setter
    def parsed_args(self, value: BuilderOptions) -> None:
        self._parsed_args = value

    def _store_parsed_args(self, value: BuilderOptions) -> None:
        self._parsed_args = value

    def _index_for(self, table_name: str, column: str) -> IndexMap:
        table = self.rr[table_name]
        if hasattr(table, "ensure_readonly_relation_index"):
            table.ensure_readonly_relation_index(column)
        else:
            table.ensure_index(column)
        return table.index[column]

    @staticmethod
    def _format_lines(lines: Iterable[str]) -> str:
        return "<br>".join(lines).replace("\n", "<br>").replace("\r", "")

    @staticmethod
    def _read_mod_stats(
        mod: Row | Mapping[str, object],
        excluded_stats: Iterable[object] = (),
        *,
        include_display: bool = False,
    ) -> tuple[list[str], list[StatValues]]:
        """Read populated stat slots in order. PoE 2 renamed StatsKeyN to StatN.

        Returns:
            The computed value."""
        stats: list[str] = []
        values: list[StatValues] = []
        for _, _, stat, value in mod_slots(mod, linked_only=True):
            if stat in excluded_stats:
                continue
            name = game_id(stat)
            low, high = value
            if (
                type(low) is int
                and type(high) is int
                and (value != (0, 0) or (include_display and name.startswith("local_display_")))
            ):
                stats.append(name)
                values.append((low, high))
        return stats, values

    def _stat_markup(self, text: str, *, hidden: bool = False, veiled: str | None = None) -> str:
        """PoE 2 resolves keywords after combining the stat lines.

        Returns:
            The computed value."""
        del hidden, veiled
        if self.schema.game != POE2.game:
            raise NotImplementedError(f"Game {self.schema.game} must implement _stat_markup")
        return text

    def _granted_effect(self, mod: Row, result: TranslationResult) -> str | None:
        """PoE 1 can supply an extra line for a zero-valued display stat.

        Returns:
            The computed value."""
        del mod, result
        if self.schema.game != POE2.game:
            raise NotImplementedError(f"Game {self.schema.game} must implement _granted_effect")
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

    def _monster_line(self, expected: str, actual: str) -> str:
        if expected and actual and expected != actual:
            return f'<span class="tooltip" title="{expected}">{actual}</span>'
        if actual:
            return f"{self._stat_markup(actual, hidden=True)} (Hidden)"
        return ""

    def _monster_current_lines(
        self,
        keys: list[TranslationId],
        text: str,
        current: list[tuple[list[TranslationId], str]],
        ids: list[list[TranslationId]],
    ) -> list[str]:
        lines: list[str] = []
        for other_keys, actual in current:
            if keys != other_keys:
                continue
            ids.append(keys)
            lines.append(self._monster_line(text, actual))
        return lines

    def _monster_lines(
        self, result: TranslationResult, suppressed: set[TranslationId], *, standalone: bool
    ) -> tuple[list[str], set[TranslationId]]:
        """Compare game and default wording once, keeping the default stat order.

        Returns:
            The computed value."""
        default = self.tc["stat_descriptions.csd"].get_translation(
            result.source_ids,
            result.source_values,
            lang=self.lang,
            standalone=standalone,
        )
        self._check_partial_translation(default)
        current: list[tuple[list[TranslationId], str]] = [
            (m.translation.ids, m.text) for m in result.matches
        ]
        missing: set[TranslationId] = {key for key, _ in result.missing}
        ids: list[list[TranslationId]] = []
        lines: list[str] = []
        covered: set[TranslationId] = set()
        for match in default.matches:
            keys, text = match.translation.ids, match.text
            if suppressed.intersection(keys):
                continue
            lines.extend(self._monster_current_lines(keys, text, current, ids))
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

    def _prepare_stats(
        self,
        stats: Iterable[str] | None,
        values: Iterable[int | StatValues] | None,
        mod: Row | Mapping[str, object] | None,
        translation_file: str | None,
    ) -> _PreparedStats:
        if translation_file is None:
            if mod is None:
                raise ValueError("A mod or translation file is required")
            if isinstance(mod, IndexResult) and len(mod) == 1:
                mod = mod.only()
            if not isinstance(mod, (DatRecord, Mapping)):
                raise TypeError("Modifier rows must be records or mappings")
            translation_file = _mod_translation_file(mod, self._constants)
        if stats is None or values is None:
            if mod is None:
                raise ValueError("A mod or explicit stats and values are required")
            stats, values = self._read_mod_stats(mod)
        mod_id = game_id(mod) if mod is not None else "??"
        return _PreparedStats(stats, values, mod, translation_file, mod_id)

    def _stat_inputs(
        self,
        stats: Iterable[str],
        values: Iterable[int | StatValues],
        mod_id: str,
    ) -> tuple[list[str], dict[str, StatInput]]:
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
        return ids, inputs

    def _effect_line(
        self, mod: Row | Mapping[str, object] | None, result: TranslationResult
    ) -> str | None:
        if mod is None or not isinstance(mod, (DatRecord, IndexResult)):
            return None
        return self._granted_effect(mod, result)

    def _match_lines(self, result: TranslationResult) -> list[str]:
        lines: list[str] = []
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
        return lines

    def _translate_stats(
        self, prepared: _PreparedStats, visibility: _StatsVisibility
    ) -> _StatTranslation:
        ids, inputs = self._stat_inputs(prepared.stats, prepared.values, prepared.mod_id)
        dictionary = self.tc[prepared.translation_file]
        result = dictionary.get_translation(
            ids, inputs, lang=self.lang, standalone=visibility.standalone
        )
        suppressed: set[TranslationId] = {
            key for key, _ in result.missing if dictionary.suppresses(key)
        }
        self._check_partial_translation(result)
        lines: list[str] = []
        if effect := self._effect_line(prepared.mod, result):
            lines.append(effect)
        covered: set[TranslationId] = set()
        if prepared.mod is not None and getattr(prepared.mod["Domain"], "name", None) == "MONSTER":
            monster, covered = self._monster_lines(
                result, suppressed, standalone=visibility.standalone
            )
            lines.extend(monster)
        else:
            lines.extend(self._match_lines(result))
        return _StatTranslation(lines, covered, suppressed, dictionary, result)

    @staticmethod
    def _missing_translations(
        translated: _StatTranslation,
        visibility: _StatsVisibility,
    ) -> list[tuple[TranslationId, StatInput]]:
        return [
            (key, value)
            for key, value in translated.result.missing
            if key not in translated.covered
            and key not in translated.suppressed
            # A complete Mod stores every stat in the wiki's numeric slots.
            # An absent dictionary entry is not a missing numeric effect.
            and not (
                (visibility.standalone or key in visibility.retained_private)
                and not translated.dictionary.describes(key)
            )
        ]

    def _report_missing(self, mod_id: str, missing: list[tuple[TranslationId, StatInput]]) -> None:
        if not missing:
            return
        if self.page_issues is not None:
            self.page_issues.append(
                "Missing translation for " + ", ".join(key for key, _ in missing)
            )
            return
        ids_list = [key for key, _ in missing]
        values_list = [value for _, value in missing]
        warnings.warn(
            f"Mod {mod_id}: Missing translations for ids {ids_list} and values {values_list}",
            MissingIdentifierWarning,
            stacklevel=2,
        )

    def _get_stats(
        self,
        stats: Iterable[str] | None = None,
        values: Iterable[int | StatValues] | None = None,
        mod: Row | Mapping[str, object] | None = None,
        translation_file: str | None = None,
        **options: Unpack[_StatsOptions],
    ) -> list[str]:
        validate_options("_get_stats", options, _StatsOptions)
        retained = options.get("retained_private")
        visibility = _StatsVisibility(
            retained if retained is not None else frozenset(), options.get("standalone", False)
        )
        prepared = self._prepare_stats(stats, values, mod, translation_file)
        translated = self._translate_stats(prepared, visibility)
        missing = self._missing_translations(translated, visibility)
        self._report_missing(prepared.mod_id, missing)
        return [line.replace("\n", "<br>") for line in translated.lines]

    def _image_init(self, parsed_args: BuilderOptions) -> None:
        if parsed_args.store_images:
            self._img_path = Path(self.base_path, "img")
            self._img_path.mkdir(parents=True, exist_ok=True)

    def read_mod_stats(
        self,
        mod: Row | Mapping[str, object],
        excluded_stats: Iterable[object] = (),
        *,
        include_display: bool = False,
    ) -> tuple[list[str], list[StatValues]]:
        return self._read_mod_stats(mod, excluded_stats, include_display=include_display)

    def get_stats(
        self,
        stats: Iterable[str] | None = None,
        values: Iterable[int | StatValues] | None = None,
        mod: Row | Mapping[str, object] | None = None,
        translation_file: str | None = None,
        **options: Unpack[_StatsOptions],
    ) -> list[str]:
        validate_options("get_stats", options, _StatsOptions)
        return self._get_stats(stats, values, mod, translation_file, **options)

    def write_dds(
        self,
        data: bytes,
        out_path: str | os.PathLike[str],
        parsed_args: BuilderOptions,
        process: Callable[[Image], Image] | None = None,
        image: Image | None = None,
    ) -> None:
        self._write_dds(data, out_path, parsed_args, process, image)

    def _write_dds(
        self,
        data: bytes,
        out_path: str | os.PathLike[str],
        parsed_args: BuilderOptions,
        process: Callable[[Image], Image] | None = None,
        image: Image | None = None,
    ) -> None:
        """Write a DDS or converted image. ``image`` is an already-processed decode.

        Raises:
            OSError: Raised for invalid or unsupported input."""
        path = Path(out_path)
        filename = path.name.replace('"', "'", 2).replace("\t", "").replace(":", "_")
        path = path.with_name(filename)
        if parsed_args.convert_images == "md5sum":
            checksum = md5(data, usedforsecurity=False).hexdigest()
            written = Path(path.with_suffix(".md5sum")).write_text(checksum, encoding="utf-8")
            if written != len(checksum):
                raise OSError(f"Incomplete checksum write for {path}")
        elif parsed_args.convert_images:
            out_img = image
            if out_img is None:
                out_img = decode_dds(self.file_system.extract_dds(data))
                if process:
                    out_img = process(out_img)
            if out_img:
                suffix = parsed_args.convert_images
                out_img.save(path.with_suffix(suffix))
                console(f'Converted "{path}" to {suffix.lstrip(".")}')
        else:
            # A missing alias target or failed decompression must not truncate an old icon.
            texture = self.file_system.extract_dds(data)
            written = Path(path).write_bytes(texture)
            if written != len(texture):
                raise OSError(f"Incomplete image write for {path}")
            console(f'Wrote "{path}"')
