"""A generated page and the wiki titles it can update."""

from collections.abc import Iterable
from dataclasses import dataclass

from PyPoE.wiki.poe2.parser import WikiCondition

BLOCKED_NAMESPACES = ("Skill:", "Monster:")

PageText = str | WikiCondition


@dataclass(frozen=True, slots=True)
class PageCandidate:
    title: str

    @property
    def blocked(self) -> bool:
        return self.title.startswith(BLOCKED_NAMESPACES)


@dataclass(frozen=True, slots=True)
class PageResult:
    text: PageText
    out_file: str | None = None
    candidates: tuple[PageCandidate, ...] = ()
    draft_name: str | None = None
    hold: str = ""
    cleared: frozenset[str] = frozenset()

    def render(self) -> str:
        return self.text.render() if isinstance(self.text, WikiCondition) else self.text


class ExporterResult(list[PageResult]):
    """Collect pages and mark each wiki target."""

    def __init__(self, pages: Iterable[PageResult] = ()) -> None:
        super().__init__(pages)
        self.skipped: list[tuple[str, str]] = []
        self.failures: list[tuple[str, str]] = []

    def add_template(
        self,
        condition: WikiCondition,
        *,
        title: str | None,
        out_file: str,
        draft_name: str | None = None,
        hold: str = "",
        cleared: frozenset[str] = frozenset(),
    ) -> None:
        """Use one template to render the page and mark its wiki target, if any."""
        candidates = () if title is None else (PageCandidate(title),)
        self.append(PageResult(condition, out_file, candidates, draft_name, hold, cleared))
