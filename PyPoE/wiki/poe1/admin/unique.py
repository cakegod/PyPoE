"""Copy unique items for the PoE 1 wiki."""

from PyPoE.game.constants import poe1 as constants
from PyPoE.wiki.admin_unique import add_unique_command, init_unique_copy
from PyPoE.wiki.poe1.parser import BaseParser
from PyPoE.wiki.poe1.publisher import WIKIS, ExporterHandler
from PyPoE.wiki.unique_copy import UniqueCopyActions

__all__ = []


class UniqueCommandHandler(ExporterHandler):
    def __init__(self, sub_parser):
        self.parser = add_unique_command(self, sub_parser, UniqueCopy)


class UniqueCopy(UniqueCopyActions, BaseParser):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        init_unique_copy(self, unique_wordlist=constants.WORDLISTS.UNIQUE_ITEM, wikis=WIKIS)
