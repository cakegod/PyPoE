"""One-process runner for the working PoE 2 wiki builders.

The normal CLI starts a separate Python process for every builder. That repeats
the index, specification and translation setup for each one. This command runs
the builders in a fixed order in one process and prints one summary.

It never contacts the wiki. ``--wiki-dry-run`` is accepted for symmetry with
the single-builder commands, and the command is offline even when the flag is
omitted. The command renders every page once and discards the text.
"""

import argparse
import ctypes
import gc
import json
import os
import threading
import time
import traceback

try:
    import resource
except ImportError:  # Windows
    resource = None

from PyPoE.cli import core
from PyPoE.cli.core import Msg, console
from PyPoE.cli.exporter import config
from PyPoE.cli.exporter.poe2wiki import parser as wiki_parser
from PyPoE.cli.exporter.poe2wiki.handler import ExporterHandler
from PyPoE.cli.exporter.poe2wiki.parsers.area import AreaParser
from PyPoE.cli.exporter.poe2wiki.parsers.ascendancy import AscendancyParser
from PyPoE.cli.exporter.poe2wiki.parsers.incursion import IncursionRoomParser
from PyPoE.cli.exporter.poe2wiki.parsers.item import ItemsParser
from PyPoE.cli.exporter.poe2wiki.parsers.lua import (
    GemTagsParser,
    KeywordParser,
    MinimapIconsParser,
    MonsterPackParser,
    MonsterParser,
    OTStatsParser,
    TagsParser,
)
from PyPoE.cli.exporter.poe2wiki.parsers.mods import ModParser
from PyPoE.cli.exporter.poe2wiki.parsers.passives import (
    AlternatePassiveSkillParser,
    PassiveSkillParser,
)
from PyPoE.cli.exporter.poe2wiki.parsers.unique import UniquesParser

__all__ = ["AllCommandHandler"]


class MemorySampler:
    """Sample the current RSS so each builder gets its own peak."""

    def __init__(self):
        self.current = 0.0
        self.peak = 0.0
        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._run, daemon=True)
        self._thread.start()

    @staticmethod
    def _rss_mb():
        try:
            with open("/proc/self/statm", encoding="ascii") as handle:
                pages = int(handle.read().split()[1])
            return pages * os.sysconf("SC_PAGE_SIZE") / 1024.0 / 1024.0
        except (OSError, ValueError, IndexError):
            return 0.0

    def _run(self):
        while not self._stop.is_set():
            rss = self._rss_mb()
            if rss:
                self.current = rss
                self.peak = max(self.peak, rss)
            self._stop.wait(0.05)

    def reset(self):
        self.peak = self.current

    def stop(self):
        self._stop.set()
        self._thread.join(timeout=1)


def release_memory(level=2, trim=True):
    """Drop cyclic result objects and return freed heap pages to the OS."""
    gc.collect(level)
    if not trim:
        return
    try:
        libc = ctypes.CDLL("libc.so.6")
        libc.malloc_trim(0)
    except (AttributeError, OSError):
        pass


class Builder:
    def __init__(self, name, parser_class, method, chunk=0, table=None, required_file=None):
        self.name = name
        self.parser_class = parser_class
        self.method = method
        if chunk and not table:
            raise ValueError(f"Chunked builder {name!r} requires a table name")
        self.chunk = chunk
        self.table = table
        self.required_file = required_file


# Fixed release-day order. The order puts the largest and most stable builders
# first, then the builders that can be absent from a patch.
BUILDERS = (
    # Chunk the large row sets. The item parser and its tables are large;
    # one small result at a time keeps the run below the VM memory limit.
    Builder("items", ItemsParser, "by_rowid", chunk=25, table="BaseItemTypes.dat64"),
    Builder("uniques", UniquesParser, "all", required_file=UniquesParser.DATA_FILE),
    Builder("mods", ModParser, "by_rowid", chunk=250, table="Mods.dat64"),
    Builder(
        "passive",
        PassiveSkillParser,
        "by_rowid",
        chunk=100,
        table="PassiveSkills.dat64",
    ),
    Builder(
        "alternate passive",
        AlternatePassiveSkillParser,
        "by_rowid",
        chunk=100,
        table="AlternatePassiveSkills.dat64",
    ),
    Builder("area", AreaParser, "by_rowid", chunk=50, table="WorldAreas.dat64"),
    Builder(
        "incursion rooms",
        IncursionRoomParser,
        "by_rowid",
        chunk=100,
        table="IncursionRooms.dat64",
    ),
    Builder("lua ot", OTStatsParser, "main"),
    Builder("lua minimap", MinimapIconsParser, "main"),
    Builder("lua monster", MonsterParser, "main"),
    Builder("lua packs", MonsterPackParser, "main"),
    Builder("lua keywords", KeywordParser, "main"),
    Builder("lua tags", TagsParser, "main"),
    Builder("lua gemtags", GemTagsParser, "main"),
    Builder("ascendancy", AscendancyParser, "by_rowid", chunk=50, table="Ascendancy.dat"),
)


class AllCommandHandler(ExporterHandler):
    def __init__(self, sub_parser):
        self.parser = sub_parser.add_parser(
            "all",
            help="Run every working PoE 2 builder in one process.",
            description=(
                "Run items, uniques, mods, passives, areas, incursions, Lua modules "
                "and ascendancies in one process. Skill gems are skipped because the "
                "Skill: namespace has no pages. The command is offline and never "
                "writes to the wiki."
            ),
            epilog=(
                "Examples:\n"
                "  pypoe_exporter poe2wiki all --wiki-dry-run\n"
                "  pypoe_exporter poe2wiki all --wiki-dry-run --wiki-titles titles.json\n"
            ),
            formatter_class=argparse.RawDescriptionHelpFormatter,
        )
        self.parser.set_defaults(func=self.run)
        self.parser.add_argument(
            "--wiki-dry-run",
            "--dry-run",
            dest="all_dry_run",
            action="store_true",
            help="Run without writing anything. This is the default.",
        )
        self.parser.add_argument(
            "--wiki-titles",
            help=(
                "JSON snapshot of existing page titles. When supplied, the summary "
                "counts created and updated pages. Without it those two columns are '-'."
            ),
        )
        self.parser.add_argument(
            "--fail-fast",
            action="store_true",
            help="Stop at the first builder failure, including a rendering error.",
        )

    def _base_args(self, args):
        return dict(
            outdir=None,
            print=False,
            write=False,
            store_images=False,
            convert_images=None,
            format="template",
            wiki=False,
            dry_run=True,
            wiki_diff=False,
            wiki_threads=1,
            only_existing=True,
            wiki_sleep=0,
            purge_cache=None,
            user="",
            password="",
            wiki_url="",
            wiki_message="",
            game_version="",
            quiet=True,
            shared_context=True,
            start=0,
            end=None,
            name=[],
            id=[],
            skill_id=[],
            allow_skill_gems=True,
            omit_skill_data=True,
            english_file_link=True,
            re_id=None,
            re_name=None,
            item_class=[],
            item_class_id=[],
        )

    def _namespace(self, args):
        return argparse.Namespace(**self._base_args(args))

    def _existing_titles(self, path):
        if not path:
            return None
        try:
            with open(path, encoding="utf-8") as handle:
                data = json.load(handle)
        except (OSError, ValueError) as exc:
            raise ValueError("could not read --wiki-titles %s: %s" % (path, exc))
        titles = set()
        if isinstance(data, dict):
            for values in data.values():
                if isinstance(values, list):
                    titles.update(self._title_key(str(value)) for value in values)
                elif isinstance(values, str):
                    titles.add(self._title_key(values))
        elif isinstance(data, list):
            titles.update(self._title_key(str(value)) for value in data)
        else:
            raise ValueError("--wiki-titles must contain a JSON object or list")
        return titles

    @staticmethod
    def _title_key(title):
        """Match MediaWiki's first-letter case rules for a title."""
        if ":" in title:
            prefix, name = title.split(":", 1)
            if name:
                name = name[0].upper() + name[1:]
            return prefix + ":" + name
        return title[:1].upper() + title[1:] if title else title

    def _count_pages(self, result, titles):
        pages = created = updated = blocked = 0
        for row in result:
            wiki_pages = row.get("wiki_page")
            if isinstance(wiki_pages, str):
                wiki_pages = [{"page": wiki_pages}]
            if not wiki_pages:
                continue
            for item in wiki_pages:
                title = item.get("page") if isinstance(item, dict) else None
                if not title:
                    continue
                pages += 1
                if title.startswith(self._empty_namespaces()):
                    blocked += 1
                elif titles is None:
                    pass
                elif self._title_key(title) in titles:
                    updated += 1
                else:
                    created += 1
        return pages, created, updated, blocked

    @staticmethod
    def _render_result(result, fail_fast=False):
        """Render each page once, as the normal exporter wrapper does."""
        failures = 0
        for row in result:
            try:
                text = row["text"]
                text() if callable(text) else text
            except Exception as exc:
                failures += 1
                console("Failed to render a page: %s" % exc, msg=Msg.error)
                if fail_fast:
                    break
        return failures

    @staticmethod
    def _empty_namespaces():
        from PyPoE.cli.exporter.poe2wiki.handler import WikiHandler

        return WikiHandler.EMPTY_NAMESPACES

    def run(self, args):
        try:
            titles = self._existing_titles(args.wiki_titles)
        except ValueError as exc:
            console(str(exc), msg=Msg.error)
            return 1

        base_path = os.environ.get("PYPOE2_DATA_DIR", "")
        if not base_path:
            base_path = config.option.get("poe2_data_dir", "")
        if not base_path:
            try:
                base_path = wiki_parser._get_poe2_data_path("")
            except Exception as exc:
                console("Could not find PoE 2 data: %s" % exc, msg=Msg.error)
                return 1

        console("PoE 2 data: %s" % base_path)

        results = []
        failures = 0
        old_quiet = core.quiet
        core.quiet = True
        sampler = MemorySampler() if os.environ.get("PYPOE_ALL_MEMORY") else None
        trace_memory = bool(os.environ.get("PYPOE_ALL_TRACEMALLOC"))
        if trace_memory:
            import tracemalloc

            tracemalloc.start()
        started = time.perf_counter()
        try:
            for builder in BUILDERS:
                if os.environ.get("PYPOE_ALL_DEBUG"):
                    print("START %s" % builder.name, flush=True)
                if sampler:
                    sampler.reset()
                builder_started = time.perf_counter()
                pages = created = updated = blocked = 0
                builder_failures = 0
                error = ""
                if builder.required_file and not os.path.isfile(builder.required_file):
                    elapsed = time.perf_counter() - builder_started
                    results.append(
                        {
                            "name": builder.name,
                            "pages": 0,
                            "created": 0,
                            "updated": 0,
                            "blocked": 0,
                            "failures": 0,
                            "time": elapsed,
                            "error": "",
                            "not_run": "missing data file %s" % builder.required_file,
                        }
                    )
                    continue
                try:
                    parsed_args = self._namespace(args)
                    source = builder.parser_class(
                        base_path=base_path,
                        parsed_args=parsed_args,
                    )
                    if sampler:
                        print(
                            "INIT %s %.1f MB" % (builder.name, sampler.current),
                            flush=True,
                        )
                    if builder.chunk:
                        start = 0
                        chunk_number = 0
                        total_rows = len(source.rr[builder.table].table_data)
                        while start < total_rows:
                            parsed_args.start = start
                            parsed_args.end = min(start + builder.chunk, total_rows)
                            result = getattr(source, builder.method)(parsed_args)
                            builder_failures += self._render_result(
                                result, fail_fast=args.fail_fast
                            )
                            p, c, u, b = self._count_pages(result, titles)
                            pages += p
                            created += c
                            updated += u
                            blocked += b
                            del result
                            if builder_failures and args.fail_fast:
                                break
                            chunk_number += 1
                            if chunk_number % 8 == 0:
                                release_memory()
                            elif chunk_number % 4 == 0:
                                release_memory(level=0, trim=False)
                            start += builder.chunk
                    else:
                        result = getattr(source, builder.method)(parsed_args)
                        builder_failures += self._render_result(result, fail_fast=args.fail_fast)
                        pages, created, updated, blocked = self._count_pages(result, titles)
                        del result
                        release_memory()
                except Exception as exc:
                    builder_failures += 1
                    error = "%s: %s (data root: %s)" % (
                        type(exc).__name__,
                        exc,
                        base_path,
                    )
                    if getattr(args, "debug", False):
                        core.quiet = old_quiet
                        console(traceback.format_exc(), msg=Msg.error)
                        core.quiet = True
                # Release the parser, its data tables and the result before
                # the next builder starts. The item result alone can exceed
                # 4 GB on 0.5.5.10.
                try:
                    del source
                except UnboundLocalError:
                    pass
                try:
                    del result
                except UnboundLocalError:
                    pass
                release_memory()

                elapsed = time.perf_counter() - builder_started
                if os.environ.get("PYPOE_ALL_DEBUG"):
                    print("TIME %s %.1fs" % (builder.name, elapsed), flush=True)
                if sampler:
                    print(
                        "PEAK %s %.1f MB" % (builder.name, sampler.peak),
                        flush=True,
                    )
                if trace_memory:
                    current, peak = tracemalloc.get_traced_memory()
                    snapshot = tracemalloc.take_snapshot()
                    print(
                        "TRACE %s current=%.1f peak=%.1f MB"
                        % (builder.name, current / 1048576.0, peak / 1048576.0),
                        flush=True,
                    )
                    for stat in snapshot.statistics("lineno")[:10]:
                        print("TRACE %s" % stat, flush=True)
                failures += builder_failures
                results.append(
                    {
                        "name": builder.name,
                        "pages": pages,
                        "created": created,
                        "updated": updated,
                        "blocked": blocked,
                        "failures": builder_failures,
                        "time": elapsed,
                        "error": error,
                    }
                )
                if error:
                    core.quiet = old_quiet
                    console("Builder %s failed: %s" % (builder.name, error), msg=Msg.error)
                    core.quiet = True
                if builder_failures and args.fail_fast:
                    break
        finally:
            core.quiet = old_quiet
            if sampler:
                sampler.stop()
            if trace_memory:
                tracemalloc.stop()

        total_time = time.perf_counter() - started
        if resource is not None:
            peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024.0
        else:
            peak = 0.0
        self._print_summary(results, total_time, peak, titles is not None)
        return 1 if failures else 0

    @staticmethod
    def _print_summary(results, total_time, peak_mb, titles_supplied):
        console("PoE 2 builder summary")
        console(
            "%-22s %8s %7s %7s %8s %8s %9s"
            % ("Builder", "Pages", "New", "Update", "Blocked", "Failures", "Time")
        )
        console("-" * 79)
        total_pages = total_new = total_updated = total_blocked = total_failures = 0
        for row in results:
            new = str(row["created"]) if titles_supplied else "-"
            updated = str(row["updated"]) if titles_supplied else "-"
            console(
                "%-22s %8d %7s %7s %8d %8d %8.1fs"
                % (
                    row["name"],
                    row["pages"],
                    new,
                    updated,
                    row["blocked"],
                    row["failures"],
                    row["time"],
                )
            )
            total_pages += row["pages"]
            total_new += row["created"]
            total_updated += row["updated"]
            total_blocked += row["blocked"]
            total_failures += row["failures"]
        console("-" * 79)
        console(
            "%-22s %8d %7s %7s %8d %8d %8.1fs"
            % (
                "TOTAL",
                total_pages,
                total_new if titles_supplied else "-",
                total_updated if titles_supplied else "-",
                total_blocked,
                total_failures,
                total_time,
            )
        )
        if peak_mb:
            console("Peak memory: %.1f MB" % peak_mb)
        else:
            console("Peak memory: not available on this platform")
        for row in results:
            if row.get("not_run"):
                console("Not run: %s (%s)" % (row["name"], row["not_run"]), msg=Msg.warning)
        console(
            "Not run: skill gems (1,148 pages; Skill: namespace has no pages on poe2wiki).",
            msg=Msg.warning,
        )
        if not titles_supplied:
            console(
                "Created and updated are '-' because no --wiki-titles snapshot was supplied.",
                msg=Msg.warning,
            )
