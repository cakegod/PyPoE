"""Translate unique item pages and publish them through the regular export pipeline."""

from collections import defaultdict

import mwclient
import mwparserfromhell
from rapidfuzz import fuzz

from PyPoE.cli.config import ConfigError
from PyPoE.cli.core import console
from PyPoE.cli.exporter.wiki_common.handler import ExporterHandler
from PyPoE.cli.exporter.wiki_common.model import Export
from PyPoE.cli.exporter.wiki_common.parser import WikiParser


class UniqueCommand(ExporterHandler):
    def __init__(self, sub_parser):
        self.parser = sub_parser.add_parser("unique", help="Unique item administrative utilities")
        self.parser.set_defaults(func=self._help)
        copy = self.parser.add_subparsers().add_parser(
            "copy", help="Translate unique items from the English wiki"
        )
        self.add_default_parsers(copy, cls=self.parser_type, func=self.parser_type.run)
        copy.set_defaults(wiki=True)
        copy.add_argument("-en-w-u", "--english-wiki-user", dest="en_user", default="")
        copy.add_argument(
            "-en-w-p", "-en-w-pw", "--english-wiki-password", dest="en_password", default=""
        )
        copy.add_argument("-uf", "-cuf", "-c-uf", "--copy-upgraded-from", action="store_true")
        copy.add_argument(
            "--ignore-drop-text", action="store_true", help="Keep the English drop text"
        )
        copy.add_argument("page", nargs="+", help="Source page of the unique item")


class UniqueParser(WikiParser):
    word_list_key: str
    item_class_key: str

    def run(self, args):
        if self.lang == "English":
            raise ConfigError("Choose a destination language other than English.")
        if not (args.wiki_url or self.target.sites.get(self.lang)):
            raise ConfigError("Specify the destination wiki using --wiki-url.")
        source = mwclient.Site(self.target.sites["English"], path="/", scheme="https")
        if args.en_user:
            source.login(args.en_user, args.en_password)

        self.words = [
            row
            for row in self.english["Words.dat"]
            if row[self.word_list_key] == self.specification.constants.WORDLISTS.UNIQUE_ITEM
        ]
        self.bases = defaultdict(list)
        for row in self.english["BaseItemTypes.dat"]:
            self.bases[row[self.item_class_key]["Id"]].append(row)

        return [item for name in args.page if (item := self.copy(source.pages[name], args))]

    def translate(self, text, table, column, candidates=None):
        """Locate the English row, then use its row ID in the localized table."""
        text = str(text).strip()
        rows = self.english[table]
        matches = rows.index_for(column).get(text, ())
        if len(matches) == 1:
            return self.rr[table][matches[0].rowid][column]

        if candidates is None:
            candidates = rows
        choices = [
            (score, row)
            for row in candidates
            if (score := fuzz.partial_ratio(row[column], text)) > 90
        ]
        if not choices:
            return input(f'Enter translation for "{text}" or leave blank to skip:\n') or None
        index = 0
        if len(choices) > 1:
            for index, (score, row) in enumerate(choices):
                console(f"{index}  {score:.1f}%  {row[column]}")
            index = int(input("Enter index of correct translation:\n"))
        return self.rr[table][choices[index][1].rowid][column]

    def copy(self, page, args) -> Export | None:
        if not page.exists:
            raise ValueError(f"Page {page.name} not found")
        code = mwparserfromhell.parse(page.text())
        item = next((t for t in code.ifilter_templates() if t.name.strip().lower() == "item"), None)
        if item is None:
            raise ValueError(f"Item template not found on {page.name}")

        original = item.get("name").value.strip()
        name = self.translate(original, "Words.dat", "Text2", self.words)
        if not name:
            return None
        item.get("name").value = f" {name}\n"
        if not item.has("inventory_icon"):
            item.add("inventory_icon".ljust(40), original)

        flavour = None
        if item.has("flavour_text_id"):
            key = item.get("flavour_text_id").value.strip()
            flavour = self.rr["FlavourText.dat"].index_for("Id")[key]["Text"]
        elif item.has("flavour_text"):
            flavour = self.translate(item.get("flavour_text").value, "FlavourText.dat", "Text")
        if flavour:
            item.add("flavour_text", " " + "<br>".join(flavour.splitlines()) + "\n")

        if item.has("base_item") and not (item.has("base_item_id") or item.has("base_item_page")):
            bases = self.bases[item.get("class_id").value.strip()]
            base = self.translate(item.get("base_item").value, "BaseItemTypes.dat", "Name", bases)
            if not base:
                return None
            item.get("base_item").value = f" {base}\n"

        if not args.copy_upgraded_from:
            for param in list(item.params):
                key = param.name.strip()
                if key == "class" or (
                    key.startswith("upgraded_from") and key != "upgraded_from_disabled"
                ):
                    item.remove(param)

        if item.has("drop_text") and not args.ignore_drop_text:
            drop = item.get("drop_text")
            console(drop.value.strip())
            text = input("New drop text (leave empty to copy old):\n")
            if text:
                drop.value = f" {text}\n"

        title = name
        if page.name != original:
            while True:
                suffix = input(f'Enter a qualifier for "{name}" (source "{page.name}"):\n')
                title = f"{name} ({suffix})"
                if input(f"Use {title}? [y/n]\n") == "y":
                    break
        return Export(
            page=title,
            filename=f"item_{title}.txt",
            content=f"{item}\n\n[[en:{page.name}]]",
            summary="Translate unique item from the English wiki",
        )
