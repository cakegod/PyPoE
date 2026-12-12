"""Unique item translation for Path of Exile 2."""

from PyPoE.cli.exporter.poe2wiki import TARGET
from PyPoE.cli.exporter.poe2wiki.handler import WikiHandler
from PyPoE.cli.exporter.wiki_common.unique import UniqueCommand, UniqueParser


class UniqueCopy(UniqueParser):
    target = TARGET
    word_list_key = "Wordlist"
    item_class_key = "ItemClass"


class UniqueCommandHandler(UniqueCommand):
    parser_type = UniqueCopy
    wiki_handler_type = WikiHandler
