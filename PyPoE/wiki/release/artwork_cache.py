"""Reuse validated preview evidence without treating an old wiki file as current."""

import json
from collections.abc import Iterator
from pathlib import Path

from PIL import Image

from PyPoE import __version__
from PyPoE.wiki import artwork
from PyPoE.wiki.api import WikiRefusal
from PyPoE.wiki.release.log import ReleaseLog

INVALID_PREVIEW = (KeyError, TypeError, ValueError, OSError, RecursionError)


def saved_plans(log: ReleaseLog) -> Iterator[tuple[str, Path, dict]]:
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
                or report.get("pypoe_version") != __version__
                or not isinstance(report.get("finished"), str)
            ):
                continue
            reports.append((report["finished"], run / "artwork", report["artwork"]["plan_sha256"]))
        except INVALID_PREVIEW:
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
        except INVALID_PREVIEW:
            continue


class PreviewPixels:
    """A fresh file lookup pins the remote hash. No original-image fanout on a page list."""

    def __init__(self, log: ReleaseLog, *, bulk: bool):
        self.bulk = bulk
        self.checks = {}
        self.rate_limited = False
        self.cached = self.requests = self.deferred = 0
        for _, folder, plan in saved_plans(log):
            for row in plan["files"]:
                if not isinstance(row, dict) or not isinstance(row.get("name"), str):
                    continue
                if not isinstance(row.get("remote_sha1"), str) or not isinstance(
                    row.get("sha256"), str
                ):
                    continue
                key = row["name"], row["remote_sha1"]
                if row.get("wiki_sha256") or row.get("status") in ("pixel_match", "different"):
                    self.checks.setdefault(key, (folder, row))

    def compare(self, name, remote, data, api, url):
        if previous := self.checks.get((name, remote)):
            folder, row = previous
            try:
                if row.get("wiki_sha256"):
                    original = artwork.read_image(
                        folder / "wiki",
                        {
                            "name": name,
                            "sha1": remote,
                            "sha256": row["wiki_sha256"],
                        },
                    )
                    difference = artwork.pixel_change(data, original)
                    self.cached += 1
                    return difference, original
                if artwork.read_image(folder, row) == data:
                    if row["status"] == "pixel_match":
                        self.cached += 1
                        return "", None
                    if row["status"] == "different":
                        self.cached += 1
                        raise LookupError(row.get("error") or "Original unavailable")
            except (*INVALID_PREVIEW, Image.DecompressionBombError):
                # An invalid local cache can never prove a match.
                pass
        if self.rate_limited:
            self.deferred += 1
            msg = "Wiki rate limit reached. No further images requested."
            raise LookupError(msg)
        if self.bulk:
            self.deferred += 1
            msg = "File hashes differ. Check the original from this image's preview."
            raise LookupError(msg)
        if not url:
            msg = "Wiki image URL unavailable"
            raise ValueError(msg)
        self.requests += 1
        try:
            original = api.image_bytes(url, remote)
        except WikiRefusal as exc:
            self.rate_limited = exc.code == "ratelimited"
            raise
        return artwork.pixel_change(data, original), original
