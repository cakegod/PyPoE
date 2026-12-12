"""A generated page and the wiki titles it can update."""

from collections.abc import Callable, Iterable
from dataclasses import dataclass
from typing import NotRequired, TypedDict

from PyPoE.wiki.poe2.parser import WikiCondition

BLOCKED_NAMESPACES = ("Skill:", "Monster:")


class WikiPageEntry(TypedDict):
    """A builder-provided title and optional related pages."""

    page: str
    data_pages: NotRequired[str | Iterable[str] | None]


PageText = str | Callable[[], str] | WikiCondition


@dataclass(frozen=True, slots=True)
class PageCandidate:
    title: str
    data_pages: tuple[str, ...] = ()

    @property
    def blocked(self) -> bool:
        return self.title.startswith(BLOCKED_NAMESPACES)


@dataclass(frozen=True, slots=True)
class PageResult:
    text: PageText
    out_file: str | None = None
    candidates: tuple[PageCandidate, ...] = ()
    wiki_message: str = ""

    def render(self) -> str:
        if isinstance(self.text, WikiCondition):
            return self.text.render()
        return self.text if isinstance(self.text, str) else self.text()


class ExporterResult(list[PageResult]):
    """Collect pages, normalizing the builder-supplied candidates once."""

    def add_template(
        self, condition: WikiCondition, *, title: str | None, out_file: str, message: str
    ) -> None:
        """Use one template to render the page and mark its wiki target, if any."""
        candidates = () if title is None else (PageCandidate(title),)
        self.append(PageResult(condition, out_file, candidates, message))

    def add_result(
        self,
        text: PageText,
        out_file: str | None = None,
        wiki_page: str | Iterable[WikiPageEntry] | None = None,
        wiki_message: str = "",
    ) -> None:
        if isinstance(wiki_page, str):
            candidates = (PageCandidate(wiki_page),)
        else:
            normalized = []
            for entry in wiki_page or ():
                data_pages = entry.get("data_pages")
                normalized.append(
                    PageCandidate(
                        entry["page"],
                        (data_pages,) if isinstance(data_pages, str) else tuple(data_pages or ()),
                    )
                )
            candidates = tuple(normalized)
        self.append(PageResult(text, out_file, candidates, wiki_message))
