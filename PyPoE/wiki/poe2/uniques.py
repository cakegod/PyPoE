"""Offline unique item page builder.

The client data has no unique-to-base, unique-to-mod or flavour link. The
committed poe2db snapshot supplies those fields, so this builder does not need
the game data. It never contacts the wiki.
"""

import json
from pathlib import Path

from PyPoE import DATA_DIR
from PyPoE.support.diagnostics import Msg, console
from PyPoE.support.names import exact_names, matching_names
from PyPoE.wiki.model import POE2, Record

DATA_FILE = Path(DATA_DIR) / "poe2" / "poe2db_uniques.json"


class UniquesParser:
    """Read the committed poe2db JSON and render one ``{{Item}}`` page each."""

    DATA_FILE = DATA_FILE

    def __init__(self, base_path, parsed_args=None, *, context=None):
        self.parsed_args = parsed_args
        path = getattr(parsed_args, "unique_file", None) or DATA_FILE
        self.path = Path(path).expanduser()
        try:
            with self.path.open(encoding="utf-8") as handle:
                data = json.load(handle)
        except FileNotFoundError as exc:
            msg = f"Unique data file not found: {self.path}. Check the path to your JSON snapshot."
            raise FileNotFoundError(msg) from exc
        except ValueError as exc:
            raise ValueError(
                'Unique data file "%s" is not valid JSON: %s' % (self.path, exc)
            ) from exc
        if not isinstance(data, dict) or not isinstance(data.get("uniques"), list):
            raise ValueError('Unique data file "%s" has no uniques list' % self.path)
        self.fetched_at = data.get("fetched_at", "")
        self.source = data.get("source", "")
        self.uniques = data["uniques"]
        for index, row in enumerate(self.uniques, 1):
            if not isinstance(row, dict) or not all(
                isinstance(row.get(key), str) and row[key].strip()
                for key in ("name", "base_item", "class_id")
            ):
                msg = f"{self.path}: unique item {index} needs a name, base_item and class_id."
                raise ValueError(msg)

            if type(row.get("is_corrupted", False)) is not bool:
                msg = f"{self.path}: unique item {index} needs a boolean is_corrupted."
                raise ValueError(msg)
            if type(row.get("jewel_limit", 1)) is not int or row.get("jewel_limit", 1) < 1:
                msg = f"{self.path}: unique item {index} needs a positive jewel_limit."
                raise ValueError(msg)
            for key in ("flavour_text", "drop_info", "review_note"):
                if not isinstance(row.get(key, ""), str):
                    msg = f"{self.path}: unique item {index} needs a string for {key}."
                    raise ValueError(msg)
            for key in ("implicit_mods", "explicit_mods"):
                mods = row.get(key, [])
                if not isinstance(mods, list) or not all(
                    isinstance(mod, str) and mod.strip() for mod in mods
                ):
                    msg = f"{self.path}: unique item {index} needs a list of non-blank strings for {key}."
                    raise ValueError(msg)

        self.aliases = data.get("aliases", {})
        self._position = {row["name"]: i for i, row in enumerate(self.uniques)}
        self.names = self._position.keys()
        if not isinstance(self.aliases, dict) or any(
            not alias.strip() or not isinstance(target, str) or target not in self.names
            for alias, target in self.aliases.items()
        ):
            msg = f"{self.path}: invalid unique aliases or unknown targets."
            raise ValueError(msg)
        self._choices = self.names | self.aliases.keys()
        if len({s.casefold() for s in self._choices}) != len(self.uniques) + len(self.aliases):
            msg = f"{self.path}: duplicate unique name or alias."
            raise ValueError(msg)

    def search(self, query):
        """Aliases are lookup keys, not separate drafts or additional search results."""
        return matching_names(self.names, query, "unique item", aliases=self.aliases)

    def _rows(self, parsed_args):
        names = getattr(parsed_args, "name", None)
        if not names:
            return self.uniques
        matches = exact_names(
            names,
            self._choices,
            getattr(parsed_args, "find_hint", "Check the name in your unique snapshot."),
        )
        # Preserve snapshot order and collapse aliases without rescanning every preview.
        positions = {self._position[self.aliases.get(name, name)] for name in matches}
        return [self.uniques[i] for i in sorted(positions)]

    @staticmethod
    def _infobox(row):
        # The Item template derives unadjusted stats and requirements from the base item.
        infobox = {
            "rarity_id": "unique",
            "name": row["name"],
            "class_id": row["class_id"],
            "base_item": row["base_item"],
        }
        for kind in ("implicit", "explicit"):
            for index, text in enumerate(row.get(f"{kind}_mods") or (), 1):
                infobox[f"{kind}{index}_text"] = text.replace("—", "-")

        if row.get("is_corrupted"):
            infobox["is_corrupted"] = "true"
        if row.get("jewel_limit"):
            infobox["jewel_limit"] = row["jewel_limit"]
        if row.get("flavour_text"):
            infobox["flavour_text"] = row["flavour_text"].replace("\n", "<br>")
        if row.get("drop_info") == "Drop disabled":
            infobox["drop_enabled"] = "false"
        elif row.get("drop_info"):
            infobox["drop_text"] = row["drop_info"]
        return infobox

    def all(self, parsed_args):
        from PyPoE.export.render import ExporterResult

        result = ExporterResult()
        rows = self._rows(parsed_args)
        if not rows:
            console("No unique items found in %s" % self.path, msg=Msg.warning)
            return result
        for row in rows:
            Record(
                "unique",
                row["name"],
                self._infobox(row),
                [row.get("review_note", "").strip()],
                title=row["name"],
            ).emit(result, POE2, parsed_args)
        return result
