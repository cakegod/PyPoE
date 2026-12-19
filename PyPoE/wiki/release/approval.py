"""A reviewed subset of a completed comparison. Never publish stored page text."""

import json
import re
from collections.abc import Collection, Iterator
from dataclasses import dataclass
from hashlib import sha256
from pathlib import Path
from typing import Annotated, Literal, TypedDict

import msgspec

from PyPoE.export.catalog import SCOPES, comparisons
from PyPoE.game.source.builds import PatchVersion
from PyPoE.support.atomic import atomic_output
from PyPoE.wiki.release.diagnostics import load_row, object_list
from PyPoE.wiki.release.review import Decision, Review
from PyPoE.wiki.release.selection import Selection
from PyPoE.wiki.release.shared_icons import shared_icons
from PyPoE.wiki.sites import SITES

_Count = Annotated[int, msgspec.Meta(ge=0)]
_Digest = Annotated[str, msgspec.Meta(pattern=r"^[a-f0-9]{64}$")]


class _Mark(msgspec.Struct, frozen=True, forbid_unknown_fields=True):
    offset: _Count
    topic: str
    title: str
    sha256: _Digest


class _Operation(msgspec.Struct, frozen=True, forbid_unknown_fields=True):
    title: str
    action: str
    page_id: _Count
    revision: _Count
    model: str
    identity: str
    before: _Digest
    after: _Digest
    uploads: dict[str, _Digest]


class _Context(TypedDict):
    game: Literal[1, 2]
    site: str
    build: str
    scope: str | None
    bundle_index_sha256: str
    run_id: str


class _Record(msgspec.Struct, frozen=True, forbid_unknown_fields=True):
    format: Literal[1]
    game: Literal[1, 2]
    site: str
    build: str
    scope: str | None
    bundle_index_sha256: _Digest
    run_id: str
    report_sha256: _Digest
    plan_bytes: _Count
    rows: tuple[_Mark, ...]
    icons: dict[str, str]
    operations: tuple[_Operation, ...]


@dataclass(frozen=True, slots=True)
class Approval:
    path: Path
    digest: str
    report: dict[str, object]
    selection: Selection

    @property
    def reference(self) -> dict[str, object]:
        return {"path": str(self.path), "sha256": self.digest, "count": len(self.selection.pending)}

    def matches(self, report: dict[str, object]) -> bool:
        return (
            self.selection.site.owns_report(report)
            and report.get("build") == self.report["build"]
            and report.get("reviewed") == self.reference
        )

    @property
    def limit(self) -> int:
        return self.selection.edit_count + len(self.selection.uploads)

    @property
    def creates(self) -> int:
        return sum(
            not row.page_id and row.topic != "artwork" for row in self.selection.pending.values()
        )


def _context(directory: Path, report: dict[str, object]) -> _Context:
    game = report.get("game")
    if type(game) is not int or game not in SITES:
        msg = "This comparison does not identify a supported wiki. Compare again."
        raise ValueError(msg)
    site = report.get("site")
    if not isinstance(site, str) or site != SITES[game].api:
        msg = "This comparison does not identify a supported wiki. Compare again."
        raise ValueError(msg)
    available = comparisons(game)
    build = report.get("build")
    scope = report.get("scope")
    digest = report.get("bundle_index_sha256")
    run_id = report.get("run_id")
    topics = object_list(report.get("topics", ()))
    topic_names = [item for item in topics or () if isinstance(item, str)]
    msg = "Approval requires a completed live comparison of a pinned English build."
    if (
        not isinstance(build, str)
        or not isinstance(digest, str)
        or not re.fullmatch(r"[0-9a-f]{64}", digest)
        or not isinstance(run_id, str)
        or run_id != directory.name
    ):
        raise ValueError(msg)
    if (
        (scope is not None and not isinstance(scope, str))
        or (isinstance(scope, str) and scope not in SCOPES.keys() & available.keys())
        or topics is None
    ):
        raise ValueError(msg)
    if (
        len(topic_names) != len(topics)
        or not set(topic_names) <= set(available.values())
        or report.get("mode") != "preview"
    ):
        raise ValueError(msg)
    if (
        report.get("completed") is not True
        or "snapshot" in report
        or type(report.get("create")) is not bool
        or report.get("language") != "English"
        or not report.get("data_dir")
    ):
        raise ValueError(msg)
    build_version = PatchVersion(build)
    if directory.parent.name != build_version.value:
        msg = "The comparison folder does not match the reviewed build."
        raise ValueError(msg)
    game_value: Literal[1, 2] = 1 if game == 1 else 2
    return _Context(
        game=game_value,
        site=site,
        build=build,
        scope=scope if isinstance(scope, str) else None,
        bundle_index_sha256=digest,
        run_id=run_id,
    )


def _selection(
    directory: Path, report: dict[str, object], rows: tuple[_Mark, ...], icons: dict[str, str]
) -> Selection:
    """Read only marked offsets. The hash pins the exact titles, revisions, text and files.

    Returns:
        The computed value.

    Raises:
        ValueError: Raised for invalid or unsupported input."""

    def lines() -> Iterator[bytes]:
        with (directory / "plan.jsonl").open("rb") as stream:
            for record in rows:
                position = stream.seek(record.offset)
                if position != record.offset:
                    msg = "Could not seek to the reviewed change."
                    raise ValueError(msg)
                line = stream.readline()
                if sha256(line).hexdigest() != record.sha256:
                    msg = "A reviewed change no longer matches the comparison."
                    raise ValueError(msg)
                yield line

    raw_scope = report.get("scope")
    scope = SCOPES.get(raw_scope) if isinstance(raw_scope, str) else None
    raw_topics = object_list(report.get("topics"))
    if raw_topics is None:
        msg = "Approval requires a completed live comparison of a pinned English build."
        raise ValueError(msg)
    known_topics = {item for item in raw_topics if isinstance(item, str)}
    game = report.get("game")
    if type(game) is not int or game not in SITES:
        msg = "This comparison does not identify a supported wiki. Compare again."
        raise ValueError(msg)
    topics = {r.topic for r in rows}
    if not topics <= known_topics or (scope and topics != {scope.topic}):
        msg = "Changes outside the reviewed scope."
        raise ValueError(msg)
    selection = Selection.parse(
        lines(),
        topics,
        create=report.get("create") is True,
        site=SITES[game],
        icons=icons,
    )
    for (title, edit), row in zip(selection.pending.items(), rows, strict=True):
        if (
            row.title != title
            or row.topic != edit.topic
            or (scope and scope.create_only and edit.page_id)
        ):
            msg = f"{title} is outside the approved scope."
            raise ValueError(msg)
        if edit.topic not in {"data", "artwork"} and not edit.identity:
            msg = f"{title} has no game identity. Compare again."
            raise ValueError(msg)
    uploads = selection.uploads
    if len({file.sha256 for file in uploads.values()}) != len(uploads):
        msg = "Use a single filename for duplicate images."
        raise ValueError(msg)
    return selection


def _operations(selection: Selection) -> tuple[_Operation, ...]:
    return tuple(
        _Operation(
            title,
            edit.operation(title),
            edit.page_id,
            edit.revision,
            edit.model,
            edit.identity,
            edit.before,
            edit.after,
            {f.name: f.sha256 for f in edit.uploads},
        )
        for title, edit in selection.pending.items()
    )


def approve(
    review: Review, chosen: Collection[Decision], *, icons: dict[str, str] | None = None
) -> Approval:
    """Persist hashes only. The comparison remains the human-readable evidence.

    Returns:
        The computed value.

    Raises:
        OSError: Raised for invalid or unsupported input.
        ValueError: Raised for invalid or unsupported input."""
    root = review.directory.resolve()
    wanted = review.selected(chosen)
    context = _context(root, review.report)
    icons = icons or {}
    if set(icons) != shared_icons(wanted).keys():
        msg = "Choose one name per shared inventory icon before approval."
        raise ValueError(msg)
    rows = tuple(_Mark(d.offset, d.topic, d.title, d.digest.hex()) for d in wanted)
    selection = _selection(root, review.report, rows, icons)
    report = (root / "report.json").read_bytes()
    if msgspec.json.encode(load_row(report), order="sorted") != msgspec.json.encode(
        review.report, order="sorted"
    ):
        msg = "The report changed. Open the comparison again."
        raise ValueError(msg)
    record = _Record(
        format=1,
        **context,
        report_sha256=sha256(report).hexdigest(),
        plan_bytes=(root / "plan.jsonl").stat().st_size,
        rows=rows,
        icons=icons,
        operations=_operations(selection),
    )
    raw = msgspec.json.encode(record, order="sorted") + b"\n"
    digest = sha256(raw).hexdigest()
    path = root / ("approval-" + digest[:16] + ".json")
    if path.is_symlink() or path.exists():
        return read_approval(path, digest)
    with atomic_output(path, overwrite=False) as output:
        written = output.write_bytes(raw)
        if written != len(raw):
            msg = "Incomplete approval write."
            raise OSError(msg)
    return Approval(path, digest, review.report, selection)


def _load_approval(root: Path, raw: bytes) -> tuple[dict[str, object], Selection]:
    record = msgspec.convert(load_row(raw), type=_Record)
    report_bytes = (root / "report.json").read_bytes()
    report = load_row(report_bytes)
    if (
        record.report_sha256 != sha256(report_bytes).hexdigest()
        or record.plan_bytes != (root / "plan.jsonl").stat().st_size
        or any(getattr(record, key) != value for key, value in _context(root, report).items())
    ):
        msg = "The approval does not match its comparison or wiki."
        raise ValueError(msg)
    selection = _selection(root, report, record.rows, record.icons)
    if record.operations != _operations(selection):
        msg = "The approved operations do not match the reviewed changes."
        raise ValueError(msg)
    return report, selection


def read_approval(path: Path, digest: str) -> Approval:
    if path.is_symlink() or not path.is_file():
        msg = "Choose an approval saved by wiki review."
        raise ValueError(msg)
    raw = path.read_bytes()
    if not digest or sha256(raw).hexdigest() != digest:
        msg = "The approval SHA-256 does not match. Review the changes again."
        raise ValueError(msg)
    root = path.resolve().parent
    try:
        report, selection = _load_approval(root, raw)
    except (
        AttributeError,
        KeyError,
        TypeError,
        OverflowError,
        RecursionError,
        json.JSONDecodeError,
    ) as exc:
        msg = "Invalid approval. Review the comparison again."
        raise ValueError(msg) from exc
    return Approval(path.resolve(), digest, report, selection)
