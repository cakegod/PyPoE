"""Narrow live Template:Item discovery without treating Cargo as article text."""

from collections.abc import Iterable, Mapping
from typing import TypeGuard

from pypoe.support.diagnostics import console
from pypoe.support.progress import report_progress
from pypoe.wiki.poe2.gems.infobox import GEM_ITEM_CLASSES
from pypoe.wiki.release._errors import invalid_value
from pypoe.wiki.release.diagnostics import object_list
from pypoe.wiki.request_api import send_request
lazy from pypoe.export.draft import Draft
lazy from pypoe.wiki.api import WikiAPI


def _mapping_str(value: object) -> TypeGuard[Mapping[str, object]]:
    return isinstance(value, Mapping)


def _cargo_rows(api: WikiAPI, offset: int) -> list[object]:
    report_progress("Checking Cargo identities", offset, unit="rows")
    data = send_request(
        api,
        "GET",
        action="cargoquery",
        tables="items",
        fields="items._pageID=pid,items.metadata_id=metadata,items.class_id=kind,items.rarity_id=rarity",
        order_by="items._ID",
        limit=api.list_limit,
        offset=offset,
    )
    rows = object_list(data.get("cargoquery"))
    if bool(rows is None or data.get("warnings")):
        msg = "Invalid Cargo response"
        raise ValueError(msg)
    return rows


def _item_identity(
    fields: Mapping[str, object], topics: set[str], identities: set[str]
) -> tuple[int, bool]:
    raw_pid = fields.get("pid")
    if not isinstance(raw_pid, (int, str)):
        msg = "Invalid Cargo item"
        invalid_value(msg)
    pid = int(raw_pid)
    kind = fields.get("kind")
    metadata = fields.get("metadata")
    if pid <= 0 or (kind is not None and not isinstance(kind, str)):
        msg = "Invalid Cargo item"
        raise ValueError(msg)
    if not bool(kind):
        return pid, True
    if not bool(topics) and (not isinstance(metadata, str) or not metadata.startswith("Metadata/")):
        return pid, True
    if isinstance(metadata, str) and metadata in identities:
        return pid, True
    topic = "gems" if kind in GEM_ITEM_CLASSES else "items"
    return pid, topic in topics and fields.get("rarity") != "unique"


def _classify_page(row: object, topics: set[str], identities: set[str]) -> tuple[int, bool]:
    if not _mapping_str(row):
        msg = "Invalid Cargo item"
        raise ValueError(msg)
    fields = row.get("title")
    if not _mapping_str(fields):
        msg = "Invalid Cargo item"
        raise ValueError(msg)
    return _item_identity(fields, topics, identities)


def unrelated_items(api: WikiAPI, sources: Iterable[Draft], topics: set[str]) -> set[int]:
    """Keep unknowns and duplicates. An empty topic set checks individual game IDs.

    Returns:
        The computed value.

    Raises:
        ValueError: Raised for invalid or unsupported input."""
    identities = {s.key.metadata for s in sources if bool(s.key)}
    pages: dict[int, bool] = {}
    offset = 0
    while True:
        rows = _cargo_rows(api, offset)
        previous = len(pages)
        for row in rows:
            pid, keep = _classify_page(row, topics, identities)
            pages[pid] = keep or pages.get(pid, False)
        if len(rows) < api.list_limit:
            break
        if len(pages) == previous:
            raise ValueError("Cargo pagination did not advance")
        offset += len(rows)
    if not bool(pages) or (bool(topics) and not any(pages.values())):
        raise ValueError("Empty Cargo item index")
    return {pid for pid, keep in pages.items() if not keep}


def item_exclusions(
    api: WikiAPI, sources: list[Draft], topics: set[str], metadata: dict[str, object]
) -> set[int]:
    try:
        return unrelated_items(api, sources, topics)
    except ValueError, KeyError, TypeError:
        console("Cargo unavailable or incomplete. Using exhaustive discovery.")
        report_progress("Cargo unavailable · exhaustive discovery")
        metadata["discovery"] = "exhaustive"
        return set()
