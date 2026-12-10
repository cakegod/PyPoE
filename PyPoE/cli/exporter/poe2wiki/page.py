"""A generated page and the existing wiki pages it can update."""

from collections.abc import Callable
from dataclasses import dataclass

from PyPoE.cli.exporter.poe2wiki.parser import WikiCondition

BLOCKED_NAMESPACES = ("Skill:", "Monster:")


@dataclass(frozen=True, slots=True)
class PageMatch:
    previous_text: str
    template: dict | None = None


@dataclass(frozen=True, slots=True)
class PageCandidate:
    title: str
    condition: WikiCondition | None = None
    data_pages: tuple[str, ...] = ()

    @property
    def blocked(self):
        return self.title.startswith(BLOCKED_NAMESPACES)

    def match(self, existing_text):
        if self.condition is None:
            return PageMatch(existing_text)
        template = self.condition.match(existing_text)
        return PageMatch(existing_text, template) if template is not None else None


@dataclass(frozen=True, slots=True)
class PageResult:
    text: str | Callable[[], str] | WikiCondition
    out_file: str | None = None
    candidates: tuple[PageCandidate, ...] = ()
    wiki_message: str = ""

    def render(self, match=None):
        if isinstance(self.text, WikiCondition):
            if match is not None:
                return self.text.render(match.template, match.previous_text)
            return self.text.render()
        return self.text() if callable(self.text) else self.text


class ExporterResult(list[PageResult]):
    """Collect pages, normalizing the builder-supplied candidates once."""

    def add_result(self, text, out_file=None, wiki_page=None, wiki_message=""):
        if isinstance(wiki_page, str):
            candidates = (PageCandidate(wiki_page),)
        else:
            candidates = tuple(
                PageCandidate(
                    entry["page"],
                    entry.get("condition"),
                    (data_pages,) if isinstance(data_pages, str) else tuple(data_pages or ()),
                )
                for entry in wiki_page or ()
                for data_pages in (entry.get("data_pages"),)
            )
        self.append(PageResult(text, out_file, candidates, wiki_message))
