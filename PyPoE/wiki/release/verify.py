"""Verify the revision MediaWiki rendered and the identity Cargo actually indexed."""

from collections import defaultdict
from collections.abc import Iterable

from PyPoE.export.catalog import ARTICLE_TOPICS
from PyPoE.export.draft import ItemKey
from PyPoE.support.progress import report_progress
from PyPoE.wiki.api import SCRIPT_ERRORS, Snapshot, WikiAPI
from PyPoE.wiki.poe2.article import ArticleTemplate
from PyPoE.wiki.poe2.site import Rendered
from PyPoE.wiki.release.contracts import family_for
from PyPoE.wiki.release.log import Change


def _parse(api: WikiAPI, expected: str, **params) -> dict:
    result = api._request("POST", action="parse", disableeditsection=1, **params)
    parsed = result.get("parse", {})
    if (
        result.get("warnings")
        or parsed.get("title") != expected
        or not isinstance(parsed.get("categories"), list)
        or not isinstance(parsed.get("text"), str)
        or not parsed["text"].strip()
        or parsed.get("parsewarnings") != []
    ):
        msg = f"{expected} did not render cleanly."
        raise ValueError(msg)
    output = Rendered()
    output.feed(parsed["text"])
    if output.error or any(
        "Category:" + c["category"].replace("_", " ") == SCRIPT_ERRORS for c in parsed["categories"]
    ):
        msg = f"{expected} has parser or script errors."
        raise ValueError(msg)
    return parsed


def preview_readers(api: WikiAPI, changes: Iterable[Change]) -> None:
    """Probe the installed PoE 1 templates with selected infoboxes before enabling edits."""
    checked = set()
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
        if not any(
            t.get("ns") == 10
            and t.get("title") == "Template:" + template
            and t.get("exists") is True
            for t in parsed.get("templates", ())
        ):
            msg = f"{change.title} did not load Template:{template}. Check the installed reader."
            raise ValueError(msg)
        checked.add(shape)


def _render(api: WikiAPI, page: Snapshot) -> None:
    parsed = _parse(
        api, page.title, oldid=page.revision, prop="text|revid|parsewarnings|categories"
    )
    if parsed.get("pageid") != page.page_id or parsed.get("revid") != page.revision:
        msg = f"{page.title} did not render cleanly at revision {page.revision}."
        raise ValueError(msg)


def _records(
    api: WikiAPI, field: str, pages: dict[int, tuple[str, str]]
) -> dict[str, tuple[str, str]]:
    table = field.split(".", maxsplit=1)[0]
    result = api._request(
        "GET",
        action="cargoquery",
        tables=table,
        fields=f"{table}._pageID=pid,{field}=value",
        where=f"{table}._pageID IN ({','.join(map(str, pages))})",
        order_by=f"{table}._ID",
        limit=500,
    )
    rows = result.get("cargoquery")
    if (
        result.get("warnings")
        or "continue" in result
        or not isinstance(rows, list)
        or len(rows) >= 500
    ):
        msg = f"Incomplete Cargo response for {table}."
        raise ValueError(msg)
    indexed = defaultdict(list)
    for row in rows:
        record = row["title"]
        pid = int(record["pid"])
        if pid not in pages:
            msg = f"Unexpected page ID from Cargo for {table}."
            raise ValueError(msg)
        indexed[pid].append(record["value"])
    issues = {}
    for pid, (title, value) in pages.items():
        if len(indexed[pid]) > 1:
            issues[title] = ("error", f"Duplicate Cargo records in {table} for page {pid}.")
        elif indexed[pid] != [value]:
            issues[title] = (
                "pending",
                f"Waiting for Cargo to index {field} = {value}. Run wiki verify again.",
            )
    return issues


def verify_articles(api: WikiAPI, pages: list[tuple[str, Snapshot]]) -> dict[str, tuple[str, str]]:
    """One exact render per article and one Cargo lookup per table per batch."""
    tables = defaultdict(dict)
    issues = {}
    for number, (topic, page) in enumerate(pages):
        report_progress("Checking rendered pages", number, len(pages), "articles")
        try:
            _render(api, page)
            family = family_for(api.site.game, topic)
            if field := family.cargo:
                fields = ArticleTemplate.read(page.text, family.template).fields
                if family.template == "Item":
                    item = ItemKey.from_fields(fields)
                    field, identity = "items." + item.column, item.metadata
                else:
                    identity = fields[field.split(".")[1]]
                if not identity:
                    msg = "Missing identity for the Cargo check."
                    raise ValueError(msg)
                tables[field][page.page_id] = (page.title, identity)
        except (KeyError, TypeError, ValueError) as exc:
            issues[page.title] = ("error", f"Could not verify the rendered page. {exc}")
    for field, targets in tables.items():
        try:
            issues.update(_records(api, field, targets))
        except (KeyError, TypeError, ValueError) as exc:
            for title, _ in targets.values():
                issues[title] = ("pending", f"Could not confirm Cargo indexing. {exc}")
    return issues
