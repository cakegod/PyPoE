"""Offline unique item page builder.

The client data has no unique-to-base, unique-to-mod or flavour link. The
committed poe2db snapshot supplies those fields, so this builder does not need
the game data. It never contacts the wiki.
"""

import json
import os
from collections import OrderedDict
from pathlib import Path

from PyPoE import DATA_DIR
from PyPoE.cli.console import Msg, console
from PyPoE.cli.export_config import config
from PyPoE.wiki.poe2.items import ItemWikiCondition
from PyPoE.wiki.poe2.publisher import ExporterHandler, ExporterResult
from PyPoE.wiki.poe2.runner import BuilderCommand, output_pages

__all__ = ["UniquesHandler", "UniquesParser"]

DATA_FILE = Path(DATA_DIR) / "poe2" / "poe2db_uniques.json"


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
                "tools/release/fetch_unique_snapshot.py to create it." % self.path
            ) from exc
        except ValueError as exc:
            raise ValueError(
                'Unique data file "%s" is not valid JSON: %s' % (self.path, exc)
            ) from exc
        if not isinstance(data.get("uniques"), list):
            raise ValueError('Unique data file "%s" has no uniques list' % self.path)
        self.fetched_at = data.get("fetched_at", "")
        self.source = data.get("source", "")
        self.uniques = data["uniques"]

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
        self.parser.set_defaults(
            func=self.run, builder_command=BuilderCommand(UniquesParser, UniquesParser.all)
        )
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

    def run(self, parsed_args):
        try:
            command = parsed_args.builder_command
            parser = command.open(None, parsed_args)
            result = command.build(parser, parsed_args)
        except (FileNotFoundError, ValueError) as exc:
            console(str(exc), msg=Msg.error)
            return 1

        out_dir = parsed_args.outdir or config.option.get("out_dir")
        if parsed_args.write:
            if not out_dir:
                console("No outdir is configured", msg=Msg.error)
                return 1
            os.makedirs(out_dir, exist_ok=True)
        output_pages(result, parsed_args, out_dir)
        console(
            "Rendered %s unique pages from %s (source %s, fetched %s)"
            % (len(result), parser.path, parser.source, parser.fetched_at)
        )
        return 0
