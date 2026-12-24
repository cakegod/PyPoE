from typing import TYPE_CHECKING, ClassVar

from pypoe.wiki.game_id import game_id
from pypoe.wiki.mods import ModBuilder
from pypoe.wiki.poe2.native_rows import NativeRows

if TYPE_CHECKING:
    from pypoe.export.options import BuilderOptions
    from pypoe.export.result import ExporterResult


class ModParser(NativeRows, ModBuilder):
    kind: ClassVar[str] = "mod"

    def by_item(self, parsed_args: BuilderOptions) -> ExporterResult:
        from pypoe.wiki.poe2.items import item_implicit_mods

        rows = item_implicit_mods(self.rr)
        if parsed_args.id:
            selected = set(parsed_args.id)
            rows = [mod for mod in rows if game_id(mod) in selected]
        return self.export(parsed_args, rows)
