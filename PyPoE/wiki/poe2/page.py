"""A generated page and the wiki titles it can update."""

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

    def render(self) -> str:
        return self.text.render() if isinstance(self.text, WikiCondition) else self.text


class ExporterResult(list[PageResult]):
    """Collect pages and mark each wiki target."""

    def add_template(self, condition: WikiCondition, *, title: str | None, out_file: str) -> None:
        """Use one template to render the page and mark its wiki target, if any."""
        candidates = () if title is None else (PageCandidate(title),)
        self.append(PageResult(condition, out_file, candidates))
