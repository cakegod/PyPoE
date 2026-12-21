"""Reuse validated preview evidence without treating an old wiki file as current."""

from typing import TYPE_CHECKING
lazy from pathlib import Path

from PIL import Image

from pypoe import __version__
from pypoe.wiki import artwork
from pypoe.wiki.api import WikiAPI, WikiRefusalError
from pypoe.wiki.release.report import ComparisonReport, ReportDetails
lazy from pypoe.wiki.artwork import AssetPlan
lazy from pypoe.wiki.release.log import ReleaseLog

if TYPE_CHECKING:
    from collections.abc import Iterator, Mapping

INVALID_PREVIEW = (KeyError, TypeError, ValueError, OSError, RecursionError)


def _text(row: Mapping[str, object], key: str, default: str = "") -> str:
    value = row.get(key)
    return value if isinstance(value, str) else default


def _report_matches(details: ReportDetails, run: Path, log: ReleaseLog) -> bool:
    if details.mode != "preview" or not details.completed:
        return False
    if details.has_snapshot or details.game != log.site.game:
        return False
    if details.site != log.site.api or details.run_id != run.name:
        return False
    if details.build != log.build:
        return False
    if details.bundle_index_sha256 != log.metadata.get("bundle_index_sha256"):
        return False
    return details.pypoe_version == __version__


def _report_evidence(path: Path, log: ReleaseLog) -> tuple[str, Path, str] | None:
    run = path.parent
    if run == log.directory or run.is_symlink() or path.is_symlink():
        return None
    try:
        details = ComparisonReport.read(path).details
    except INVALID_PREVIEW:
        return None
    if not _report_matches(details, run, log):
        return None
    finished = details.finished
    raw_artwork = details.artwork
    plan_sha256 = None if raw_artwork is None else raw_artwork.get("plan_sha256")
    if not isinstance(plan_sha256, str) or not isinstance(finished, str):
        return None
    return finished, run / "artwork", plan_sha256


def _validated_plan(folder: Path, digest: str, log: ReleaseLog) -> AssetPlan | None:
    if folder.is_symlink() or (folder / "plan.json").is_symlink():
        return None
    try:
        plan, actual = artwork.load_plan(folder, log.site)
    except INVALID_PREVIEW:
        return None
    if actual != digest or plan.get("build") != log.build:
        return None
    if plan.get("index_sha256") != log.metadata.get("bundle_index_sha256"):
        return None
    return plan if isinstance(plan.get("files"), list) else None


def saved_plans(log: ReleaseLog) -> Iterator[tuple[str, Path, AssetPlan]]:
    """Only original, finished comparisons can supply evidence. Never chain copies.

    Yields:
        The generated values."""
    reports: list[tuple[str, Path, str]] = []
    for path in log.directory.parent.glob("*/report.json"):
        evidence = _report_evidence(path, log)
        if evidence is not None:
            reports.append(evidence)
    for finished, folder, digest in sorted(reports, reverse=True):
        plan = _validated_plan(folder, digest, log)
        if plan is not None:
            yield finished, folder, plan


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
                if not bool(name) or not bool(remote_sha1) or not bool(_text(row, "sha256")):
                    continue
                key = name, remote_sha1
                if (
                    bool(row.get("wiki_sha256"))
                    or _text(row, "status") in {"pixel_match", "different"}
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
            WikiRefusalError: Raised for invalid or unsupported input.
            LookupError: The saved evidence cannot verify this file.
            ValueError: No original image URL is available.
        """
        if bool(previous := self.checks.get((name, remote))):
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
            raise LookupError("Wiki rate limit reached. No further images requested.")
        if self.bulk:
            self.deferred += 1
            raise LookupError("File hashes differ. Check the original from this image's preview.")
        if not bool(url):
            raise ValueError("Wiki image URL unavailable")
        self.requests += 1
        try:
            original = api.image_bytes(url, remote)
        except WikiRefusalError as exc:
            self.rate_limited = exc.code == "ratelimited"
            raise
        return artwork.pixel_change(data, original), original
