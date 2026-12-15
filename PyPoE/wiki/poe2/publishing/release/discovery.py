"""Narrow live Template:Item discovery without treating Cargo as article text."""

from collections.abc import Iterable

from PyPoE.support.diagnostics import console
from PyPoE.support.progress import report_progress
from PyPoE.wiki.poe2.gems.infobox import GEM_ITEM_CLASSES
from PyPoE.wiki.poe2.publishing.release.contracts import Projection
from PyPoE.wiki.poe2.publishing.update_api import WikiAPI


def unrelated_items(api: WikiAPI, sources: Iterable[Projection], topics: set[str]) -> set[int]:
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
            raise ValueError("Invalid Cargo response")
        previous = len(keep | skip)
        for row in rows:
            fields = row["title"]
            pid = int(fields["pid"])
            kind = fields["kind"]
            metadata = fields["metadata"]
            if pid <= 0 or (kind is not None and not isinstance(kind, str)):
                raise ValueError("Invalid Cargo item")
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
            raise ValueError("Cargo pagination did not advance")
        offset += len(rows)
    if not keep and (topics or not skip):
        raise ValueError("Empty Cargo item index")
    return skip - keep


def item_exclusions(
    api: WikiAPI, sources: list[Projection], topics: set[str], metadata: dict
) -> set[int]:
    try:
        return unrelated_items(api, sources, topics)
    except (ValueError, KeyError, TypeError):
        console("Cargo unavailable or incomplete. Using exhaustive discovery.")
        report_progress("Cargo unavailable · exhaustive discovery")
        metadata["discovery"] = "exhaustive"
        return set()
