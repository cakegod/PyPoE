"""Differential checks for wiki decisions and the ordered, simulated write protocol."""

from typing import TYPE_CHECKING, cast

from pypoe.wiki.release.contracts import ItemIndex
from pypoe.wiki.release.log import ReleaseLog
from pypoe.wiki.release.tooltips import TooltipReview
from pypoe.wiki.release.writer import ReleaseWriter
from tests._native import _transport
lazy from pypoe.wiki.api import Snapshot

if TYPE_CHECKING:
    from collections.abc import Callable, Iterator, Sequence

    import pytest

    from pypoe.export.draft import Draft, ItemHelp, ItemKey
    from pypoe.wiki.api import WikiAPI
    from pypoe.wiki.release.contracts import Match
    from pypoe.wiki.release.log import Change
    from tests._native import Native


def check_index(native: Native, patch: pytest.MonkeyPatch) -> Iterator[None]:
    records: dict[ItemIndex, list[Snapshot]] = {}
    add = ItemIndex.add
    resolve = ItemIndex.resolve
    updates = TooltipReview.updates
    called: list[str] = []

    def collect(index: ItemIndex, page: Snapshot) -> ItemKey | None:
        called.append("add")
        records.setdefault(index, []).append(page)
        expected = add(index, page)
        assert native("article.key", page) == _transport(expected)
        return expected

    def match(
        index: ItemIndex,
        sources: list[Draft],
        pages: dict[str, Snapshot | None],
        *,
        inventory: list[Draft] | None = None,
    ) -> Iterator[Match]:
        called.append("resolve")
        expected = list(resolve(index, sources, pages, inventory=inventory))
        assert native(
            "article.resolve", records.get(index, []), sources, pages, inventory
        ) == _transport([[m.page, m.reason, m.candidates, m.projection.title] for m in expected])
        yield from expected

    def tips(
        review: TooltipReview, before: dict[str, str], after: dict[str, str], *, item_help: ItemHelp
    ) -> set[str]:
        called.append("tips")
        original = _transport(review.differences)
        expected = updates(review, before, after, item_help=item_help)
        assert native("article.tips", before, after, item_help, original) == _transport(
            [sorted(expected), review.differences]
        )
        return expected

    patch.setattr(ItemIndex, "add", collect)
    patch.setattr(ItemIndex, "resolve", match)
    patch.setattr(TooltipReview, "updates", tips)
    yield
    assert called


def _calls(
    patch: pytest.MonkeyPatch, api: WikiAPI, trace: list[object], responses: list[object]
) -> None:
    def wrap(name: str, method: Callable[..., object]) -> Callable[..., object]:
        def record(*args: object, **kwargs: object) -> object:
            trace.append(_transport([name, args, kwargs]))
            try:
                reply = method(*args, **kwargs)
            except ValueError as exc:
                responses.append([getattr(exc, "code", "error"), str(exc)])
                raise
            responses.append(
                ["ok", reply, sorted(cast("set[str]", kwargs.get("script_errors", set())))]
            )
            return reply

        return record

    for name in ("enable_edits", "save", "snapshots"):
        patch.setattr(api, name, wrap(name, getattr(api, name)))


def _state(log: ReleaseLog) -> dict[str, object]:
    return {
        "last": {key: dict(entry) for key, entry in log.last.items()},
        "holds": {str(key): dict(entry) for key, entry in log.script_error_holds.items()},
        "counts": {k: dict(v) for k, v in log.counts.items()},
    }


def check_writer(native: Native, patch: pytest.MonkeyPatch) -> Iterator[None]:
    original = ReleaseWriter.apply
    propose = ReleaseLog.propose
    recheck = ReleaseLog.recheck_script_errors
    called: list[str] = []

    def stage(log: ReleaseLog, change: Change) -> bool:
        called.append("propose")
        before = _transport(_state(log))
        accepted = propose(log, change)
        assert native("release.propose", log.publish, log.build, before, change) == _transport(
            [accepted, _state(log)["counts"]]
        )
        return accepted

    def apply(writer: ReleaseWriter, changes: Sequence[Change]) -> None:
        called.append("apply")
        log = writer.log
        trace: list[object] = []
        replies: list[object] = []
        inputs = _transport(
            [
                log.publish,
                log.build,
                writer.batch_size,
                writer.remaining,
                changes,
                list(writer.prepared),
                _state(log),
            ]
        )
        with patch.context() as local:
            _calls(local, writer.api, trace, replies)
            error = ""
            try:
                original(writer, changes)
            except ValueError as e:
                error = str(e)
                raise
            finally:
                actual = native("release.apply", inputs, replies)
                assert actual == _transport(
                    [trace, error, writer.remaining, list(writer.prepared), _state(log)]
                )

    def verify(log: ReleaseLog, api: WikiAPI, titles: set[str] | None = None) -> None:
        called.append("recheck")
        trace: list[object] = []
        replies: list[object] = []
        before = _transport(_state(log))
        with patch.context() as local:
            _calls(local, api, trace, replies)
            recheck(log, api, titles)
        assert native("release.recheck", log.publish, before, titles, replies) == _transport(
            [trace, _state(log)]
        )

    patch.setattr(ReleaseLog, "propose", stage)
    patch.setattr(ReleaseLog, "recheck_script_errors", verify)
    patch.setattr(ReleaseWriter, "apply", apply)
    yield
    assert called, "Missing writer exercise"
