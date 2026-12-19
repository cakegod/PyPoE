import json
from collections.abc import Callable, Iterable, Sequence
from dataclasses import replace
from pathlib import Path
from typing import TypedDict, cast
from unittest.mock import Mock, call

import pytest
from typing_extensions import Unpack

from PyPoE.export.draft import Draft
from PyPoE.wiki.api import Snapshot, WikiRefusal
from PyPoE.wiki.release.compare import compare_wiki
from PyPoE.wiki.release.log import Change, ReleaseLog
from PyPoE.wiki.release.review import Review
from PyPoE.wiki.release.shared_icons import Upload
from PyPoE.wiki.release.state import Baseline
from PyPoE.wiki.release.writer import ReleaseWriter

from ._checks import expect_result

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


class WriterOptions(TypedDict, total=False):
    batch_size: int
    limit: int | None


@pytest.fixture(autouse=True)
def rendered(monkeypatch: pytest.MonkeyPatch) -> None:
    # Rendering and Cargo have separate API contract tests.
    monkeypatch.setattr("PyPoE.wiki.release.writer.verify_articles", lambda _api, _pages: {})


def approved_writer(
    api: Mock,
    log: ReleaseLog,
    credentials: Callable[[], tuple[str, str]],
    *,
    changes: Sequence[Change] = EDITS,
    **options: Unpack[WriterOptions],
) -> ReleaseWriter:
    from PyPoE.wiki.release.approval import approve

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
    writer = ReleaseWriter(api, log, credentials, approval=approval, **options)
    writer.prepare(changes)
    return writer


def simulate() -> Mock:
    api = Mock()
    api.save.side_effect = lambda base, *_a, **_k: base.revision + 1
    api.snapshots.side_effect = lambda titles, **_kwargs: {
        p.title: replace(p, text=ITEM_NEW, revision=p.revision + 1)
        for p in PAGES
        if p.title in titles
    }
    return api


def script_errors_on_read(api: Mock) -> None:
    read = cast("Callable[..., dict[str, Snapshot]]", api.snapshots.side_effect)

    def broken(titles: Iterable[str], *, script_errors: set[str]) -> dict[str, Snapshot]:
        script_errors.update(titles)
        return read(titles)

    api.snapshots.side_effect = broken


def test_preview_only_logs_old_and_new_bodies(tmp_path: Path) -> None:
    api, credentials = Mock(), Mock()
    with ReleaseLog(tmp_path, BUILD, publish=False) as log:
        assert log.propose(EDITS[0])
        ReleaseWriter(api, log, credentials).apply(EDITS)
        assert not log.history.exists()
        assert log.finish(completed=True) == 0
    credentials.assert_not_called()
    api.save.assert_not_called()
    plan = json.loads((log.directory / "plan.jsonl").read_text())
    assert plan["before"] == ITEM_OLD
    assert plan["after"] == ITEM_NEW


def test_bot_logs_verified_revisions_in_bounded_batches_and_does_not_fight_reverts(
    tmp_path: Path,
) -> None:
    api, credentials = simulate(), Mock(return_value=("Bot@Login", "Example password"))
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
    assert [json.loads(row)["saved"] for row in history.splitlines()] == [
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


def test_stop_on_edit_conflict_and_verify_prior_pages(tmp_path: Path) -> None:
    api = simulate()
    api.save.side_effect = [102, WikiRefusal("editconflict", "edited"), 104]
    with ReleaseLog(tmp_path, BUILD, publish=True) as log:
        writer = approved_writer(api, log, lambda: ("name", ""))
        with pytest.raises(ValueError, match="Stopped at B"):
            writer.apply([c for c in EDITS if log.propose(c)])
        assert log.counts["items"]["conflict"] == 1
        assert log.counts["items"]["saved"] == 1
        assert api.save.call_count == EXPECTED_SAVES
        assert log.finish(completed=True) == 1


def test_interruption_keeps_last_pending_write_and_verifies_earlier_saves(tmp_path: Path) -> None:
    api = simulate()
    api.save.side_effect = [102, ValueError("No edit will be retried automatically.")]
    with ReleaseLog(tmp_path, BUILD, publish=True) as log:
        writer = approved_writer(api, log, lambda: ("name", ""))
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


def test_script_error_keeps_saved_revision_and_stops_before_the_next_batch(tmp_path: Path) -> None:
    api = simulate()
    with ReleaseLog(tmp_path, BUILD, publish=False) as preview:
        assert preview.propose(EDITS[0])
        assert preview.finish(completed=True) == 0

    script_errors_on_read(api)
    with ReleaseLog(tmp_path, BUILD, publish=True) as log:
        writer = approved_writer(api, log, lambda: ("name", ""), batch_size=1)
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


def test_saved_script_error_is_not_hidden_by_a_tooltip_review_note(tmp_path: Path) -> None:
    api = simulate()
    script_errors_on_read(api)
    change = replace(EDITS[0], tooltip_diff="description\nold → new")
    with ReleaseLog(tmp_path, BUILD, publish=True) as log:
        writer = approved_writer(api, log, lambda: ("name", ""), batch_size=1, changes=[change])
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
    api = Mock()
    api.save.return_value = 102

    def snapshots(titles: Iterable[str], *, script_errors: set[str]) -> dict[str, Snapshot]:
        script_errors.update(titles)
        return {"A": saved}

    api.snapshots.side_effect = snapshots
    with ReleaseLog(tmp_path, BUILD, publish=True) as log:
        change = Change("items", base, ITEM_NEW, source)
        writer = approved_writer(api, log, lambda: ("name", ""), batch_size=1, changes=[change])
        assert log.propose(change)
        with pytest.raises(ValueError, match="script errors on A"):
            writer.apply([change])
        assert log.finish(completed=False) == 1
    return saved, source


@pytest.mark.parametrize("revision", [102, 103])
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


def test_moved_script_error_page_stays_held_by_page_id(tmp_path: Path) -> None:
    saved, source = script_error_retry(tmp_path)
    moved = replace(saved, title="B")
    retry = Change("items", moved, ITEM_NEW, source)

    def listed(_titles: Iterable[str], *, script_errors: set[str]) -> dict[str, Snapshot]:
        script_errors.add("B")
        return {"A": moved}

    live = Mock()
    live.snapshots.side_effect = listed
    with ReleaseLog(tmp_path, BUILD, publish=True) as log:
        log.recheck_script_errors(live)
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


def test_moved_script_error_hold_clears_after_live_category_check(tmp_path: Path) -> None:
    saved, source = script_error_retry(tmp_path)
    moved = replace(saved, title="B")
    live = Mock()
    live.snapshots.return_value = {"A": moved}
    with ReleaseLog(tmp_path, BUILD, publish=True) as log:
        log.recheck_script_errors(live)
        assert "script_error" not in log.last["A"]
        assert not log.propose(Change("items", moved, ITEM_NEW, source))
        assert log.counts["items"]["current"] == 1
        assert log.finish(completed=True) == 0


def test_script_error_hold_blocks_pending_artwork_uploads(tmp_path: Path) -> None:
    saved, source = script_error_retry(tmp_path)
    upload = Upload("Icon.png", "0" * 64, "0" * 40)
    retry = Change("items", saved, ITEM_NEW, source, (upload,))
    with ReleaseLog(tmp_path, BUILD, publish=True) as log:
        assert not log.propose(retry)
        assert log.counts["items"]["error"] == 1
        assert log.counts["items"]["artwork"] == 0
        assert log.finish(completed=True) == 1


def test_script_error_hold_clears_only_after_live_category_check(tmp_path: Path) -> None:
    saved, source = script_error_retry(tmp_path)

    def listed(titles: Iterable[str], *, script_errors: set[str]) -> dict[str, Snapshot]:
        script_errors.update(titles)
        return {"A": saved}

    api = Mock()
    api.snapshots.return_value = {"A": None}
    with ReleaseLog(tmp_path, BUILD, publish=True) as log:
        log.recheck_script_errors(api)
        assert log.last["A"]["script_error"] is True
        api.snapshots.return_value = None
        api.snapshots.side_effect = listed
        log.recheck_script_errors(api)
        assert log.last["A"]["script_error"] is True
        api.snapshots.side_effect = None
        api.snapshots.return_value = {"A": saved}
        log.recheck_script_errors(api)
        assert "script_error" not in log.last["A"]
        assert not log.propose(Change("items", saved, ITEM_NEW, source))
        assert log.counts["items"]["current"] == 1
        assert log.counts["items"]["error"] == 0
        assert log.finish(completed=True) == 0
    with ReleaseLog(tmp_path, BUILD, publish=False) as preview:
        assert "script_error" not in preview.last["A"]
        live = Mock()
        preview.recheck_script_errors(live)
        live.snapshots.assert_not_called()


def test_compare_wiki_rechecks_held_script_errors_with_the_live_api(tmp_path: Path) -> None:
    saved, source = script_error_retry(tmp_path)
    live = Mock()
    live.snapshots.side_effect = lambda _titles, **_kwargs: {"A": saved}
    with ReleaseLog(tmp_path, BUILD, publish=True) as log:
        live.site = log.site
        expect_result(
            compare_wiki(Mock(site=log.site), log, [], set(), create=False, live_api=live)
        )
        live.snapshots.assert_called_once_with(["A"], script_errors=set())
        assert "script_error" not in log.last["A"]
        assert not log.propose(Change("items", saved, ITEM_NEW, source))
        assert log.counts["items"]["current"] == 1
        assert log.finish(completed=True) == 0


def test_failed_read_back_stops_before_the_next_batch(tmp_path: Path) -> None:
    api = Mock()
    api.save.return_value = 102
    api.snapshots.return_value = {"A": PAGES[0]}
    with ReleaseLog(tmp_path, BUILD, publish=True) as log:
        writer = approved_writer(api, log, lambda: ("name", ""), batch_size=1)
        with pytest.raises(ValueError, match="Stopped"):
            writer.apply([c for c in EDITS if log.propose(c)])
        assert api.save.call_args_list == [
            call(PAGES[0], ITEM_NEW, BUILD, summary=EDITS[0].summary, bot=True)
        ]
