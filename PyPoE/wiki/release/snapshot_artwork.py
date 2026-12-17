"""Join a text-only wiki copy to matching, previously captured artwork evidence."""

import json
import re
from collections.abc import Iterator
from pathlib import Path

from PIL import Image

from PyPoE.export.context import DataContext
from PyPoE.game.formats.common import ParserError
from PyPoE.support.atomic import new_directory
from PyPoE.wiki import artwork
from PyPoE.wiki.release.artwork import note_difference
from PyPoE.wiki.release.log import Change, ReleaseLog
from PyPoE.wiki.snapshot import SnapshotWiki

_INVALID = (KeyError, TypeError, ValueError, OSError, RecursionError)


def _plans(log: ReleaseLog) -> Iterator[tuple[str, Path, dict]]:
    """Only original, finished comparisons can supply evidence. Never chain copies."""
    reports = []
    for path in log.directory.parent.glob("*/report.json"):
        run = path.parent
        if run == log.directory or run.is_symlink() or path.is_symlink():
            continue
        try:
            report = json.loads(path.read_bytes())
            if (
                not isinstance(report, dict)
                or report.get("mode") != "preview"
                or report.get("completed") is not True
                or "snapshot" in report
                or report.get("game") != log.site.game
                or report.get("site") != log.site.api
                or report.get("run_id") != run.name
                or report.get("build") != log.build
                or report.get("bundle_index_sha256") != log.metadata["bundle_index_sha256"]
                or not isinstance(report.get("finished"), str)
            ):
                continue
            reports.append((report["finished"], run / "artwork", report["artwork"]["plan_sha256"]))
        except _INVALID:
            continue
    for finished, folder, digest in sorted(reports, reverse=True):
        if folder.is_symlink() or (folder / "plan.json").is_symlink():
            continue
        try:
            plan, actual = artwork.load_plan(folder, log.site)
            if (
                actual == digest
                and plan["build"] == log.build
                and plan["index_sha256"] == log.metadata["bundle_index_sha256"]
                and isinstance(plan["files"], list)
                and isinstance(plan["revisions"], dict)
            ):
                yield finished, folder, plan
        except _INVALID:
            continue


def _evidence(log: ReleaseLog, wiki: SnapshotWiki, articles: dict[str, Change]):
    # A newer file lookup can invalidate an older pixel check even if the new
    # lookup only checked presence. Article revision IDs do not pin file bytes.
    latest = {}
    seen = set()
    for finished, folder, plan in _plans(log):
        for row in plan["files"]:
            try:
                name = artwork.file_name(row["name"])
                remote = row["remote_sha1"]
                if name != row["name"] or latest.setdefault(name, remote) != remote or name in seen:
                    continue
                page = wiki.pages.get("File:" + name)
                if (
                    not page
                    or page.redirect
                    or page.missing
                    or page.namespace != 6
                    or not re.fullmatch("[a-f0-9]{40}", remote)
                    or not re.fullmatch("[a-f0-9]{40}", row.get("sha1", ""))
                    or not re.fullmatch("[a-f0-9]{64}", row.get("sha256", ""))
                    or len(row["sources"]) != 1
                    or not isinstance(row["owners"], list)
                ):
                    continue
                state = row["status"]
                if state == "present" and row["sha1"] != remote:
                    state = "different"  # Earlier previews lost the failed pixel check.
                if state not in {"different", "pixel_match", "pixel_mismatch", "identical"} or (
                    (state == "identical") != (row["sha1"] == remote)
                ):
                    continue
                owners = {
                    owner
                    for owner in row["owners"]
                    if owner in articles
                    and plan["revisions"].get(owner) == articles[owner].base.revision
                }
                if owners:
                    seen.add(name)
                    yield finished, folder, row | {"status": state}, owners
            except _INVALID:
                continue


def check_saved_artwork(
    log: ReleaseLog, wiki: SnapshotWiki, context: DataContext, candidates: list[Change]
) -> list[Change]:
    """Record read-only image reviews separately from the article edit plan."""
    articles = {c.title: c for c in candidates if not c.base.missing}
    stats = {"source": "saved", "checked": 0, "articles": len(articles)}
    log.metadata["artwork"] = stats
    resolved = {}
    files = []
    revisions = {}
    for finished, folder, row, owners in _evidence(log, wiki, articles):
        name = row["name"]
        matching = []
        for owner in sorted(owners):
            if owner not in resolved:
                try:
                    resolved[owner] = {
                        (artwork.file_name(art.name), art.source)
                        for art in artwork.article_art(context, articles[owner].base.text)
                    }
                except (ValueError, LookupError, OSError, ParserError):
                    resolved[owner] = set()
            sources = [src for filename, src in resolved[owner] if filename == name]
            if len(sources) == 1 and [list(sources[0])] == row["sources"]:
                matching.append(owner)
        if not matching:
            continue
        try:
            # An exact file match in an article check normally has no staged
            # PNG. Its two recorded hashes still agree. Never invent a preview.
            has_image = (folder / "images" / name).is_file()
            png = (
                artwork.read_image(folder, row)
                if has_image or row["status"] != "identical"
                else None
            )
            original = None
            if row.get("wiki_sha256"):
                original = artwork.read_image(
                    folder / "wiki",
                    {
                        "name": name,
                        "sha1": row["remote_sha1"],
                        "sha256": row["wiki_sha256"],
                    },
                )
                if png is None:
                    raise ValueError("Missing client image")
                change = artwork.pixel_change(png, original)
                row = row | {
                    "status": "pixel_mismatch" if change else "pixel_match",
                    "pixel_change": change,
                }
        except (*_INVALID, Image.DecompressionBombError) as exc:
            log.note("artwork", "review", "File:" + name, f"Saved PNG verification failed. {exc}")
            continue
        row = row | {
            "owners": matching,
            "targets": matching,
            "saved_at": finished,
            "saved_run": folder.parent.name,
        }
        files.append((row, png, original))
        revisions.update({title: articles[title].base.revision for title in matching})
    if not files:
        return candidates
    with new_directory(log.directory / "artwork") as saved:
        (saved / "images").mkdir()
        for row, png, original in files:
            if png is not None:
                (saved / "images" / row["name"]).write_bytes(png)
            if original:
                others = saved / "wiki" / "images"
                others.mkdir(parents=True, exist_ok=True)
                (others / row["name"]).write_bytes(original)
            if row["status"] in {"different", "pixel_mismatch"}:
                note_difference(log, row, saved=True)
        stats.update(
            checked=len(files),
            files=len(files),
            plan_sha256=artwork.write_plan(
                saved,
                {
                    "format": 1,
                    "wiki": log.site.api,
                    "build": log.build,
                    "index_sha256": log.metadata["bundle_index_sha256"],
                    "revisions": revisions,
                    "issues": [],
                    "files": [r for r, _, _ in files],
                },
            ),
        )
    return candidates
