"""Table selection and presentation shared by both wiki parser families."""

import os
from collections.abc import Callable
from hashlib import md5
from math import copysign

from PIL.Image import Image

from PyPoE.cli.console import Msg, console
from PyPoE.cli.export_paths import fix_path
from PyPoE.wiki.images import decode_dds


class ParserPrimitives:
    """Table filtering and image output; data and translation policy stay local."""

    def _column_index_filter(self, dat_file_name, column_id, arg_list, error_msg=None):
        self.rr[dat_file_name].build_index(column_id)

        rows = []
        missing = []

        if column_id in self.rr[dat_file_name].columns_unique:
            func = rows.append
        else:
            func = rows.extend

        for argument in arg_list:
            if argument in self.rr[dat_file_name].index[column_id]:
                func(self.rr[dat_file_name].index[column_id][argument])
            else:
                missing.append(argument)

        if missing:
            error_msg = error_msg or "Several arguments have not been found:\n%s"
            console(error_msg % "\n".join(missing), msg=Msg.warning)

        return rows

    def _format_lines(self, lines):
        return "<br>".join(lines).replace("\n", "<br>").replace("\r", "")

    def _format_wiki_title(self, title):
        return title.replace("_", "~").replace("~~~", "_~~_~~_")

    def _fix_sign(self, values: tuple[int, int], mod_id: str, stat: str):
        if "Inverted" in mod_id and stat in self._INVERTED_STAT_SIGNS:
            sign = self._INVERTED_STAT_SIGNS[stat]
            return int(copysign(values[0], sign)), int(copysign(values[1], sign))
        else:
            return values

    def _image_init(self, parsed_args):
        if parsed_args.store_images:
            self._img_path = os.path.join(self.base_path, "img")
            if not os.path.exists(self._img_path):
                os.makedirs(self._img_path)

    def _write_dds(
        self, data, out_path, parsed_args, process: Callable[[Image], Image] | None = None
    ):
        out_path = fix_path(out_path)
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
