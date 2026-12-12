"""Table selection and presentation shared by both wiki parser families."""

import os
from collections.abc import Callable, Iterable, Mapping
from hashlib import md5
from math import copysign
from pathlib import Path
from typing import ClassVar

from PIL.Image import Image

from PyPoE.cli.configuration import ConfigKey
from PyPoE.cli.console import console
from PyPoE.cli.export_config import config
from PyPoE.cli.export_paths import fix_path
from PyPoE.game.constants import VERSION
from PyPoE.game.formats.dat import RelationalReader
from PyPoE.game.formats.identity import Language
from PyPoE.game.storage.filesystem import FileSystem
from PyPoE.wiki.arguments import BuilderOptions
from PyPoE.wiki.images import decode_dds
from PyPoE.wiki.selection import Row, select_indexed_rows

# A stat's (min, max) value pair as read from a DAT row.
StatValues = tuple[int, int]


def get_language() -> Language:
    """Return the configured language, defaulting to English when unset."""
    language = config.option.get(ConfigKey.LANGUAGE, "English")
    if not isinstance(language, str) or not language:
        raise TypeError("The configured language must be a non-empty string")
    return Language(language)


def get_game_version() -> VERSION:
    """Return the configured game version as a checked enum member."""
    version = config.get_option(ConfigKey.VERSION)
    if not isinstance(version, VERSION):
        raise TypeError("The configured game version must be a VERSION member")
    return version


class ParserPrimitives:
    """Table filtering and image output; data and translation policy stay local."""

    rr: RelationalReader
    file_system: FileSystem
    base_path: str | os.PathLike[str]
    _img_path: Path
    _ICON_MAX_DIMENSION: ClassVar[int]
    _INVERTED_STAT_SIGNS: ClassVar[Mapping[str, int]]

    def _index_for(self, table_name: str, column: str):
        table = self.rr[table_name]
        table.ensure_index(column)
        return table.index[column]

    def _column_index_filter(
        self,
        dat_file_name: str,
        column_id: str,
        arg_list: Iterable[str],
        error_msg: str | None = None,
    ) -> list[Row]:
        return select_indexed_rows(
            self.rr[dat_file_name],
            column_id,
            arg_list,
            error_msg or "Several arguments have not been found:\n%s",
        )

    def _format_lines(self, lines: Iterable[str]) -> str:
        return "<br>".join(lines).replace("\n", "<br>").replace("\r", "")

    def _format_wiki_title(self, title: str) -> str:
        return title.replace("_", "~").replace("~~~", "_~~_~~_")

    def _fix_sign(self, values: StatValues, mod_id: str, stat: str) -> StatValues:
        if "Inverted" in mod_id and stat in self._INVERTED_STAT_SIGNS:
            sign = self._INVERTED_STAT_SIGNS[stat]
            return int(copysign(values[0], sign)), int(copysign(values[1], sign))
        else:
            return values

    def _image_init(self, parsed_args: BuilderOptions) -> None:
        if parsed_args.store_images:
            self._img_path = Path(self.base_path, "img")
            if not os.path.exists(self._img_path):
                os.makedirs(self._img_path)

    def _write_dds(
        self,
        data: bytes,
        out_path: str | os.PathLike[str],
        parsed_args: BuilderOptions,
        process: Callable[[Image], Image] | None = None,
    ) -> None:
        out_path = fix_path(os.fspath(out_path))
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
            with open(out_path, "wb") as f:
                f.write(self.file_system.extract_dds(data))

                console('Wrote "%s"' % out_path)
