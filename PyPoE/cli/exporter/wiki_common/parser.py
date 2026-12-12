"""Shared parser lifecycle. Mapping and formatting rules live in the game packages."""

from functools import cached_property
from hashlib import md5
from pathlib import Path

from PyPoE.cli.core import Msg, console
from PyPoE.cli.exporter.settings import command_config
from PyPoE.cli.exporter.util import fix_path, open_game_data
from PyPoE.cli.exporter.wiki_common import WikiTarget
from PyPoE.cli.files import atomic_output
from PyPoE.poe.file.it import ITFileCache
from PyPoE.poe.file.ot import OTFileCache
from PyPoE.poe.file.translations import TranslationFileCache, data_dependent_quantifiers
from PyPoE.poe.game_data import GameData
from PyPoE.poe.text import parse_description_tags


class WikiParser:
    """One export owns its readers. Direct callers may supply a GameData instance."""

    target: WikiTarget
    _files = ()
    _translations = ()
    _TC_KWARGS = {}
    _DETAILED_FORMAT = '<span class="tooltip" title="%s">%s</span>'
    _HIDDEN_FORMAT = {"English": "%s (Hidden)"}

    def __init__(self, base_path, parsed_args=None, *, game_data: GameData | None = None):
        self.base_path = base_path
        self.parsed_args = parsed_args
        if game_data is None:
            game_data = open_game_data(command_config(parsed_args), target=self.target)
        if game_data.specification.sequel != self.target.sequel:
            raise ValueError(f"{self.target.command} requires a PoE {self.target.sequel} schema")

        self.game_data = game_data
        self.specification = game_data.specification
        self.file_system = game_data.file_system
        self.lang = game_data.language
        self.rr = game_data.relational_reader(self._files)
        self.tc = TranslationFileCache(
            path_or_file_system=self.file_system,
            sequel=self.specification.sequel,
            quantifiers=data_dependent_quantifiers(self.rr),
            files=self._translations,
            **self._TC_KWARGS,
        )
        self.ot = OTFileCache(path_or_file_system=self.file_system)
        self.it = ITFileCache(path_or_file_system=self.file_system)
        self._img_path = None

    @cached_property
    def english(self):
        if self.lang == "English":
            return self.rr
        return self.game_data.relational_reader(language="English")

    @property
    def custom(self):
        return self.tc.custom_file

    def _column_index_filter(self, dat_file_name, column_id, arg_list, error_msg=None):
        table = self.rr[dat_file_name]
        index = table.index_for(column_id)
        rows = []
        missing = []
        for argument in arg_list:
            if argument in index:
                rows.extend(index[argument])
            else:
                missing.append(str(argument))
        if missing:
            error_msg = error_msg or "Several arguments have not been found:\n%s"
            console(error_msg % "\n".join(missing), msg=Msg.warning)
        return rows

    def _link(self, text):
        return text

    def _format_tr(self, tr):
        return self._link(self._format_lines(tr.lines))

    def _format_lines(self, lines):
        return "<br>".join(lines).replace("\n", "<br>").replace("\r", "")

    def _format_wiki_title(self, title):
        return title.replace("_", "~").replace("~~~", "_~~_~~_")

    def _format_hidden(self, custom):
        return self._format_custom_hidden(self._link(custom))

    def _format_custom_hidden(self, string):
        return self._HIDDEN_FORMAT.get(self.lang, self._HIDDEN_FORMAT["English"]) % string

    def _format_detailed(self, custom, ingame):
        return self._DETAILED_FORMAT % (custom, ingame)

    def _format_description_tags(self, text, tag_handler=None):
        if tag_handler is None:
            tag_handler = self._tag_handler()
        return parse_description_tags(text).handle_tags(tag_handler.tag_handlers)

    def _write_dds(self, data, out_path, parsed_args, process=None):
        out_path = fix_path(out_path)
        if parsed_args.convert_images == "md5sum":
            with atomic_output(out_path.replace(".dds", ".md5sum")) as output:
                output.write(md5(data).hexdigest())
        elif parsed_args.convert_images:
            from dds import decode_dds

            image = decode_dds(data)
            if process:
                image = process(image)
            if image:
                destination = out_path.replace(".dds", parsed_args.convert_images)
                image.save(destination)
                console(f'Converted "{out_path}" to "{destination}"')
        else:
            with atomic_output(out_path, encoding=None) as output:
                output.write(self.file_system.extract_dds(data))
            console(f'Wrote "{out_path}"')

    def _image_init(self, parsed_args):
        if parsed_args.store_images:
            directory = Path(self.base_path) / "img"
            directory.mkdir(parents=True, exist_ok=True)
            self._img_path = str(directory)
