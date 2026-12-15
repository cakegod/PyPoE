"""Run with python -m tools.browser_benchmark ROOT BUILD [--runs 30 --warm 100].

Each pair uses a private, initially empty cache and two fresh interpreters.
--published includes card cache lookups. --profile DIR writes cProfile
files for reader/CLI children (inspect with pstats, not for latency numbers).
"""

import argparse
import asyncio
import json
import math
import os
import subprocess
import sys
import tempfile
from collections import defaultdict
from pathlib import Path
from time import perf_counter as clock
from unittest.mock import patch

from PyPoE.tui import gem_reader, preview_cache
from PyPoE.tui.browser import Browser
from PyPoE.tui.session import Session
from PyPoE.tui.shell import Shell


def rss(pid):
    """Resident KiB of a single Linux process."""
    root = Path("/proc") / str(pid)
    try:
        pages = int((root / "statm").read_text().split()[1])
        return pages * os.sysconf("SC_PAGE_SIZE") // 1024
    except (OSError, IndexError):
        return 0


async def sample(args):
    session = Session(offline=not args.published)
    session.select(args.root, args.build)
    app = Shell(session=session)
    if args.published:
        from textual_image.widget import Image

        app.image_widget = Image
    data = defaultdict(list)
    counts: defaultdict[str, float] = defaultdict(
        int, dict.fromkeys(("memory hits", "disk hits", "discarded", "process starts"), 0)
    )
    children = []
    spawn = asyncio.create_subprocess_exec

    def elapsed(label, start):
        data[label].append(round(1000 * (clock() - start), 2))

    def timed(func, label):
        def measure(*a, **kw):
            start = clock()
            result = func(*a, **kw)
            elapsed(label, start)
            if label == "disk lookup" and result:
                counts["disk hits"] += 1
            return result

        return measure

    async def launch(*cmd, **kw):
        counts["process starts"] += 1
        if args.profile and "-m" in cmd:
            index = cmd.index("-m")
            path = args.profile.resolve() / f"{os.getpid()}-{counts['process starts']}.prof"
            cmd = (*cmd[:index], "-m", "cProfile", "-o", str(path), *cmd[index:])
        start = clock()
        child = await spawn(*cmd, **kw)
        children.append(child)
        elapsed("spawn", start)
        return child

    async def monitor():
        while True:
            children[:] = [p for p in children if p.returncode is None]
            resident = rss(os.getpid()) + sum(rss(p.pid) for p in children)
            counts["peak KiB"] = max(counts["peak KiB"], resident)
            start = clock()
            await asyncio.sleep(0.025)
            counts["max loop stall ms"] = max(
                counts["max loop stall ms"], round(1000 * (clock() - start) - 25, 2)
            )

    async def painted(view, condition, label, start):
        async with asyncio.timeout(60):
            while not condition():
                if view.status.has_class("error"):
                    raise RuntimeError(str(view.status.content))
                await asyncio.sleep(0.001)
            refreshed = asyncio.Event()
            view.call_after_refresh(refreshed.set)
            await refreshed.wait()
        elapsed(label, start)

    async def select(view, index, label):
        start = clock()
        entry = view.filtered[index]
        view.matches.highlighted = index
        view.select_preview()
        await painted(view, lambda: view.ready and view.current == entry, label, start)

    with (
        patch.object(asyncio, "create_subprocess_exec", launch),
        patch.object(gem_reader, "fingerprint", timed(gem_reader.fingerprint, "fingerprint")),
        patch.object(preview_cache, "get", timed(preview_cache.get, "disk lookup")),
        patch.object(preview_cache, "put", timed(preview_cache.put, "disk write")),
        patch.object(Browser, "filter_names", timed(Browser.filter_names, "bind")),
    ):
        async with app.run_test(size=(110, 35)) as pilot:
            await pilot.pause()
            watcher = asyncio.create_task(monitor())
            start = clock()
            app.navigate(args.kind)
            while not isinstance(app.screen, Browser) or not app.screen.is_mounted:
                await asyncio.sleep(0.001)
            view = app.screen
            await painted(view, lambda: bool(view.filtered), "first group", start)
            if view.loaded:
                elapsed("names", start)
            else:
                await painted(view, lambda: view.loaded, "names", start)
            if view.failures:
                raise RuntimeError(view.failures)
            entries = view.filtered.copy()
            for kind in dict.fromkeys(k for k, _ in entries):
                indices = [
                    i
                    for i, (k, n) in enumerate(entries)
                    if k == kind and (kind != "table" or n == "ItemClasses.dat")
                ]
                await select(view, indices[0], kind + " first")
                if kind == entries[0][0]:
                    elapsed(kind + " since open", start)
                if kind != "table":
                    for i in indices[1 : args.warm + 1]:
                        await select(view, i, kind + " distinct")
                    await select(view, indices[0], kind + " revisit")
                    for i in indices[1:6]:
                        view.matches.highlighted = i
                        view.select_preview()
                        await asyncio.sleep(0.005)
                    await select(view, indices[0], kind + " backtrack")
            for query in ("a", "an", "a-n", "", *list(session.aliases)[:1]):
                expected = view._matching_names(query, query.casefold())
                before = clock()
                view.search.value = query
                await painted(
                    view,
                    lambda rows=expected: view.filtered == rows,
                    "search",
                    before,
                )
            if args.kind in ("item", "gem"):
                view.search.value = ""
                await pilot.pause()
                await select(view, 0, "restore")
                from PyPoE.wiki.poe2.article import article_fields

                if key := article_fields(view.draft).get("metadata_id"):
                    before = clock()
                    view.search.value = key
                    await painted(
                        view,
                        lambda: view.current == (args.kind, key) and view.ready,
                        "metadata",
                        before,
                    )
            watcher.cancel()
            await asyncio.gather(watcher, return_exceptions=True)
            counts.update(getattr(app.gems, "counts", {}))
    data.update({k: [v] for k, v in counts.items()})
    return data


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root")
    parser.add_argument("build")
    parser.add_argument("--kind", choices=("all", "gem", "item", "table", "unique"), default="all")
    parser.add_argument("--published", action="store_true")
    parser.add_argument("--profile", type=Path)
    parser.add_argument("--runs", type=int, default=1)
    parser.add_argument("--warm", type=int, default=2)
    parser.add_argument("--child", action="store_true", help=argparse.SUPPRESS)
    args = parser.parse_args()
    if args.child:
        print(json.dumps(asyncio.run(sample(args))))
        return
    if args.profile:
        args.profile.mkdir(parents=True, exist_ok=True)
    values = defaultdict(list)
    for _ in range(args.runs):
        with tempfile.TemporaryDirectory() as cache:
            for phase in ("cold", "reopen"):
                output = subprocess.check_output(  # noqa: S603
                    [sys.executable, "-m", "tools.browser_benchmark", *sys.argv[1:], "--child"],
                    env={**os.environ, "XDG_CACHE_HOME": cache},
                )
                for key, samples in json.loads(output).items():
                    values[phase + " " + key].extend(samples)
    print(
        "Local paint latency (ms unless labelled),",
        "card cache enabled" if args.published else "offline",
    )
    for key, samples in values.items():
        samples.sort()
        n = len(samples)
        print(
            f"{key:32} n={n:5} p50={samples[(n - 1) // 2]:8} p95={samples[math.ceil(n * 0.95) - 1]:8}"
        )


if __name__ == "__main__":
    main()
