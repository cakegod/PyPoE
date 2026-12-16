"""Serial bot writes with bounded verification batches and an interruption journal."""

from collections.abc import Callable, Sequence

from PyPoE.support.progress import report_progress
from PyPoE.wiki.poe2.publishing.job_api import JobAPI
from PyPoE.wiki.poe2.publishing.release.log import Change, ReleaseLog
from PyPoE.wiki.poe2.publishing.update_api import WikiAPI, WikiRefusal, recheck_pages

_CONFLICTS = frozenset(
    {"editconflict", "articleexists", "pagedeleted", "nocreate-missing", "missingtitle"}
)
_PROTECTED = frozenset(
    {"protectedpage", "protectedtitle", "cascadeprotected", "titleblacklist-forbidden"}
)


class ReleaseWriter:
    def __init__(
        self,
        api: WikiAPI,
        log: ReleaseLog,
        credentials: Callable[[], tuple[str, str]],
        *,
        batch_size: int = 25,
        limit: int | None = None,
    ) -> None:
        self.api = api
        self.log = log
        self.credentials = credentials
        self.batch_size = batch_size
        self.remaining = limit
        self.signed_in = False
        self.can_edit = False

    def sign_in_for_checks(self, *, upload: bool = False) -> None:
        """Use the confirmed publisher for reads without requesting an edit token."""
        if not self.log.publish:
            raise RuntimeError("Cannot authenticate a publisher for a preview")
        if not isinstance(self.api, JobAPI):
            credentials = self.credentials()
            report_progress("Signing in to check selected pages")
            try:
                rights = self.api.login_reader(*credentials)
            except (ValueError, KeyError) as exc:
                self.log.metadata["publisher_login_failed"] = True
                raise ValueError(
                    "Publisher sign-in failed. Check the Bot Password and connection."
                ) from exc
            if upload and "upload" not in rights:
                raise ValueError("The wiki account lacks upload permission.")
        self.signed_in = True
        self.log.metadata["read_batch_limit"] = self.api.title_limit

    def authenticate(self) -> None:
        if not self.log.publish:
            raise RuntimeError("Cannot authenticate a preview")
        if not self.can_edit:
            if self.signed_in:
                self.api.enable_edits()
            else:
                self.api.login(*self.credentials())
            self.can_edit = True

    def apply(self, changes: Sequence[Change]) -> None:
        if not self.log.publish:
            return
        if self.remaining is not None:
            for change in changes[self.remaining :]:
                self.log.note(change.topic, "deferred", change.title, "Edit limit reached")
            changes = changes[: self.remaining]
            self.remaining -= len(changes)
        for start in range(0, len(changes), self.batch_size):
            self._batch(changes[start : start + self.batch_size])

    def _batch(self, changes: Sequence[Change]) -> None:
        self.authenticate()
        saved: list[tuple[Change, int | None]] = []
        try:
            for number, change in enumerate(changes):
                report_progress(
                    "Publishing batch",
                    number,
                    len(changes),
                    "checked",
                    detail=f"{len(saved)} written, {number - len(saved)} skipped",
                )
                self.log.checkpoint(change)
                try:
                    revision = self.api.save(
                        change.base, change.text, self.log.build, summary=change.summary, bot=True
                    )
                except WikiRefusal as exc:
                    if exc.code not in _CONFLICTS | _PROTECTED:
                        raise
                    status = "conflict" if exc.code in _CONFLICTS else "review"
                    self.log.note(change.topic, status, change.title, str(exc))
                    continue
                saved.append((change, revision))
        finally:
            if saved:
                self._verify(saved)

    def _verify(self, saved: list[tuple[Change, int | None]]) -> None:
        report_progress("Rechecking saved revisions")
        errors: set[str] = set()
        pages = recheck_pages(
            self.api,
            [change.base for change, _ in saved],
            script_errors=errors if any(c.base.model == "wikitext" for c, _ in saved) else None,
        )
        failed = []
        for number, (change, revision) in enumerate(saved):
            report_progress(
                "Verifying batch", number, len(saved), "edits", detail=f"{len(failed)} failed"
            )
            page = pages[change.title]
            if (
                page is None
                or page.missing
                or page.title != change.title
                or (not change.base.missing and page.page_id != change.base.page_id)
                or (revision and page.revision != revision)
                or page.text != change.text
            ):
                self.log.note(
                    change.topic, "error", change.title, "Could not verify the saved revision"
                )
                failed.append(change.title)
            elif page.title in errors:
                # The edit exists. Keep its revision in the journal, but don't
                # treat broken output as the next confirmed build baseline.
                self.log.checkpoint(change, page, script_error=True)
            else:
                self.log.checkpoint(change, page)
        self.log.baseline.commit()
        if failed:
            raise ValueError(f"Stopped after a saved revision did not match: {', '.join(failed)}")
        if errors:
            raise ValueError(
                f"Stopped after the wiki reported script errors on {', '.join(sorted(errors))}"
            )
