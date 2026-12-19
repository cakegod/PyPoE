"""Explain saved warnings without rerunning the export or reading a different revision."""

import json
from collections.abc import Mapping
from typing import TypeGuard, cast

from pypoe.wiki.release._errors import invalid_value


def _is_mapping(value: object) -> TypeGuard[Mapping[str, object]]:
    return isinstance(value, Mapping)


def is_object_dict(value: object) -> TypeGuard[dict[object, object]]:
    return isinstance(value, dict)


def object_row(value: object) -> dict[str, object]:
    """Validate a JSON object with string keys.

    Returns:
        A typed shallow copy of the object.

    Raises:
        ValueError: The value is not a JSON object with string keys.
    """
    if not is_object_dict(value):
        msg = "Expected a JSON object"
        raise ValueError(msg)
    result: dict[str, object] = {}
    for key, item in value.items():
        if not isinstance(key, str):
            msg = "Expected a JSON object"
            invalid_value(msg)
        result[key] = item
    return result


def _json_object(pairs: list[tuple[str, object]]) -> dict[str, object]:
    result: dict[str, object] = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"Duplicate JSON key: {key!r}")
        result[key] = value
    return result


def _invalid_number(token: str) -> None:
    raise ValueError(f"Invalid JSON number: {token}")


def load_row(data: str | bytes) -> dict[str, object]:
    """Load one JSON object while rejecting duplicate keys.

    Returns:
        The validated JSON object.

    """
    parsed = cast(
        "object",
        json.loads(data, object_pairs_hook=_json_object, parse_constant=_invalid_number),
    )
    return object_row(parsed)


def _is_list(value: object) -> TypeGuard[list[object]]:
    return isinstance(value, list)


def _is_tuple(value: object) -> TypeGuard[tuple[object, ...]]:
    return isinstance(value, tuple)


def _is_str_list(value: object) -> TypeGuard[list[str]]:
    return _is_list(value) and all(isinstance(item, str) for item in value)


def object_list(value: object) -> list[object] | None:
    """Return a shallow list of arbitrary values, or None for non-lists.

    Returns:
        The list items, or None for an invalid value.
    """
    if not _is_list(value):
        return None
    return list(value)


def string_list(value: object) -> list[str] | None:
    """Return a list of text values, or None when any item is not text.

    Returns:
        The text list, or None for an invalid value.
    """
    if not _is_list(value):
        return None
    result: list[str] = []
    for item in value:
        if not isinstance(item, str):
            return None
        result.append(item)
    return result


def string_tuple(value: object) -> tuple[str, ...] | None:
    """Return a tuple of text values, or None when any item is not text.

    Returns:
        The text tuple, or None for an invalid value.
    """
    if not _is_tuple(value):
        return None
    result: list[str] = []
    for item in value:
        if not isinstance(item, str):
            return None
        result.append(item)
    return tuple(result)


def string_lists(value: object) -> list[list[str]] | None:
    """Return a list of text lists, or None when any item is invalid.

    Returns:
        The nested text lists, or None for an invalid value.
    """
    if not _is_list(value):
        return None
    result: list[list[str]] = []
    for item in value:
        nested = string_list(item)
        if nested is None:
            return None
        result.append(nested)
    return result


IMAGE_CHANGES = {
    "size": "Different dimensions",
    "outline": "Different outline",
    "opacity": "Same outline · Opacity changed",
    "color": "Color only · Same transparency",
}


def _artwork_summary(record: Mapping[str, object]) -> str | None:
    if record.get("topic") != "artwork":
        return None
    if record.get("reason_code") == "pixel_mismatch":
        return IMAGE_CHANGES.get(str(record.get("pixel_change", "")), "Pixels differ")
    if record.get("reason_code") == "different":
        return "File differs · Check pixels"
    return None


def _review_summary(record: Mapping[str, object]) -> str:
    conflicts = record.get("conflicts")
    if _is_mapping(conflicts) and conflicts:
        return ", ".join(conflicts)[:120]
    differences = record.get("differences")
    if _is_mapping(differences) and differences and not record.get("reason"):
        return ", ".join(str(key) for key in differences)[:120]
    reason = str(record.get("reason", ""))
    if reason.startswith("Edited since "):
        return reason.partition(": ")[2] or reason
    return " ".join(reason.split())[:120]


def warning_summary(record: Mapping[str, object]) -> str:
    """One searchable line per result. Keep long values in the on-demand detail.

    Returns:
        The computed value."""
    if record.get("status") == "current" and record.get("class_id"):
        return "Currency" if record["class_id"] == "StackableCurrency" else str(record["class_id"])
    if (summary := _artwork_summary(record)) is not None:
        return summary
    if record.get("status") not in {"review", "conflict"}:
        return ""
    return _review_summary(record)


def warning_search(record: Mapping[str, object]) -> str:
    """Field names and retained values for review search, separate from display text.

    Returns:
        The computed value."""
    parts: list[str] = []
    for key in ("conflicts", "differences"):
        mapping = record.get(key)
        if not _is_mapping(mapping):
            continue
        for name, values in mapping.items():
            parts.append(str(name))
            if _is_mapping(values):
                for field in ("confirmed", "wiki", "proposed", "client"):
                    value = values.get(field)
                    if isinstance(value, str) and value:
                        parts.append(value)
    return " ".join(" ".join(parts).split())


_CONFLICT_STEPS = (
    (
        "previously matched",
        (
            "Check the article's page ID and move history. Match the game ID to the original "
            "page before comparing again. A matching title alone cannot prove a move."
        ),
    ),
    (
        "edited since ",
        (
            "This older report lacks field values. Run Compare pages again with the same "
            "build, wiki copy and confirmed edits to see all three versions."
        ),
    ),
)

_FALLBACK_STEP = (
    "Check the reported source data and the article for this build. Correct the source "
    "or article, then run Compare pages again to verify the result."
)

_REASON_STEPS = (
    (
        ("bot restrictions",),
        "any",
        "Respect the page's editing restrictions. Leave this page for a human editor.",
    ),
    (
        ("historical", "unavailable"),
        "any",
        (
            "Check the release and removal dates against Version history. For a retired item, "
            "compare with the last playable build. Keep its original stats and availability."
        ),
    ),
    (
        ("shared name", "ambiguous wiki", "target this title"),
        "any",
        (
            "Find the article with this exact game ID. Compare the candidate pages and correct "
            "duplicate IDs or the title mapping. Keep distinct variants on separate pages."
        ),
    ),
    (
        ("identity", "variant", "matches this article by id"),
        "any",
        (
            "Compare metadata_id, class_id and any skill or variant IDs. Check for a rename or "
            "a different base. Correct the article mapping before updating stats."
        ),
    ),
    (
        ("template", "ambiguous"),
        "any",
        (
            "Check for a commented or repeated template and duplicate parameters. Confirm which "
            "values belong in the active infobox before merging anything."
        ),
    ),
    (
        ("charm-slot",),
        "any",
        (
            "Check the belt's implicit list and the charm range for this build. Verify the "
            "modifier ID and range before restoring the link."
        ),
    ),
    (
        ("level", "manual"),
        "all",
        (
            "Verify drop level and required level separately. Check the item's history against "
            "the manual level exceptions in item_constants.py before changing either value."
        ),
    ),
    (
        ("no matching", ".dat"),
        "all",
        (
            "Look up the game ID in BaseItemTypes and check its link in the named table. "
            "Verify the build and item class. Missing data cannot prove a zero or an empty field."
        ),
    ),
    (
        ("item text differs",),
        "any",
        (
            "Check the changed lines below. Keep editor notes and links when updating the "
            "tooltip. If the generated wording is wrong, correct the translation first."
        ),
    ),
    (
        ("translation", "stat description"),
        "any",
        (
            "Check the stat IDs, values and conditions in this build's stat descriptions. "
            "Supply the missing translation or inputs, then regenerate and verify the wording."
        ),
    ),
    (
        ("graph", "connections"),
        "any",
        (
            "Find this ID in the matching tree or area and verify its neighbours. "
            "Preserve existing links until the export accounts for them."
        ),
    ),
)
_MODULE_STEP = (
    "Check the generated entries against the existing Lua module. Preserve local "
    "functions and validate changed IDs and counts before merging the data."
)
_TOPIC_STEPS = {
    "data": "Check the recorded row numbers and keys. Read duplicate keys by row number.",
    "areas": "Check WorldAreas, map pins and connections for this build before changing the area.",
    "site": "Verify this dependency in the wiki copy before relying on pages that use it.",
}


def _artwork_step(row: Mapping[str, object], reason: str, topic: object) -> str | None:
    if topic != "artwork":
        return None
    code = row.get("reason_code")
    if code == "pixel_mismatch":
        return (
            "Check the article and the file's other uses. If the client image is correct "
            "for all of them, upload it as a new version on the File page. For one article "
            "only, give the image a separate filename and change its link. Existing files "
            "are never overwritten automatically."
        )
    if code in {"different", "pixel_mismatch"} or "pixel" in reason or "hash" in reason:
        return (
            "Compare the client preview with the original wiki PNG. Different file hashes "
            "can come from PNG compression. Verify the artwork and its owners before "
            "replacing a shared image. This check cannot overwrite an existing file."
        )
    if code in {"unavailable", "conflict"}:
        return (
            "Check the mapped client texture and every source for this File page. "
            "Fix the export or the article link, then compare again."
        )
    return None


def _conflict_step(reason: str) -> str:
    for marker, answer in _CONFLICT_STEPS:
        if marker in reason:
            return answer
    return (
        "Compare the page again. Check the latest text against the earlier attempt "
        "before choosing a new change."
    )


def _reason_step(reason: str, topic: object) -> str:
    for markers, mode, answer in _REASON_STEPS:
        matched = (
            all(marker in reason for marker in markers)
            if mode == "all"
            else any(marker in reason for marker in markers)
        )
        if matched:
            return answer
    if "module" in reason or topic == "modules":
        return _MODULE_STEP
    if isinstance(topic, str):
        return _TOPIC_STEPS.get(topic, _FALLBACK_STEP)
    return _FALLBACK_STEP


def _next_step(row: Mapping[str, object]) -> str:
    reason = str(row.get("reason", "")).lower()
    if row["status"] == "conflict":
        return _conflict_step(reason)
    if (answer := _artwork_step(row, reason, row.get("topic"))) is not None:
        return answer
    return _reason_step(reason, row.get("topic"))


def _value(value: object) -> str:
    if value is None:
        return "(absent)"
    if isinstance(value, str):
        return value or "(blank)"
    return str(value)


_DETAIL_SKIP = frozenset(
    {
        "title",
        "reason",
        "status",
        "diff",
        "differences",
        "candidates",
        "availability",
        "wiki_excerpt",
        "client_excerpt",
        "reason_code",
        "pixel_change",
    }
)
_DETAIL_LABELS = {"game_id": "Game ID", "revision": "Wiki revision", "page_id": "Page ID"}


def _detail_candidates(row: Mapping[str, object]) -> list[str]:
    candidates = row.get("candidates")
    return ["", "Possible articles", *candidates] if _is_str_list(candidates) else []


def _detail_availability(row: Mapping[str, object]) -> list[str]:
    availability = row.get("availability")
    if not _is_mapping(availability):
        return []
    return [
        "",
        "Availability on the wiki",
        *(f"  {key}  {_value(value)}" for key, value in availability.items()),
    ]


def _detail_changes(row: Mapping[str, object]) -> list[str]:
    changes = row.get("differences")
    if not _is_mapping(changes):
        return []
    lines = ["", "Field differences · for comparison only"]
    for key, values in changes.items():
        if not _is_mapping(values):
            raise ValueError("Invalid field comparison. Reopen or regenerate the report.")
        client = values.get("client")
        lines.extend(
            (
                key,
                f"  Wiki    {_value(values.get('wiki'))}",
                f"  Client  {_value(client) if client is not None else '(not generated)'}",
            )
        )
    return lines


def _detail_excerpt(row: Mapping[str, object]) -> list[str]:
    excerpt = row.get("wiki_excerpt")
    if not isinstance(excerpt, str):
        return []
    return ["", "Wiki excerpt", excerpt, "", "Client excerpt", str(row.get("client_excerpt", ""))]


def _detail_metadata(row: Mapping[str, object]) -> list[str]:
    lines = [""]
    for key, value in row.items():
        if key not in _DETAIL_SKIP:
            lines.append(f"{_DETAIL_LABELS.get(key, key.replace('_', ' ').capitalize())}  {value}")
    return lines


def warning_detail(row: Mapping[str, object]) -> str:
    if row["status"] == "conflict" and row.get("conflicts"):
        return _conflict_detail(row)
    lines = [str(row.get("reason") or row["status"]), "", "How to resolve", _next_step(row)]
    lines.extend(_detail_candidates(row))
    lines.extend(_detail_availability(row))
    lines.extend(_detail_changes(row))
    lines.extend(_detail_excerpt(row))
    lines.extend(_detail_metadata(row))
    diff = row.get("diff")
    if isinstance(diff, str):
        lines.extend(("", diff))
    return "\n".join(lines).rstrip()


def _conflict_detail(row: Mapping[str, object]) -> str:
    """Keep the original three versions available even after the next comparison.

    Returns:
        The computed value."""
    lines = ["A wiki edit changed fields this update would overwrite. The update is blocked."]
    conflicts = row["conflicts"]
    if _is_mapping(conflicts):
        for key, values in conflicts.items():
            if not _is_mapping(values):
                continue
            lines.extend(
                (
                    "",
                    key,
                    f"  Confirmed  {_value(values.get('confirmed'))}",
                    f"  Wiki       {_value(values.get('wiki'))}",
                    f"  Proposed   {_value(values.get('proposed'))}",
                )
            )
    lines.extend(("", "How to resolve"))
    if (
        _is_mapping(row["conflicts"])
        and any(k.startswith("implicit") for k in row["conflicts"])
        and row["topic"] == "items"
    ):
        lines.append(
            "Check Missing item modifiers first. A missing modifier page can break the infobox if you restore its link."
        )
    lines.extend(
        (
            "Check each value against the game and the editor's notes. If the wiki is right, correct the export. Otherwise merge the verified fields into the article, keeping editor text. Compare again to verify the result.",
            "",
            f"Confirmed revision  {row['confirmed_revision']} · build {row['confirmed_build']}",
            f"Wiki revision       {row['revision']}",
            f"Game ID             {row['game_id']}",
            "",
            "Full diff of the blocked update",
            str(row["diff"]),
        )
    )
    return "\n".join(lines).rstrip()
