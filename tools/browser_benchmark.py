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
import sys
import tempfile
from collections import defaultdict
from collections.abc import Awaitable, Callable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from time import perf_counter as clock
from typing import IO, ParamSpec, TypedDict, TypeVar, Unpack
from unittest.mock import patch

import msgspec
from textual.pilot import Pilot
from textual_image.widget import Image

from PyPoE.cli.arguments import register_argument
from PyPoE.wiki.poe2.gems.cache import fingerprint as gem_cache_fingerprint
from PyPoE.support.names import search_ranks
from PyPoE.tui import preview_cache
from PyPoE.tui.browser import Browser
from PyPoE.tui.session import Session
from PyPoE.tui.shell import Shell
from PyPoE.wiki.poe2.article import article_fields

P = ParamSpec("P")
T = TypeVar("T")


class SpawnKwargs(TypedDict, total=False):
    env: Mapping[str, str] | None
    cwd: str | os.PathLike[str] | None
    stdin: int | IO[bytes] | None
    stdout: int | IO[bytes] | None
    stderr: int | IO[bytes] | None
    limit: int
    pass_fds: Sequence[int]


@dataclass(frozen=True, slots=True)
class SampleOptions:
    root: Path
    build: str
    published: bool
    profile: Path | None
    kind: str
    warm: int


class Recorder:
    options: SampleOptions
    data: defaultdict[str, list[float]]
    counts: defaultdict[str, float]
    children: list[asyncio.subprocess.Process]
    spawn: Callable[..., Awaitable[asyncio.subprocess.Process]]

    def __init__(self, options: SampleOptions) -> None:
        self.options = options
        self.data = defaultdict(list)
        self.counts = defaultdict(
            float, dict.fromkeys(("memory hits", "disk hits", "discarded", "process starts"), 0.0)
        )
        self.children = []
        self.spawn = asyncio.create_subprocess_exec

    def elapsed(self, label: str, start: float) -> None:
        self.data[label].append(round(1000 * (clock() - start), 2))

    def timed(self, func: Callable[P, T], label: str) -> Callable[P, T]:
        def measure(*a: P.args, **kw: P.kwargs) -> T:
            start = clock()
            result = func(*a, **kw)
            self.elapsed(label, start)
            if label == "disk lookup" and result:
                self.counts["disk hits"] += 1
            return result

        return measure

    async def launch(self, *cmd: str, **kw: Unpack[SpawnKwargs]) -> asyncio.subprocess.Process:
        return await _recorder_spawn(self, cmd, kw)

    async def monitor(self) -> None:
        while True:
            self.children[:] = [p for p in self.children if p.returncode is None]
            resident = rss(os.getpid()) + sum(rss(p.pid) for p in self.children)
            self.counts["peak KiB"] = max(self.counts["peak KiB"], resident)
            start = clock()
            await asyncio.sleep(0.025)
            self.counts["max loop stall ms"] = max(
                self.counts["max loop stall ms"], round(1000 * (clock() - start) - 25, 2)
            )

    async def painted(
        self, view: Browser, condition: Callable[[], bool], label: str, start: float
    ) -> None:
        async with asyncio.timeout(60):
            while not condition():
                if view.status.has_class("error"):
                    raise RuntimeError(str(view.status.content))
                await asyncio.sleep(0.001)
            refreshed = asyncio.Event()
            assert view.call_after_refresh(refreshed.set) is not None
            assert await refreshed.wait()
        self.elapsed(label, start)

    async def select(self, view: Browser, index: int, label: str) -> None:
        start = clock()
        entry = view.filtered[index]
        view.matches.highlighted = index
        view.select_preview()
        await self.painted(view, lambda: view.ready and view.current == entry, label, start)


async def _recorder_spawn(
    recorder: Recorder, cmd: tuple[str, ...], kw: SpawnKwargs
) -> asyncio.subprocess.Process:
    recorder.counts["process starts"] += 1
    if recorder.options.profile and "-m" in cmd:
        index = cmd.index("-m")
        path = recorder.options.profile.resolve() / (
            f"{os.getpid()}-{recorder.counts['process starts']}.prof"
        )
        cmd = (*cmd[:index], "-m", "cProfile", "-o", str(path), *cmd[index:])
    start = clock()
    child = await recorder.spawn(*cmd, **kw)
    recorder.children.append(child)
    recorder.elapsed("spawn", start)
    return child


def rss(pid: int) -> int:
    """Resident KiB of a single Linux process.

    Returns:
        Resident memory in KiB, or zero when the process is gone.
    """
    root = Path("/proc") / str(pid)
    try:
        pages = int((root / "statm").read_text().split()[1])
        return pages * os.sysconf("SC_PAGE_SIZE") // 1024
    except (OSError, IndexError):
        return 0


async def _wait_browser(app: Shell) -> Browser:
    while True:
        screen = app.screen
        if isinstance(screen, Browser) and screen.is_mounted:
            return screen
        await asyncio.sleep(0.001)


async def _measure_entries(view: Browser, recorder: Recorder, start: float, warm: int) -> None:
    if view.failures:
        raise RuntimeError(str(view.failures))
    entries = view.filtered.copy()
    if not entries:
        return
    for kind in dict.fromkeys(k for k, _ in entries):
        indices = [
            i
            for i, (k, n) in enumerate(entries)
            if k == kind and (kind != "table" or n == "ItemClasses.dat")
        ]
        if not indices:
            continue
        await recorder.select(view, indices[0], kind + " first")
        if kind == entries[0][0]:
            recorder.elapsed(kind + " since open", start)
        if kind == "table":
            continue
        for i in indices[1 : warm + 1]:
            await recorder.select(view, i, kind + " distinct")
        await recorder.select(view, indices[0], kind + " revisit")
        for i in indices[1:6]:
            view.matches.highlighted = i
            view.select_preview()
            await asyncio.sleep(0.005)
        await recorder.select(view, indices[0], kind + " backtrack")


def _matching_names(view: Browser, raw: str, aliases: Mapping[str, str]) -> list[tuple[str, str]]:
    if not raw.strip():
        return view.entries.copy()
    if raw.startswith("Metadata/") and view.kind in {"gem", "item"}:
        return [(view.kind, raw)]
    groups: dict[str, list[str]] = {}
    for kind, name in view.entries:
        groups.setdefault(kind, []).append(name)
    ranks = {
        kind: search_ranks(
            names,
            raw,
            table=kind == "table",
            aliases=aliases if kind == "unique" else None,
        )
        for kind, names in groups.items()
    }
    found: list[tuple[str, str]] = []
    seen: set[tuple[str, str]] = set()
    for entry in view.entries:
        kind, name = entry
        if name in ranks[kind] and entry not in seen:
            found.append(entry)
            if kind == "unique":
                seen.add(entry)
    found.sort(key=lambda entry: ranks[entry[0]][entry[1]])
    return found


async def _measure_queries(view: Browser, recorder: Recorder, aliases: Mapping[str, str]) -> None:
    for query in ("a", "an", "a-n", "", *list(aliases)[:1]):
        expected = _matching_names(view, query, aliases)
        before = clock()
        view.search.value = query
        await recorder.painted(
            view,
            lambda rows=expected: view.filtered == rows,
            "search",
            before,
        )


async def _measure_metadata(
    pilot: Pilot[None], view: Browser, recorder: Recorder, kind: str
) -> None:
    view.search.value = ""
    await pilot.pause()
    await recorder.select(view, 0, "restore")
    key = article_fields(view.draft).get("metadata_id")
    if key:
        before = clock()
        view.search.value = key
        await recorder.painted(
            view,
            lambda: view.current == (kind, key) and view.ready,
            "metadata",
            before,
        )


async def sample(options: SampleOptions) -> defaultdict[str, list[float]]:
    recorder = Recorder(options)
    session = Session(offline=not options.published)
    session.select(str(options.root), options.build)
    app = Shell(session=session)
    if options.published:
        app.image_widget = Image
    with (
        patch.object(asyncio, "create_subprocess_exec", recorder.launch),
        patch(
            "PyPoE.tui.gem_reader.fingerprint",
            recorder.timed(gem_cache_fingerprint, "fingerprint"),
        ),
        patch.object(preview_cache, "get", recorder.timed(preview_cache.get, "disk lookup")),
        patch.object(preview_cache, "put", recorder.timed(preview_cache.put, "disk write")),
        patch.object(Browser, "filter_names", recorder.timed(Browser.filter_names, "bind")),
    ):
        async with app.run_test(size=(110, 35)) as pilot:
            await pilot.pause()
            watcher = asyncio.create_task(recorder.monitor())
            start = clock()
            app.navigate(options.kind)
            view = await _wait_browser(app)
            await recorder.painted(view, lambda: bool(view.filtered), "first group", start)
            if view.loaded:
                recorder.elapsed("names", start)
            else:
                await recorder.painted(view, lambda: view.loaded, "names", start)
            await _measure_entries(view, recorder, start, options.warm)
            await _measure_queries(view, recorder, session.aliases)
            if options.kind in {"item", "gem"}:
                await _measure_metadata(pilot, view, recorder, options.kind)
            assert watcher.cancel() is not None
            assert await asyncio.gather(watcher, return_exceptions=True) is not None
    recorder.data.update({k: [v] for k, v in recorder.counts.items()})
    return recorder.data


async def _run_benchmark_child(
    raw_args: tuple[str, ...], env: dict[str, str]
) -> dict[str, list[float]]:
    process = await asyncio.create_subprocess_exec(
        sys.executable,
        "-m",
        "tools.browser_benchmark",
        *raw_args,
        "--child",
        env=env,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
    )
    stdout, stderr = await process.communicate()
    if process.returncode:
        raise RuntimeError(stderr.decode("utf-8", "replace"))
    return msgspec.json.decode(stdout, type=dict[str, list[float]])


def _parse_options(args: argparse.Namespace) -> SampleOptions:
    root = getattr(args, "root", None)
    build = getattr(args, "build", None)
    published = getattr(args, "published", False)
    profile = getattr(args, "profile", None)
    kind = getattr(args, "kind", "all")
    warm = getattr(args, "warm", 2)
    if not isinstance(root, str) or not isinstance(build, str):
        msg = "ROOT and BUILD are required"
        raise TypeError(msg)
    if not isinstance(published, bool) or not isinstance(kind, str):
        msg = "Invalid published or kind option"
        raise TypeError(msg)
    if not isinstance(warm, int) or isinstance(warm, bool):
        msg = "Invalid warm option"
        raise TypeError(msg)
    if profile is not None and not isinstance(profile, Path):
        msg = "Invalid profile option"
        raise TypeError(msg)
    return SampleOptions(Path(root), build, published, profile, kind, warm)


async def _main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    assert parser.add_argument("root") is not None
    assert parser.add_argument("build") is not None
    assert (
        parser.add_argument(
            "--kind", choices=("all", "gem", "item", "table", "unique"), default="all"
        )
        is not None
    )
    register_argument(parser, "--published", action="store_true")
    register_argument(parser, "--profile", type=Path)
    assert parser.add_argument("--runs", type=int, default=1) is not None
    assert parser.add_argument("--warm", type=int, default=2) is not None
    assert parser.add_argument("--child", action="store_true", help=argparse.SUPPRESS) is not None
    args = parser.parse_args()
    options = _parse_options(args)
    raw_args = tuple(sys.argv[1:])
    if getattr(args, "child", False):
        print(json.dumps(await sample(options)))
        return
    if options.profile:
        options.profile.mkdir(parents=True, exist_ok=True)
    runs = getattr(args, "runs", 1)
    if not isinstance(runs, int) or isinstance(runs, bool):
        msg = "Invalid runs option"
        raise TypeError(msg)
    values: defaultdict[str, list[float]] = defaultdict(list)
    for _ in range(runs):
        with tempfile.TemporaryDirectory() as cache:
            for phase in ("cold", "reopen"):
                output = await _run_benchmark_child(
                    raw_args, {**os.environ, "XDG_CACHE_HOME": cache}
                )
                for key, samples in output.items():
                    values[phase + " " + key].extend(samples)
    print(
        "Local paint latency (ms unless labelled),",
        "card cache enabled" if options.published else "offline",
    )
    for key, samples in values.items():
        samples.sort()
        n = len(samples)
        print(
            f"{key:32} n={n:5} p50={samples[(n - 1) // 2]:8} p95={samples[math.ceil(n * 0.95) - 1]:8}"
        )


def main() -> None:
    asyncio.run(_main())


if __name__ == "__main__":
    main()
