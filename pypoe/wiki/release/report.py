"""Typed view and validation for release comparison reports."""

from __future__ import annotations

import re
from collections.abc import Iterator, Mapping, Sequence
from dataclasses import dataclass
from typing import TYPE_CHECKING, Literal, TypeGuard, cast

from pypoe.export.catalog import ARTICLE_TOPICS, SCOPES, comparisons
from pypoe.game.source.builds import PatchVersion
from pypoe.wiki.release._errors import invalid_value
from pypoe.wiki.release.diagnostics import (
    is_object_dict,
    load_row,
    object_list,
    object_row,
    string_list,
)
from pypoe.wiki.sites import SITES

if TYPE_CHECKING:
    from pathlib import Path

ReportMode = Literal["preview", "publish", "verify"]
_MODES = frozenset({"preview", "publish", "verify"})
_WIKI_ERROR = "This comparison does not identify a supported wiki. Compare again."
_APPROVAL_ERROR = "Approval report has invalid comparison settings."


def _is_str_sequence(value: object) -> TypeGuard[Sequence[str]]:
    return isinstance(value, (list, tuple)) and all(
        isinstance(item, str) for item in cast("Sequence[object]", value)
    )


def valid_counts(counts: object) -> bool:
    """Only non-negative integer counts can establish a clean comparison.

    Returns:
        The computed value.
    """
    if not is_object_dict(counts):
        return False
    for values_value in counts.values():
        if not is_object_dict(values_value):
            return False
        for n in values_value.values():
            if type(n) is not int or n < 0:
                return False
    return True


@dataclass(frozen=True, slots=True)
class ReportContext:
    """Verified comparison identity used to bind an approval."""

    game: Literal[1, 2]
    site: str
    build: str
    scope: str | None
    bundle_index_sha256: str
    run_id: str


@dataclass(frozen=True, slots=True)
class ApprovalSettings:
    """Freshly validated comparison settings needed to rebuild an approval."""

    game: int
    build: str
    data_dir: str
    cache_file: str
    create: bool
    allow_download: bool
    fields: tuple[str, ...]
    modules: tuple[str, ...]
    series_id: str | None
    scope: str | None


@dataclass(frozen=True, slots=True)
class ReportDetails:
    """Parsed scalar fields from a comparison report."""

    wiki: str
    game: int | None
    site: str | None
    build: str | None
    run_id: str | None
    pypoe_version: str | None
    mode: str | None
    completed: bool
    finished: str | None
    language: str | None
    data_dir: str | None
    cache_file: str | None
    scope: str | None
    series_id: str | None
    bundle_index_sha256: str | None
    publication: str | None
    snapshot: str | None
    has_snapshot: bool
    create: bool | None
    allow_download: bool
    reader_login_failed: bool
    publisher_login_failed: bool
    reviewed: dict[str, object] | None
    reviewed_present: bool
    artwork: dict[str, object] | None
    topics: tuple[str, ...]
    fields: tuple[str, ...]
    modules: tuple[str, ...]
    counts: dict[str, dict[str, int]]
    raw_artwork_sources: object

    def artwork_sources(self) -> dict[str, dict[str, object]] | None:
        """Read optional per-page artwork source references.

        Returns:
            The validated source mapping, or None.
        """
        if self.raw_artwork_sources is None:
            return None
        sources = object_row(self.raw_artwork_sources)
        result: dict[str, dict[str, object]] = {}
        for name, source in sources.items():
            result[name] = object_row(source)
        return result


class ComparisonReport(Mapping[str, object]):
    """A validated view over one release report row without changing its shape."""

    __slots__ = ("_row",)
    _row: Mapping[str, object]

    def __init__(self, row: Mapping[str, object]) -> None:
        self._row = row

    @classmethod
    def read(cls, path: Path) -> ComparisonReport:
        return cls(load_row(path.read_bytes()))

    def to_row(self) -> dict[str, object]:
        return dict(self._row)

    def __getitem__(self, key: str) -> object:
        return self._row[key]

    def __iter__(self) -> Iterator[str]:
        return iter(self._row)

    def __len__(self) -> int:
        return len(self._row)

    def __repr__(self) -> str:
        return f"{type(self).__name__}({self._row!r})"

    def _text(self, key: str) -> str | None:
        value = self._row.get(key)
        return value if isinstance(value, str) else None

    def _strings(self, key: str) -> tuple[str, ...]:
        value = self._row.get(key)
        if not _is_str_sequence(value):
            return ()
        return tuple(value)

    def _counts(self) -> dict[str, dict[str, int]]:
        value = self._row.get("counts")
        if not is_object_dict(value):
            return {}
        result: dict[str, dict[str, int]] = {}
        for topic, raw_counts in value.items():
            if not isinstance(topic, str) or not is_object_dict(raw_counts):
                continue
            result[topic] = {
                status: n
                for status, n in raw_counts.items()
                if isinstance(status, str) and type(n) is int
            }
        return result

    def _optional_row(self, key: str) -> dict[str, object] | None:
        value = self._row.get(key)
        return cast("dict[str, object]", value) if is_object_dict(value) else None

    @property
    def details(self) -> ReportDetails:
        game = self._row.get("game")
        create = self._row.get("create")
        return ReportDetails(
            wiki=self._text("wiki") or "",
            game=game if type(game) is int else None,
            site=self._text("site"),
            build=self._text("build"),
            run_id=self._text("run_id"),
            pypoe_version=self._text("pypoe_version"),
            mode=self._text("mode"),
            completed=self._row.get("completed") is True,
            finished=self._text("finished"),
            language=self._text("language"),
            data_dir=self._text("data_dir"),
            cache_file=self._text("cache_file"),
            scope=self._text("scope"),
            series_id=self._text("series_id"),
            bundle_index_sha256=self._text("bundle_index_sha256"),
            publication=self._text("publication"),
            snapshot=self._text("snapshot"),
            has_snapshot="snapshot" in self._row,
            create=create if type(create) is bool else None,
            allow_download=self._row.get("allow_download", False) is True,
            reader_login_failed=bool(self._row.get("reader_login_failed")),
            publisher_login_failed=bool(self._row.get("publisher_login_failed")),
            reviewed=self._optional_row("reviewed"),
            reviewed_present="reviewed" in self._row,
            artwork=self._optional_row("artwork"),
            topics=self._strings("topics"),
            fields=self._strings("fields"),
            modules=self._strings("modules"),
            counts=self._counts(),
            raw_artwork_sources=self._row.get("artwork_sources"),
        )

    def validate(self, directory: Path, mode: str | None) -> str:
        """Validate the shared report envelope before review or verification.

        Returns:
            The effective report mode.
        """
        if self._row.get("run_id") != directory.name:
            invalid_value("The report belongs to a different run.")
        effective = mode
        if effective is None:
            raw_mode = self._row.get("mode")
            effective = raw_mode if isinstance(raw_mode, str) else None
        if effective not in _MODES or self._row.get("mode") != effective:
            invalid_value(f"Expected a release {effective} report.")
        if not valid_counts(self._row.get("counts")):
            invalid_value("Invalid comparison counts.")
        for option in ("topics", "fields", "modules"):
            values = string_list(self._row.get(option, []))
            if values is None or not all(v.strip() for v in values):
                invalid_value(f"Invalid comparison {option}.")
        series = self._row.get("series_id")
        if series is not None and (not isinstance(series, str) or not series.strip()):
            invalid_value("Invalid map series ID.")
        return effective

    def preview_expected(self) -> tuple[int, dict[str, int]]:
        counts = self._counts()
        historical = counts.get("items", {}).get("historical", 0)
        current = {topic: counts.get(topic, {}).get("current", 0) for topic in ARTICLE_TOPICS}
        return historical, current

    def context(self, directory: Path) -> ReportContext:
        """Build the verified identity an approval binds to this run.

        Returns:
            The validated report context.

        Raises:
            ValueError: The report cannot identify a valid comparison.
        """
        game = self.details.game
        if game is None or game not in SITES:
            raise ValueError(_WIKI_ERROR)
        site = self._text("site")
        if site is None or site != SITES[game].api:
            raise ValueError(_WIKI_ERROR)
        available = comparisons(game)
        build = self._row.get("build")
        scope = self._row.get("scope")
        digest = self._row.get("bundle_index_sha256")
        run_id = self._row.get("run_id")
        topics = object_list(self._row.get("topics", ()))
        topic_names = [item for item in topics or () if isinstance(item, str)]
        error = "Approval requires a completed live comparison of a pinned English build."
        if (
            not isinstance(build, str)
            or not isinstance(digest, str)
            or not re.fullmatch(r"[0-9a-f]{64}", digest)
            or not isinstance(run_id, str)
            or run_id != directory.name
        ):
            raise ValueError(error)
        if (
            (scope is not None and not isinstance(scope, str))
            or (isinstance(scope, str) and scope not in SCOPES.keys() & available.keys())
            or topics is None
        ):
            raise ValueError(error)
        if (
            len(topic_names) != len(topics)
            or not set(topic_names) <= set(available.values())
            or self._row.get("mode") != "preview"
        ):
            raise ValueError(error)
        if (
            self._row.get("completed") is not True
            or "snapshot" in self._row
            or type(self._row.get("create")) is not bool
            or self._row.get("language") != "English"
            or not self._row.get("data_dir")
        ):
            raise ValueError(error)
        build_version = PatchVersion(build)
        if directory.parent.name != build_version.value:
            raise ValueError("The comparison folder does not match the reviewed build.")
        game_value: Literal[1, 2] = 1 if game == 1 else 2
        return ReportContext(
            game=game_value,
            site=site,
            build=build,
            scope=scope if isinstance(scope, str) else None,
            bundle_index_sha256=digest,
            run_id=run_id,
        )

    def approval_settings(self) -> ApprovalSettings:
        """Read the comparison settings needed to rebuild an approved run.

        Returns:
            The validated settings.

        Raises:
            ValueError: The report settings are invalid.
        """
        game = self._row.get("game")
        build = self._row.get("build")
        data_dir = self._row.get("data_dir")
        cache_file = self._row.get("cache_file")
        create = self._row.get("create")
        allow_download = self._row.get("allow_download", False)
        raw_fields = self._row.get("fields", ())
        raw_modules = self._row.get("modules", ())
        series_id = self._row.get("series_id")
        scope_value = self._row.get("scope")
        if type(create) is not bool or type(allow_download) is not bool:
            raise ValueError(_APPROVAL_ERROR)
        if (
            type(game) is not int
            or not isinstance(build, str)
            or not isinstance(data_dir, str)
            or not isinstance(cache_file, str)
        ):
            raise ValueError(_APPROVAL_ERROR)
        if not _is_str_sequence(raw_fields) or not _is_str_sequence(raw_modules):
            raise ValueError(_APPROVAL_ERROR)
        if (series_id is not None and not isinstance(series_id, str)) or (
            scope_value is not None and not isinstance(scope_value, str)
        ):
            raise ValueError(_APPROVAL_ERROR)
        return ApprovalSettings(
            game,
            build,
            data_dir,
            cache_file,
            create,
            allow_download,
            tuple(raw_fields),
            tuple(raw_modules),
            series_id,
            scope_value,
        )
