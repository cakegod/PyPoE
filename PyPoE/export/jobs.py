"""Builder execution and row windows for local exports."""

from collections.abc import Callable
from dataclasses import dataclass, replace
from pathlib import Path

from PyPoE.export.catalog import (
    MAP_KINDS,
    MODULES,
    RESOURCES,
    SCOPES,
    SELECTORS,
    TOPICS,
    map_command,
    module_command,
)
from PyPoE.export.context import use_data_context
from PyPoE.export.options import BuilderOptions
from PyPoE.export.render import ExporterResult
from PyPoE.support.diagnostics import Msg, console, review, single_line


@dataclass(frozen=True, slots=True)
class BuilderCommand:
    parser_class: type
    action: Callable

    def open(self, base_path, args, data_context=None):
        return self.parser_class(base_path=base_path, parsed_args=args, context=data_context)

    def build(self, source, args, *extra, **kwargs):
        with use_data_context(getattr(source, "data_context", None)):
            return self.action(source, args, *extra, **kwargs)


def select_pages(
    command: BuilderCommand, source, args: BuilderOptions, kind: str
) -> ExporterResult:
    """Check each exact operand before writing any drafts, including picker aliases."""
    if (
        args.game != 2
        or kind not in {"item", "area", "ascendancy", "passive"}
        or not (args.id or args.name)
    ):
        return command.build(source, args)
    selector = "id" if args.id else "name"
    pages = ExporterResult()
    missing = []
    for term in args.id or args.name:
        selection = replace(args, **{selector: (term,)})
        try:
            result = command.build(source, selection)
            problems = result.failures or result.skipped
            if not result or problems:
                reason = problems[0][1] if problems else "No matching exportable record"
                if kind == "item":
                    reason += ". For PoE 2 gems use 'pypoe gem export NAME'."
                missing.append(f"{term!r}: {reason}")
                continue
            pages.extend(result)
        except (LookupError, OSError, TypeError, ValueError) as exc:
            missing.append(f"{term!r}: {exc}")
    if missing:
        raise ValueError("Cannot export " + "; ".join(map(single_line, missing)))
    return pages


def check_pages(pages: ExporterResult, options: BuilderOptions) -> int:
    """Explain incomplete drafts and reject empty exports before any output."""

    def report(records, label, level):
        if records:
            console(label.format(len(records)), msg=level)
            for title, reason in records if options.debug else records[:5]:
                console(single_line(f"  {title} · {reason}"), msg=level)
            if len(records) > 5 and not options.debug:
                console("Use --debug for the complete list.")

    report(pages.failures, "Failed to render {:,} records.", Msg.error)
    report(pages.skipped, "Skipped {:,} unsupported records.", Msg.default)
    if not pages:
        if options.exclude_gems and options.game == 2:
            raise ValueError("No matching base item. For PoE 2 gems use 'pypoe gem export NAME'.")
        raise ValueError(
            "No matching export. Check the in-game or snapshot spelling and your filters."
        )
    held = 0
    for page in pages:
        if page.hold:
            held += 1
            if held <= 5 or options.debug:
                review(f"{page.out_file} · {page.hold}")
    if held > 5 and not options.debug:
        review(f"needed for {held:,} drafts. Use --debug for all reasons.")
    return held


def page_text(pages: ExporterResult):
    return (page.text.rstrip("\n") for page in pages)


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


def _module_jobs(game: int, names: tuple[str, ...]):
    prefix = "lua-" if game == 1 else "lua "
    for name in MODULES[game]:
        if not names or name in names:
            yield BatchJob(prefix + name, module_command(game, name), topic="modules")


def release_jobs(topics: set[str] | None = None, modules: tuple[str, ...] = ()):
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
            yield from _module_jobs(2, modules)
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


def poe1_jobs(topics: set[str] | None = None, modules: tuple[str, ...] = ()):
    """The same order as the local page digest. Gems share the item table."""
    order = ("item", "skill", "mod", "passive", "area", "monster", "mastery", "incursion")
    for key in (*order, *(k for k in SELECTORS if k not in order)):
        resource = SELECTORS[key]
        topic = resource.topic
        if 1 not in resource.games or (
            topics is not None and topic not in topics and not (key == "item" and "gems" in topics)
        ):
            continue
        for alternate in (False, True) if key == "passive" else (False,):
            cmd = resource.command(1, "by_rowid", alternate=alternate)
            # Passive graph construction needs the complete tree. Keep local job boundaries too.
            chunk = 250 if topics and key in {"item", "skill", "mod", "monster"} else 0
            yield BatchJob(
                "alt-passives" if alternate else topic,
                cmd,
                chunk,
                cmd.parser_class.table_name,
                topic=topic,
            )
    for key, kind in MAP_KINDS.items():
        name = RESOURCES[key].topic
        if topics is None or name in topics:
            yield BatchJob(name, map_command(kind), topic=name)
    if topics is None or "modules" in topics:
        yield from _module_jobs(1, modules)
