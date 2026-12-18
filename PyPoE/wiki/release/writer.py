"""Serial writes from a freshly regenerated approval, with bounded verification."""

from collections.abc import Callable, Iterable, Sequence

from PyPoE.support.progress import report_progress
from PyPoE.wiki.api import Snapshot, WikiAPI, WikiRefusal, recheck_pages
from PyPoE.wiki.job_api import JobAPI
from PyPoE.wiki.release.approval import Approval
from PyPoE.wiki.release.log import Change, ReleaseLog
from PyPoE.wiki.release.selection import Selection
from PyPoE.wiki.release.verify import verify_articles
from PyPoE.wiki.wikitext import content_digest

_CONFLICTS = frozenset(
    {"editconflict", "articleexists", "pagedeleted", "nocreate-missing", "missingtitle"}
)
_PROTECTED = frozenset(
    {"protectedpage", "protectedtitle", "cascadeprotected", "titleblacklist-forbidden"}
)


def verify_batch(
    api: WikiAPI,
    log: ReleaseLog,
    entries: Sequence[dict],
    *,
    changes: dict[str, Change] | None = None,
    retry: bool = False,
) -> set[str]:
    """An interrupted request is never retried until the live page proves it safe."""
    errors: set[str] = set()
    bases = [Snapshot(row["title"], row["page_id"], row["revision"], "", "") for row in entries]
    pages = recheck_pages(
        api,
        bases,
        script_errors=errors if any(row["model"] == "wikitext" for row in entries) else None,
    )
    matched: dict[str, Snapshot] = {}
    articles = []
    failed = []
    for row in entries:
        title = row["title"]
        page = pages.get(title)
        same = (
            page
            and not page.redirect
            and page.title == title
            and (not row["page_id"] or row["page_id"] == page.page_id)
            and log.site.normalize(title)[1] == page.namespace
        )
        saved = row.get("saved") or row.get("submitted")
        if (
            same
            and page
            and not page.missing
            and page.model == row["model"]
            and (not saved or saved == page.revision)
            and content_digest(page.text) == row["after"]
        ):
            matched[title] = page
            if page.model == "wikitext" and title not in errors:
                articles.append((row["topic"], page))
        elif (
            retry
            and not saved
            and same
            and page
            and page.revision == row["revision"]
            and content_digest(page.text) == row["before"]
        ):
            continue
        else:
            log.note(
                row["topic"],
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
        msg = f"Stopped after a saved revision did not match: {', '.join(failed)}"
        raise ValueError(msg)
    if errors:
        msg = f"Stopped after the wiki reported script errors on {', '.join(sorted(errors))}"
        raise ValueError(msg)
    if issues:
        msg = "Verification incomplete. Check the report and run wiki verify before continuing."
        raise ValueError(msg)
    return set(matched)


def recover(api: WikiAPI, log: ReleaseLog, approval: Approval, *, retry: bool) -> Selection:
    """Check only the attempted writes belonging to this approval."""
    selection = approval.selection
    done = set()
    entries = []
    files = selection.uploads
    attempted = {}
    for title, entry in log.attempts.items():
        if entry["topic"] == "artwork":
            name = title.removeprefix("File:")
            if name not in files or files[name].sha256 != entry["after"]:
                msg = f"Unexpected upload in the journal: {title}"
                raise ValueError(msg)
            attempted[name] = entry
        else:
            edit = selection.pending.get(title)
            if (
                not edit
                or edit.after != entry["after"]
                or edit.revision != entry["revision"]
                or edit.topic != entry["topic"]
                or edit.model != entry["model"]
                or (edit.page_id and edit.page_id != entry["page_id"])
            ):
                msg = f"Unexpected edit in the journal: {title}"
                raise ValueError(msg)
            entries.append(entry)
    if attempted:
        states = api.file_states(attempted)
        for name, entry in attempted.items():
            if states.get(name) == files[name].sha1:
                log.upload(files[name], verified=True)
                done.add("File:" + name)
            elif not (
                retry
                and name in states
                and states[name] is None
                and entry.get("status") == "attempted"
            ):
                msg = f"Could not verify File:{name}. Check the file on the wiki."
                raise ValueError(msg)
    for start in range(0, len(entries), 25):
        group = entries[start : start + 25]
        report_progress("Checking earlier writes", len(done), len(entries), "pages")
        done.update(verify_batch(api, log, group, retry=retry))
    return selection.subset(selection.pending.keys() - done)


class ReleaseWriter:
    def __init__(
        self,
        api: WikiAPI,
        log: ReleaseLog,
        credentials: Callable[[], tuple[str, str]],
        *,
        approval: Approval | None = None,
        batch_size: int = 25,
        limit: int | None = None,
    ) -> None:
        self.api = api
        self.log = log
        self.batch_size = batch_size
        self.remaining = limit
        self.can_edit = False
        self.prepared: dict[str, Change] = {}
        self.selection: Selection | None = None
        if not log.publish:
            return
        if (
            not approval
            or approval.digest != log.approval
            or log.site != approval.selection.site
            or api.site != log.site
            or approval.report["build"] != log.build
            or log.metadata["mode"] != "publish"
        ):
            msg = "Publishing requires a reviewed approval for this site and build."
            raise ValueError(msg)
        if not 1 <= batch_size <= 50 or (limit is not None and limit < 1):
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
        """Check the entire selection, including the activation, before the first write."""
        if self.selection is None or self.prepared or self.can_edit:
            msg = "Expected one fresh comparison of the approved changes."
            raise ValueError(msg)
        expected = self.selection.pending
        ready = {}
        for change in changes:
            title = change.title
            edit = expected.get(title)
            if (
                not edit
                or title in ready
                or edit.topic != change.topic
                or edit.identity != (change.source.identity[1] if change.source else "")
                or (change.source and change.source.game != self.log.site.game)
                or change.base.namespace != self.log.site.normalize(title)[1]
                or not edit.matches(change.base, change.text)
                or (change.uploads, change.shared_icon, change.reuse_icon)
                != (edit.uploads, edit.shared_icon, edit.reuse_icon)
            ):
                msg = f"{title} no longer matches the approval. Compare again."
                raise ValueError(msg)
            ready[title] = change
        if ready.keys() != expected.keys():
            msg = "Some approved changes could not be regenerated. Compare again."
            raise ValueError(msg)
        self.prepared = ready

    def authenticate(self) -> None:
        if not self.prepared:
            msg = "Cannot write before checking the approval"
            raise RuntimeError(msg)
        if not self.can_edit:
            self.api.enable_edits()
            self.can_edit = True

    def apply(self, changes: Sequence[Change]) -> None:
        if not self.log.publish:
            return
        if self.remaining is None:
            msg = "Missing approval limit."
            raise ValueError(msg)
        for change in changes[self.remaining :]:
            self.log.note(change.topic, "deferred", change.title, "Edit limit reached")
        changes = changes[: self.remaining]
        for start in range(0, len(changes), self.batch_size):
            group = changes[start : start + self.batch_size]
            self.remaining -= len(group)
            self._batch(group)

    def _batch(self, changes: Sequence[Change]) -> None:
        if any(self.prepared.get(c.title) is not c or not c.edits_text for c in changes):
            msg = "This page was not approved for editing."
            raise ValueError(msg)
        self.authenticate()
        saved = {}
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
                except WikiRefusal as exc:
                    if exc.code not in _CONFLICTS | _PROTECTED:
                        raise
                    status = "conflict" if exc.code in _CONFLICTS else "blocked"
                    self.log.note(change.topic, status, change.title, str(exc))
                    msg = f"Stopped at {change.title}. Review the conflict before continuing."
                    raise ValueError(msg) from exc
                saved[change.title] = change
                if revision:
                    self.log.record({**self.log.attempts[change.title], "submitted": revision})
        finally:
            if saved:
                report_progress("Rechecking saved revisions")
                verify_batch(
                    self.api, self.log, [self.log.attempts[t] for t in saved], changes=saved
                )
