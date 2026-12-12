"""Values exchanged by game parsers, local writers and MediaWiki."""

from dataclasses import dataclass
from enum import Enum, auto

from PyPoE.cli.exporter.wiki_common.templates import WikiTemplate


@dataclass(frozen=True, slots=True)
class Export:
    """One document with ordered candidate titles and optional Cargo dependencies."""

    page: str
    filename: str
    content: str | WikiTemplate
    summary: str = ""
    alternatives: tuple[str, ...] = ()
    data_pages: tuple[str, ...] = ()

    @property
    def titles(self):
        return (self.page, *self.alternatives)

    def render(self, source: str | None = None) -> str | None:
        """A missing source creates a page. A missing result tries the next title."""
        if isinstance(self.content, str):
            return self.content
        return self.content.render(source)


class Action(Enum):
    UNCHANGED = auto()
    UNTRANSLATED = auto()
    PROTECTED = auto()
    PRINT = auto()
    DIFF = auto()
    SAVE = auto()


@dataclass(frozen=True, slots=True)
class PublishPolicy:
    """Editing rules independent of the CLI, authentication and transport."""

    dry_run: bool = False
    diff: bool = False
    only_existing: bool = False
    purge_cache: str | None = None
    summary: str = ""

    def decide(self, source: str | None, text: str, previous: str | None = None) -> Action:
        """Protect manual edits even in previews. Ignore line-ending differences."""
        lines = text.splitlines()
        if (source or "").splitlines() == lines:
            return Action.UNCHANGED
        if source is None and ("[DNT" in text or "[UNUSED" in text):
            return Action.UNTRANSLATED
        if previous is not None and previous.splitlines() == lines:
            return Action.PROTECTED
        if self.dry_run:
            return Action.DIFF if self.diff else Action.PRINT
        return Action.SAVE
