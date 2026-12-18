"""Narrow live Template:Item discovery without treating Cargo as article text."""

from collections.abc import Iterable

from PyPoE.export.draft import Draft
from PyPoE.support.diagnostics import console
from PyPoE.support.progress import report_progress
from PyPoE.wiki.api import WikiAPI
from PyPoE.wiki.poe2.gems.infobox import GEM_ITEM_CLASSES


def unrelated_items(api: WikiAPI, sources: Iterable[Draft], topics: set[str]) -> set[int]:
    """Keep unknowns and duplicates. An empty topic set checks individual game IDs."""
    identities = {s.key.metadata for s in sources if s.key}
    keep: set[int] = set()
    skip: set[int] = set()
    offset = 0
    while True:
        report_progress("Checking Cargo identities", offset, unit="rows")
        data = api._request(
            "GET",
            action="cargoquery",
            tables="items",
            fields="items._pageID=pid,items.metadata_id=metadata,items.class_id=kind,items.rarity_id=rarity",
            order_by="items._ID",
            limit=api.list_limit,
            offset=offset,
        )
        rows = data["cargoquery"]
        if not isinstance(rows, list) or data.get("warnings"):
            msg = "Invalid Cargo response"
            raise ValueError(msg)
        previous = len(keep | skip)
        for row in rows:
            fields = row["title"]
            pid = int(fields["pid"])
            kind = fields["kind"]
            metadata = fields["metadata"]
            if pid <= 0 or (kind is not None and not isinstance(kind, str)):
                msg = "Invalid Cargo item"
                raise ValueError(msg)
            topic = "gems" if kind in GEM_ITEM_CLASSES else "items"
            if (
                not kind
                or (
                    not topics
                    and (not isinstance(metadata, str) or not metadata.startswith("Metadata/"))
                )
                or metadata in identities
                or (topic in topics and fields["rarity"] != "unique")
            ):
                keep.add(pid)
            else:
                skip.add(pid)
        if len(rows) < api.list_limit:
            break
        if len(keep | skip) == previous:
            msg = "Cargo pagination did not advance"
            raise ValueError(msg)
        offset += len(rows)
    if not keep and (topics or not skip):
        msg = "Empty Cargo item index"
        raise ValueError(msg)
    return skip - keep


def item_exclusions(
    api: WikiAPI, sources: list[Draft], topics: set[str], metadata: dict
) -> set[int]:
    try:
        return unrelated_items(api, sources, topics)
    except (ValueError, KeyError, TypeError):
        console("Cargo unavailable or incomplete. Using exhaustive discovery.")
        report_progress("Cargo unavailable · exhaustive discovery")
        metadata["discovery"] = "exhaustive"
        return set()
