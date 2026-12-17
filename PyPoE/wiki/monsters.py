"""Both games emit monster pages in client order, with distances in game units."""

from PyPoE.export.render import ExporterResult
from PyPoE.support.diagnostics import Msg, console
from PyPoE.wiki.columns import Column, ColumnMap, project
from PyPoE.wiki.game_id import data_title, game_id
from PyPoE.wiki.selection import TableSelection


class MonsterPages(TableSelection[ExporterResult]):
    table_name = "MonsterVarieties.dat64"
    game: int
    columns: ColumnMap
    stats = (
        Column("MinimumAttackDistance", "minimum_attack_distance"),
        Column("MaximumAttackDistance", "maximum_attack_distance"),
        Column("ModelSizeMultiplier", "model_size_multiplier", lambda v: v / 100),
        Column("ExperienceMultiplier", "experience_multiplier", lambda v: v / 100),
        Column("DamageMultiplier", "damage_multiplier", lambda v: v / 100),
        Column("LifeMultiplier", "health_multiplier", lambda v: v / 100),
    )

    def export(self, parsed_args, monsters):
        pages = ExporterResult()
        if not monsters:
            console("No monsters found for the specified parameters. Quitting.", msg=Msg.warning)
            return pages
        console(f"Found {len(monsters)} monsters, parsing...")
        if self.game == 1:
            console("Accessing additional data...")
        for monster in monsters:
            key = game_id(monster)
            fields = project(monster, self.columns, required=self.game == 1)
            if self.game == 1:
                # PoE 1 omits zero after conversion. PoE 2 tests individual raw columns.
                fields = {k: v for k, v in fields.items() if v}
            pages.add_template(
                self.game,
                "monster",
                fields,
                parsed_args,
                title=data_title("Monster", key),
                out_file=f"monster_{key.replace('/', '_')}.txt",
            )
        return pages
