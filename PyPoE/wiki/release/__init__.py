"""Match and publish a complete release against a recorded baseline."""

import re
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from uuid import uuid4

from PyPoE.export.catalog import (
    ARTWORK_TOPICS,
    MODULES,
    RECHECK_TOPICS,
    SCOPES,
    SERIES_TOPICS,
    comparisons,
)
from PyPoE.game.source.builds import DEFAULT_BUILDS, PatchVersion
from PyPoE.support.paths import DEFAULT_CACHE_POE2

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
    if not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_-]{0,79}", name) or re.fullmatch(
        r"CON|PRN|AUX|NUL|COM[1-9]|LPT[1-9]", name, re.IGNORECASE
    ):
        msg = "Choose a run name with letters, digits, hyphens or underscores."
        raise ValueError(msg)
    return name


def new_run_name() -> str:
    return datetime.now(UTC).strftime("%Y%m%dT%H%M%S%fZ-") + uuid4().hex[:8]


def review_digest(digest: str) -> str:
    if not re.fullmatch(r"[a-f0-9]{64}", digest):
        msg = "Choose a verified selection of reviewed changes."
        raise ValueError(msg)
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

    def targets(self) -> tuple[set[str], str | None]:
        """Resolve the same constraints before CLI dispatch and terminal confirmation.

        Returns:
            The computed value.

        Raises:
            ValueError: Raised for invalid or unsupported input."""
        if any(
            type(flag) is not bool for flag in (self.create, self.login_reader, self.allow_download)
        ):
            msg = "Choose whether to log in, include new pages or download artwork."
            raise ValueError(msg)
        available = comparisons(self.game)
        keys = set(self.topics) or (available.keys() - SCOPES.keys() - {"artwork"})
        if not keys or not keys <= available.keys():
            msg = f"Choose a supported PoE {self.game} wiki topic."
            raise ValueError(msg)
        scopes = keys & SCOPES.keys()
        if (scopes or "artwork" in keys) and len(keys) > 1:
            msg = "Use a comparison scope or artwork on its own."
            raise ValueError(msg)
        topics = {available[k] for k in keys}
        if self.modules and (
            "module" not in self.topics or not set(self.modules).issubset(MODULES[self.game])
        ):
            msg = f"Choose a PoE {self.game} Lua group with --topic module."
            raise ValueError(msg)
        if self.series_id is not None and (
            not SERIES_TOPICS.intersection(self.topics) or not self.series_id.strip()
        ):
            msg = "Choose a map series ID with --topic map or --topic atlas."
            raise ValueError(msg)
        live = self.snapshot is None
        if self.login_reader and not live:
            msg = "--login-reader requires --live"
            raise ValueError(msg)
        if self.allow_download and not (
            live and topics & (ARTWORK_TOPICS[self.game] | {"artwork"})
        ):
            msg = "--allow-download requires a live comparison with artwork."
            raise ValueError(msg)
        live_items = live and "todos" not in topics and bool(topics & {"items", "gems"})
        if self.discovery is not None and (not live_items or self.discovery not in DISCOVERY):
            msg = "--discovery requires a live gem or item comparison without todos."
            raise ValueError(msg)
        if self.seed_dump and (
            self.game != _POE2_GAME
            or not live
            or self.discovery == "quick"
            or not (live_items or "todos" in topics)
        ):
            msg = "--seed-dump requires live PoE 2 item, gem or todo discovery."
            raise ValueError(msg)
        if self.fields and (not self.titles or not topics <= {"items", "gems"} or self.create):
            msg = "Select fields on existing item or gem pages with --page."
            raise ValueError(msg)
        for label, values in (("title", self.titles), ("field", self.fields)):
            if any(not t.strip() or "\0" in t for t in values):
                msg = f"Choose a non-blank wiki {label}."
                raise ValueError(msg)
        if self.titles and topics & {"data", "todos"}:
            msg = "Choose an article topic with --page."
            raise ValueError(msg)
        if self.check_existing and not (
            live and topics & (ARTWORK_TOPICS[self.game] | {"artwork"})
        ):
            msg = "--check-existing requires a live comparison with artwork."
            raise ValueError(msg)
        if (self.drafts or self.mappings) and topics != {"artwork"}:
            msg = "Choose --topic artwork for draft or mapped images."
            raise ValueError(msg)
        if topics == {"artwork"} and (
            not live or not (self.titles or self.drafts or self.mappings)
        ):
            msg = "Compare artwork with --live and at least one --page, --draft or --mapping."
            raise ValueError(msg)
        if (self.marks is None) != (self.marks_digest is None) or (
            self.marks and not topics <= RECHECK_TOPICS
        ):
            msg = "Choose saved page marks and their SHA-256 together."
            raise ValueError(msg)
        if self.marks_digest is not None:
            digest = review_digest(self.marks_digest)
            del digest
        return topics, next(iter(scopes), None)
