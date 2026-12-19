"""Builder execution and row windows for local exports."""

from __future__ import annotations

from dataclasses import dataclass, replace
from pathlib import Path
from typing import TYPE_CHECKING, Literal

from PyPoE.export.catalog import (
    MAP_KINDS,
    MODULES,
    RESOURCES,
    SCOPES,
    BuilderCommand,
    BuilderParser,
    Resource,
    comparisons,
    map_command,
    module_command,
)
from PyPoE.export.options import BuilderOptions
from PyPoE.export.result import ExporterResult
from PyPoE.game.formats.table_paths import table_key
from PyPoE.support.diagnostics import Msg, console, review, single_line

_POE2 = 2
_PREVIEW_LIMIT = 5

if TYPE_CHECKING:
    from collections.abc import Generator, Iterable, Iterator, Sequence

    from PyPoE.export.context import DataContext


def select_pages(
    command: BuilderCommand, source: BuilderParser, args: BuilderOptions, kind: str
) -> ExporterResult:
    """Check each exact operand before writing any drafts, including picker aliases.

    Returns:
        The computed value.

    Raises:
        ValueError: Raised when the operation cannot complete.
    """
    if (
        args.game != _POE2
        or kind not in {"item", "area", "ascendancy", "passive"}
        or not (args.id or args.name)
    ):
        return command.build(source, args)
    selector = "id" if args.id else "name"
    pages = ExporterResult()
    missing: list[str] = []
    for term in args.id or args.name:
        selection = replace(args, **{selector: (term,)})
        try:
            result = command.build(source, selection)
        except (LookupError, OSError, TypeError, ValueError) as exc:
            missing.append(f"{term!r}: {exc}")
            continue
        problems = result.failures or result.skipped
        if not result or problems:
            reason = problems[0][1] if problems else "No matching exportable record"
            if kind == "item":
                reason += ". For PoE 2 gems use 'pypoe gem export NAME'."
            missing.append(f"{term!r}: {reason}")
            continue
        pages.extend(result)
    if missing:
        raise ValueError("Cannot export " + "; ".join(map(single_line, missing)))
    return pages


def _report_records(
    records: Sequence[tuple[str, str]], label: str, level: Msg, *, debug: bool
) -> None:
    if not records:
        return
    console(label.format(len(records)), msg=level)
    shown = records if debug else records[:_PREVIEW_LIMIT]
    for title, reason in shown:
        console(single_line(f"  {title} · {reason}"), msg=level)
    if len(records) > _PREVIEW_LIMIT and not debug:
        console("Use --debug for the complete list.")


def _unique_job(resource: Resource, game: int, topic: str) -> BatchJob:
    cmd = resource.command(game, "all")
    data_file = getattr(cmd.parser_class, "DATA_FILE", None)
    if not isinstance(data_file, Path):
        msg = "Unique exporter must define a Path DATA_FILE"
        raise TypeError(msg)
    return BatchJob(topic, cmd, optional_file=data_file, topic=topic)


def _builder_jobs(
    resource: Resource, key: str, game: int, topic: str, topics: set[str] | None
) -> Iterator[BatchJob]:
    # PoE 1 local batches keep the entire job together, as in the original digest.
    chunk = resource.chunk[game - 1] if topics or game == _POE2 else 0
    for alternate in (False, True) if key == "passive" else (False,):
        cmd = resource.command(game, "by_rowid", alternate=alternate)
        raw_table = getattr(cmd.parser_class, "table_name", None)
        if not isinstance(raw_table, str):
            msg = f"Builder {cmd.parser_class.__name__} must define a table_name"
            raise TypeError(msg)
        table = raw_table
        name = topic
        if game == _POE2:
            table = table_key(table)
            name = topic if key in {"item", "mod"} else key
        if alternate:
            name = "alt-passives" if game == 1 else "alternate passive"
        yield BatchJob(name, cmd, chunk, table, topic=topic)


def check_pages(pages: ExporterResult, options: BuilderOptions) -> int:
    """Explain incomplete drafts and reject empty exports before any output.

    Returns:
        The computed value.

    Raises:
        ValueError: Raised when the operation cannot complete.
    """

    _report_records(
        pages.failures, "Failed to render {:,} records.", Msg.error, debug=options.debug
    )
    _report_records(
        pages.skipped, "Skipped {:,} unsupported records.", Msg.default, debug=options.debug
    )
    if not pages:
        if options.item_scope == "items" and options.game == _POE2:
            msg = "No matching base item. For PoE 2 gems use 'pypoe gem export NAME'."
            raise ValueError(msg)
        msg = "No matching export. Check the in-game or snapshot spelling and your filters."
        raise ValueError(msg)
    held = 0
    for page in pages:
        if page.hold:
            held += 1
            if held <= _PREVIEW_LIMIT or options.debug:
                review(f"{page.out_file} · {page.hold}")
    if held > _PREVIEW_LIMIT and not options.debug:
        review(f"needed for {held:,} drafts. Use --debug for all reasons.")
    return held


def page_text(pages: ExporterResult) -> Generator[str]:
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

    def __post_init__(self) -> None:
        if self.chunk and not self.table:
            msg = f"Chunked builder {self.name!r} requires a table name"
            raise ValueError(msg)

    def open(
        self,
        context: DataContext,
        *,
        english_file_link: bool = True,
        item_scope: Literal["items", "gems"] | None = None,
    ) -> tuple[BuilderParser, BuilderOptions]:
        """Open one builder and its row selection for a batch or inventory run.

        Returns:
            The computed value.
        """
        args = BuilderOptions(
            game=context.game,
            patch=context.patch,
            english_file_link=english_file_link,
            item_scope=item_scope,
        )
        return self.command.open(context.base_path, args, data_context=context), args

    def windows(self, source: BuilderParser) -> Iterable[tuple[int, int | None]]:
        """Yield the builder's row windows without retaining its rendered pages.

        Returns:
            The computed value.

        Raises:
            ValueError: Raised when the operation cannot complete.
        """
        if not self.chunk:
            return ((0, None),)
        if self.table is None:
            msg = f"Chunked builder {self.name!r} requires a table name"
            raise ValueError(msg)
        total = source.rr[self.table].table_rows
        return ((start, min(start + self.chunk, total)) for start in range(0, total, self.chunk))


def _module_jobs(game: int, names: tuple[str, ...]) -> Iterator[BatchJob]:
    prefix = "lua-" if game == 1 else "lua "
    for name in MODULES[game]:
        if not names or name in names:
            yield BatchJob(prefix + name, module_command(game, name), topic="modules")


# Preserve the order and names in existing batch reports and per-page digests.
_ORDER = {
    1: (
        "item",
        "skill",
        "mod",
        "passive",
        "area",
        "monster",
        "mastery",
        "incursion",
        *MAP_KINDS,
        "module",
    ),
    2: ("item", "unique", "mod", "passive", "area", "module", "ascendancy"),
}


def release_jobs(
    topics: set[str] | None = None, modules: tuple[str, ...] = (), *, game: int = 2
) -> Iterator[BatchJob]:
    """Choose builders before loading any game tables. New topics follow the stable batch order.

    Yields:
        The computed value.
    """
    if topics and len(topics) == 1 and (scope := SCOPES.get(next(iter(topics)))):
        if game in scope.games:
            command = RESOURCES[scope.resource].command(game, scope.action)
            yield BatchJob(scope.topic, command, topic=scope.topic)
        return
    if game == 1 and topics and "gems" in topics:
        topics |= {"items"}  # One pass over BaseItemTypes includes all gem variants.
    available = comparisons(game)
    for key in dict.fromkeys((*_ORDER[game], *RESOURCES)):
        resource = RESOURCES[key]
        topic = resource.topic
        if key not in available or (topics is not None and topic not in topics):
            continue
        if key == "module":
            yield from _module_jobs(game, modules)
        elif key in MAP_KINDS:
            yield BatchJob(topic, map_command(MAP_KINDS[key]), topic=topic)
        elif key == "unique":
            yield _unique_job(resource, game, topic)
        elif resource.builder:
            yield from _builder_jobs(resource, key, game, topic, topics)
