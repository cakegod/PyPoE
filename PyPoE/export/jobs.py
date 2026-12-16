"""Builder execution and row windows for local exports."""

from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from PyPoE.export.catalog import MODULES, RESOURCES, SCOPES, TOPICS, module_command
from PyPoE.export.context import use_data_context
from PyPoE.export.options import BuilderOptions


@dataclass(frozen=True, slots=True)
class BuilderCommand:
    parser_class: type
    action: Callable

    def open(self, base_path, args, data_context=None):
        return self.parser_class(base_path=base_path, parsed_args=args, context=data_context)

    def build(self, source, args, *extra, **kwargs):
        with use_data_context(getattr(source, "data_context", None)):
            return self.action(source, args, *extra, **kwargs)


@dataclass(frozen=True, slots=True)
class BatchJob:
    name: str
    command: BuilderCommand
    chunk: int = 0
    table: str | None = None
    optional_file: Path | None = None
    optional_table: bool = False
    topic: str = ""

    def __post_init__(self):
        if self.chunk and not self.table:
            raise ValueError(f"Chunked builder {self.name!r} requires a table name")

    def open(self, context, *, english_file_link: bool = True, exclude_gems: bool = False):
        """Open one builder and its row selection for a batch or inventory run."""
        args = BuilderOptions(
            game=context.game,
            patch=context.patch,
            english_file_link=english_file_link,
            exclude_gems=exclude_gems,
            include_gems=context.game == 1 and not exclude_gems,
        )
        return self.command.open(context.base_path, args, data_context=context), args

    def windows(self, source):
        """Yield the builder's row windows without retaining its rendered pages."""
        if not self.chunk:
            return ((0, None),)
        total = len(source.rr[self.table].table_data)
        return ((start, min(start + self.chunk, total)) for start in range(0, total, self.chunk))


def release_jobs(topics: set[str] | None = None):
    """Keep the original stream order, including alternate passives and Lua groups."""
    if topics is not None and len(topics) == 1 and (scope := SCOPES.get(next(iter(topics)))):
        yield BatchJob(
            scope.topic, RESOURCES[scope.resource].command(2, scope.action), topic=scope.topic
        )
        return
    order = ("item", "unique", "mod", "passive", "area", "module", "ascendancy")
    for key in (*order, *(k for k in RESOURCES if k not in order)):
        r = RESOURCES[key]
        if key not in TOPICS or (topics is not None and r.topic not in topics):
            continue
        if key == "module":
            for name in MODULES[2]:
                yield BatchJob(f"lua {name}", module_command(2, name), topic=r.topic)
        elif key == "unique":
            cmd = r.command(2, "all")
            yield BatchJob(r.topic, cmd, optional_file=cmd.parser_class.DATA_FILE, topic=r.topic)
        elif r.builder:
            name = r.topic if key in {"item", "mod"} else key
            yield BatchJob(name, r.command(2, "by_rowid"), r.chunk, r.table, topic=r.topic)
            if key == "passive":
                yield BatchJob(
                    "alternate passive",
                    r.command(2, "by_rowid", alternate=True),
                    r.chunk,
                    "AlternatePassiveSkills.dat",
                    topic=r.topic,
                )


def poe1_jobs():
    """All PoE 1 exporters in the order used by the local page digest."""
    for key in ("item", "skill", "mod", "passive", "area", "monster", "mastery", "incursion"):
        resource = RESOURCES[key]
        name = resource.topic
        yield BatchJob(name, resource.command(1, "by_rowid"), topic=name)
        if key == "passive":
            yield BatchJob(
                "alt-passives", resource.command(1, "by_rowid", alternate=True), topic=name
            )
    for name in ("maps", "map-series", "atlas-nodes"):
        yield BatchJob(
            name, RESOURCES["map"].command(1, "export_" + name.replace("-", "_")), topic=name
        )
    for name in MODULES[1]:
        yield BatchJob("lua-" + name, module_command(1, name), topic="modules")
