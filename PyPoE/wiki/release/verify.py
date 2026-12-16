"""Verify the revision MediaWiki rendered and the identity Cargo actually indexed."""

from collections import defaultdict

from PyPoE.export.draft import item_identity
from PyPoE.support.progress import report_progress
from PyPoE.wiki.api import SCRIPT_ERRORS, Snapshot, WikiAPI
from PyPoE.wiki.poe2.article import ArticleTemplate
from PyPoE.wiki.poe2.site import Rendered
from PyPoE.wiki.release.contracts import family_for


def _render(api: WikiAPI, page: Snapshot) -> None:
    result = api._request(
        "POST",
        action="parse",
        oldid=page.revision,
        prop="text|revid|parsewarnings|categories",
        disableeditsection=1,
    )
    parsed = result.get("parse", {})
    if (
        result.get("warnings")
        or parsed.get("pageid") != page.page_id
        or parsed.get("revid") != page.revision
        or parsed.get("title") != page.title
        or not isinstance(parsed.get("categories"), list)
        or not parsed.get("text")
        or parsed.get("parsewarnings") != []
    ):
        raise ValueError(f"{page.title} did not render cleanly at revision {page.revision}.")
    output = Rendered()
    output.feed(parsed["text"])
    if output.error or any(
        "Category:" + c["category"].replace("_", " ") == SCRIPT_ERRORS for c in parsed["categories"]
    ):
        raise ValueError("The rendered page has parser or script errors.")


def _records(
    api: WikiAPI, field: str, pages: dict[int, tuple[str, str]]
) -> dict[str, tuple[str, str]]:
    table = field.split(".")[0]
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
        raise ValueError(f"Incomplete Cargo response for {table}.")
    indexed = defaultdict(list)
    for row in rows:
        record = row["title"]
        pid = int(record["pid"])
        if pid not in pages:
            raise ValueError(f"Unexpected page ID from Cargo for {table}.")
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
                if api.site.game == 1 and topic == "gems" and "base_item_id" in fields:
                    field = "items.base_item_id"
                key = field.split(".")[1]
                identity = item_identity(fields) if family.template == "Item" else fields[key]
                if not identity:
                    raise ValueError("Missing identity for the Cargo check.")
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
