"""Shared unique-page translation and copy after a wiki session is opened."""

from __future__ import annotations

import traceback
from collections import defaultdict
from collections.abc import Callable, Iterable, Sequence
from typing import TYPE_CHECKING, NotRequired, TypedDict

import mwparserfromhell
from rapidfuzz import fuzz

from PyPoE.cli.console import console
from PyPoE.game.formats.dat import DatRecord, RelationalReader
from PyPoE.game.storage.filesystem import FileSystem
from PyPoE.wiki.arguments import BuilderOptions

if TYPE_CHECKING:
    import mwclient


class BaseItemCacheInstance(list):
    index = {"Name": defaultdict(list)}


class FuzzyMatch(TypedDict):
    """One candidate returned by the fuzzy text lookup."""

    id: int
    text: str
    ratio: float
    i: NotRequired[int]


class UniqueCopyActions:
    """Use the source, target, and data readers supplied by the game adapter."""

    rr: RelationalReader
    rr_english: RelationalReader
    site_english: mwclient.Site
    site_other: mwclient.Site
    words: Sequence[DatRecord]
    cache: dict[str, BaseItemCacheInstance]
    parsed_args: BuilderOptions
    file_system: FileSystem
    lang: str

    def fuzzy_find_text(
        self,
        text: str,
        file_name: str,
        key: str,
        source_list: Iterable[DatRecord] | None = None,
        fuzzy_func: Callable[[str, str], float] = fuzz.partial_ratio,
    ) -> str | None:
        text = text.strip()

        if source_list is None:
            source_list = self.rr_english[file_name]

        # Try faster indexed search first and see if we get any perfect results
        if key not in self.rr_english[file_name].index:
            self.rr_english[file_name].build_index(key)
        indexed = self.rr_english[file_name].index[key][text]
        if len(indexed) == 1:
            return self.rr[file_name][indexed[0].rowid][key]

        # Try to find translation for the name using fuzzy search
        results: list[FuzzyMatch] = []
        for row in source_list:
            ratio = fuzzy_func(str(row[key]), text)
            if ratio > 90:
                results.append(
                    {
                        "id": row.rowid,
                        "text": str(row[key]),
                        "ratio": ratio,
                    }
                )

        if len(results) == 0:
            console("No matching text found for %s." % key)
            text = input("Enter translated text.\n")
            if text == "":
                console('No text specified - skipping search for "%s".' % text)
                return None
            return text
        elif len(results) >= 2:
            console("Multiple matching values found for %s\n" % key)
            for i, row in enumerate(results):
                row["i"] = i
                console("%(i)s: %(ratio)s\n%(text)s\n----------------" % row)

            try:
                correct = results[int(input("Enter index of correct translation:\n"))]
            except Exception:
                traceback.print_exc()
                return None

            return self.rr[file_name][correct["id"]][key]
        else:
            return self.rr[file_name][results[0]["id"]][key]

    def copy(self, parsed_args: BuilderOptions, pn: str) -> None:
        console("Processing %s" % pn)
        page = self.site_english.pages[pn]
        if not page.exists:
            raise Exception("Page %s not found" % pn)

        mwtext = mwparserfromhell.parse(page.text())
        for mwtemplate in mwtext.filter_templates():
            if mwtemplate.name.strip().lower() == "item":
                break
        else:
            raise Exception("Item template not found")

        console("Finding flavour text...")
        ftext: str | None = None
        if not mwtemplate.has("flavour_text_id") and mwtemplate.has("flavour_text"):
            console("Missing flavour_text_id. Trying to find flavour text in FlavourText.dat")

            ftext = self.fuzzy_find_text(
                str(mwtemplate.get("flavour_text")),
                "FlavourText.dat",
                "Text",
                fuzzy_func=fuzz.partial_ratio,
            )
            mwtemplate.get("flavour_text").value = ftext
        # Grab flavour text from other language
        elif mwtemplate.has("flavour_text_id"):
            flavour_text = self.rr["FlavourText.dat"].index["Id"][
                mwtemplate.get("flavour_text_id").value.strip()
            ]["Text"]
            if not isinstance(flavour_text, str):
                raise TypeError("FlavourText.dat row is missing its Text column")
            ftext = flavour_text

        if ftext:
            mwtemplate.get("flavour_text").value = " %s\n" % ftext.replace("\r", "").replace(
                "\n", "<br>"
            )

        # Need this for multiple things
        name = mwtemplate.get("name").value.strip()

        # Add inventory icon so it shows up correctly
        if not mwtemplate.has("inventory_icon"):
            mwtemplate.add("{0: <40}".format("inventory_icon"), name)

        # Find translated item name
        console("Finding item name...")
        new = self.fuzzy_find_text(name, "Words.dat", "Text2", source_list=self.words)
        if new is None:
            console("Didn't get an english name for this item, skipping.")
            return

        mwtemplate.get("name").value = " %s\n" % new

        # Find the correct name of the base item
        console("Finding base item...")
        if mwtemplate.has("base_item_id") or mwtemplate.has("base_item_page"):
            # TODO
            pass
        elif mwtemplate.has("base_item"):
            base = self.fuzzy_find_text(
                str(mwtemplate.get("base_item").value),
                "BaseItemTypes.dat",
                "Name",
                source_list=self.cache[mwtemplate.get("class_id").value.strip()],
            )
            if base is None:
                console("Base item is required for unique items. Skipping.")
                return

            mwtemplate.get("base_item").value = " %s\n" % base

        if parsed_args.copy_upgraded_from:
            # TODO
            pass
        else:
            # Need to copy the list or it won't be deleted properly as it deletes from itself
            for mwparam in list(mwtemplate.params):
                pname = mwparam.name.strip()
                if (
                    pname.startswith("upgraded_from") and pname != "upgraded_from_disabled"
                ) or pname in ("class"):
                    mwtemplate.remove(str(mwparam.name))

        if mwtemplate.has("drop_text") and not parsed_args.ignore_drop_text:
            console(
                "Drop text might need a translation. Current text:\n\n%s"
                % mwtemplate.get("drop_text").value.strip()
            )
            text = input("\nNew text (leave empty to copy old):\n")
            if text:
                mwtemplate.get("drop_text").value = " %s\n" % text

        if pn == name:
            page = self.site_other.pages[new]
        else:
            console("Name of page doesn't equal item name. \nOld: %s\nItem:%s" % (pn, new))
            cont = True
            while cont:
                t = "%s (%s)" % (new, input("Enter phrase for parenthesis:\n"))
                console("Is this correct?:\n%s" % t)
                cont = input("y/n?\n") != "y"
            page = self.site_other.pages[t]

        console('Saving to "%s" on other wiki...' % page.name)
        page.save("%s\n\n[[en:%s]]" % (str(mwtemplate), pn))
        console("Done.")

    def run(self, parsed_args: BuilderOptions, **kwargs: object) -> None:
        console("Parsing...")
        for item in parsed_args.page:
            self.copy(parsed_args, item)
