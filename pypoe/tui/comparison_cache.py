"""Reopen a recent preview from this session without dispatching a wiki job."""

from __future__ import annotations

import os
from dataclasses import dataclass, replace
from pathlib import Path
from time import monotonic
from typing import TYPE_CHECKING, TypeGuard, final

import msgspec

from pypoe.support.file_version import file_version
from pypoe.wiki.release import new_run_name, run_name

if TYPE_CHECKING:
    from collections.abc import Iterator

    from pypoe.tui.session import ReaderLogin
    from pypoe.wiki.contract import ReleasePreview
    from pypoe.wiki.release.review import Review

InputSignature = tuple[tuple[int, int, int, int, int] | None, ...]
VersionEntry = tuple[str, str, tuple[int, int, int, int, int] | None]
CacheKey = tuple[tuple[str, int] | None, Path, tuple[str, ...], tuple[str, ...]]


_POE2 = 2

_MAX_AGE_SECONDS = 300
_MAX_ENTRIES = 4


def _is_dict(value: object) -> TypeGuard[dict[str, object]]:
    return isinstance(value, dict)


def _is_list(value: object) -> TypeGuard[list[object]]:
    return isinstance(value, list)


def _run_id(request: ReleasePreview) -> int:
    index = request.argv.index("--run-id") + 1
    if request.argv[index] != request.directory.name:
        raise ValueError("This comparison does not match the report folder.")
    return index


def fresh_request(request: ReleasePreview) -> ReleasePreview:
    index, name = _run_id(request), new_run_name()
    return replace(
        request,
        argv=(*request.argv[:index], name, *request.argv[index + 1 :]),
        directory=request.directory.with_name(name),
    )


def _saved_artwork_paths(folder: Path, build: Path) -> Iterator[Path]:
    plan_path = folder / "artwork" / "plan.json"
    if plan_path.is_symlink() or not plan_path.is_file():
        return
    try:
        plan = msgspec.json.decode(plan_path.read_bytes(), type=object)
    except OSError, ValueError, TypeError:
        return
    if not _is_dict(plan) or not _is_list(rows := plan.get("files")):
        return
    saved_roots: dict[str, Path] = {}
    for candidate in rows:
        if not _is_dict(candidate):
            continue
        origin, name = candidate.get("saved_run"), candidate.get("name")
        if not isinstance(origin, str) or not isinstance(name, str):
            continue
        if (artwork := saved_roots.get(origin)) is None:
            try:
                artwork = saved_roots[origin] = build / run_name(origin) / "artwork"
            except ValueError:
                continue
            yield artwork
            yield artwork / "plan.json"
        yield artwork / "images" / name
        yield artwork / "wiki" / "images" / name


def _inputs(request: ReleasePreview) -> tuple[InputSignature, tuple[VersionEntry, ...]]:
    """Cheap change detection for reopening only. Publishing still verifies bytes.

    Returns:
        The computed value.
    """
    folder, root = request.directory, request.data_dir
    build = folder.parent
    state = build.parent / ("poe2wiki.sqlite3" if request.game == _POE2 else "poewiki.sqlite3")
    paths = [
        root / "manifest.json",
        root / "Content.ggpk",
        root / "Bundles2" / "_.index.bin",
        state,
        Path(str(state) + "-wal"),
        build / "edits.jsonl",
        folder,
        folder / "report.json",
        folder / "plan.jsonl",
        folder / "coverage.jsonl",
        folder / "todos.jsonl",
        folder / "artwork" / "plan.json",
        *_saved_artwork_paths(folder, build),
    ]
    for flag in ("--wiki-snapshot", "--cache-file"):
        if flag in request.argv:
            path = Path(request.argv[request.argv.index(flag) + 1])
            paths.extend([path, path.with_name("report.json")])
    if not request.live:
        # A newer live preview may supply original PNGs to a downloaded copy.
        paths.append(build)
    # A cached installation may acquire or replace individual game bundles.
    versions: list[VersionEntry] = []
    if (root / "manifest.json").is_file() and (root / "Bundles2").is_dir():
        for directory, _, names in os.walk(root / "Bundles2"):
            versions.extend(
                (directory, name, file_version(Path(directory) / name, missing_ok=True))
                for name in sorted(names)
            )
    unique_paths = {os.fspath(path): path for path in paths}
    stamps = tuple(file_version(path, missing_ok=True) for path in unique_paths.values())
    return stamps, tuple(versions)


@final
@dataclass(frozen=True)
class RecentComparison:
    request: ReleasePreview
    review: Review
    code: int
    saved: float
    inputs: tuple[InputSignature, tuple[VersionEntry, ...]]

    @property
    def age(self) -> int:
        return max(0, int(monotonic() - self.saved))


@final
class ComparisonCache:
    """Hold only a few in-memory references to completed reports. Never reuse marks."""

    def __init__(self) -> None:
        self.entries: dict[CacheKey, RecentComparison] = {}

    def clear(self) -> None:
        self.entries.clear()

    @staticmethod
    def key(request: ReleasePreview, reader: ReaderLogin | None) -> CacheKey | None:
        if request.topic == "artwork" or any(
            flag in request.argv for flag in ("--marks", "--seed-dump", "--draft", "--mapping")
        ):
            return None
        try:
            index = _run_id(request)
        except ValueError, IndexError:
            return None
        account = (reader.user, id(reader)) if bool(request.live and reader) else None
        return account, request.directory.parent, request.argv[:index], request.argv[index + 1 :]

    def find(self, key: CacheKey) -> RecentComparison | None:
        hit = self.entries.pop(key, None)
        if bool(hit) and (not hit.request.live or hit.age < _MAX_AGE_SECONDS):
            try:
                if hit.inputs == _inputs(hit.request):
                    self.entries[key] = hit
                    return hit
            except OSError:
                pass
        return None

    def remember(self, key: CacheKey, request: ReleasePreview, review: Review, code: int) -> None:
        if (
            not review.completed
            or code not in {0, 1}
            or any(r.status in {"error", "blocked", "pending"} for r in review.problems)
            or (bool(code) and not any(r.status == "conflict" for r in review.problems))
        ):
            return
        try:
            inputs = _inputs(request)
        except OSError:
            return
        if len(self.entries) >= _MAX_ENTRIES:
            del self.entries[next(iter(self.entries))]
        self.entries[key] = RecentComparison(request, review, code, monotonic(), inputs)
