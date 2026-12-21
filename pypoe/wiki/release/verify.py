"""Verify the revision MediaWiki rendered and the identity Cargo actually indexed."""

from collections import defaultdict
from collections.abc import Iterable, Mapping
from typing import TypeGuard

from pypoe.export.catalog import ARTICLE_TOPICS
from pypoe.export.draft import ItemKey
from pypoe.support.progress import report_progress
from pypoe.wiki.api import SCRIPT_ERRORS, Snapshot, WikiAPI
from pypoe.wiki.poe2.article import ArticleTemplate
from pypoe.wiki.poe2.site import Rendered
from pypoe.wiki.release._errors import invalid_value
from pypoe.wiki.release.contracts import family_for
from pypoe.wiki.release.diagnostics import is_object_dict, object_list, object_row
from pypoe.wiki.request_api import send_request
lazy from pypoe.wiki.release.log import Change

_TEMPLATE_NAMESPACE = 10
_CARGO_LIMIT = 500
_DUPLICATE = object()


def _mapping_str(value: object) -> TypeGuard[Mapping[str, object]]:
    return isinstance(value, Mapping)


def _has_script_error(categories: list[object]) -> bool:
    for category in categories:
        if _mapping_str(category):
            value = category.get("category")
            if isinstance(value, str) and "Category:" + value.replace("_", " ") == SCRIPT_ERRORS:
                return True
    return False


def _parse(api: WikiAPI, expected: str, **params: str | int) -> dict[str, object]:
    result = send_request(api, "POST", action="parse", disableeditsection=1, **params)
    raw_parsed = result.get("parse")
    msg = f"{expected} did not render cleanly."
    if bool(result.get("warnings")) or not is_object_dict(raw_parsed):
        raise ValueError(msg)
    parsed = object_row(raw_parsed)
    categories = object_list(parsed.get("categories"))
    text = parsed.get("text")
    if parsed.get("title") != expected or categories is None:
        raise ValueError(msg)
    if not isinstance(text, str) or not bool(text.strip()) or parsed.get("parsewarnings") != []:
        raise ValueError(msg)
    output = Rendered()
    output.feed(text)
    if output.error or _has_script_error(categories):
        msg = f"{expected} has parser or script errors."
        raise ValueError(msg)
    return parsed


def _exact_id(value: object, expected: int) -> bool:
    return type(value) is int and value == expected


def preview_readers(api: WikiAPI, changes: Iterable[Change]) -> None:
    """Probe the installed PoE 1 templates with selected infoboxes before enabling edits.

    Raises:
        ValueError: Raised for invalid or unsupported input."""
    checked: set[tuple[object, ...]] = set()
    for change in changes:
        if change.topic not in ARTICLE_TOPICS or not change.edits_text:
            continue
        template = family_for(api.site.game, change.topic).template
        block = ArticleTemplate.read(change.text, template)
        fields = block.fields
        shape = (
            change.topic,
            fields.get("class_id"),
            fields.get("is_support"),
            "alternate_tree" in fields,
            "granted_skill" in fields,
            "base_item_id" in fields,
        )
        if shape in checked:
            continue
        parsed = _parse(
            api,
            change.title,
            title=change.title,
            text=str(block.template),
            contentmodel="wikitext",
            prop="text|templates|parsewarnings|categories",
        )
        templates = object_list(parsed.get("templates"))
        if templates is None or not any(
            _mapping_str(t)
            and t.get("title") == "Template:" + template
            and t.get("exists") is True
            and _exact_id(t.get("ns"), _TEMPLATE_NAMESPACE)
            for t in templates
        ):
            raise ValueError(
                f"{change.title} did not load Template:{template}. Check the installed reader."
            )
        checked.add(shape)


def _render(api: WikiAPI, page: Snapshot) -> None:
    parsed = _parse(
        api, page.title, oldid=page.revision, prop="text|revid|parsewarnings|categories"
    )
    if not (
        _exact_id(parsed.get("pageid"), page.page_id)
        and _exact_id(parsed.get("revid"), page.revision)
    ):
        raise ValueError(f"{page.title} did not render cleanly at revision {page.revision}.")


def _records(
    api: WikiAPI, field: str, pages: dict[int, tuple[str, str]]
) -> dict[str, tuple[str, str]]:
    table = field.split(".", maxsplit=1)[0]
    result = send_request(
        api,
        "GET",
        action="cargoquery",
        tables=table,
        fields=f"{table}._pageID=pid,{field}=value",
        where=f"{table}._pageID IN ({','.join(map(str, pages))})",
        order_by=f"{table}._ID",
        limit=_CARGO_LIMIT,
    )
    rows = object_list(result.get("cargoquery"))
    incomplete = f"Incomplete Cargo response for {table}."
    if (
        bool(result.get("warnings"))
        or "continue" in result
        or rows is None
        or len(rows) >= _CARGO_LIMIT
    ):
        raise ValueError(incomplete)
    indexed: dict[int, object] = {}
    for row in rows:
        record = row.get("title") if _mapping_str(row) else None
        if not _mapping_str(record):
            raise ValueError(incomplete)
        raw_pid = record.get("pid")
        if type(raw_pid) is not int and not isinstance(raw_pid, str):
            raise ValueError(incomplete)
        pid = int(raw_pid)
        if pid not in pages:
            raise ValueError(f"Unexpected page ID from Cargo for {table}.")
        indexed[pid] = _DUPLICATE if pid in indexed else record.get("value")
    issues: dict[str, tuple[str, str]] = {}
    for pid, (title, value) in pages.items():
        observed = indexed.get(pid)
        if observed is _DUPLICATE:
            issues[title] = ("error", f"Duplicate Cargo records in {table} for page {pid}.")
        elif observed != value:
            issues[title] = (
                "pending",
                f"Waiting for Cargo to index {field} = {value}. Run wiki verify again.",
            )
    return issues


def _cargo_target(api: WikiAPI, topic: str, page: Snapshot) -> tuple[str, str] | None:
    _render(api, page)
    family = family_for(api.site.game, topic)
    field = family.cargo
    if not bool(field):
        return None
    fields = ArticleTemplate.read(page.text, family.template).fields
    if family.template == "Item":
        item = ItemKey.from_fields(fields)
        field, identity = "items." + item.column, item.metadata
    else:
        identity = fields[field.split(".")[1]]
    if not bool(identity):
        msg = "Missing identity for the Cargo check."
        invalid_value(msg)
    return field, identity


def verify_articles(api: WikiAPI, pages: list[tuple[str, Snapshot]]) -> dict[str, tuple[str, str]]:
    """One exact render per article and one Cargo lookup per table per batch.

    Returns:
        The computed value."""
    tables: defaultdict[str, dict[int, tuple[str, str]]] = defaultdict(dict)
    issues: dict[str, tuple[str, str]] = {}
    for number, (topic, page) in enumerate(pages):
        report_progress("Checking rendered pages", number, len(pages), "articles")
        try:
            target = _cargo_target(api, topic, page)
        except (KeyError, TypeError, ValueError) as exc:
            issues[page.title] = ("error", f"Could not verify the rendered page. {exc}")
        else:
            if target is not None:
                field, identity = target
                tables[field][page.page_id] = (page.title, identity)
    for field, targets in tables.items():
        try:
            issues.update(_records(api, field, targets))
        except (KeyError, TypeError, ValueError) as exc:
            for title, _ in targets.values():
                issues[title] = ("pending", f"Could not confirm Cargo indexing. {exc}")
    return issues
