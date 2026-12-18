"""Both games emit monster pages in client order, with distances in game units."""

from collections.abc import Sequence
from typing import ClassVar

from typing_extensions import override

from PyPoE.export.options import BuilderOptions
from PyPoE.export.render import ExporterResult
from PyPoE.support.diagnostics import Msg, console
from PyPoE.wiki.columns import Column, ColumnMap, copied, project
from PyPoE.wiki.game_id import game_id
from PyPoE.wiki.model import Record
from PyPoE.wiki.parser_base import WikiParser
from PyPoE.wiki.selection import Row, TableSelection


def _scale(value: object) -> object:
    if isinstance(value, (int, float)):
        return value / 100
    msg = f"Expected a number, got {type(value).__name__}"
    raise TypeError(msg)


class MonsterPages(TableSelection, WikiParser):
    table_name: ClassVar[str] = "MonsterVarieties.dat64"
    columns: ClassVar[ColumnMap]
    omit_converted_zero: ClassVar[bool] = False
    stats: ClassVar[ColumnMap] = (
        *copied("MinimumAttackDistance", "MaximumAttackDistance"),
        Column("ModelSizeMultiplier", "model_size_multiplier", _scale),
        Column("ExperienceMultiplier", "experience_multiplier", _scale),
        Column("DamageMultiplier", "damage_multiplier", _scale),
        Column("LifeMultiplier", "health_multiplier", _scale),
    )

    @override
    def export(self, parsed_args: BuilderOptions, monsters: Sequence[Row]) -> ExporterResult:
        pages = ExporterResult()
        if not monsters:
            console("No monsters found for the specified parameters. Quitting.", msg=Msg.warning)
            return pages
        console(f"Found {len(monsters)} monsters, parsing...")
        for monster in monsters:
            key = game_id(monster)
            fields: dict[str, object] = project(
                monster, self.columns, required=self.omit_converted_zero
            )
            if self.omit_converted_zero:
                # PoE 1 omits zero after conversion. PoE 2 tests individual raw columns.
                fields = {k: v for k, v in fields.items() if v}
            Record("monster", key, fields).emit(pages, self.schema, parsed_args)
        return pages
