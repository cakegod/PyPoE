"""Serial writes from a freshly regenerated approval, with bounded verification."""

from collections.abc import Callable, Iterable, Mapping, Sequence
from typing import TypedDict, Unpack

from pypoe.support.options import validate_options
from pypoe.support.progress import report_progress
from pypoe.wiki.api import Snapshot, WikiAPI, WikiRefusalError, recheck_pages
from pypoe.wiki.job_api import JobAPI
from pypoe.wiki.release._errors import invalid_value
from pypoe.wiki.release.approval import Approval
from pypoe.wiki.release.log import Change, ReleaseLog
from pypoe.wiki.release.selection import Selection
from pypoe.wiki.release.shared_icons import Upload
from pypoe.wiki.release.verify import verify_articles
from pypoe.wiki.wikitext import content_digest

_CONFLICTS = frozenset(
    {"editconflict", "articleexists", "pagedeleted", "nocreate-missing", "missingtitle"}
)
_PROTECTED = frozenset(
    {"protectedpage", "protectedtitle", "cascadeprotected", "titleblacklist-forbidden"}
)
_MAX_BATCH_SIZE = 50


def _entry_text(row: Mapping[str, object], key: str) -> str:
    value = row.get(key)
    if not isinstance(value, str):
        msg = f"Invalid journal entry {key!r}"
        invalid_value(msg)
    return value


def _entry_int(row: Mapping[str, object], key: str) -> int:
    value = row.get(key)
    if type(value) is not int:
        raise ValueError(f"Invalid journal entry {key!r}")
    return value


def _matches_saved(page: Snapshot, row: Mapping[str, object], saved: int | None) -> bool:
    if page.missing or page.model != _entry_text(row, "model"):
        return False
    if saved and saved != page.revision:
        return False
    return content_digest(page.text) == _entry_text(row, "after")


def _matches_retry(page: Snapshot, row: Mapping[str, object], revision: int) -> bool:
    return page.revision == revision and content_digest(page.text) == _entry_text(row, "before")


def verify_batch(
    api: WikiAPI,
    log: ReleaseLog,
    entries: Sequence[dict[str, object]],
    *,
    changes: dict[str, Change] | None = None,
    retry: bool = False,
) -> set[str]:
    """An interrupted request is never retried until the live page proves it safe.

    Returns:
        The computed value.

    Raises:
        ValueError: Raised for invalid or unsupported input."""
    errors: set[str] = set()
    bases = [
        Snapshot(
            _entry_text(row, "title"),
            _entry_int(row, "page_id"),
            _entry_int(row, "revision"),
            "",
            "",
        )
        for row in entries
    ]
    pages = recheck_pages(
        api,
        bases,
        script_errors=errors
        if any(_entry_text(row, "model") == "wikitext" for row in entries)
        else None,
    )
    matched: dict[str, Snapshot] = {}
    articles: list[tuple[str, Snapshot]] = []
    failed: list[str] = []
    for row in entries:
        title = _entry_text(row, "title")
        page = pages.get(title)
        page_id = _entry_int(row, "page_id")
        revision = _entry_int(row, "revision")
        same = (
            page
            and not page.redirect
            and page.title == title
            and (not page_id or page_id == page.page_id)
            and log.site.normalize(title)[1] == page.namespace
        )
        saved_value = row.get("saved") or row.get("submitted")
        saved = saved_value if type(saved_value) is int else None
        if page is not None and same and _matches_saved(page, row, saved):
            matched[title] = page
            if page.model == "wikitext" and title not in errors:
                articles.append((_entry_text(row, "topic"), page))
        elif (
            page is not None
            and same
            and retry
            and not saved
            and _matches_retry(page, row, revision)
        ):
            continue
        else:
            log.note(
                _entry_text(row, "topic"),
                "error",
                title,
                "Could not verify the saved revision",
                reason_code="unverified",
            )
            failed.append(title)
    issues = verify_articles(api, articles)
    for title, page in matched.items():
        if title in errors:
            issues[title] = (
                "error",
                "The wiki lists this page under Pages with script errors. Check the rendered page and Cargo indexing.",
            )
        log.confirm(
            page,
            source=changes[title].source if changes else None,
            issue=issues.get(title),
            script_error=title in errors,
            recovered=changes is None,
        )
    log.baseline.commit()
    if failed:
        raise ValueError(f"Stopped after a saved revision did not match: {', '.join(failed)}")
    if errors:
        raise ValueError(
            f"Stopped after the wiki reported script errors on {', '.join(sorted(errors))}"
        )
    if issues:
        raise ValueError(
            "Verification incomplete. Check the report and run wiki verify before continuing."
        )
    return set(matched)


def _collect_attempts(
    selection: Selection, log: ReleaseLog
) -> tuple[dict[str, dict[str, object]], list[dict[str, object]]]:
    files = selection.uploads
    attempted: dict[str, dict[str, object]] = {}
    entries: list[dict[str, object]] = []
    for title, entry in log.attempts.items():
        if _entry_text(entry, "topic") == "artwork":
            name = title.removeprefix("File:")
            if name not in files or files[name].sha256 != _entry_text(entry, "after"):
                msg = f"Unexpected upload in the journal: {title}"
                raise ValueError(msg)
            attempted[name] = entry
            continue
        edit = selection.pending.get(title)
        if edit is None:
            msg = f"Unexpected edit in the journal: {title}"
            raise ValueError(msg)
        if (
            edit.after != _entry_text(entry, "after")
            or edit.revision != _entry_int(entry, "revision")
            or edit.topic != _entry_text(entry, "topic")
        ):
            msg = f"Unexpected edit in the journal: {title}"
            raise ValueError(msg)
        if edit.model != _entry_text(entry, "model") or (
            edit.page_id and edit.page_id != _entry_int(entry, "page_id")
        ):
            msg = f"Unexpected edit in the journal: {title}"
            raise ValueError(msg)
        entries.append(entry)
    return attempted, entries


def _verify_uploads(
    api: WikiAPI,
    log: ReleaseLog,
    files: dict[str, Upload],
    attempted: dict[str, dict[str, object]],
    *,
    retry: bool,
) -> set[str]:
    if not attempted:
        return set()
    states = api.file_states(attempted)
    done: set[str] = set()
    for name, entry in attempted.items():
        if states.get(name) == files[name].sha1:
            log.upload(files[name], verified=True)
            done.add("File:" + name)
            continue
        if retry and name in states and states[name] is None and entry.get("status") == "attempted":
            continue
        msg = f"Could not verify File:{name}. Check the file on the wiki."
        raise ValueError(msg)
    return done


def recover(api: WikiAPI, log: ReleaseLog, approval: Approval, *, retry: bool) -> Selection:
    """Check only the attempted writes belonging to this approval.

    Returns:
        The computed value."""
    selection = approval.selection
    attempted, entries = _collect_attempts(selection, log)
    done = _verify_uploads(api, log, selection.uploads, attempted, retry=retry)
    for start in range(0, len(entries), 25):
        group = entries[start : start + 25]
        report_progress("Checking earlier writes", len(done), len(entries), "pages")
        done.update(verify_batch(api, log, group, retry=retry))
    return selection.subset(selection.pending.keys() - done)


class _WriterOptions(TypedDict, total=False):
    approval: Approval | None
    batch_size: int
    limit: int | None


class ReleaseWriter:
    def __init__(
        self,
        api: WikiAPI,
        log: ReleaseLog,
        credentials: Callable[[], tuple[str, str]],
        **options: Unpack[_WriterOptions],
    ) -> None:
        validate_options("ReleaseWriter.__init__", options, _WriterOptions)
        approval = options.get("approval")
        batch_size = options.get("batch_size", 25)
        limit = options.get("limit")
        self.api: WikiAPI = api
        self.log: ReleaseLog = log
        self.batch_size: int = batch_size
        self.remaining: int | None = limit
        self.can_edit: bool = False
        self.prepared: dict[str, Change] = {}
        self.selection: Selection | None = None
        if not log.publish:
            return
        msg = "Publishing requires a reviewed approval for this site and build."
        if not approval or approval.digest != log.approval:
            raise ValueError(msg)
        if (
            log.site != approval.selection.site
            or api.site != log.site
            or approval.report["build"] != log.build
            or log.metadata["mode"] != "publish"
        ):
            raise ValueError(msg)
        if not 1 <= batch_size <= _MAX_BATCH_SIZE or (limit is not None and limit < 1):
            msg = "Expected a positive write limit and a batch size of 1-50."
            raise ValueError(msg)
        self.remaining = min(approval.limit, limit or approval.limit)
        if not isinstance(api, JobAPI):
            login = credentials()
            report_progress("Signing in to check selected pages")
            try:
                rights = api.login_reader(*login)
            except (ValueError, KeyError) as exc:
                log.metadata["publisher_login_failed"] = True
                msg = "Publisher sign-in failed. Check the Bot Password and connection."
                raise ValueError(msg) from exc
            if approval.selection.uploads and "upload" not in rights:
                msg = "The wiki account lacks upload permission."
                raise ValueError(msg)
        log.metadata["read_batch_limit"] = api.title_limit
        self.selection = recover(api, log, approval, retry=True)

    def prepare(self, changes: Iterable[Change]) -> None:
        """Check the entire selection, including the activation, before the first write.

        Raises:
            ValueError: Raised for invalid or unsupported input."""
        if self.selection is None or self.prepared or self.can_edit:
            msg = "Expected one fresh comparison of the approved changes."
            raise ValueError(msg)
        expected = self.selection.pending
        ready: dict[str, Change] = {}
        for change in changes:
            title = change.title
            edit = expected.get(title)
            msg = f"{title} no longer matches the approval. Compare again."
            if not edit:
                raise ValueError(msg)
            if title in ready or edit.topic != change.topic:
                raise ValueError(msg)
            if (
                edit.identity != (change.source.identity[1] if change.source else "")
                or (change.source and change.source.game != self.log.site.game)
                or change.base.namespace != self.log.site.normalize(title)[1]
            ):
                raise ValueError(msg)
            if not edit.matches(change.base, change.text) or (
                change.uploads,
                change.shared_icon,
                change.reuse_icon,
            ) != (edit.uploads, edit.shared_icon, edit.reuse_icon):
                raise ValueError(msg)
            ready[title] = change
        if ready.keys() != expected.keys():
            msg = "Some approved changes could not be regenerated. Compare again."
            raise ValueError(msg)
        self.prepared = ready

    def authenticate(self) -> None:
        if not self.prepared:
            raise RuntimeError("Cannot write before checking the approval")
        if not self.can_edit:
            self.api.enable_edits()
            self.can_edit = True

    def apply(self, changes: Sequence[Change]) -> None:
        if not self.log.publish:
            return
        if self.remaining is None:
            raise ValueError("Missing approval limit.")
        for change in changes[self.remaining :]:
            self.log.note(change.topic, "deferred", change.title, "Edit limit reached")
        changes = changes[: self.remaining]
        for start in range(0, len(changes), self.batch_size):
            group = changes[start : start + self.batch_size]
            self.remaining -= len(group)
            self._batch(group)

    def _batch(self, changes: Sequence[Change]) -> None:
        if any(self.prepared.get(c.title) is not c or not c.edits_text for c in changes):
            raise ValueError("This page was not approved for editing.")
        self.authenticate()
        saved: dict[str, Change] = {}
        try:
            for number, change in enumerate(changes):
                report_progress(
                    "Publishing batch",
                    number,
                    len(changes),
                    "checked",
                    detail=f"{len(saved)} written",
                )
                del self.prepared[change.title]
                self.log.checkpoint(change)
                try:
                    revision = self.api.save(
                        change.base, change.text, self.log.build, summary=change.summary, bot=True
                    )
                except WikiRefusalError as exc:
                    if exc.code not in _CONFLICTS | _PROTECTED:
                        raise
                    status = "conflict" if exc.code in _CONFLICTS else "blocked"
                    self.log.note(change.topic, status, change.title, str(exc))
                    raise ValueError(
                        f"Stopped at {change.title}. Review the conflict before continuing."
                    ) from exc
                saved[change.title] = change
                if revision:
                    self.log.record({**self.log.attempts[change.title], "submitted": revision})
        finally:
            if saved:
                report_progress("Rechecking saved revisions")
                verified = verify_batch(
                    self.api, self.log, [self.log.attempts[t] for t in saved], changes=saved
                )
                del verified
