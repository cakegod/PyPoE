import posixpath
from typing import TYPE_CHECKING, ClassVar, override

from pypoe.wiki.passives import PassiveBuilder
from pypoe.wiki.poe2.native_rows import NativeRows

if TYPE_CHECKING:
    from pypoe.wiki.selection import Row


class PassiveSkillParser(NativeRows, PassiveBuilder):
    kind: ClassVar[str] = "passive"

    @override
    def _save_icon(self, row: Row) -> None:
        self._handle_icon({}, row)

    @override
    def _icon_data(self, path: str) -> bytes:
        directory, filename = posixpath.split(path)
        try:
            return super()._icon_data(posixpath.join(directory, "4k", filename))
        except FileNotFoundError:
            return super()._icon_data(path)


class AlternatePassiveSkillParser(PassiveSkillParser):
    table_name: ClassVar[str] = "AlternatePassiveSkills.datc64"
