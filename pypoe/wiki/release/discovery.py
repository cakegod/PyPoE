"""Narrow live Template:Item discovery without treating Cargo as article text."""

from collections.abc import Iterable, Mapping
from typing import TypeGuard

from pypoe.export.draft import Draft
from pypoe.support.diagnostics import console
from pypoe.support.progress import report_progress
from pypoe.wiki.api import WikiAPI
from pypoe.wiki.poe2.gems.infobox import GEM_ITEM_CLASSES
from pypoe.wiki.release._errors import invalid_value
from pypoe.wiki.release.diagnostics import object_list
from pypoe.wiki.request_api import send_request


def _mapping_str(value: object) -> TypeGuard[Mapping[str, object]]:
    return isinstance(value, Mapping)


def unrelated_items(api: WikiAPI, sources: Iterable[Draft], topics: set[str]) -> set[int]:
    """Keep unknowns and duplicates. An empty topic set checks individual game IDs.

    Returns:
        The computed value.

    Raises:
        ValueError: Raised for invalid or unsupported input."""
    identities = {s.key.metadata for s in sources if s.key}
    keep: set[int] = set()
    skip: set[int] = set()
    offset = 0
    while True:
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
        if rows is None or data.get("warnings"):
            msg = "Invalid Cargo response"
            raise ValueError(msg)
        previous = len(keep | skip)
        for row in rows:
            if not _mapping_str(row):
                msg = "Invalid Cargo item"
                raise ValueError(msg)
            fields_value = row.get("title")
            if not _mapping_str(fields_value):
                msg = "Invalid Cargo item"
                raise ValueError(msg)
            fields = fields_value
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
            topic = "gems" if kind in GEM_ITEM_CLASSES else "items"
            rarity = fields.get("rarity")
            invalid_metadata = not topics and (
                not isinstance(metadata, str) or not metadata.startswith("Metadata/")
            )
            known_metadata = isinstance(metadata, str) and metadata in identities
            relevant_topic = topic in topics and rarity != "unique"
            if not kind or invalid_metadata or known_metadata or relevant_topic:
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
    api: WikiAPI, sources: list[Draft], topics: set[str], metadata: dict[str, object]
) -> set[int]:
    try:
        return unrelated_items(api, sources, topics)
    except (ValueError, KeyError, TypeError):
        console("Cargo unavailable or incomplete. Using exhaustive discovery.")
        report_progress("Cargo unavailable · exhaustive discovery")
        metadata["discovery"] = "exhaustive"
        return set()
