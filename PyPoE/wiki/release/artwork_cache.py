"""Reuse validated preview evidence without treating an old wiki file as current."""

from collections.abc import Iterator, Mapping
from pathlib import Path

from PIL import Image

from PyPoE import __version__
from PyPoE.wiki import artwork
from PyPoE.wiki.api import WikiAPI, WikiRefusal
from PyPoE.wiki.artwork import AssetPlan
from PyPoE.wiki.release.diagnostics import load_row, object_row
from PyPoE.wiki.release.log import ReleaseLog

INVALID_PREVIEW = (KeyError, TypeError, ValueError, OSError, RecursionError)


def _text(row: Mapping[str, object], key: str, default: str = "") -> str:
    value = row.get(key)
    return value if isinstance(value, str) else default


def saved_plans(log: ReleaseLog) -> Iterator[tuple[str, Path, AssetPlan]]:
    """Only original, finished comparisons can supply evidence. Never chain copies.

    Yields:
        The generated values."""
    reports: list[tuple[str, Path, str]] = []
    for path in log.directory.parent.glob("*/report.json"):
        run = path.parent
        if run == log.directory or run.is_symlink() or path.is_symlink():
            continue
        try:
            report = load_row(path.read_bytes())
            if (
                report.get("mode") != "preview"
                or report.get("completed") is not True
                or "snapshot" in report
                or report.get("game") != log.site.game
                or report.get("site") != log.site.api
            ):
                continue
            if (
                report.get("run_id") != run.name
                or report.get("build") != log.build
                or report.get("bundle_index_sha256") != log.metadata.get("bundle_index_sha256")
                or report.get("pypoe_version") != __version__
                or not isinstance(report.get("finished"), str)
            ):
                continue
            raw_artwork = object_row(report.get("artwork"))
            plan_sha256 = raw_artwork.get("plan_sha256")
            finished = report.get("finished")
            if not isinstance(plan_sha256, str) or not isinstance(finished, str):
                continue
            reports.append((finished, run / "artwork", plan_sha256))
        except INVALID_PREVIEW:
            continue
    for finished, folder, digest in sorted(reports, reverse=True):
        if folder.is_symlink() or (folder / "plan.json").is_symlink():
            continue
        try:
            plan, actual = artwork.load_plan(folder, log.site)
            if (
                actual == digest
                and plan.get("build") == log.build
                and plan.get("index_sha256") == log.metadata.get("bundle_index_sha256")
                and isinstance(plan.get("files"), list)
            ):
                yield finished, folder, plan
        except INVALID_PREVIEW:
            continue


class PreviewPixels:
    """A fresh file lookup pins the remote hash. No original-image fanout on a page list."""

    bulk: bool
    checks: dict[tuple[str, str], tuple[Path, dict[str, object]]]
    rate_limited: bool
    cached: int
    requests: int
    deferred: int

    def __init__(self, log: ReleaseLog, *, bulk: bool) -> None:
        self.bulk = bulk
        self.checks = {}
        self.rate_limited = False
        self.cached = self.requests = self.deferred = 0
        for _, folder, plan in saved_plans(log):
            for raw in plan.get("files", ()):
                row = dict(raw)
                name = _text(row, "name")
                remote_sha1 = _text(row, "remote_sha1")
                if not name or not remote_sha1 or not _text(row, "sha256"):
                    continue
                key = name, remote_sha1
                if (
                    row.get("wiki_sha256") or _text(row, "status") in {"pixel_match", "different"}
                ) and key not in self.checks:
                    self.checks[key] = (folder, row)

    def _cached(
        self, name: str, remote: str, data: bytes, folder: Path, row: Mapping[str, object]
    ) -> tuple[str, bytes | None] | None:
        wiki_sha256 = row.get("wiki_sha256")
        if isinstance(wiki_sha256, str):
            original = artwork.read_image(
                folder / "wiki",
                {
                    "name": name,
                    "sha1": remote,
                    "sha256": wiki_sha256,
                },
            )
            difference = artwork.pixel_change(data, original)
            self.cached += 1
            return difference, original
        if artwork.read_image(folder, row) == data:
            status = _text(row, "status")
            if status == "pixel_match":
                self.cached += 1
                return "", None
            if status == "different":
                self.cached += 1
                raise LookupError(_text(row, "error") or "Original unavailable")
        return None

    def compare(
        self,
        name: str,
        remote: str,
        data: bytes,
        api: WikiAPI,
        url: str | None,
    ) -> tuple[str, bytes | None]:
        """Reuse one saved comparison when it still matches the live file hash.

        Returns:
            The pixel change category and any original wiki image bytes.

        Raises:
            WikiRefusal: Raised for invalid or unsupported input.
            LookupError: The saved evidence cannot verify this file.
            ValueError: No original image URL is available.
        """
        if previous := self.checks.get((name, remote)):
            folder, row = previous
            try:
                cached = self._cached(name, remote, data, folder, row)
            except (*INVALID_PREVIEW, Image.DecompressionBombError):
                # An invalid local cache can never prove a match.
                cached = None
            if cached is not None:
                return cached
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
