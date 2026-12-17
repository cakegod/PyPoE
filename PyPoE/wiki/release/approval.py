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
from PyPoE.wiki.release.shared_icons import apply_choice, shared_icons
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
        raise ValueError("This comparison does not identify a supported wiki. Compare again.")
    available = comparisons(game)
    if (
        report.get("mode") != "preview"
        or report.get("completed") is not True
        or "snapshot" in report
        or report.get("run_id") != directory.name
        or not re.fullmatch("[0-9a-f]{64}", report.get("bundle_index_sha256", ""))
        or (
            report.get("scope") is not None
            and report.get("scope") not in SCOPES.keys() & available.keys()
        )
        or not set(report.get("topics", ())) <= set(available.values())
        or type(report.get("create")) is not bool
        or report.get("language") != "English"
        or not report.get("data_dir")
    ):
        raise ValueError("Approval requires a completed live comparison of a pinned English build.")
    build = PatchVersion(report["build"])
    if directory.parent.name != build.value:
        raise ValueError("The comparison folder does not match the reviewed build.")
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
                    raise ValueError("A reviewed change no longer matches the comparison.")
                if icons:
                    line = (
                        json.dumps(apply_choice(strict_json.loads(line), icons), ensure_ascii=False)
                        + "\n"
                    ).encode()
                yield line

    scope = SCOPES.get(report.get("scope"))
    topics = {r.topic for r in rows}
    if not topics <= set(report["topics"]) or (scope and topics != {scope.topic}):
        raise ValueError("Changes outside the reviewed scope.")
    selection = Selection.parse(
        lines(), topics, create=report.get("create") is True, site=SITES[report["game"]]
    )
    for (title, edit), row in zip(selection.pending.items(), rows, strict=True):
        if (
            row.title != title
            or row.topic != edit.topic
            or (scope and scope.create_only and edit.page_id)
        ):
            raise ValueError(f"{title} is outside the approved scope.")
        if edit.topic not in {"data", "artwork"} and not edit.identity:
            raise ValueError(f"{title} has no game identity. Compare again.")
    uploads = selection.uploads
    if len({file.sha256 for file in uploads.values()}) != len(uploads):
        raise ValueError("Use a single filename for duplicate images.")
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
    wanted = set(chosen)
    if (
        not review.completed
        or not wanted
        or not wanted.issubset(review.changes)
        or not all(d.selectable for d in wanted)
    ):
        raise ValueError("Choose eligible changes from one completed comparison.")
    context = _context(root, review.report)
    icons = icons or {}
    if set(icons) != shared_icons(wanted).keys():
        raise ValueError("Choose one name per shared inventory icon before approval.")
    rows = tuple(
        _Mark(d.offset, d.topic, d.title, d.digest.hex()) for d in review.changes if d in wanted
    )
    selection = _selection(root, review.report, rows, icons)
    report = (root / "report.json").read_bytes()
    if msgspec.json.encode(strict_json.loads(report), order="sorted") != msgspec.json.encode(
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
        output.write_bytes(raw)
    return Approval(path, digest, review.report, selection)


def read_approval(path: Path, digest: str) -> Approval:
    if path.is_symlink() or not path.is_file():
        raise ValueError("Choose an approval saved by wiki review.")
    raw = path.read_bytes()
    if not digest or sha256(raw).hexdigest() != digest:
        raise ValueError("The approval SHA-256 does not match. Review the changes again.")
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
            raise ValueError("The approval does not match its comparison or wiki.")
        selection = _selection(root, report, record.rows, record.icons)
        if record.operations != _operations(selection):
            raise ValueError("The approved operations do not match the reviewed changes.")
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
