"""The shared command vocabulary for exporting game tables."""

from collections.abc import Callable
from dataclasses import dataclass
from functools import partial

from PyPoE.poe.constants import sequel


def _identifier(parser, _, *, dest="id"):
    parser.add_argument(dest, nargs="+", help="Internal IDs")


def _name(parser, _, *, dest="name"):
    parser.add_argument(dest, nargs="+", help="Visible names in the selected language")


def _range(parser, _):
    parser.add_argument("start", nargs="?", type=int, default=0, help="Starting index")
    parser.add_argument("end", nargs="?", type=int, help="Ending index")


def _filter_id(parser, _):
    parser.add_argument(
        "-ft-id",
        "--filter-id",
        "--filter-metadata-id",
        dest="re_id",
        help="Filter internal IDs using a regular expression",
    )


def _filter_items(parser, target):
    parser.add_argument(
        "-ft-n", "--filter-name", dest="re_name", help="Regular expression for item names"
    )
    _filter_id(parser, target)
    parser.add_argument(
        "-ft-c", "--filter-class", dest="item_class", nargs="*", help="Item classes"
    )
    parser.add_argument(
        "-ft-cid", "--filter-class-id", dest="item_class_id", nargs="*", help="Item class IDs"
    )


def _filter_mods(parser, target):
    _filter_id(parser, target)
    constants = sequel(target.sequel)
    parser.add_argument("--domain", choices=[k.name for k in constants.MOD_DOMAIN])
    parser.add_argument(
        "--generation-type", choices=[k.name for k in constants.MOD_GENERATION_TYPE]
    )
    if target.sequel == 1:
        parser.add_argument("--game-mode", choices=[k.name for k in constants.GAME_MODES])


def _item_options(parser, target):
    parser.add_argument(
        "--disable-english-file-links",
        action="store_false",
        dest="english_file_link",
        help="Use localized inventory icons",
    )
    if target.sequel == 2:
        parser.add_argument(
            "--omit-skill-data", action="store_true", help="Omit skill data from gems"
        )


def _skill_options(parser, target):
    if target.sequel == 2:
        parser.add_argument("--allow-skill-gems", action="store_true", help="Include skill gems")


def _skill_id(parser, _):
    parser.add_argument("skill_id", nargs="+", help="Skill IDs")


def _skill_names(parser, _):
    parser.add_argument("name", nargs="*", help="Visible names, or omit to export all")


@dataclass(frozen=True, slots=True)
class Selector:
    name: str
    method: str
    help: str
    arguments: Callable


_BY_TABLE = (
    Selector("id", "by_id", "Extract by internal ID", _identifier),
    Selector("name", "by_name", "Extract by name", _name),
    Selector("rowid", "by_rowid", "Extract a range of rows", _range),
)


@dataclass(frozen=True, slots=True)
class TableCommand:
    name: str
    help: str
    selectors: tuple[Selector, ...] = _BY_TABLE
    options: Callable | None = None
    images: bool = False

    def register(self, handler, parent, parser_type):
        group = command_group(parent, self.name, self.help)
        for selector in self.selectors:
            command = group.add_parser(selector.name, help=selector.help)
            handler.add_default_parsers(
                parser=command, cls=parser_type, func=getattr(parser_type, selector.method)
            )
            handler.add_format_argument(command)
            if self.images:
                handler.add_image_arguments(command)
            if self.options:
                self.options(command, parser_type.target)
            selector.arguments(command, parser_type.target)


def command_group(parent, name, help):
    parser = parent.add_parser(name, help=help)
    parser.set_defaults(func=lambda args: parser.print_help())
    return parser.add_subparsers()


_FILTERED = (*_BY_TABLE, Selector("filter", "by_filter", "Filter by ID", _filter_id))
AREA = TableCommand("area", "Area exporter", _FILTERED)
MONSTER = TableCommand(
    "monster",
    "Monster exporter (non-lua)",
    (
        Selector("id", "by_id", "Extract by monster ID", partial(_identifier, dest="monster_id")),
        Selector("name", "by_name", "Extract by monster name", partial(_name, dest="monster_name")),
        *_FILTERED[2:],
    ),
)
MODS = TableCommand(
    "mods",
    "Export mods data",
    (*_BY_TABLE, Selector("filter", "by_filter", "Filter mods", _filter_mods)),
)
ITEM = TableCommand(
    "item",
    "Regular item export",
    (*_BY_TABLE, Selector("filter", "by_filter", "Filter items", _filter_items)),
    options=_item_options,
    images=True,
)
ROOMS = TableCommand("rooms", "Export incursion rooms", images=True)
MASTERY = TableCommand(
    "mastery", "Passive Skill Tree Mastery exporter", options=_filter_id, images=True
)
PASSIVE = TableCommand("passive", "Export passive skills", options=_filter_id, images=True)
ALTERNATE = TableCommand(
    "alternate", "Export alternate passive skills", options=_filter_id, images=True
)
SKILL = TableCommand(
    "skill",
    "Skill data Exporter",
    (
        Selector("by_id", "by_id", "Extract skills by ID", _skill_id),
        Selector("by_row", "by_rowid", "Extract skills by row ID", _range),
        Selector("by_name", "by_name", "Extract skills by active skill name", _skill_names),
        Selector("by_gem", "by_gem", "Extract skills by gem name", _skill_names),
    ),
    options=_skill_options,
    images=True,
)
