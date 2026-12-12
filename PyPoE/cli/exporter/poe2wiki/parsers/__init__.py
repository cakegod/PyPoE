"""Parser commands for the Path of Exile 2 wiki."""

import sys

from PyPoE.cli.exporter.poe2wiki.handler import ExporterHandler
from PyPoE.cli.exporter.wiki_common.commands import discover_handlers

__all__ = ["WIKI_HANDLERS"]

WIKI_HANDLERS = discover_handlers(sys.modules[__name__], ExporterHandler)
