"""A reviewed subset of a completed comparison. Never publish stored page text."""

import json
import re
from collections.abc import Collection, Iterator
from dataclasses import dataclass
from hashlib import sha256
from pathlib import Path
from typing import Annotated, Literal, TypedDict

import msgspec

from pypoe.export.catalog import SCOPES, comparisons
from pypoe.game.source.builds import PatchVersion
from pypoe.support.atomic import atomic_output
from pypoe.wiki.release.diagnostics import load_row, object_list
from pypoe.wiki.release.review import Decision, Review
from pypoe.wiki.release.selection import Selection
from pypoe.wiki.release.shared_icons import shared_icons
from pypoe.wiki.sites import SITES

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


def _marked_lines(directory: Path, rows: tuple[_Mark, ...]) -> Iterator[bytes]:
    with (directory / "plan.jsonl").open("rb") as stream:
        for record in rows:
            position = stream.seek(record.offset)
            if position != record.offset:
                raise ValueError("Could not seek to the reviewed change.")
            line = stream.readline()
            if sha256(line).hexdigest() != record.sha256:
                raise ValueError("A reviewed change no longer matches the comparison.")
            yield line


def _validate_selection_rows(
    selection: Selection, rows: tuple[_Mark, ...], *, create_only: bool
) -> None:
    for (title, edit), row in zip(selection.pending.items(), rows, strict=True):
        if row.title != title or row.topic != edit.topic or (create_only and edit.page_id):
            raise ValueError(f"{title} is outside the approved scope.")
        if edit.topic not in {"data", "artwork"} and not edit.identity:
            raise ValueError(f"{title} has no game identity. Compare again.")
    uploads = selection.uploads
    if len({file.sha256 for file in uploads.values()}) != len(uploads):
        raise ValueError("Use a single filename for duplicate images.")


def _selection(
    directory: Path, report: dict[str, object], rows: tuple[_Mark, ...], icons: dict[str, str]
) -> Selection:
    """Read only marked offsets. The hash pins the exact titles, revisions, text and files.

    Returns:
        The computed value.

    Raises:
        ValueError: Raised for invalid or unsupported input."""
    raw_scope = report.get("scope")
    scope = SCOPES.get(raw_scope) if isinstance(raw_scope, str) else None
    raw_topics = object_list(report.get("topics"))
    if raw_topics is None:
        raise ValueError("Approval requires a completed live comparison of a pinned English build.")
    known_topics = {item for item in raw_topics if isinstance(item, str)}
    game = report.get("game")
    if type(game) is not int or game not in SITES:
        raise ValueError("This comparison does not identify a supported wiki. Compare again.")
    topics = {row.topic for row in rows}
    if not topics <= known_topics or (scope and topics != {scope.topic}):
        raise ValueError("Changes outside the reviewed scope.")
    selection = Selection.parse(
        _marked_lines(directory, rows),
        topics,
        create=report.get("create") is True,
        site=SITES[game],
        icons=icons,
    )
    _validate_selection_rows(selection, rows, create_only=bool(scope and scope.create_only))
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
        raise ValueError("Choose one name per shared inventory icon before approval.")
    rows = tuple(_Mark(d.offset, d.topic, d.title, d.digest.hex()) for d in wanted)
    selection = _selection(root, review.report, rows, icons)
    report = (root / "report.json").read_bytes()
    if msgspec.json.encode(load_row(report), order="sorted") != msgspec.json.encode(
        review.report, order="sorted"
    ):
        raise ValueError("The report changed. Open the comparison again.")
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
            raise OSError("Incomplete approval write.")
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
        raise ValueError("The approval does not match its comparison or wiki.")
    selection = _selection(root, report, record.rows, record.icons)
    if record.operations != _operations(selection):
        raise ValueError("The approved operations do not match the reviewed changes.")
    return report, selection


def read_approval(path: Path, digest: str) -> Approval:
    if path.is_symlink() or not path.is_file():
        raise ValueError("Choose an approval saved by wiki review.")
    raw = path.read_bytes()
    if not digest or sha256(raw).hexdigest() != digest:
        raise ValueError("The approval SHA-256 does not match. Review the changes again.")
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
        raise ValueError("Invalid approval. Review the comparison again.") from exc
    return Approval(path.resolve(), digest, report, selection)
