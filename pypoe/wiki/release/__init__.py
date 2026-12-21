"""Match and publish a complete release against a recorded baseline."""

import re
from dataclasses import dataclass
from datetime import UTC, datetime
from uuid import uuid4
lazy from pathlib import Path

from pypoe.export.catalog import (
    ARTWORK_TOPICS,
    MODULES,
    RECHECK_TOPICS,
    SCOPES,
    SERIES_TOPICS,
    comparisons,
)
from pypoe.game.source.builds import DEFAULT_BUILDS, PatchVersion
from pypoe.support.paths import DEFAULT_CACHE_POE2

PROBLEMS = frozenset(
    {
        "artwork_needed",
        "review",
        "error",
        "conflict",
        "blocked",
        "todo",
        "missing",
        "unmatched",
        "pending",
    }
)
DISCOVERY = ("smart", "quick", "exhaustive")
_POE2_GAME = 2


def run_name(name: str) -> str:
    """A portable, single-use directory name below the selected build.

    Returns:
        The computed value.

    Raises:
        ValueError: Raised for invalid or unsupported input."""
    if bool(
        not bool(re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_-]{0,79}", name))
        or re.fullmatch(r"CON|PRN|AUX|NUL|COM[1-9]|LPT[1-9]", name, re.IGNORECASE)
    ):
        raise ValueError("Choose a run name with letters, digits, hyphens or underscores.")
    return name


def new_run_name() -> str:
    return datetime.now(UTC).strftime("%Y%m%dT%H%M%S%fZ-") + uuid4().hex[:8]


def review_digest(digest: str) -> str:
    if not bool(re.fullmatch(r"[a-f0-9]{64}", digest)):
        raise ValueError("Choose a verified selection of reviewed changes.")
    return digest


@dataclass(frozen=True, slots=True)
class Comparison:
    game: int = 2
    patch: PatchVersion | None = None
    data_dir: str | None = None
    topics: tuple[str, ...] = ()
    modules: tuple[str, ...] = ()
    series_id: str | None = None
    output: Path = DEFAULT_CACHE_POE2 / "releases"
    cache: Path = DEFAULT_CACHE_POE2 / "wiki-pages.sqlite3"
    run_id: str | None = None
    snapshot: Path | None = None
    create: bool = False
    login_reader: bool = False
    discovery: str | None = None
    seed_dump: Path | None = None
    allow_download: bool = False
    titles: tuple[str, ...] = ()
    fields: tuple[str, ...] = ()
    drafts: tuple[Path, ...] = ()
    mappings: tuple[Path, ...] = ()
    check_existing: bool = False
    marks: Path | None = None
    marks_digest: str | None = None
    debug: bool = False

    @property
    def build(self) -> PatchVersion:
        return self.patch or DEFAULT_BUILDS[self.game]

    def _validate_flags(self) -> None:
        if any(
            type(flag) is not bool for flag in (self.create, self.login_reader, self.allow_download)
        ):
            raise ValueError("Choose whether to log in, include new pages or download artwork.")

    def _select_topics(self) -> tuple[set[str], set[str]]:
        available = comparisons(self.game)
        keys = set(self.topics) or (available.keys() - SCOPES.keys() - {"artwork"})
        if not bool(keys) or not keys <= available.keys():
            raise ValueError(f"Choose a supported PoE {self.game} wiki topic.")
        scopes = keys & SCOPES.keys()
        if (bool(scopes) or "artwork" in keys) and len(keys) > 1:
            raise ValueError("Use a comparison scope or artwork on its own.")
        return {available[k] for k in keys}, scopes

    def _validate_topic_options(self) -> None:
        if bool(self.modules) and (
            "module" not in self.topics or not set(self.modules).issubset(MODULES[self.game])
        ):
            raise ValueError(f"Choose a PoE {self.game} Lua group with --topic module.")
        if self.series_id is not None and (
            not bool(SERIES_TOPICS.intersection(self.topics)) or not bool(self.series_id.strip())
        ):
            raise ValueError("Choose a map series ID with --topic map or --topic atlas.")

    def _validate_live_options(self, topics: set[str]) -> tuple[bool, bool]:
        live = self.snapshot is None
        if self.login_reader and not live:
            raise ValueError("--login-reader requires --live")
        artwork = topics & (ARTWORK_TOPICS[self.game] | {"artwork"})
        if self.allow_download and not (bool(live and artwork)):
            raise ValueError("--allow-download requires a live comparison with artwork.")
        live_items = live and "todos" not in topics and bool(topics & {"items", "gems"})
        if self.discovery is not None and (not live_items or self.discovery not in DISCOVERY):
            raise ValueError("--discovery requires a live gem or item comparison without todos.")
        if self.check_existing and not (bool(live and artwork)):
            raise ValueError("--check-existing requires a live comparison with artwork.")
        if bool(self.seed_dump):
            if self.game != _POE2_GAME or not live or self.discovery == "quick":
                raise ValueError("--seed-dump requires live PoE 2 item, gem or todo discovery.")
            if not (live_items or "todos" in topics):
                raise ValueError("--seed-dump requires live PoE 2 item, gem or todo discovery.")
        return live, live_items

    def _validate_fields(self, topics: set[str]) -> None:
        if bool(self.fields) and (
            not bool(self.titles) or not topics <= {"items", "gems"} or self.create
        ):
            raise ValueError("Select fields on existing item or gem pages with --page.")
        for label, values in (("title", self.titles), ("field", self.fields)):
            if any(not bool(t.strip()) or "\0" in t for t in values):
                raise ValueError(f"Choose a non-blank wiki {label}.")
        if bool(bool(self.titles) and topics & {"data", "todos"}):
            raise ValueError("Choose an article topic with --page.")

    def _validate_artwork_selection(self, topics: set[str], *, live: bool) -> None:
        if (bool(bool(self.drafts) or self.mappings)) and topics != {"artwork"}:
            raise ValueError("Choose --topic artwork for draft or mapped images.")
        if topics == {"artwork"} and (
            not live or not (bool(bool(self.titles) or bool(self.drafts) or self.mappings))
        ):
            raise ValueError(
                "Compare artwork with --live and at least one --page, --draft or --mapping."
            )

    def _validate_marks(self, topics: set[str]) -> None:
        if (self.marks is None) != (self.marks_digest is None) or (
            bool(self.marks) and not topics <= RECHECK_TOPICS
        ):
            raise ValueError("Choose saved page marks and their SHA-256 together.")
        if self.marks_digest is not None:
            _ = review_digest(self.marks_digest)

    def targets(self) -> tuple[set[str], str | None]:
        """Resolve the same constraints before CLI dispatch and terminal confirmation.

        Returns:
            The computed value."""
        self._validate_flags()
        topics, scopes = self._select_topics()
        self._validate_topic_options()
        live, _ = self._validate_live_options(topics)
        self._validate_fields(topics)
        self._validate_artwork_selection(topics, live=live)
        self._validate_marks(topics)
        return topics, next(iter(scopes), None)
