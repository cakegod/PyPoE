"""Reconcile wiki coverage in both directions, including maintenance work."""

import re
from collections import defaultdict
from dataclasses import dataclass, field, replace
from hashlib import sha256
from pathlib import Path
from typing import TYPE_CHECKING, TypedDict, Unpack

from pypoe.export.catalog import LUA_TOPICS
from pypoe.support.options import validate_options
from pypoe.support.progress import report_progress
from pypoe.wiki.audit_text import discover, tasks
from pypoe.wiki.poe2.article import comparison_fields
from pypoe.wiki.poe2.publishing.article_review import UnavailableItem, article_diff
from pypoe.wiki.poe2.site.tags import TITLE as TAGS_TITLE
from pypoe.wiki.poe2.site.tags import merge_tags
from pypoe.wiki.release.contracts import DATA_NAMESPACES, ItemIndex, Match, family_for, merge
from pypoe.wiki.release.dependencies import dependency_issues
from pypoe.wiki.release.history import check_retired_item
from pypoe.wiki.release.log import Change, ReleaseLog
from pypoe.wiki.release.shared_icons import link_icon
from pypoe.wiki.release.tooltips import TOOLTIPS, TooltipReview

if TYPE_CHECKING:
    from collections.abc import Callable, Iterable

    from pypoe.export.draft import Draft
    from pypoe.wiki.api import Snapshot, WikiAPI
    from pypoe.wiki.release.selection import ReviewedEdit, Selection
    from pypoe.wiki.release.state import Confirmed

_POE2_GAME = 2
_MODULE_NAMESPACE = 828


def _discover(api: WikiAPI, topics: set[str]) -> Iterable[str]:
    if "todos" in topics:
        # Scan main-space too: not all TODOs are transclusions or category members.
        yield from discover(api, api.site.namespaces)
    elif bool(topics.intersection({"gems", "items"})):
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
            k for k in current if bool(re.fullmatch(r"(?:implicit|explicit)\d+_text", k))
        }
        changed = sorted(k for k in keys if current.get(k) != generated.get(k))
    except ValueError as exc:
        log.note(source.topic, "review", page.title, str(exc))
        return
    if bool(changed):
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
        if bool(source.files):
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
        raise OSError(f"Incomplete module write for {name}")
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
    if bool(match.candidates):
        inputs["candidates"] = match.candidates
    if not bool(page) or page.missing:
        return inputs
    inputs["revision"] = page.revision
    try:
        family = family_for(source.game, source.topic)
        if not bool(family.template):
            return inputs
        current = comparison_fields(page.text, family.template)
        draft = comparison_fields(source.text, family.template, generated=True)
    except ValueError, RecursionError:
        # A commented-out, duplicate or absent template is itself useful evidence.
        inputs["wiki_excerpt"] = page.text[:900]
        inputs["client_excerpt"] = source.text[:900]
        return inputs
    availability = {
        k: current[k]
        for k in ("release_version", "removal_version", "is_in_game", "drop_enabled")
        if k in current
    }
    if bool(availability):
        inputs["availability"] = availability
    keys = set(draft) | source.cleared | family.owned(current, draft)
    if source.topic == "items":
        keys.update(k for k in current if bool(re.fullmatch(r"required_\w+|implicit\d+_text", k)))
    # Keep identity ahead of the other differences on a mismatched article.
    priority = ("metadata_id", "id", "class_id", "name", "skill_id", "gem_effect_id", "stat_text")
    changes: dict[str, dict[str, object]] = {}
    for key in (*priority, *sorted(keys.difference(priority))):
        if key in keys and current.get(key) != draft.get(key):
            changes[key] = {"wiki": current.get(key), "client": draft.get(key)}
    if bool(changes):
        inputs["differences"] = changes
    return inputs


@dataclass(frozen=True, slots=True)
class _CompareRequest:
    selection: Selection | None
    fields: tuple[str, ...]
    expected: ReviewedEdit | None
    create: bool


def _reject_match(match: Match, log: ReleaseLog) -> bool:
    source, page = match.projection, match.page
    if bool(match.reason) or bool(source.hold) or page is None or source.game != log.site.game:
        log.note(
            source.topic,
            "review",
            page.title if bool(page) else source.title,
            match.reason
            or source.hold
            or "Unknown wiki target, invalid redirect or incomplete snapshot",
            **_review_inputs(match),
        )
        return True
    return False


def _module_selection_allows(change: Change, request: _CompareRequest, log: ReleaseLog) -> bool:
    expected, source = request.expected, change.source
    if expected is None or source is None:
        return False
    if (bool(log.publish or expected.identity)) and expected.identity != source.identity[1]:
        return False
    if bool(expected.uploads) and not bool(source.files):
        return False
    return expected.matches(change.base, change.text)


def _compare_module(
    match: Match, page: Snapshot, log: ReleaseLog, request: _CompareRequest, title: str
) -> Change | None:
    source = match.projection
    change = _module(page, source, log, create=request.create)
    if request.selection is not None and change is not None:
        if not _module_selection_allows(change, request, log):
            return None
        del request.selection.pending[title]
        if log.publish and request.expected is not None:
            change = replace(change, uploads=request.expected.uploads)
    return change


def _needs_text_check(match: Match) -> bool:
    source = match.projection
    return (
        source.game == _POE2_GAME
        and source.topic == "items"
        and any(key in source.text for key in TOOLTIPS)
    )


def _retirement_eligible(request: _CompareRequest, log: ReleaseLog, source: Draft) -> bool:
    return (
        request.selection is None
        and not bool(request.fields)
        and not log.publish
        and source.game == _POE2_GAME
        and source.topic == "items"
    )


def _review_merge_error(
    match: Match, page: Snapshot, log: ReleaseLog, request: _CompareRequest, exc: ValueError
) -> None:
    source = match.projection
    if isinstance(exc, UnavailableItem) and _retirement_eligible(request, log, source):
        try:
            history = check_retired_item(source, page, log.build)
        except ValueError, RecursionError:
            history = None
        if bool(history):
            log.note(
                source.topic,
                "historical",
                page.title,
                history.reason,
                revision=page.revision,
                game_id=source.identity[1],
                checked_fields=history.fields,
            )
            return
    log.note(
        source.topic,
        "review",
        page.title,
        str(exc),
        **_review_inputs(match),
    )


def _merge_or_review(
    match: Match, page: Snapshot, log: ReleaseLog, request: _CompareRequest
) -> tuple[str, TooltipReview | None] | None:
    source = match.projection
    check_text = _needs_text_check(match)
    try:
        tooltips = TooltipReview(log.baseline.item_text(source)) if check_text else None
        proposed = merge(source, page, tooltips=tooltips, fields=request.fields)
        expected = request.expected
        if bool(
            bool(expected)
            and (
                icon := expected.reuse_icon.name
                if bool(expected.reuse_icon)
                else expected.shared_icon
            )
        ):
            proposed = link_icon(proposed, icon)
    except ValueError as exc:
        _review_merge_error(match, page, log, request, exc)
        return None
    return proposed, tooltips


def _article_checkpoint(
    match: Match, page: Snapshot, request: _CompareRequest, previous: Confirmed | None
) -> Change | None:
    source = match.projection
    if (
        not bool(request.fields)
        and not _needs_text_check(match)
        and request.expected is None
        and previous is not None
        and previous.current(source, page)
    ):
        # A text checkpoint cannot vouch for the existence of files on the wiki.
        return Change(source.topic, page, page.text, source)
    return None


def _previous_conflict(
    previous: Confirmed | None, source: Draft, page: Snapshot, log: ReleaseLog
) -> bool:
    if previous is None or previous.page_id == page.page_id:
        return False
    log.note(
        source.topic,
        "conflict",
        page.title,
        f"Previously matched {previous.title} (page {previous.page_id}). Confirm the new target.",
        game_id=source.identity[1],
        confirmed_revision=previous.revision,
        page_id=page.page_id,
        revision=page.revision,
    )
    return True


def _selection_matches(
    request: _CompareRequest, source: Draft, page: Snapshot, proposed: str, log: ReleaseLog
) -> bool:
    expected = request.expected
    if expected is None:
        return False
    if (bool(log.publish or expected.identity)) and expected.identity != source.identity[1]:
        return False
    return expected.matches(page, proposed)


def _compare_article(
    match: Match, page: Snapshot, log: ReleaseLog, request: _CompareRequest, title: str
) -> Change | None:
    source = match.projection
    previous = log.baseline.records.get(source.identity)
    checkpoint = _article_checkpoint(match, page, request, previous)
    if checkpoint is not None:
        return checkpoint
    if _previous_conflict(previous, source, page, log):
        return None
    if page.missing and not request.create:
        log.note(source.topic, "missing", page.title, "No article. Allow creation with --create.")
        return None
    merged = _merge_or_review(match, page, log, request)
    if merged is None:
        return None
    proposed, tooltips = merged
    if request.selection is not None:
        if not _selection_matches(request, source, page, proposed, log):
            return None
        del request.selection.pending[title]
    expected = request.expected
    return Change(
        source.topic,
        page,
        proposed,
        source,
        expected.uploads if (bool(expected) and log.publish) else (),
        shared_icon=expected.shared_icon if bool(expected) else "",
        reuse_icon=expected.reuse_icon if bool(expected) else None,
        tooltip_diff=(
            "\n".join(tooltips.differences.values())
            if (bool(tooltips) and request.selection is None)
            else ""
        ),
    )


def _compare(
    match: Match,
    log: ReleaseLog,
    selection: Selection | None,
    fields: tuple[str, ...],
    *,
    create: bool,
) -> Change | None:
    source, page = match.projection, match.page
    topic = source.topic
    title = page.title if bool(page) else source.title
    expected = None
    if selection is not None:
        expected = selection.pending.get(title)
        if expected is None or expected.topic != topic:
            return None
    if _reject_match(match, log):
        return None
    if page is None:
        return None
    if topic == "uniques":
        _reference(page, source, log)
        return None
    request = _CompareRequest(selection, fields, expected, create)
    if topic in LUA_TOPICS:
        return _compare_module(match, page, log, request, title)
    return _compare_article(match, page, log, request, title)


def _check_dependencies(
    api: WikiAPI,
    candidates: list[Change],
    log: ReleaseLog,
    *,
    reviewed: bool,
) -> list[Change]:
    issues = dependency_issues(api, candidates)
    if not bool(issues):
        return candidates
    ready: list[Change] = []
    for change in candidates:
        if bool(reason := issues.get(change.title)):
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


class _CompareRequired(TypedDict):
    create: bool


class _CompareOptions(_CompareRequired, total=False):
    create_only: bool
    titles_filter: tuple[str, ...]
    fields: tuple[str, ...]
    selection: Selection | None
    item_pages: Iterable[Snapshot] | None
    live_api: WikiAPI | None
    check_artwork: Callable[[list[Change]], Iterable[Change]] | None


@dataclass(slots=True)
class _ScanResult:
    candidates: list[Change] = field(default_factory=list)
    matched: set[int] = field(default_factory=set)
    reviewed_titles: set[str] = field(default_factory=set)
    unmatched: int = 0
    proposed: int = 0


@dataclass(slots=True)
class _ScanInput:
    batch: list[Draft]
    pages: dict[str, Snapshot | None]
    ready: list[Draft]
    direct: dict[str, Snapshot | None]
    wanted: set[str]


@dataclass(slots=True)
class _CompareRun:
    api: WikiAPI
    log: ReleaseLog
    sources: Iterable[Draft]
    topics: set[str]
    create: bool
    create_only: bool = False
    titles_filter: tuple[str, ...] = ()
    fields: tuple[str, ...] = ()
    selection: Selection | None = None
    item_pages: Iterable[Snapshot] | None = None
    live_api: WikiAPI | None = None
    check_artwork: Callable[[list[Change]], Iterable[Change]] | None = None

    def _prepare(self) -> None:
        if self.api.site != self.log.site or (
            self.live_api is not None and self.live_api.site != self.log.site
        ):
            raise ValueError("The wiki source belongs to a different site.")
        if self.selection is not None:
            if self.selection.site != self.log.site:
                raise ValueError("The reviewed pages belong to a different wiki.")
            self.selection = self.selection.subset(
                {title for title, edit in self.selection.pending.items() if edit.topic != "data"}
            )
        if self.live_api is not None:
            self.log.recheck_script_errors(
                self.live_api, set(self.selection.pending) if bool(self.selection) else None
            )

    def _ready_sources(self) -> list[Draft]:
        ready: list[Draft] = []
        for source in self.sources:
            invalid = any(
                not bool(title.strip()) or re.search(r"[\n\r#|\[\]{}<>]|\b(?:DNT|UNUSED)\b", title)
                for title in (source.title, *source.alternatives)
            )
            if not invalid:
                ready.append(source)
            elif self.selection is None:
                self.log.note(
                    source.topic,
                    "review",
                    source.title,
                    source.hold or "Invalid or internal game title",
                )
        return ready

    def _baseline_notes(self, ready: list[Draft], wanted: set[str]) -> set[str]:
        partial = self.create_only or self.selection or wanted or self.log.metadata.get("scope")
        complete: set[str] = set() if bool(partial) else self.topics.copy()
        if bool(self.log.metadata.get("modules")):
            complete.discard("modules")
        if self.log.site.game == 1:
            complete.difference_update({"maps", "atlas-nodes"})
        delta, absent = self.log.baseline.compare(ready, complete)
        self.log.metadata["client_delta"] = delta
        unavailable = {topic for topic, counts in delta.items() if set(counts) == {"not_compared"}}
        if self.selection is None:
            for topic in sorted(unavailable):
                count = delta[topic]["not_compared"]
                self.log.note(
                    topic,
                    "review",
                    topic,
                    f"No usable client data: {count:,} previous records not compared",
                )
        for topic, record in absent:
            if self.selection is None and not bool(self.log.counts[topic]["error"]):
                self.log.note(
                    topic,
                    "unmatched",
                    record.title,
                    f"Last confirmed in {record.build}. Check removal or a changed game ID.",
                    revision=record.revision,
                )
        return unavailable

    def _batch_sources(self, ready: list[Draft]) -> list[Draft]:
        batch: list[Draft] = []
        for source in ready:
            if bool(source.local_only):
                if self.selection is None:
                    self.log.note(
                        source.topic,
                        "review" if bool(source.hold) else "internal",
                        source.title,
                        source.hold or source.local_only,
                        game_id=source.identity[1],
                    )
            elif self.selection is None or self.selection.includes(source.topic, source.title):
                batch.append(source)
        return batch

    def _titles_for(
        self,
        pages: dict[str, Snapshot | None],
        batch: list[Draft],
        wanted: set[str],
    ) -> dict[str, None]:
        titles: dict[str, None] = {}
        if bool(self.selection):
            titles.update(
                dict.fromkeys(
                    title
                    for title, row in self.selection.pending.items()
                    if row.topic in {"items", "gems"}
                )
            )
        if self.item_pages is None and not bool(self.selection):
            titles.update(dict.fromkeys(_discover(self.api, self.topics)))
        for source in batch:
            if (
                (bool(bool(self.selection) or wanted))
                and bool(source.key)
                and not bool(source.alternatives)
            ):
                continue
            if bool(wanted) and not any(
                self.log.site.normalize(t)[0] in wanted for t in source.titles
            ):
                continue
            for title in source.titles:
                if title not in pages:
                    titles[title] = None
        if bool(wanted):
            titles.update(dict.fromkeys(self.titles_filter))
        return titles

    def _validate_direct(
        self,
        pages: dict[str, Snapshot | None],
        direct: dict[str, Snapshot | None],
        titles: dict[str, None],
    ) -> None:
        if self.selection is None or self.item_pages is None:
            return
        if direct.keys() != titles.keys():
            raise ValueError("Incomplete reviewed wiki lookup. Preview again.")
        by_id = {page.page_id: page for page in pages.values() if bool(page)}
        for title, page in direct.items():
            previous = pages.get(title)
            if bool(previous) and (page is None or not previous.same_revision(page)):
                raise ValueError(f"{title} changed during preflight. Preview again.")
            if (
                bool(page)
                and not page.missing
                and previous is None
                and title in self.selection.pending
                and self.selection.pending[title].topic in {"items", "gems"}
            ):
                raise ValueError(f"{title} is missing from the item index. Preview again.")
            if (
                bool(page)
                and not page.missing
                and not by_id.setdefault(page.page_id, page).same_revision(page)
            ):
                raise ValueError(f"Conflicting page ID for {title}. Preview again.")

    def _load_pages(
        self, batch: list[Draft], wanted: set[str]
    ) -> tuple[dict[str, Snapshot | None], dict[str, Snapshot | None]]:
        pages: dict[str, Snapshot | None] = {}
        if self.item_pages is not None:
            pages.update((page.title, page) for page in self.item_pages)
        titles = self._titles_for(pages, batch, wanted)
        if bool(self.item_pages is not None or self.selection):
            self.log.metadata["direct_lookups"] = len(titles)
        direct = self.api.snapshots(titles) if bool(titles) else {}
        self._validate_direct(pages, direct, titles)
        pages.update(direct)
        if bool(self.selection):
            for source in batch:
                if bool(source.key) and source.title not in pages:
                    pages[source.title] = direct.get(self.log.site.normalize(source.title)[0])
        return pages, direct

    def _index_pages(self, unique: dict[int, Snapshot], topics: set[str]) -> ItemIndex:
        index = ItemIndex()
        items = topics.intersection({"items", "gems"})
        for number, page in enumerate(unique.values()):
            report_progress("Indexing wiki", number, len(unique), "pages")
            if bool(items) and page.namespace == 0 and "{{" in page.text:
                _ = index.add(page)
            if "todos" in topics and page.model in {"wikitext", "Scribunto"}:
                for line, task in tasks(page.text):
                    self.log.note(
                        "todos",
                        "todo",
                        page.title,
                        task,
                        revision=page.revision,
                        line=line,
                    )
        return index

    def _process_match(
        self,
        match: Match,
        result: _ScanResult,
        direct: dict[str, Snapshot | None],
        wanted: set[str],
    ) -> None:
        if (
            bool(self.selection)
            and bool(match.projection.key)
            and bool(match.page)
            and direct.get(match.page.title) is not match.page
        ):
            return
        if bool(wanted):
            if not bool(match.page) or self.log.site.normalize(match.page.title)[0] not in wanted:
                return
            result.reviewed_titles.add(self.log.site.normalize(match.page.title)[0])
        if bool(match.page) and not match.page.missing:
            result.matched.add(match.page.page_id)
        else:
            result.unmatched += 1
        if (
            self.create_only
            and bool(match.page)
            and not match.page.missing
            and not bool(match.reason)
        ):
            self.log.note(
                match.projection.topic, "present", match.page.title, revision=match.page.revision
            )
            return
        if bool(
            change := _compare(match, self.log, self.selection, self.fields, create=self.create)
        ):
            result.candidates.append(change)
            result.proposed += change.edits_text

    def _scan_matches(self, index: ItemIndex, scan: _ScanInput) -> _ScanResult:
        result = _ScanResult()
        total = len(scan.batch)
        for number, match in enumerate(index.resolve(scan.batch, scan.pages, inventory=scan.ready)):
            report_progress(
                "Comparing",
                number,
                total,
                "records",
                detail=f"{result.proposed:,} text changes · {result.unmatched:,} unmatched",
            )
            self._process_match(match, result, scan.direct, scan.wanted)
        return result

    def _block_failed_selection(self, changes: dict[str, list[Change]]) -> None:
        if self.selection is None:
            return
        for title, expected in self.selection.pending.items():
            self.log.note(
                expected.topic,
                "conflict",
                title,
                "Reviewed page, revision or proposed text no longer matches. Preview again.",
            )
        if bool(self.selection.pending) or any(
            bool(counts["conflict"]) or counts["error"] for counts in self.log.counts.values()
        ):
            for group in changes.values():
                for change in group:
                    self.log.note(
                        change.topic, "blocked", change.title, "Reviewed batch failed preflight"
                    )
            changes.clear()

    def _finalize(self, result: _ScanResult) -> dict[str, list[Change]]:
        candidates = result.candidates
        if self.live_api is not None:
            candidates = _check_dependencies(
                self.live_api,
                candidates,
                self.log,
                reviewed=self.selection is not None,
            )
        changes: dict[str, list[Change]] = defaultdict(list)
        produced = self.check_artwork(candidates) if bool(self.check_artwork) else candidates
        for change in produced:
            if self.log.propose(change):
                changes[change.topic].append(change)
        if self.item_pages is not None:
            self.log.metadata["unmatched_records"] = result.unmatched
        if self.selection is not None:
            self._block_failed_selection(changes)
        return changes

    def _todo_topic(self, page: Snapshot) -> str | None:
        topic = DATA_NAMESPACES[self.log.site.game].get(page.namespace)
        if page.namespace != 0:
            return topic
        if bool(re.search(r"\{\{\s*(?:Template:)?Item\s*[|}]", page.text, re.IGNORECASE)):
            return "items"
        if bool(re.search(r"\{\{\s*MonsterBox\s*[|}]", page.text, re.IGNORECASE)):
            return "monsters"
        return topic

    def _note_todo_unmatched(
        self,
        unique: dict[int, Snapshot],
        matched: set[int],
        unavailable: set[str],
    ) -> None:
        if "todos" not in self.topics:
            return
        for page_id in unique.keys() - matched:
            page = unique[page_id]
            topic = self._todo_topic(page)
            if (
                bool(topic)
                and topic not in unavailable
                and (topic in self.topics or topic == "monsters")
            ):
                self.log.note(
                    topic,
                    "unmatched",
                    page.title,
                    "Wiki page without a matching export. Check for renamed, historical or unsupported data.",
                    revision=page.revision,
                )

    def execute(self) -> dict[str, list[Change]]:
        self._prepare()
        wanted = {self.log.site.normalize(title)[0] for title in self.titles_filter}
        ready = self._ready_sources()
        unavailable = self._baseline_notes(ready, wanted)
        batch = self._batch_sources(ready)
        total = len(batch)
        report_progress(
            "Checking marked pages" if bool(self.selection) else "Discovering wiki pages",
            0,
            total,
            "records",
        )
        pages, direct = self._load_pages(batch, wanted)
        unique = {
            page.page_id: page for page in pages.values() if (bool(page) and not page.missing)
        }
        index = self._index_pages(unique, self.topics)
        scan = _ScanInput(batch, pages, ready, direct, wanted)
        result = self._scan_matches(index, scan)
        for title in sorted(wanted - result.reviewed_titles):
            self.log.note("run", "unmatched", title, "No matching client draft for this wiki page.")
        changes = self._finalize(result)
        self._note_todo_unmatched(unique, result.matched, unavailable)
        self.log.metadata["pages_read"] = len(unique)
        self.log.metadata["pages_matched"] = len(result.matched)
        self.log.baseline.commit()
        return dict(changes)


def compare_wiki(
    api: WikiAPI,
    log: ReleaseLog,
    sources: Iterable[Draft],
    topics: set[str],
    **options: Unpack[_CompareOptions],
) -> dict[str, list[Change]]:
    validate_options("compare_wiki", options, _CompareOptions)
    run = _CompareRun(
        api,
        log,
        sources,
        topics,
        create=options["create"],
        create_only=options.get("create_only", False),
        titles_filter=options.get("titles_filter", ()),
        fields=options.get("fields", ()),
        selection=options.get("selection"),
        item_pages=options.get("item_pages"),
        live_api=options.get("live_api"),
        check_artwork=options.get("check_artwork"),
    )
    return run.execute()
