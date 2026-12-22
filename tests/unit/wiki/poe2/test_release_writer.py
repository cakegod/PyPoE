import os
from dataclasses import replace
from io import FileIO
from pathlib import Path
from typing import IO, TYPE_CHECKING, TypedDict, Unpack, cast, override

import msgspec
import pytest

from pypoe.export.draft import Draft
from pypoe.wiki.api import Snapshot, WikiAPI, WikiRefusalError
from pypoe.wiki.release.compare import compare_wiki
from pypoe.wiki.release.log import Change, ReleaseLog
from pypoe.wiki.release.review import Review
from pypoe.wiki.release.shared_icons import Upload
from pypoe.wiki.release.state import Baseline
from pypoe.wiki.release.writer import ReleaseWriter
from pypoe.wiki.sites import POE2, Site
lazy from tests._native import Native

from ._checks import expect_result
from ._spy import Spy

if TYPE_CHECKING:
    from collections.abc import Buffer, Callable, Iterable, Sequence

BUILD = "1.0.0.1"
ITEM_OLD = "{{Item|metadata_id=Metadata/A|class_id=Bow|stack_size=1}}"
ITEM_NEW = ITEM_OLD.replace("stack_size=1", "stack_size=2")
PAGES: list[Snapshot] = [
    Snapshot(name, i, 100 + i, ITEM_OLD, "now") for i, name in enumerate(("A", "B", "C"), 1)
]
EDITS: list[Change] = [
    Change("items", page, ITEM_NEW, Draft("items", page.title, ITEM_NEW)) for page in PAGES
]
SAVED_REVISION = 102
EXPECTED_SAVES = 2


def _json_line(raw: str | bytes) -> dict[str, object]:
    data = raw.encode() if isinstance(raw, str) else raw
    return msgspec.json.decode(data, type=dict[str, object])


def _json_dict(path: Path) -> dict[str, object]:
    return msgspec.json.decode(path.read_bytes(), type=dict[str, object])


class _WriterAPI:
    site: Site = POE2
    title_limit: int = 500

    def __init__(self) -> None:
        self.save: Spy[int] = Spy()
        self.snapshots: Spy[dict[str, Snapshot | None]] = Spy()
        self.file_states: Spy[dict[str, str | None]] = Spy(return_value={})
        self.login_reader: Spy[frozenset[str]] = Spy(return_value=frozenset({"edit", "upload"}))
        self.calls: list[object] = []

    def enable_edits(self) -> None:
        self.calls.append("enable_edits")


def _no_credentials() -> tuple[str, str]:
    return "name", ""


class WriterOptions(TypedDict, total=False):
    batch_size: int
    limit: int | None


@pytest.fixture(autouse=True)
def rendered(monkeypatch: pytest.MonkeyPatch) -> None:
    # Rendering and Cargo have separate API contract tests.
    def no_verify(_api: object, _pages: object) -> dict[str, object]:
        return {}

    monkeypatch.setattr("pypoe.wiki.release.writer.verify_articles", no_verify)


def approved_writer(
    api: _WriterAPI,
    log: ReleaseLog,
    credentials: Callable[[], tuple[str, str]],
    *,
    changes: Sequence[Change] = EDITS,
    **options: Unpack[WriterOptions],
) -> ReleaseWriter:
    from pypoe.wiki.release.approval import approve

    api.site = log.site
    api.title_limit = 500
    with ReleaseLog(log.directory.parents[1], BUILD, publish=False) as preview:
        preview.metadata.update(
            data_dir="client",
            topics=["items"],
            create=False,
            language="English",
            bundle_index_sha256="0" * 64,
        )
        for change in changes:
            assert preview.propose(change)
        assert preview.finish(completed=True) == 0
    review = Review.read(preview.directory)
    approval = approve(review, review.changes)
    log.approval = approval.digest
    writer = ReleaseWriter(
        cast("WikiAPI", cast("object", api)), log, credentials, approval=approval, **options
    )
    writer.prepare(changes)
    return writer


def simulate() -> _WriterAPI:
    def next_revision(base: Snapshot, *_args: object, **_kwargs: object) -> int:
        return base.revision + 1

    def read_snapshots(titles: Iterable[str], **_kwargs: object) -> dict[str, Snapshot | None]:
        return {
            p.title: replace(p, text=ITEM_NEW, revision=p.revision + 1)
            for p in PAGES
            if p.title in titles
        }

    api = _WriterAPI()
    api.save.side_effect = next_revision
    api.snapshots.side_effect = read_snapshots
    return api


def script_errors_on_read(api: _WriterAPI) -> None:
    read = cast("Callable[..., dict[str, Snapshot | None]]", api.snapshots.side_effect)

    def broken(titles: Iterable[str], *, script_errors: set[str]) -> dict[str, Snapshot | None]:
        script_errors.update(titles)
        return read(titles)

    api.snapshots.side_effect = broken


@pytest.mark.shared_native
@pytest.mark.usefixtures("writer_backend")
def test_preview_only_logs_old_and_new_bodies(tmp_path: Path) -> None:
    api = _WriterAPI()
    credentials: Spy[tuple[str, str]] = Spy()
    with ReleaseLog(tmp_path, BUILD, publish=False) as log:
        assert log.propose(EDITS[0])
        ReleaseWriter(cast("WikiAPI", cast("object", api)), log, credentials).apply(EDITS)
        assert not log.history.exists()
        assert log.finish(completed=True) == 0
    credentials.assert_not_called()
    api.save.assert_not_called()
    plan = _json_dict(log.directory / "plan.jsonl")
    assert plan["before"] == ITEM_OLD
    assert plan["after"] == ITEM_NEW


@pytest.mark.shared_native
@pytest.mark.usefixtures("writer_backend")
def test_bot_logs_verified_revisions_in_bounded_batches_and_does_not_fight_reverts(
    tmp_path: Path,
) -> None:
    api = simulate()
    credentials = Spy[tuple[str, str]](return_value=("Bot@Login", "Example password"))
    with ReleaseLog(tmp_path, BUILD, publish=True) as log:
        writer = approved_writer(api, log, credentials, batch_size=1, limit=2)
        writer.apply([c for c in EDITS if log.propose(c)])
        assert log.finish(completed=True) == 0
    assert api.snapshots.call_count == EXPECTED_SAVES
    assert api.save.call_count == EXPECTED_SAVES
    assert log.counts["items"]["deferred"] == 1
    credentials.assert_called_once()
    history = log.history.read_text()
    assert "Example password" not in history
    assert [_json_line(row)["saved"] for row in history.splitlines()] == [
        None,
        None,
        102,
        None,
        None,
        103,
    ]
    with ReleaseLog(tmp_path, BUILD, publish=True) as rerun:
        assert not rerun.propose(Change("items", replace(PAGES[0], revision=108), ITEM_NEW))
        assert rerun.counts["items"]["conflict"] == 1
        assert rerun.propose(EDITS[-1])


@pytest.mark.shared_native
@pytest.mark.usefixtures("writer_backend")
def test_stop_on_edit_conflict_and_verify_prior_pages(tmp_path: Path) -> None:
    api = simulate()
    api.save.side_effect = [102, WikiRefusalError("editconflict", "edited"), 104]
    with ReleaseLog(tmp_path, BUILD, publish=True) as log:
        writer = approved_writer(api, log, _no_credentials)
        with pytest.raises(ValueError, match="Stopped at B"):
            writer.apply([c for c in EDITS if log.propose(c)])
        assert log.counts["items"]["conflict"] == 1
        assert log.counts["items"]["saved"] == 1
        assert api.save.call_count == EXPECTED_SAVES
        assert log.finish(completed=True) == 1


@pytest.mark.shared_native
@pytest.mark.usefixtures("writer_backend")
def test_interruption_keeps_last_pending_write_and_verifies_earlier_saves(tmp_path: Path) -> None:
    api = simulate()
    api.save.side_effect = [102, ValueError("No edit will be retried automatically.")]
    with ReleaseLog(tmp_path, BUILD, publish=True) as log:
        writer = approved_writer(api, log, _no_credentials)
        with pytest.raises(ValueError, match="No edit"):
            writer.apply([c for c in EDITS if log.propose(c)])
        assert api.save.call_count == EXPECTED_SAVES
    with ReleaseLog(tmp_path, BUILD, publish=True) as followup:
        assert followup.last["A"]["saved"] == SAVED_REVISION
        assert followup.last["B"]["saved"] is None
        assert "C" not in followup.last
        assert followup.propose(EDITS[1])  # Same original revision is still present.
        assert not followup.propose(
            Change("items", replace(PAGES[1], revision=188, text="other"), ITEM_NEW)
        )


@pytest.mark.shared_native
@pytest.mark.usefixtures("writer_backend")
def test_script_error_keeps_saved_revision_and_stops_before_the_next_batch(tmp_path: Path) -> None:
    api = simulate()
    with ReleaseLog(tmp_path, BUILD, publish=False) as preview:
        assert preview.propose(EDITS[0])
        assert preview.finish(completed=True) == 0

    script_errors_on_read(api)
    with ReleaseLog(tmp_path, BUILD, publish=True) as log:
        writer = approved_writer(api, log, _no_credentials, batch_size=1)
        with pytest.raises(ValueError, match="script errors on A"):
            writer.apply([c for c in EDITS if log.propose(c)])
        assert api.save.call_count == 1
        assert log.last["A"]["saved"] == SAVED_REVISION
        assert log.counts["items"]["error"] == 1
        assert log.finish(completed=False) == 1
    report = Review.read(log.directory, mode="publish")
    [result] = report.publication_results(Review.read(preview.directory).changes)
    assert result.status == "Saved with errors"
    assert "Saved revision 102" in result.detail()


@pytest.mark.shared_native
@pytest.mark.usefixtures("writer_backend")
def test_saved_script_error_is_not_hidden_by_a_tooltip_review_note(tmp_path: Path) -> None:
    api = simulate()
    script_errors_on_read(api)
    change = replace(EDITS[0], tooltip_diff="description\nold → new")
    with ReleaseLog(tmp_path, BUILD, publish=True) as log:
        writer = approved_writer(api, log, _no_credentials, batch_size=1, changes=[change])
        assert log.propose(change)
        with pytest.raises(ValueError, match="script errors on A"):
            writer.apply([change])
        assert log.finish(completed=False) == 1
    report = Review.read(log.directory, mode="publish")
    assert [(row.status, row.title) for row in report.problems] == [
        ("error", "A"),
        ("review", "A"),
    ]
    [result] = report.publication_results(report.changes)
    assert result.status == "Saved with errors"
    assert "Saved revision 102" in result.detail()
    report.problems.reverse()
    [result] = report.publication_results(report.changes)
    assert result.status == "Saved with errors"


def script_error_retry(tmp_path: Path) -> tuple[Snapshot, Draft]:
    base = Snapshot("A", 1, 101, ITEM_OLD, "now")
    saved = replace(base, revision=102, text=ITEM_NEW)
    source = Draft("items", "A", ITEM_NEW)
    api = _WriterAPI()
    api.save.return_value = 102

    def snapshots(titles: Iterable[str], *, script_errors: set[str]) -> dict[str, Snapshot | None]:
        script_errors.update(titles)
        return {"A": saved}

    api.snapshots.side_effect = snapshots
    with ReleaseLog(tmp_path, BUILD, publish=True) as log:
        change = Change("items", base, ITEM_NEW, source)
        writer = approved_writer(api, log, _no_credentials, batch_size=1, changes=[change])
        assert log.propose(change)
        with pytest.raises(ValueError, match="script errors on A"):
            writer.apply([change])
        assert log.finish(completed=False) == 1
    return saved, source


@pytest.mark.parametrize("revision", [102, 103])
@pytest.mark.shared_native
@pytest.mark.usefixtures("writer_backend")
def test_script_error_revision_stays_unconfirmed_on_the_next_run(
    tmp_path: Path, revision: int
) -> None:
    saved, source = script_error_retry(tmp_path)
    retry = Change("items", replace(saved, revision=revision), ITEM_NEW, source)
    with ReleaseLog(tmp_path, BUILD, publish=True) as log:
        assert not log.propose(retry)
        assert log.counts["items"]["error"] == 1
        assert log.counts["items"]["current"] == 0
        log.baseline.commit()
        assert log.finish(completed=True) == 1
    baseline = Baseline(tmp_path, BUILD, publish=True)
    try:
        assert source.identity not in baseline.records
    finally:
        baseline.close()


@pytest.mark.shared_native
@pytest.mark.usefixtures("writer_backend")
def test_moved_script_error_page_stays_held_by_page_id(tmp_path: Path) -> None:
    saved, source = script_error_retry(tmp_path)
    moved = replace(saved, title="B")
    retry = Change("items", moved, ITEM_NEW, source)

    def listed(_titles: Iterable[str], *, script_errors: set[str]) -> dict[str, Snapshot | None]:
        script_errors.add("B")
        return {"A": moved}

    live = _WriterAPI()
    live.snapshots.side_effect = listed
    with ReleaseLog(tmp_path, BUILD, publish=True) as log:
        log.recheck_script_errors(cast("WikiAPI", cast("object", live)))
        assert log.last["A"]["script_error"] is True
        assert not log.propose(retry)
        assert log.counts["items"]["error"] == 1
        assert log.counts["items"]["current"] == 0
        log.baseline.commit()
        assert log.finish(completed=True) == 1
    baseline = Baseline(tmp_path, BUILD, publish=True)
    try:
        assert source.identity not in baseline.records
    finally:
        baseline.close()
    assert not (log.directory / "plan.jsonl").read_text()


@pytest.mark.shared_native
@pytest.mark.usefixtures("writer_backend")
def test_moved_script_error_hold_survives_pending_new_title_entry(tmp_path: Path) -> None:
    saved, source = script_error_retry(tmp_path)
    moved = replace(saved, title="B")
    retry = Change("items", moved, ITEM_NEW, source)
    with ReleaseLog(tmp_path, BUILD, publish=True) as log:
        log.checkpoint(retry)
        assert log.last["B"]["saved"] is None
        assert not log.propose(retry)
        assert log.counts["items"]["error"] == 1
        assert log.counts["items"]["current"] == 0
        assert log.finish(completed=True) == 1


@pytest.mark.shared_native
@pytest.mark.usefixtures("writer_backend")
def test_moved_script_error_hold_clears_after_live_category_check(tmp_path: Path) -> None:
    saved, source = script_error_retry(tmp_path)
    moved = replace(saved, title="B")
    live = _WriterAPI()
    live.snapshots.return_value = {"A": moved}
    with ReleaseLog(tmp_path, BUILD, publish=True) as log:
        log.recheck_script_errors(cast("WikiAPI", cast("object", live)))
        assert "script_error" not in log.last["A"]
        assert not log.propose(Change("items", moved, ITEM_NEW, source))
        assert log.counts["items"]["current"] == 1
        assert log.finish(completed=True) == 0


@pytest.mark.shared_native
@pytest.mark.usefixtures("writer_backend")
def test_script_error_hold_blocks_pending_artwork_uploads(tmp_path: Path) -> None:
    saved, source = script_error_retry(tmp_path)
    upload = Upload("Icon.png", "0" * 64, "0" * 40)
    retry = Change("items", saved, ITEM_NEW, source, (upload,))
    with ReleaseLog(tmp_path, BUILD, publish=True) as log:
        assert not log.propose(retry)
        assert log.counts["items"]["error"] == 1
        assert log.counts["items"]["artwork"] == 0
        assert log.finish(completed=True) == 1


@pytest.mark.shared_native
@pytest.mark.usefixtures("writer_backend")
def test_script_error_hold_clears_only_after_live_category_check(tmp_path: Path) -> None:
    saved, source = script_error_retry(tmp_path)

    def listed(titles: Iterable[str], *, script_errors: set[str]) -> dict[str, Snapshot | None]:
        script_errors.update(titles)
        return {"A": saved}

    api = _WriterAPI()
    api.snapshots.return_value = {"A": None}
    with ReleaseLog(tmp_path, BUILD, publish=True) as log:
        log.recheck_script_errors(cast("WikiAPI", cast("object", api)))
        assert log.last["A"]["script_error"] is True
        api.snapshots.return_value = None
        api.snapshots.side_effect = listed
        log.recheck_script_errors(cast("WikiAPI", cast("object", api)))
        assert log.last["A"]["script_error"] is True
        api.snapshots.side_effect = None
        api.snapshots.return_value = {"A": saved}
        log.recheck_script_errors(cast("WikiAPI", cast("object", api)))
        assert "script_error" not in log.last["A"]
        assert not log.propose(Change("items", saved, ITEM_NEW, source))
        assert log.counts["items"]["current"] == 1
        assert log.counts["items"]["error"] == 0
        assert log.finish(completed=True) == 0
    with ReleaseLog(tmp_path, BUILD, publish=False) as preview:
        assert "script_error" not in preview.last["A"]
        live = _WriterAPI()
        preview.recheck_script_errors(cast("WikiAPI", cast("object", live)))
        live.snapshots.assert_not_called()


@pytest.mark.shared_native
@pytest.mark.usefixtures("writer_backend")
def test_compare_wiki_rechecks_held_script_errors_with_the_live_api(tmp_path: Path) -> None:
    saved, source = script_error_retry(tmp_path)
    live = _WriterAPI()

    def saved_snapshots(_titles: Iterable[str], **_kwargs: object) -> dict[str, Snapshot | None]:
        return {"A": saved}

    live.snapshots.side_effect = saved_snapshots
    with ReleaseLog(tmp_path, BUILD, publish=True) as log:
        live.site = log.site
        expect_result(
            compare_wiki(
                cast("WikiAPI", cast("object", live)),
                log,
                [],
                set(),
                create=False,
                live_api=cast("WikiAPI", cast("object", live)),
            )
        )
        live.snapshots.assert_called_once_with(["A"], script_errors=set[str]())
        assert "script_error" not in log.last["A"]
        assert not log.propose(Change("items", saved, ITEM_NEW, source))
        assert log.counts["items"]["current"] == 1
        assert log.finish(completed=True) == 0


@pytest.mark.shared_native
@pytest.mark.usefixtures("writer_backend")
def test_failed_read_back_stops_before_the_next_batch(tmp_path: Path) -> None:
    api = _WriterAPI()
    api.save.return_value = 102
    api.snapshots.return_value = {"A": PAGES[0]}
    with ReleaseLog(tmp_path, BUILD, publish=True) as log:
        writer = approved_writer(api, log, _no_credentials, batch_size=1)
        with pytest.raises(ValueError, match="Stopped"):
            writer.apply([c for c in EDITS if log.propose(c)])
        [saved_call] = api.save.call_args_list
        assert saved_call.args == (PAGES[0], ITEM_NEW, BUILD)
        assert saved_call.kwargs == {"summary": EDITS[0].summary, "bot": True}


@pytest.mark.shared_native
def test_journal_recovery_preserves_complete_records_and_refuses_interior_damage(
    native: Native | None,
    tmp_path: Path,
) -> None:
    with ReleaseLog(tmp_path, BUILD, publish=True) as log:
        log.checkpoint(EDITS[0])
    journal = log.history
    complete = journal.read_bytes()
    assert journal.write_bytes(complete.rstrip()) > 0
    with ReleaseLog(tmp_path, BUILD, publish=True) as resumed:
        assert EDITS[0].title in resumed.last
        resumed.checkpoint(EDITS[1])
    assert len(journal.read_bytes().splitlines()) == EXPECTED_SAVES
    damaged = complete + b'{"title":'
    assert journal.write_bytes(damaged) > 0
    with ReleaseLog(tmp_path, BUILD, publish=False) as preview:
        assert EDITS[0].title in preview.last
    assert journal.read_bytes() == damaged
    interior = damaged + b"\n" + complete
    assert journal.write_bytes(interior) > 0
    with (
        pytest.raises(ValueError, match="Expecting value"),
        ReleaseLog(tmp_path, BUILD, publish=True),
    ):
        pytest.fail("Corrupt journal accepted")
    assert journal.read_bytes() == interior
    if native is not None:
        out = tmp_path / "native.jsonl"
        out.write_bytes(complete.rstrip())
        assert native("release.journal", str(out), True, EDITS[1], None) == [
            EDITS[0].title,
            EDITS[1].title,
        ]
        assert len(out.read_bytes().splitlines()) == EXPECTED_SAVES
        out.write_bytes(damaged)
        assert native("release.journal", str(out), False, None, None) == [EDITS[0].title]
        assert out.read_bytes() == damaged
        out.write_bytes(interior)
        assert "Expecting value" in native.reject("release.journal", str(out), True, None, None)
        assert out.read_bytes() == interior


def _fault_journal_copy(journal: Path, failure: str, monkeypatch: pytest.MonkeyPatch) -> None:
    real_open = Path.open

    class FaultyFile(FileIO):
        def __init__(self, path: Path, mode: str) -> None:
            super().__init__(path, mode)
            self.source: bool = path == journal

        @override
        def read(self, size: int | None = -1, /) -> bytes:
            if self.source:
                if failure == "read":
                    raise OSError("Injected journal read failure")
                if failure == "short-read":
                    return b""
            result = super().read(size)
            assert isinstance(result, bytes)
            return result

        @override
        def write(self, data: Buffer, /) -> int:
            if not self.source and failure == "short-write":
                result = super().write(memoryview(data)[:1])
            else:
                result = super().write(data)
            assert isinstance(result, int)
            return result

    def open_faulty(
        path: Path, mode: str = "r", *args: object, **kwargs: object
    ) -> IO[str] | IO[bytes]:
        if (path == journal and mode == "r+b") or (
            path.name == "edits.original.jsonl" and mode == "xb"
        ):
            return FaultyFile(path, mode)
        opener = cast("Callable[..., IO[str] | IO[bytes]]", real_open)
        return opener(path, mode, *args, **kwargs)

    monkeypatch.setattr(Path, "open", open_faulty)


def _fault_journal_sync(
    journal: Path, failure: str, appended: bytes, monkeypatch: pytest.MonkeyPatch
) -> None:
    real_sync = os.fsync

    def sync_faulty(fd: int) -> None:
        if failure == "sync":
            raise OSError("Injected journal sync failure")
        real_sync(fd)
        if failure == "growth":
            with journal.open("ab") as writer:
                assert writer.write(appended) == len(appended)

    monkeypatch.setattr(os, "fsync", sync_faulty)


_JOURNAL_CHANGED = "Journal changed during recovery. Stop other writers and retry."


@pytest.mark.parametrize(
    ("failure", "error", "message"),
    [
        ("read", OSError, "Injected journal read failure"),
        ("short-read", ValueError, _JOURNAL_CHANGED),
        ("short-write", OSError, "Incomplete journal backup"),
        ("sync", OSError, "Injected journal sync failure"),
        ("growth", ValueError, _JOURNAL_CHANGED),
    ],
)
@pytest.mark.shared_native
def test_failed_journal_backup_leaves_source_untouched(
    native: Native | None,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    failure: str,
    error: type[Exception],
    message: str,
) -> None:
    with ReleaseLog(tmp_path, BUILD, publish=True) as log:
        log.checkpoint(EDITS[0])
    journal = log.history
    prefix = journal.read_bytes()
    damaged = prefix + b'{"title":'
    assert journal.write_bytes(damaged) == len(damaged)
    appended = b"racing append"
    with monkeypatch.context() as faults:
        _fault_journal_copy(journal, failure, faults)
        _fault_journal_sync(journal, failure, appended, faults)
        with pytest.raises(error) as failed, ReleaseLog(tmp_path, BUILD, publish=True):
            pytest.fail("Recovery proceeded after a backup failure")
    assert str(failed.value) == message
    if failure == "growth":
        [backup] = journal.parent.glob("*/edits.original.jsonl")
        assert backup.read_bytes() == damaged
        damaged += appended
    if native is not None:
        out = tmp_path / "native.jsonl"
        out.write_bytes(prefix + b'{"title":')
        assert (
            native.reject("release.journal", str(out), True, None, [failure, appended]) == message
        )
        assert out.read_bytes() == damaged
        if failure == "short-read":
            assert native("release.journal", str(out), True, None, None) == [EDITS[0].title]
            assert out.read_bytes() == prefix
    assert journal.read_bytes() == damaged
    if failure == "short-read":
        [partial] = journal.parent.glob("*/edits.original.jsonl")
        assert partial.read_bytes() == b""
        assert not (partial.parent / "report.json").exists()
        with ReleaseLog(tmp_path, BUILD, publish=True) as retry:
            assert (retry.directory / "edits.original.jsonl").read_bytes() == damaged
        assert journal.read_bytes() == prefix
        assert partial.read_bytes() == b""
