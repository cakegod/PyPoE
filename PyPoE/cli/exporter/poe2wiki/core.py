"""Path of Exile 2 wiki command group."""

from PyPoE.cli.exporter.poe2wiki import TARGET
from PyPoE.cli.exporter.wiki_common.commands import WikiCommand

__all__ = ["WikiHandler"]


class WikiHandler(WikiCommand):
    target = TARGET
