"""Unique item translation for Path of Exile."""

from PyPoE.cli.exporter.wiki import TARGET
from PyPoE.cli.exporter.wiki.handler import WikiHandler
from PyPoE.cli.exporter.wiki_common.unique import UniqueCommand, UniqueParser


class UniqueCopy(UniqueParser):
    target = TARGET
    word_list_key = "WordlistsKey"
    item_class_key = "ItemClassesKey"


class UniqueCommandHandler(UniqueCommand):
    parser_type = UniqueCopy
    wiki_handler_type = WikiHandler
