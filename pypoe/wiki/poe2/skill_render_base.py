"""Shared render helpers for PoE 2 skill stat sections and quality."""

import re
from typing import TYPE_CHECKING

from pypoe.wiki.game_id import game_id
from pypoe.wiki.poe2 import parser
from pypoe.wiki.poe2.skill_model import PROJECTILE_IDS
from pypoe.wiki.poe2.skill_stats import Row, number_field, text_field
from pypoe.wiki.skill_effects import SkillProjection

if TYPE_CHECKING:
    from collections.abc import Sequence

    from pypoe.game.formats.dat import IndexMap
    from pypoe.game.formats.translations import TranslationFile


class SkillRenderBase(SkillProjection, parser.BaseParser):
    """Base class with shared helpers for skill section mixins."""

    def projectile_speed(self, effect: Row) -> str | None:
        projectile = PROJECTILE_IDS.get(game_id(effect))
        if bool(projectile):
            try:
                match = self._index_for("Projectiles.dat64", "Id").get(projectile)
            except FileNotFoundError:
                return None
            if bool(bool(match) and (speed := number_field(match.only(), "ProjectileSpeed"))):
                return f"{speed / 100:g}"
        return None

    def _additional_properties(
        self,
        granted: Row,
        rows: Sequence[Row | None],
        copied: object,
        parent_skill: Row | None = None,
    ) -> list[str]:
        del granted, rows, copied, parent_skill
        raise NotImplementedError(type(self).__name__)

    @staticmethod
    def _effect_properties(
        effect: Row,
        timing: Sequence[Row],
        rows: Sequence[Row],
        strings: IndexMap,
        **options: object,
    ) -> list[str]:
        del effect, timing, rows, strings, options
        raise NotImplementedError

    def section_label(self, label: str) -> str:
        # Conditional supports can grant both an attack and a spell of the same name.
        def substitute(match: re.Match[str]) -> str:
            tags = self._index_for("GemTags.dat64", "Id").get(match[1])
            return (
                parser.strip_keywords(text_field(tags.only(), "Name")) if bool(tags) else match[0]
            )

        for key, kind in (("S", "spell"), ("A", "attack")):
            label = label.replace(f"[Matching|{key}]", f"<<support_context_{kind}>>")
        label = re.sub(r"(?<=\S)\((?=<<support_context_)", " (", label)
        return re.sub(r"<<support_context_(attack|spell)>>", substitute, label)

    def _section_translation(
        self, path: str | None, index: int, primary: TranslationFile
    ) -> TranslationFile:
        # Numbered stat sets follow source order, including hidden sets. Older
        # skills without separate descriptions reuse the primary dictionary.
        if not bool(path) or not path.endswith("/statset_0.csd") or not bool(index):
            return primary
        candidate = f"{path.removesuffix('0.csd')}{index}.csd"
        try:
            return self.tc[candidate]
        except FileNotFoundError:
            return primary
