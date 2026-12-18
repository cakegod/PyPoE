"""Reopen a recent preview from this session without dispatching a wiki job."""

from __future__ import annotations

import os
from dataclasses import dataclass, replace
from pathlib import Path
from time import monotonic

from PyPoE.cli.contract import ReleasePreview
from PyPoE.support import strict_json
from PyPoE.wiki.release import new_run_name, run_name
from PyPoE.wiki.release.review import Review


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


def _version(path: Path):
    try:
        info = path.stat()
    except FileNotFoundError:
        return None
    return info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns, info.st_ctime_ns


def _saved_artwork_paths(folder: Path, build: Path) -> list[Path]:
    plan_path = folder / "artwork" / "plan.json"
    if plan_path.is_symlink() or not plan_path.is_file():
        return []
    try:
        plan = strict_json.loads(plan_path.read_bytes())
    except (OSError, ValueError, TypeError):
        return []
    rows = plan.get("files") if isinstance(plan, dict) else None
    if not isinstance(rows, list):
        return []
    paths: list[Path] = []
    for row in rows:
        if not isinstance(row, dict):
            continue
        origin, name = row.get("saved_run"), row.get("name")
        if not isinstance(origin, str) or not isinstance(name, str):
            continue
        try:
            saved = build / run_name(origin)
        except ValueError:
            continue
        artwork = saved / "artwork"
        paths.extend(
            (
                artwork,
                artwork / "plan.json",
                artwork / "images" / name,
                artwork / "wiki" / "images" / name,
            )
        )
    return paths


def _inputs(request: ReleasePreview):
    """Cheap change detection for reopening only. Publishing still verifies bytes."""
    folder, root = request.directory, request.data_dir
    build = folder.parent
    state = build.parent / ("poe2wiki.sqlite3" if request.game == 2 else "poewiki.sqlite3")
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
    versions = []
    if (root / "manifest.json").is_file() and (root / "Bundles2").is_dir():
        for directory, _, names in os.walk(root / "Bundles2"):
            versions.extend(
                (directory, name, _version(Path(directory) / name)) for name in sorted(names)
            )
    return tuple(map(_version, paths)), tuple(versions)


@dataclass(frozen=True)
class RecentComparison:
    request: ReleasePreview
    review: Review
    code: int
    saved: float
    inputs: tuple

    @property
    def age(self) -> int:
        return max(0, int(monotonic() - self.saved))


class ComparisonCache:
    """Hold only a few in-memory references to completed reports. Never reuse marks."""

    def __init__(self) -> None:
        self.entries: dict[tuple, RecentComparison] = {}

    def clear(self) -> None:
        self.entries.clear()

    def key(self, request: ReleasePreview, reader) -> tuple | None:
        if request.topic == "artwork" or any(
            flag in request.argv for flag in ("--marks", "--seed-dump", "--draft", "--mapping")
        ):
            return None
        try:
            index = _run_id(request)
        except (ValueError, IndexError):
            return None
        account = (reader.user, id(reader)) if request.live and reader else None
        return account, request.directory.parent, request.argv[:index], request.argv[index + 1 :]

    def find(self, key: tuple) -> RecentComparison | None:
        hit = self.entries.pop(key, None)
        if hit and (not hit.request.live or hit.age < 300):
            try:
                if hit.inputs == _inputs(hit.request):
                    self.entries[key] = hit
                    return hit
            except OSError:
                pass
        return None

    def remember(self, key: tuple, request: ReleasePreview, review: Review, code: int) -> None:
        if (
            not review.completed
            or code not in (0, 1)
            or any(r.status in ("error", "blocked", "pending") for r in review.problems)
            or (code and not any(r.status == "conflict" for r in review.problems))
        ):
            return
        try:
            inputs = _inputs(request)
        except OSError:
            return
        if len(self.entries) >= 4:
            self.entries.pop(next(iter(self.entries)))
        self.entries[key] = RecentComparison(request, review, code, monotonic(), inputs)
