"""Shared builder execution and local page output for wiki commands."""

import argparse
import os
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from PyPoE.cli.console import console
from PyPoE.cli.export_paths import fix_path
from PyPoE.wiki.poe2.parser import use_data_context


@dataclass(frozen=True, slots=True)
class BuilderCommand:
    parser_class: type
    action: Callable | None

    def open(self, base_path, args, data_context=None):
        if data_context is not None:
            args.data_context = data_context
        return self.parser_class(base_path=base_path, parsed_args=args)

    def build(self, source, args, *extra, **kwargs):
        if self.action is None:
            raise RuntimeError("This builder has no action to run")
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

    def __post_init__(self):
        if self.chunk and not self.table:
            raise ValueError(f"Chunked builder {self.name!r} requires a table name")

    def open(self, context, *, english_file_link: bool = True, exclude_gems: bool = False):
        """Open one builder and its row selection for a batch or inventory run."""
        args = argparse.Namespace(
            quiet=True,
            format="template",
            start=0,
            end=None,
            store_images=False,
            english_file_link=english_file_link,
            include_gems=False,
            exclude_gems=exclude_gems,
            re_id=None,
            patch=context.patch,
        )
        return self.command.open(context.base_path, args, data_context=context), args

    def windows(self, source):
        """Yield the builder's row windows without retaining its rendered pages."""
        if not self.chunk:
            return ((0, None),)
        total = len(source.rr[self.table].table_data)
        return ((start, min(start + self.chunk, total)) for start in range(0, total, self.chunk))


def output_pages(pages, args, out_dir):
    for page in pages:
        text = page.render()
        if args.print:
            print(text)
        if args.write:
            path = os.path.join(out_dir, fix_path(page.out_file))
            console(f'Writing data to "{path}"...')
            with open(path, "w", encoding="utf-8") as handle:
                handle.write(text)
