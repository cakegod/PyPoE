"""Read the CLI's release reports without retaining whole articles in memory."""

import json
from dataclasses import dataclass, field
from pathlib import Path

from PyPoE.wiki.poe2.publishing.article_review import article_diff


@dataclass(frozen=True, slots=True)
class Decision:
    title: str
    status: str
    path: Path
    offset: int
    has_diff: bool = False

    def detail(self) -> str:
        with self.path.open("rb") as stream:
            stream.seek(self.offset)
            row = json.loads(stream.readline())
        if row.get("title") != self.title:
            raise ValueError(f"{self.path.name} changed. Open the preview again.")
        if self.path.name == "plan.jsonl":
            return article_diff(row["before"], row["after"])
        extra = (
            f"{key.replace('_', ' ').capitalize()}  {value}"
            for key, value in row.items()
            if key not in {"title", "reason", "status", "diff"}
        )
        diff = row.get("diff", "")
        return "\n".join([row.get("reason", self.status), "", *extra, "", diff]).rstrip()


@dataclass(slots=True)
class Review:
    directory: Path
    report: dict = field(default_factory=dict)
    totals: str = ""
    problems: list[Decision] = field(default_factory=list)
    changes: list[Decision] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)

    @property
    def completed(self) -> bool:
        return self.report.get("completed") is True and not self.errors

    @classmethod
    def read(cls, directory: Path) -> "Review":
        """An interrupted run may still have usable rows before a truncated line."""
        review = cls(directory)
        try:
            report = json.loads((directory / "report.json").read_bytes())
            if not isinstance(report, dict) or report.get("run_id") != directory.name:
                raise ValueError("The report belongs to a different run.")
            if report.get("mode") != "preview":
                raise ValueError("Expected a release preview.")
            review.totals = "\n".join(
                f"{topic.title()}   "
                + " · ".join(f"{n:,} {status}" for status, n in counts.items())
                for topic, counts in report["counts"].items()
            )
            review.report = report
        except (OSError, ValueError, AttributeError, TypeError, KeyError) as exc:
            review.errors.append(f"Could not read report.json. {exc}")
        for name, entries in (("todos.jsonl", review.problems), ("plan.jsonl", review.changes)):
            path = directory / name
            try:
                with path.open("rb") as stream:
                    offset = 0
                    for line in stream:
                        row = json.loads(line)
                        status = (
                            row["status"]
                            if name == "todos.jsonl"
                            else ("Update" if row["page_id"] else "Create")
                        )
                        if not isinstance(row["title"], str) or not isinstance(status, str):
                            raise ValueError("Expected a page title and a decision.")
                        entries.append(
                            Decision(row["title"], status, path, offset, bool(row.get("diff")))
                        )
                        offset += len(line)
            except (OSError, ValueError, TypeError, KeyError) as exc:
                review.errors.append(f"Could not finish {name}. {exc}")
        review.problems.sort(key=lambda row: row.status not in {"error", "conflict", "blocked"})
        return review
