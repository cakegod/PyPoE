"""Reconcile wiki coverage in both directions, including maintenance work."""

from __future__ import annotations

import re
from collections import defaultdict
from collections.abc import Callable, Iterable
from hashlib import sha256
from pathlib import Path

from PyPoE.support.progress import report_progress
from PyPoE.wiki.poe2.article import ArticleTemplate
from PyPoE.wiki.poe2.publishing.article_review import article_diff
from PyPoE.wiki.poe2.publishing.audit import DATA_NAMESPACES, discover, tasks
from PyPoE.wiki.poe2.publishing.release.contracts import ItemIndex, Match, Projection
from PyPoE.wiki.poe2.publishing.release.log import Change, ReleaseLog
from PyPoE.wiki.poe2.publishing.release.selection import Selection
from PyPoE.wiki.poe2.publishing.release.shared_icons import link_icon
from PyPoE.wiki.poe2.publishing.release.tooltips import TOOLTIPS, TooltipReview
from PyPoE.wiki.poe2.publishing.update_api import Snapshot, WikiAPI
from PyPoE.wiki.poe2.publishing.wiki_snapshot import NAMESPACES
from PyPoE.wiki.poe2.site.item import item_issues, stored_modifiers
from PyPoE.wiki.poe2.site.tags import TITLE as TAGS_TITLE
from PyPoE.wiki.poe2.site.tags import merge_tags
from PyPoE.wiki.poe2.titles import normalize_title


def _discover(api: WikiAPI, topics: set[str]) -> Iterable[str]:
    if "todos" in topics:
        # Scan main-space too: not all TODOs are transclusions or category members.
        yield from discover(api, NAMESPACES)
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
    if (
        normalize_title(page.title) != normalize_title(source.title)
        or page.namespace != 828
        or (not page.missing and page.model != "Scribunto")
    ):
        log.note(
            source.topic,
            "review",
            source.title,
            "Expected a direct Scribunto module target",
            revision=page.revision,
        )
        return
    text = source.text
    if page.title == TAGS_TITLE and not page.missing:
        try:
            text = merge_tags(page.text, text)
        except ValueError as exc:
            log.note(source.topic, "review", page.title, str(exc), revision=page.revision)
            return
    if page.text.rstrip() == text.rstrip():
        log.note(source.topic, "current", page.title, revision=page.revision)
        return
    folder = log.directory / "modules"
    folder.mkdir(exist_ok=True)
    stem = re.sub(r"[^\w.-]", "_", source.title)[:120]
    digest = sha256(source.title.encode()).hexdigest()[:16]
    name = f"{stem}-{digest}.lua"
    (folder / name).write_text(text, encoding="utf-8", newline="")
    log.note(
        source.topic,
        "missing" if page.missing else "review",
        page.title,
        "Generated Lua data needs a site maintainer",
        file=str(Path("modules") / name),
        diff=article_diff(page.text, text),
        revision=page.revision,
    )


def _compare(
    match: Match, log: ReleaseLog, create: bool, selection: Selection | None
) -> Change | None:
    source, page = match.projection, match.page
    topic = source.topic
    title = page.title if page else source.title
    expected = None
    if selection is not None:
        expected = selection.pending.get(title)
        if expected is None or expected.topic != topic:
            return None
    if match.reason or source.hold or page is None:
        log.note(
            topic,
            "review",
            page.title if page else source.title,
            match.reason or source.hold or "Invalid wiki title or redirect",
            game_id=source.identity[1],
        )
        return None
    if topic == "uniques":
        _reference(page, source, log)
        return None
    if topic == "modules":
        _module(page, source, log)
        return None
    previous = log.baseline.records.get(source.identity)
    # Previously confirmed articles can still contain editor text that needs
    # a comparison, even if an unrelated field was saved on this revision.
    check_text = topic == "items" and any(key in source.text for key in TOOLTIPS)
    if not check_text and expected is None and previous and previous.current(source, page):
        # A text checkpoint cannot vouch for the existence of files on the wiki.
        return Change(topic, page, page.text, source)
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
        tooltips = TooltipReview(log.baseline.item_text(source)) if check_text else None
        proposed = source.merge(page, tooltips=tooltips)
        if expected and (
            icon := expected.reuse_icon.name if expected.reuse_icon else expected.shared_icon
        ):
            proposed = link_icon(proposed, icon)
    except ValueError as exc:
        log.note(
            topic,
            "review",
            page.title,
            str(exc),
            revision=page.revision,
            game_id=source.identity[1],
        )
        return None
    if selection is not None:
        if expected is None or not expected.matches(page, proposed):
            return None
        del selection.pending[title]
    return Change(
        topic,
        page,
        proposed,
        source,
        expected.uploads if expected and log.publish else (),
        shared_icon=expected.shared_icon if expected else "",
        reuse_icon=expected.reuse_icon if expected else None,
        tooltip_diff=(
            "\n".join(tooltips.differences.values()) if tooltips and selection is None else ""
        ),
    )


def _check_dependencies(
    api: WikiAPI,
    candidates: list[Change],
    log: ReleaseLog,
    *,
    missing_implicit: bool,
    reviewed: bool,
) -> list[Change]:
    # Check the final merged wikitext. A reviewed subset must not cause
    # dependency reads or publication decisions for unmarked articles.
    if missing_implicit:
        ids = {c.title: ArticleTemplate.read(c.text, "Mod").fields["id"] for c in candidates}
        counts = stored_modifiers(api, set(ids.values()))
        issues = {
            title: f"Cargo already stores {mid}. Check its page and redirects before creating it."
            for title, mid in ids.items()
            if counts[mid]
        }
    else:
        issues = item_issues(api, {c.title: c.text for c in candidates if c.topic == "items"})
    if not issues:
        return candidates
    ready = []
    for change in candidates:
        if reason := issues.get(change.title):
            log.note(
                change.topic,
                "conflict" if reviewed else "review",
                change.title,
                reason,
                revision=change.base.revision,
            )
        else:
            ready.append(change)
    if reviewed:
        for change in ready:
            log.note(change.topic, "blocked", change.title, "Reviewed batch failed preflight")
        return []
    return ready


def _recheck_script_errors(api: WikiAPI, log: ReleaseLog) -> None:
    held = sorted(title for title, entry in log.last.items() if entry.get("script_error"))
    if not held:
        return
    errors: set[str] = set()
    api.snapshots(held, script_errors=errors)
    for title in held:
        if title not in errors:
            del log.last[title]["script_error"]


def compare_wiki(
    api: WikiAPI,
    log: ReleaseLog,
    sources: Iterable[Projection],
    topics: set[str],
    *,
    create: bool,
    missing_implicit: bool = False,
    selection: Selection | None = None,
    item_pages: Iterable[Snapshot] | None = None,
    dependency_api: WikiAPI | None = None,
    check_artwork: Callable[[list[Change]], Iterable[Change]] | None = None,
) -> dict[str, list[Change]]:
    if dependency_api is not None:
        _recheck_script_errors(dependency_api, log)
    ready = []
    for source in sources:
        if not source.title.strip() or re.search(
            r"[\n\r#|\[\]{}<>]|\b(?:DNT|UNUSED)\b", source.title
        ):
            if selection is not None:
                continue
            log.note(
                source.topic,
                "review",
                source.title,
                source.hold or "Invalid or internal game title",
            )
        else:
            ready.append(source)
    # The dependency scan cannot establish that an unrelated mod was removed.
    delta, absent = log.baseline.compare(ready, set() if missing_implicit else topics)
    log.metadata["client_delta"] = delta
    unavailable = {topic for topic, counts in delta.items() if set(counts) == {"not_compared"}}
    if selection is None:
        for topic in sorted(unavailable):
            count = delta[topic]["not_compared"]
            log.note(
                topic,
                "review",
                topic,
                f"No usable client data: {count:,} previous records not compared",
            )
    for topic, record in absent:
        if selection is None and not log.counts[topic]["error"]:
            log.note(
                topic,
                "unmatched",
                record.title,
                f"Last confirmed in {record.build}. Check removal or a changed game ID.",
                revision=record.revision,
            )
    batch = []
    for source in ready:
        if source.local_only:
            if selection is None:
                log.note(
                    source.topic,
                    "review" if source.hold else "internal",
                    source.title,
                    source.hold or source.local_only,
                    game_id=source.identity[1],
                )
        elif selection is None or selection.includes(source.topic, source.title):
            batch.append(source)
    total = len(batch)
    report_progress(
        "Checking marked pages" if selection else "Discovering wiki pages", 0, total, "records"
    )
    pages: dict[str, Snapshot | None] = {}
    if item_pages is not None:
        pages.update((page.title, page) for page in item_pages)
    titles = dict.fromkeys(_discover(api, topics)) if item_pages is None else {}
    if selection:
        # Use the actual reviewed wiki title for ID matches, including renamed
        # and shared-name items. Other topics must still resolve their aliases.
        titles.update(
            dict.fromkeys(
                title for title, row in selection.pending.items() if row.topic in {"items", "gems"}
            )
        )
    for source in batch:
        if selection and source.topic in {"items", "gems"}:
            continue
        if not source.match_only and source.title not in pages:
            titles[source.title] = None
    if item_pages is not None or selection:
        log.metadata["direct_lookups"] = len(titles)
    direct = api.snapshots(titles) if titles else {}
    if selection and item_pages is not None:
        # Keep the direct reads as edit bases. A contradictory second read must
        # not silently displace a competing identity by title or by page ID.
        if direct.keys() != titles.keys():
            raise ValueError("Incomplete reviewed wiki lookup. Preview again.")
        by_id = {page.page_id: page for page in pages.values() if page}
        for title, page in direct.items():
            previous = pages.get(title)
            if previous and (not page or not previous.same_revision(page)):
                raise ValueError(f"{title} changed during preflight. Preview again.")
            if (
                page
                and not page.missing
                and previous is None
                and title in selection.pending
                and selection.pending[title].topic in {"items", "gems"}
            ):
                raise ValueError(f"{title} is missing from the item index. Preview again.")
            if (
                page
                and not page.missing
                and not by_id.setdefault(page.page_id, page).same_revision(page)
            ):
                raise ValueError(f"Conflicting page ID for {title}. Preview again.")
    pages.update(direct)
    if selection:
        # A proposed creation can come back with normalized casing or spaces.
        for source in batch:
            if source.key and source.title not in pages:
                pages[source.title] = direct.get(normalize_title(source.title)[0])
    unique = {page.page_id: page for page in pages.values() if page and not page.missing}
    index = ItemIndex()
    items = topics.intersection({"items", "gems"})
    for number, page in enumerate(unique.values()):
        report_progress("Indexing wiki", number, len(unique), "pages")
        if items and page.namespace == 0 and "{{" in page.text:
            index.add(page)
        if "todos" in topics and page.model in {"wikitext", "Scribunto"}:
            for line, task in tasks(page.text):
                log.note(
                    "todos",
                    "todo",
                    page.title,
                    task,
                    revision=page.revision,
                    line=line,
                )
    changes: dict[str, list[Change]] = defaultdict(list)
    candidates: list[Change] = []
    proposed = 0
    matched = set()
    unmatched = 0
    for number, match in enumerate(index.resolve(batch, pages, inventory=ready)):
        report_progress(
            "Comparing",
            number,
            total,
            "records",
            detail=f"{proposed:,} text changes · {unmatched:,} unmatched",
        )
        if (
            selection
            and match.projection.key
            and match.page
            and direct.get(match.page.title) is not match.page
        ):
            # Competing identities can block a change, never authorize one.
            continue
        if match.page and not match.page.missing:
            matched.add(match.page.page_id)
        else:
            unmatched += 1
        if change := _compare(match, log, create, selection):
            if missing_implicit and not change.base.missing:
                log.note("mods", "present", change.title, revision=change.base.revision)
                continue
            candidates.append(change)
            proposed += change.edits_text
    if dependency_api is not None and (missing_implicit or "items" in topics):
        candidates = _check_dependencies(
            dependency_api,
            candidates,
            log,
            missing_implicit=missing_implicit,
            reviewed=selection is not None,
        )
    for change in check_artwork(candidates) if check_artwork else candidates:
        if log.propose(change):
            changes[change.topic].append(change)
    if item_pages is not None:
        log.metadata["unmatched_records"] = unmatched
    if selection is not None:
        for title, expected in selection.pending.items():
            log.note(
                expected.topic,
                "conflict",
                title,
                "Reviewed page, revision or proposed text no longer matches. Preview again.",
            )
        if selection.pending or any(c["conflict"] or c["error"] for c in log.counts.values()):
            for group in changes.values():
                for change in group:
                    log.note(
                        change.topic, "blocked", change.title, "Reviewed batch failed preflight"
                    )
            changes.clear()
    if "todos" in topics:
        for page_id in unique.keys() - matched:
            page = unique[page_id]
            topic = DATA_NAMESPACES.get(page.namespace)
            if page.namespace == 0:
                if re.search(r"\{\{\s*(?:Template:)?Item\s*[|}]", page.text, re.I):
                    topic = "items"
                elif re.search(r"\{\{\s*MonsterBox\s*[|}]", page.text, re.I):
                    topic = "monsters"
            if topic and topic not in unavailable and (topic in topics or topic == "monsters"):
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
