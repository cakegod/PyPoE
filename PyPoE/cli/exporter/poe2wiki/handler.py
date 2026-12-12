"""Public exporter handlers for the poe2wiki commands."""

from PyPoE.cli.exporter.poe2wiki import TARGET
from PyPoE.cli.exporter.wiki_common import handler
from PyPoE.cli.exporter.wiki_common.handler import ExporterResult, add_parser_arguments

__all__ = ["ExporterHandler", "ExporterResult", "WikiHandler", "WIKIS", "add_parser_arguments"]

WIKIS = TARGET.sites


class WikiHandler(handler.WikiHandler):
    target = TARGET


class ExporterHandler(handler.ExporterHandler):
    wiki_handler_type = WikiHandler
