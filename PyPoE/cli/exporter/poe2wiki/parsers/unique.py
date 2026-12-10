"""Offline unique item page builder.

The client data has no unique-to-base, unique-to-mod or flavour link. The
committed poe2db snapshot supplies those fields, so this builder does not need
the game data. It never contacts the wiki.
"""

import argparse
import json
import os
from collections import OrderedDict
from pathlib import Path

from PyPoE.cli.core import Msg, console
from PyPoE.cli.exporter import config
from PyPoE.cli.exporter.poe2wiki import parser
from PyPoE.cli.exporter.poe2wiki.handler import ExporterHandler, ExporterResult
from PyPoE.cli.exporter.poe2wiki.parsers.item import ItemWikiCondition

__all__ = ["UniquesHandler", "UniquesParser"]

DATA_FILE = Path(__file__).resolve().parent.parent / "data" / "poe2db_uniques.json"


class UniquesParser:
    """Read the committed poe2db JSON and render one ``{{Item}}`` page each."""

    DATA_FILE = DATA_FILE

    def __init__(self, base_path, parsed_args=None):
        self.parsed_args = parsed_args
        path = getattr(parsed_args, "unique_file", None) or DATA_FILE
        self.path = Path(path)
        try:
            with self.path.open(encoding="utf-8") as handle:
                data = json.load(handle)
        except FileNotFoundError as exc:
            raise FileNotFoundError(
                'Unique data file "%s" is missing. Run '
                "scripts/fetch_poe2db_uniques.py to create it." % self.path
            ) from exc
        except ValueError as exc:
            raise ValueError('Unique data file "%s" is not valid JSON: %s' % (self.path, exc))
        if not isinstance(data.get("uniques"), list):
            raise ValueError('Unique data file "%s" has no uniques list' % self.path)
        self.fetched_at = data.get("fetched_at", "")
        self.source = data.get("source", "")
        self.uniques = data["uniques"]

    @classmethod
    def available(cls):
        return DATA_FILE.is_file()

    def _rows(self, parsed_args):
        names = set(getattr(parsed_args, "name", []) or [])
        rows = self.uniques
        if names:
            rows = [row for row in rows if row.get("name") in names]
            missing = names - {row.get("name") for row in rows}
            for name in sorted(missing):
                console('Unique "%s" was not found in %s' % (name, self.path), msg=Msg.warning)
        return rows

    @staticmethod
    def _add_mods(infobox, prefix, mods):
        for index, text in enumerate(mods or [], start=1):
            infobox["%s%d_text" % (prefix, index)] = text.replace("\u2014", "-")

    def _infobox(self, row):
        infobox = OrderedDict()
        infobox["rarity_id"] = "unique"
        infobox["name"] = row["name"]
        infobox["class_id"] = row["class_id"]
        infobox["base_item"] = row["base_item"]

        # The Item template derives base stats and requirements from
        # base_item. Poe2db shows those values with its default quality, so
        # copying them here would put quality-adjusted stats on the page.
        self._add_mods(infobox, "implicit", row.get("implicit_mods"))
        self._add_mods(infobox, "explicit", row.get("explicit_mods"))

        if row.get("flavour_text"):
            infobox["flavour_text"] = row["flavour_text"].replace("\n", "<br>")
        if row.get("drop_info"):
            infobox["drop_text"] = row["drop_info"]
        return infobox

    def all(self, parsed_args):
        result = ExporterResult()
        rows = self._rows(parsed_args)
        if not rows:
            console("No unique items found in %s" % self.path, msg=Msg.warning)
            return result
        for row in rows:
            if not row.get("name") or not row.get("base_item"):
                console("Skipping a unique row with no name or base item", msg=Msg.warning)
                continue
            infobox = self._infobox(row)
            condition = ItemWikiCondition(data=infobox, cmdargs=parsed_args)
            result.add_result(
                text=condition,
                out_file="unique_%s.txt" % row["name"].replace("/", "_"),
                wiki_page=[{"page": row["name"], "condition": condition}],
                wiki_message="Unique item exporter",
            )
        return result

    # The all runner uses the ``all`` method; keep one name for both callers.
    export = all


class UniquesHandler(ExporterHandler):
    def __init__(self, sub_parser):
        self.parser = sub_parser.add_parser(
            "uniques",
            help="Render unique item pages from the committed poe2db snapshot.",
            description=(
                "Render one {{Item}} page per unique from the committed poe2db "
                "data. This command is offline and has no wiki-write option."
            ),
        )
        self.parser.set_defaults(func=self.run)
        self.parser.add_argument(
            "--file",
            dest="unique_file",
            help="Override the committed unique data file.",
        )
        self.parser.add_argument(
            "--name",
            action="append",
            default=[],
            help="Render only this unique name. Can be repeated.",
        )
        self.parser.add_argument(
            "-p",
            "--print",
            action="store_true",
            help="Print the rendered pages.",
        )
        self.parser.add_argument(
            "-wr",
            "--write",
            action="store_true",
            help="Write rendered pages to the outdir.",
        )
        self.parser.add_argument(
            "-d",
            "--outdir",
            default=None,
            help="Destination directory for --write.",
        )
        self.parser.add_argument(
            "--format",
            choices=["template", "module"],
            default="template",
            help="Output format.",
        )
        self.parser.add_argument("--debug", action="store_true", help=argparse.SUPPRESS)

    def run(self, parsed_args):
        try:
            parser = UniquesParser(None, parsed_args)
            result = parser.all(parsed_args)
        except (FileNotFoundError, ValueError) as exc:
            console(str(exc), msg=Msg.error)
            return 1

        out_dir = parsed_args.outdir or config.get_option("out_dir", safe=False)
        for row in result:
            text = row["text"]()
            if parsed_args.print:
                console(text)
            if parsed_args.write:
                if not out_dir:
                    console("No outdir is configured", msg=Msg.error)
                    return 1
                os.makedirs(out_dir, exist_ok=True)
                path = os.path.join(out_dir, row["out_file"])
                with open(path, "w", encoding="utf-8") as handle:
                    handle.write(text)
        console("Rendered %s unique pages from %s" % (len(result), parser.path))
        return 0
