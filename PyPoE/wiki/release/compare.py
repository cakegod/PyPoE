"""Reconcile wiki coverage in both directions, including maintenance work."""

from __future__ import annotations

import re
from collections import defaultdict
from dataclasses import replace
from hashlib import sha256
from pathlib import Path
from typing import TYPE_CHECKING

from PyPoE.export.catalog import LUA_TOPICS
from PyPoE.support.progress import report_progress
from PyPoE.wiki.audit_text import discover, tasks
from PyPoE.wiki.poe2.article import comparison_fields
from PyPoE.wiki.poe2.publishing.article_review import UnavailableItem, article_diff
from PyPoE.wiki.poe2.site.tags import TITLE as TAGS_TITLE
from PyPoE.wiki.poe2.site.tags import merge_tags
from PyPoE.wiki.release.contracts import DATA_NAMESPACES, ItemIndex, Match, family_for, merge
from PyPoE.wiki.release.dependencies import dependency_issues
from PyPoE.wiki.release.history import check_retired_item
from PyPoE.wiki.release.log import Change, ReleaseLog
from PyPoE.wiki.release.shared_icons import link_icon
from PyPoE.wiki.release.tooltips import TOOLTIPS, TooltipReview

if TYPE_CHECKING:
    from collections.abc import Callable, Iterable

    from PyPoE.export.draft import Draft
    from PyPoE.wiki.api import Snapshot, WikiAPI
    from PyPoE.wiki.release.selection import Selection

_POE2_GAME = 2
_MODULE_NAMESPACE = 828


def _discover(api: WikiAPI, topics: set[str]) -> Iterable[str]:
    if "todos" in topics:
        # Scan main-space too: not all TODOs are transclusions or category members.
        yield from discover(api, api.site.namespaces)
    elif topics.intersection({"gems", "items"}):
        for page in api.listings(
            "embeddedin",
            eititle="Template:Item",
            einamespace=0,
            eifilterredir="nonredirects",
            eilimit=500,
        ):
            title = page.get("title")
            if isinstance(title, str):
                yield title


def _reference(page: Snapshot, source: Draft, log: ReleaseLog) -> None:
    if page.missing:
        log.note(
            source.topic,
            "missing",
            page.title,
            "Reference item absent on wiki. Confirm the current base and modifiers.",
        )
        return
    try:
        current = comparison_fields(page.text)
        generated = comparison_fields(source.text)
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


def _module(page: Snapshot, source: Draft, log: ReleaseLog, *, create: bool) -> Change | None:
    if (
        log.site.normalize(page.title) != log.site.normalize(source.title)
        or page.redirect
        or page.namespace != _MODULE_NAMESPACE
        or (not page.missing and page.model != "Scribunto")
    ):
        log.note(
            source.topic,
            "review",
            source.title,
            "Expected a direct Scribunto module target",
            revision=page.revision,
        )
        return None
    text = source.text
    additive = log.site.game == _POE2_GAME and page.title == TAGS_TITLE and not page.missing
    if additive:
        try:
            text = merge_tags(page.text, text)
        except ValueError as exc:
            log.note(source.topic, "review", page.title, str(exc), revision=page.revision)
            return None
    if page.text.rstrip() == text.rstrip():
        if source.files:
            return Change(source.topic, page, page.text, source)
        log.note(source.topic, "current", page.title, revision=page.revision)
        return None
    previous = log.baseline.records.get(source.identity)
    previous_matches = (
        previous is not None
        and previous.page_id == page.page_id
        and previous.revision == page.revision
    )
    if (page.missing and create) or additive or previous_matches:
        return Change(source.topic, replace(page, model="Scribunto"), text, source)
    folder = log.directory / "modules"
    folder.mkdir(exist_ok=True)
    stem = re.sub(r"[^\w.-]", "_", source.title)[:120]
    digest = sha256(source.title.encode()).hexdigest()[:16]
    name = f"{stem}-{digest}.lua"
    written = (folder / name).write_text(text, encoding="utf-8", newline="")
    if written != len(text):
        msg = f"Incomplete module write for {name}"
        raise OSError(msg)
    log.note(
        source.topic,
        "missing" if page.missing else "review",
        page.title,
        "Generated Lua data needs a site maintainer",
        file=str(Path("modules") / name),
        diff=article_diff(page.text, text),
        revision=page.revision,
    )
    return None


def _review_inputs(match: Match) -> dict[str, object]:
    """Report source differences without treating an incomplete draft as an edit.

    Returns:
        The computed value."""
    source, page = match.projection, match.page
    inputs: dict[str, object] = {"game_id": source.identity[1]}
    if match.candidates:
        inputs["candidates"] = match.candidates
    if not page or page.missing:
        return inputs
    inputs["revision"] = page.revision
    try:
        family = family_for(source.game, source.topic)
        if not family.template:
            return inputs
        current = comparison_fields(page.text, family.template)
        draft = comparison_fields(source.text, family.template, generated=True)
    except (ValueError, RecursionError):
        # A commented-out, duplicate or absent template is itself useful evidence.
        inputs["wiki_excerpt"] = page.text[:900]
        inputs["client_excerpt"] = source.text[:900]
        return inputs
    availability = {
        k: current[k]
        for k in ("release_version", "removal_version", "is_in_game", "drop_enabled")
        if k in current
    }
    if availability:
        inputs["availability"] = availability
    keys = set(draft) | source.cleared | family.owned(current, draft)
    if source.topic == "items":
        keys.update(k for k in current if re.fullmatch(r"required_\w+|implicit\d+_text", k))
    # Keep identity ahead of the other differences on a mismatched article.
    priority = ("metadata_id", "id", "class_id", "name", "skill_id", "gem_effect_id", "stat_text")
    changes: dict[str, dict[str, object]] = {}
    for key in (*priority, *sorted(keys.difference(priority))):
        if key in keys and current.get(key) != draft.get(key):
            changes[key] = {"wiki": current.get(key), "client": draft.get(key)}
    if changes:
        inputs["differences"] = changes
    return inputs


def _compare(
    match: Match,
    log: ReleaseLog,
    create: bool,
    selection: Selection | None,
    fields: tuple[str, ...],
) -> Change | None:
    source, page = match.projection, match.page
    topic = source.topic
    title = page.title if page else source.title
    expected = None
    if selection is not None:
        expected = selection.pending.get(title)
        if expected is None or expected.topic != topic:
            return None
    if match.reason or source.hold or page is None or source.game != log.site.game:
        log.note(
            topic,
            "review",
            page.title if page else source.title,
            match.reason
            or source.hold
            or "Unknown wiki target, invalid redirect or incomplete snapshot",
            **_review_inputs(match),
        )
        return None
    if topic == "uniques":
        _reference(page, source, log)
        return None
    if topic in LUA_TOPICS:
        change = _module(page, source, log, create=create)
        if selection and change:
            if not expected:
                return None
            if (
                ((log.publish or expected.identity) and expected.identity != source.identity[1])
                or bool(expected.uploads and not source.files)
                or not expected.matches(change.base, change.text)
            ):
                return None
            del selection.pending[title]
            if log.publish:
                change = replace(change, uploads=expected.uploads)
        return change
    previous = log.baseline.records.get(source.identity)
    # Previously confirmed articles can still contain editor text that needs
    # a comparison, even if an unrelated field was saved on this revision.
    check_text = (
        source.game == _POE2_GAME
        and topic == "items"
        and any(key in source.text for key in TOOLTIPS)
    )
    if (
        not fields
        and not check_text
        and expected is None
        and previous
        and previous.current(source, page)
    ):
        # A text checkpoint cannot vouch for the existence of files on the wiki.
        return Change(topic, page, page.text, source)
    if previous and previous.page_id != page.page_id:
        log.note(
            topic,
            "conflict",
            page.title,
            f"Previously matched {previous.title} (page {previous.page_id}). Confirm the new target.",
            game_id=source.identity[1],
            confirmed_revision=previous.revision,
            page_id=page.page_id,
            revision=page.revision,
        )
        return None
    if page.missing and not create:
        log.note(topic, "missing", page.title, "No article. Allow creation with --create.")
        return None
    try:
        tooltips = TooltipReview(log.baseline.item_text(source)) if check_text else None
        proposed = merge(source, page, tooltips=tooltips, fields=fields)
        if expected and (
            icon := expected.reuse_icon.name if expected.reuse_icon else expected.shared_icon
        ):
            proposed = link_icon(proposed, icon)
    except ValueError as exc:
        unavailable = (
            not selection
            and not fields
            and not log.publish
            and source.game == _POE2_GAME
            and topic == "items"
        )
        if isinstance(exc, UnavailableItem) and unavailable:
            try:
                history = check_retired_item(source, page, log.build)
            except (ValueError, RecursionError):
                history = None
            if history:
                log.note(
                    topic,
                    "historical",
                    page.title,
                    history.reason,
                    revision=page.revision,
                    game_id=source.identity[1],
                    checked_fields=history.fields,
                )
                return None
        log.note(
            topic,
            "review",
            page.title,
            str(exc),
            **_review_inputs(match),
        )
        return None
    if selection is not None:
        if (
            expected is None
            or ((log.publish or expected.identity) and expected.identity != source.identity[1])
            or not expected.matches(page, proposed)
        ):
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
    reviewed: bool,
) -> list[Change]:
    issues = dependency_issues(api, candidates)
    if not issues:
        return candidates
    ready: list[Change] = []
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


def compare_wiki(
    api: WikiAPI,
    log: ReleaseLog,
    sources: Iterable[Draft],
    topics: set[str],
    *,
    create: bool,
    create_only: bool = False,
    titles_filter: tuple[str, ...] = (),
    fields: tuple[str, ...] = (),
    selection: Selection | None = None,
    item_pages: Iterable[Snapshot] | None = None,
    live_api: WikiAPI | None = None,
    check_artwork: Callable[[list[Change]], Iterable[Change]] | None = None,
) -> dict[str, list[Change]]:
    if api.site != log.site or (live_api and live_api.site != log.site):
        msg = "The wiki source belongs to a different site."
        raise ValueError(msg)
    if selection:
        if selection.site != log.site:
            msg = "The reviewed pages belong to a different wiki."
            raise ValueError(msg)
        selection = selection.subset({t for t, e in selection.pending.items() if e.topic != "data"})
    if live_api is not None:
        log.recheck_script_errors(live_api, set(selection.pending) if selection else None)
    wanted = {log.site.normalize(t)[0] for t in titles_filter}
    ready: list[Draft] = []
    for source in sources:
        if any(
            not title.strip() or re.search(r"[\n\r#|\[\]{}<>]|\b(?:DNT|UNUSED)\b", title)
            for title in (source.title, *source.alternatives)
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
    # Partial selections cannot establish removals outside the requested records.
    partial = create_only or selection or wanted or log.metadata.get("scope")
    complete: set[str] = set() if partial else topics.copy()
    if log.metadata.get("modules"):
        complete.discard("modules")
    if log.site.game == 1:
        complete.difference_update({"maps", "atlas-nodes"})
    delta, absent = log.baseline.compare(ready, complete)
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
    batch: list[Draft] = []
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
    titles: dict[str, None] = (
        dict.fromkeys(_discover(api, topics)) if item_pages is None and not selection else {}
    )
    if selection:
        # Use the actual reviewed wiki title for ID matches, including renamed
        # and shared-name items. Other topics must still resolve their aliases.
        titles.update(
            dict.fromkeys(
                title for title, row in selection.pending.items() if row.topic in {"items", "gems"}
            )
        )
    for source in batch:
        # Reviewed items use their exact wiki title. Recheck declared alternatives
        # as well so a newly occupied destination cannot slip through preflight.
        if (selection or wanted) and source.key and not source.alternatives:
            continue
        if wanted and not any(log.site.normalize(t)[0] in wanted for t in source.titles):
            continue
        for title in source.titles:
            if title not in pages:
                titles[title] = None
    if wanted:
        titles.update(dict.fromkeys(titles_filter))
    if item_pages is not None or selection:
        log.metadata["direct_lookups"] = len(titles)
    direct = api.snapshots(titles) if titles else {}
    if selection and item_pages is not None:
        # Keep the direct reads as edit bases. A contradictory second read must
        # not silently displace a competing identity by title or by page ID.
        if direct.keys() != titles.keys():
            msg = "Incomplete reviewed wiki lookup. Preview again."
            raise ValueError(msg)
        by_id = {page.page_id: page for page in pages.values() if page}
        for title, page in direct.items():
            previous = pages.get(title)
            if previous and (not page or not previous.same_revision(page)):
                msg = f"{title} changed during preflight. Preview again."
                raise ValueError(msg)
            if (
                page
                and not page.missing
                and previous is None
                and title in selection.pending
                and selection.pending[title].topic in {"items", "gems"}
            ):
                msg = f"{title} is missing from the item index. Preview again."
                raise ValueError(msg)
            if (
                page
                and not page.missing
                and not by_id.setdefault(page.page_id, page).same_revision(page)
            ):
                msg = f"Conflicting page ID for {title}. Preview again."
                raise ValueError(msg)
    pages.update(direct)
    if selection:
        # A proposed creation can come back with normalized casing or spaces.
        for source in batch:
            if source.key and source.title not in pages:
                pages[source.title] = direct.get(log.site.normalize(source.title)[0])
    unique = {page.page_id: page for page in pages.values() if page and not page.missing}
    index = ItemIndex()
    items = topics.intersection({"items", "gems"})
    for number, page in enumerate(unique.values()):
        report_progress("Indexing wiki", number, len(unique), "pages")
        if items and page.namespace == 0 and "{{" in page.text:
            item_key = index.add(page)
            del item_key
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
    matched: set[int] = set()
    unmatched = 0
    reviewed_titles: set[str] = set()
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
        if wanted:
            if not match.page or log.site.normalize(match.page.title)[0] not in wanted:
                continue
            reviewed_titles.add(log.site.normalize(match.page.title)[0])
        if match.page and not match.page.missing:
            matched.add(match.page.page_id)
        else:
            unmatched += 1
        if create_only and match.page and not match.page.missing and not match.reason:
            log.note(
                match.projection.topic, "present", match.page.title, revision=match.page.revision
            )
            continue
        if change := _compare(match, log, create, selection, fields):
            candidates.append(change)
            proposed += change.edits_text
    for title in sorted(wanted - reviewed_titles):
        log.note("run", "unmatched", title, "No matching client draft for this wiki page.")
    if live_api is not None:
        candidates = _check_dependencies(
            live_api,
            candidates,
            log,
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
            topic = DATA_NAMESPACES[log.site.game].get(page.namespace)
            if page.namespace == 0:
                if re.search(r"\{\{\s*(?:Template:)?Item\s*[|}]", page.text, re.IGNORECASE):
                    topic = "items"
                elif re.search(r"\{\{\s*MonsterBox\s*[|}]", page.text, re.IGNORECASE):
                    topic = "monsters"
            if topic and topic not in unavailable and (topic in topics or topic == "monsters"):
                log.note(
                    topic,
                    "unmatched",
                    page.title,
                    "Wiki page without a matching export. Check for renamed, historical or unsupported data.",
                    revision=page.revision,
                )
    log.metadata["pages_read"] = len(unique)
    log.metadata["pages_matched"] = len(matched)
    log.baseline.commit()
    return dict(changes)
