"""A reviewed subset of a completed comparison. Never publish stored page text."""

import json
import re
from collections.abc import Collection, Iterator
from dataclasses import dataclass
from hashlib import sha256
from pathlib import Path
from typing import Annotated, Literal

import msgspec

from PyPoE.export.catalog import SCOPES, comparisons
from PyPoE.game.source.builds import PatchVersion
from PyPoE.support import strict_json
from PyPoE.support.atomic import atomic_output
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
    report: dict
    selection: Selection

    @property
    def reference(self) -> dict:
        return {"path": str(self.path), "sha256": self.digest, "count": len(self.selection.pending)}

    def matches(self, report: dict) -> bool:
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


def _context(directory: Path, report: dict) -> dict:
    game = report.get("game")
    if type(game) is not int or game not in SITES or report.get("site") != SITES[game].api:
        msg = "This comparison does not identify a supported wiki. Compare again."
        raise ValueError(msg)
    available = comparisons(game)
    if (
        report.get("mode") != "preview"
        or report.get("completed") is not True
        or "snapshot" in report
        or report.get("run_id") != directory.name
        or not re.fullmatch(r"[0-9a-f]{64}", report.get("bundle_index_sha256", ""))
        or (
            report.get("scope") is not None
            and report.get("scope") not in SCOPES.keys() & available.keys()
        )
        or not set(report.get("topics", ())) <= set(available.values())
        or type(report.get("create")) is not bool
        or report.get("language") != "English"
        or not report.get("data_dir")
    ):
        msg = "Approval requires a completed live comparison of a pinned English build."
        raise ValueError(msg)
    build = PatchVersion(report["build"])
    if directory.parent.name != build.value:
        msg = "The comparison folder does not match the reviewed build."
        raise ValueError(msg)
    return {
        k: report.get(k)
        for k in ("game", "site", "build", "scope", "bundle_index_sha256", "run_id")
    }


def _selection(
    directory: Path, report: dict, rows: tuple[_Mark, ...], icons: dict[str, str]
) -> Selection:
    """Read only marked offsets. The hash pins the exact titles, revisions, text and files."""

    def lines() -> Iterator[bytes]:
        with (directory / "plan.jsonl").open("rb") as stream:
            for record in rows:
                stream.seek(record.offset)
                line = stream.readline()
                if sha256(line).hexdigest() != record.sha256:
                    msg = "A reviewed change no longer matches the comparison."
                    raise ValueError(msg)
                yield line

    scope = SCOPES.get(report.get("scope"))
    topics = {r.topic for r in rows}
    if not topics <= set(report["topics"]) or (scope and topics != {scope.topic}):
        msg = "Changes outside the reviewed scope."
        raise ValueError(msg)
    selection = Selection.parse(
        lines(),
        topics,
        create=report.get("create") is True,
        site=SITES[report["game"]],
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
    """Persist hashes only. The comparison remains the human-readable evidence."""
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
    if msgspec.json.encode(strict_json.loads(report), order="sorted") != msgspec.json.encode(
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
        output.write_bytes(raw)
    return Approval(path, digest, review.report, selection)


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
        record = msgspec.convert(strict_json.loads(raw), type=_Record)
        report_bytes = (root / "report.json").read_bytes()
        report = strict_json.loads(report_bytes)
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
