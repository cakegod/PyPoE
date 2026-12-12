"""Reconcile wiki coverage in both directions, including maintenance work."""

import re
from collections import defaultdict
from collections.abc import Iterable
from pathlib import Path

from PyPoE.wiki.poe2.article import ArticleTemplate
from PyPoE.wiki.poe2.release import FAMILIES, ItemIndex, Match, Projection
from PyPoE.wiki.poe2.release_log import Change, ReleaseLog
from PyPoE.wiki.poe2.update_api import Snapshot, WikiAPI

_TASK = re.compile(
    r"\{\{\s*(?:Template:)?(?:todo|stub|needs? (?:update|verification|image|cleanup)|outdated|"
    r"verify|fact|citation needed|incomplete|cleanup|missing (?:information|data))(?=[\s|}])"
    r"[^}]*\}\}|<!--\s*(?:TODO|FIXME)\b.*?-->",
    re.IGNORECASE | re.DOTALL,
)
_DATA = {
    rule.namespace: topic for topic, rule in FAMILIES.items() if rule.namespace not in (0, 828)
}


def _discover(api: WikiAPI, topics: set[str]) -> Iterable[str]:
    if "todos" in topics:
        # Scan main-space too: not all TODOs are transclusions or category members.
        for namespace in (0, *_DATA):
            for page in api.listings(
                "allpages", apnamespace=namespace, apfilterredir="nonredirects", aplimit=500
            ):
                yield page["title"]
    elif topics.intersection({"gems", "items"}):
        for page in api.listings(
            "embeddedin",
            eititle="Template:Item",
            einamespace=0,
            eifilterredir="nonredirects",
            eilimit=500,
        ):
            yield page["title"]


def _reference(page: Snapshot, source: Projection, log: ReleaseLog) -> None:
    if page.missing:
        log.note(
            source.topic,
            "missing",
            page.title,
            "Reference item absent on wiki. Confirm the current base and modifiers.",
        )
        return
    try:
        current = ArticleTemplate.read(page.text).fields
        generated = ArticleTemplate.read(source.text).fields
        keys = set(generated) | {
            k for k in current if re.fullmatch(r"(?:implicit|explicit)\d+_text", k)
        }
        changed = sorted(k for k in keys if current.get(k) != generated.get(k))
    except ValueError as exc:
        log.note(source.topic, "review", page.title, str(exc))
        return
    if changed:
        log.note(
            source.topic,
            "review",
            page.title,
            "Differences from the unversioned PoE2DB reference",
            fields=changed,
            revision=page.revision,
        )
    else:
        log.note(source.topic, "reference_match", page.title, revision=page.revision)


def _module(page: Snapshot, source: Projection, log: ReleaseLog) -> None:
    if page.text.rstrip() == source.text:
        log.note(source.topic, "current", page.title, revision=page.revision)
        return
    folder = log.directory / "modules"
    folder.mkdir(exist_ok=True)
    name = re.sub(r"[^\w.-]", "_", source.title) + ".lua"
    (folder / name).write_text(source.text, encoding="utf-8")
    log.note(
        source.topic,
        "missing" if page.missing else "review",
        page.title,
        "Generated Lua data needs a site maintainer",
        file=str(Path("modules") / name),
        revision=page.revision,
    )


def _compare(match: Match, log: ReleaseLog, create: bool) -> Change | None:
    source, page = match.projection, match.page
    topic = source.topic
    if match.reason or source.hold or page is None:
        log.note(
            topic,
            "review",
            source.title,
            match.reason or source.hold or "Invalid wiki title or redirect",
        )
        return None
    if topic == "uniques":
        _reference(page, source, log)
        return None
    if topic == "modules":
        _module(page, source, log)
        return None
    previous = log.baseline.records.get(source.identity)
    if previous and previous.current(source, page):
        log.note(topic, "current", page.title, revision=page.revision)
        return None
    if previous and previous.page_id != page.page_id:
        log.note(
            topic,
            "conflict",
            page.title,
            f"Previously matched {previous.title} (page {previous.page_id}). Confirm the new target.",
        )
        return None
    if page.missing and not create:
        log.note(topic, "missing", page.title, "No article. Allow creation with --create.")
        return None
    try:
        proposed = source.merge(page)
    except ValueError as exc:
        log.note(topic, "review", page.title, str(exc), revision=page.revision)
        return None
    if proposed == page.text:
        log.baseline.confirm(source, page)
        log.note(topic, "current", page.title, revision=page.revision)
        return None
    change = Change(topic, page, proposed, source)
    return change if log.propose(change) else None


def compare_wiki(
    api: WikiAPI, log: ReleaseLog, sources: Iterable[Projection], topics: set[str], *, create: bool
) -> dict[str, list[Change]]:
    ready = []
    for source in sources:
        if not source.title.strip() or re.search(
            r"[\n\r#|\[\]{}<>]|\b(?:DNT|UNUSED)\b", source.title
        ):
            log.note(
                source.topic,
                "review",
                source.title,
                source.hold or "Invalid or internal game title",
            )
        else:
            ready.append(source)
    delta, absent = log.baseline.compare(ready)
    log.metadata["client_delta"] = delta
    for topic, record in absent:
        if not log.counts[topic]["error"]:
            log.note(
                topic,
                "unmatched",
                record.title,
                f"Last confirmed in {record.build}. Check removal or a changed game ID.",
                revision=record.revision,
            )
    titles = dict.fromkeys(_discover(api, topics))
    titles.update(dict.fromkeys(source.title for source in ready))
    pages = api.snapshots(titles)
    unique = {page.page_id: page for page in pages.values() if page and not page.missing}
    index = ItemIndex()
    for page in unique.values():
        if page.namespace == 0 and "{{" in page.text:
            index.add(page)
        if page.model == "wikitext":
            for task in _TASK.finditer(page.text):
                log.note(
                    "todos",
                    "todo",
                    page.title,
                    " ".join(task[0].split())[:500],
                    revision=page.revision,
                    line=page.text.count("\n", 0, task.start()) + 1,
                )
    changes: dict[str, list[Change]] = defaultdict(list)
    matched = set()
    for match in index.resolve(ready, pages):
        if match.page and not match.page.missing:
            matched.add(match.page.page_id)
        if change := _compare(match, log, create):
            changes[change.topic].append(change)
    if "todos" in topics:
        for page_id in unique.keys() - matched:
            page = unique[page_id]
            topic = _DATA.get(page.namespace)
            if page.namespace == 0:
                if re.search(r"\{\{\s*(?:Template:)?Item\s*[|}]", page.text, re.I):
                    topic = "items"
                elif re.search(r"\{\{\s*MonsterBox\s*[|}]", page.text, re.I):
                    topic = "monsters"
            if topic and (topic in topics or topic == "monsters"):
                log.note(
                    topic,
                    "unmatched",
                    page.title,
                    "Wiki page without a matching export. Check for renamed, historical or unsupported data.",
                    revision=page.revision,
                )
    log.metadata["wiki"] = {
        "endpoint": log.metadata["wiki"],
        "pages_read": len(unique),
        "pages_matched": len(matched),
    }
    log.baseline.commit()
    return dict(changes)
