"""Offline unique item page builder.

The client data has no unique-to-base, unique-to-mod or flavour link. The
committed poe2db snapshot supplies those fields, so this builder does not need
the game data. It never contacts the wiki.
"""

import json
from pathlib import Path

from PyPoE import DATA_DIR
from PyPoE.cli.console import Msg, console
from PyPoE.support.names import suggestion

DATA_FILE = Path(DATA_DIR) / "poe2" / "poe2db_uniques.json"


class UniquesParser:
    """Read the committed poe2db JSON and render one ``{{Item}}`` page each."""

    DATA_FILE = DATA_FILE

    def __init__(self, base_path, parsed_args=None):
        self.parsed_args = parsed_args
        path = getattr(parsed_args, "unique_file", None) or DATA_FILE
        self.path = Path(path).expanduser()
        try:
            with self.path.open(encoding="utf-8") as handle:
                data = json.load(handle)
        except FileNotFoundError as exc:
            raise FileNotFoundError(
                f"Unique data file not found: {self.path}. Use --snapshot FILE to select another."
            ) from exc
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
                isinstance(row.get(key), str) and row[key]
                for key in ("name", "base_item", "class_id")
            ):
                raise ValueError(
                    f"{self.path}: unique item {index} needs a name, base_item and class_id."
                )

    @property
    def names(self) -> set[str]:
        return {row["name"] for row in self.uniques}

    def _rows(self, parsed_args):
        names = getattr(parsed_args, "name", []) or []
        rows = self.uniques
        if names:
            available = self.names
            missing = [name for name in names if name not in available]
            if missing:
                hint = suggestion(" ".join(missing), available)
                raise ValueError(
                    f"No matching export for {', '.join(missing)}.{hint}\n"
                    "Run pypoe data uniques to list exact names. Quote names containing spaces."
                )
            requested = set(names)
            rows = [row for row in rows if row["name"] in requested]
        return rows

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

        if row.get("flavour_text"):
            infobox["flavour_text"] = row["flavour_text"].replace("\n", "<br>")
        if row.get("drop_info"):
            infobox["drop_text"] = row["drop_info"]
        return infobox

    def all(self, parsed_args):
        from PyPoE.wiki.poe2.items import ItemWikiCondition
        from PyPoE.wiki.poe2.page import ExporterResult

        result = ExporterResult()
        rows = self._rows(parsed_args)
        if not rows:
            console("No unique items found in %s" % self.path, msg=Msg.warning)
            return result
        for row in rows:
            result.add_template(
                ItemWikiCondition(self._infobox(row), parsed_args),
                title=row["name"],
                out_file=f"unique_{row['name'].replace('/', '_')}.txt",
            )
        return result
