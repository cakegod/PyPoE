"""A local first draft for editors who don't know the command names."""

import argparse
import os
import shlex
import subprocess
import sys
from collections.abc import Callable
from copy import copy
from pathlib import Path
from typing import Protocol, cast

from PyPoE import DIR
from PyPoE.cli.arguments import single_value, suggested_file
from PyPoE.cli.commands.data import SearchArgs, name_search
from PyPoE.export.resources import DRAFT_EXAMPLES, NAMES
from PyPoE.game.formats.identity import Language
from PyPoE.game.source.builds import DEFAULT_BUILD, PatchVersion
from PyPoE.game.source.discovery import resolve_data_root
from PyPoE.support.paths import DEFAULT_CACHE_POE2
from PyPoE.wiki.contract import local_path


def _show(text: str) -> None:
    print(text, file=sys.stderr, flush=True)


class _BackError(Exception):
    """Return one step without abandoning the guide."""


def _ask(prompt: str, default: str = "") -> str:
    print(prompt + " ", end="", file=sys.stderr, flush=True)
    line = sys.stdin.readline()
    if not line or line.strip().casefold() in {"q", "quit"}:
        raise EOFError
    if line.strip().casefold() == "back":
        raise _BackError
    return line.strip() or default


def _browse_matches(matches: list[str]) -> tuple[str | None, str]:
    offset = 0
    while True:
        group = matches[offset : offset + 8]
        more = offset + len(group) < len(matches)
        if more or offset:
            _show(f"Matches {offset + 1}-{offset + len(group)} of {len(matches)}")
        for i, name in enumerate(group, 1):
            _show(f"  {i}  {name}")
        try:
            answer = _ask(
                "Pick a number or type a new search." + (" Enter for more." if more else "")
            )
        except _BackError:
            if offset:
                offset -= 8
                continue
            return None, ""
        if not answer and more:
            offset += 8
            continue
        if answer in {str(i) for i in range(1, len(group) + 1)}:
            return group[int(answer) - 1], ""
        if not answer or answer.isdecimal():
            _show(f"Choose 1 to {len(group)}, type a new search or enter back.")
            continue
        return None, answer


def _pick(search: Callable[[str], list[str]], example: str, query: str = "") -> str:
    while True:
        if not query:
            query = _ask(f"Name or part of a name [{example}]", example)
        try:
            matches = search(query)
        except ValueError as exc:
            _show(str(exc))
            query = _ask("Search again")
            continue
        exact = [name for name in matches if name.casefold() == query.casefold()]
        if len(exact) == 1:
            return exact[0]
        if len(matches) == 1:
            return matches[0]
        selected, query = _browse_matches(matches)
        if selected is not None:
            return selected


def _destination_path(name: str, answer: str) -> Path | None:
    path = local_path(answer, "file or folder")
    if path.is_dir():
        return suggested_file(name, ".wiki", path)
    if path.exists() or path.is_symlink():
        _show(f"{path} already exists. Choose a new name to keep your old draft.")
    elif any(parent.exists() and not parent.is_dir() for parent in path.parents):
        _show("A parent is not a folder. Choose a different path.")
    else:
        return path
    return None


def _destination(name: str) -> Path | None:
    target = suggested_file(name, ".wiki")
    _show(f"\nSelected {name}\nSave in {Path.cwd()}")
    while True:
        answer = single_value(
            _ask(f"File name, folder, full path or - to print [{target}]", str(target))
        )
        if answer == "-":
            return None
        try:
            path = _destination_path(name, answer)
        except (ValueError, RuntimeError, OSError) as exc:
            _show(str(exc))
            continue
        if path is not None:
            return path


class _GuideArgs(Protocol):
    config: Path | None
    data_dir: str | None
    language: Language | None
    offline: bool
    patch: PatchVersion | None
    resource: str | None
    query: str | None
    debug: bool


def _local_data(args: _GuideArgs, *, needs_build: bool) -> bool:
    from PyPoE.game.source.manifest import download_needed, poe2_build
    from PyPoE.support.settings import config

    config.load(args.config)
    patch = args.patch or DEFAULT_BUILD
    cache = (DEFAULT_CACHE_POE2 / patch.value).absolute()
    caches = tuple(
        (base / DEFAULT_CACHE_POE2 / patch.value).absolute()
        for base in dict.fromkeys((Path.cwd(), Path(DIR).parent))
    )
    try:
        root = resolve_data_root(poe2=True, data_dir=args.data_dir, patch=args.patch)
    except FileNotFoundError:
        if args.data_dir or (
            args.patch is None
            and (os.environ.get("PYPOE2_DATA_DIR") or config.get("poe2_data_dir"))
        ):
            raise
        root = cache
    if (
        not args.data_dir
        and any(root == candidate or root.resolve() == candidate.resolve() for candidate in caches)
        and not (root / "Data/Balance").is_dir()
        and download_needed(root)
    ):
        if args.offline:
            _show(f"No complete local build {patch.value}. Downloads are disabled by --offline.")
            return False
        _show(f"This draft needs PoE 2 game data. Build {patch.value} will go in {root}.")
        prompt = (
            "Resume downloading the missing game files? [y/N]"
            if (root / "Bundles2").is_dir()
            else "Download game data now (about 710 MiB)? [y/N]"
        )
        if _ask(prompt).casefold() not in {"y", "yes"}:
            return False
        from PyPoE.game.source import fetch

        # A standalone download prints its result. In the guide stdout belongs
        # exclusively to the requested draft, even if the user later cancels.
        request = fetch.FetchRequest(
            fetch.FetchGame.POE2, patch, root.parent, None, fetch.FetchMode.REUSE
        )
        if fetch.fetch(request, report=_show):
            raise RuntimeError("The download stopped. Run pypoe start again to retry.") from None
    args.patch = poe2_build(root, args.patch)
    if args.patch is None:
        if needs_build:
            raise ValueError(
                f"Unknown PoE 2 build in {root}. Specify --patch BUILD for these files."
            )
        args.data_dir = str(root)
        _show("Reading local PoE 2 files with the base layout…")
    else:
        cached = (DEFAULT_CACHE_POE2 / args.patch.value).absolute()
        args.data_dir = None if root == cached else str(root)
        _show(f"Reading PoE 2 build {args.patch.value}…")
    return True


def _choose_resource() -> str:
    resources = {str(i): key for i, key in enumerate(DRAFT_EXAMPLES, 1)}
    for number, resource in resources.items():
        label, example = NAMES[resource], DRAFT_EXAMPLES[resource]
        source = "included" if resource == "unique" else "game data"
        _show(f"  {number}  {label:<12} {example} ({source})")
    while True:
        choice = _ask(f"\nChoose 1-{len(resources)} [1]", "1").casefold()
        if choice in resources:
            return resources[choice]
        if choice in DRAFT_EXAMPLES:
            return choice
        _show(f"Enter a number from 1 to {len(resources)}, or q to quit.")


def _draft_options(args: _GuideArgs, resource: str) -> list[str]:
    if resource == "unique":
        return []
    if not _local_data(args, needs_build=resource == "gem"):
        _show("Download skipped. Choose 1 to try an included item offline.")
        raise _BackError
    options: list[str] = []
    if args.patch:
        options = ["--patch", args.patch.value]
    if args.data_dir:
        options.extend(["--data-dir", args.data_dir])
    if args.config:
        options.extend(["--config", str(args.config)])
    return options


def _draft(args: _GuideArgs, resource: str, query: str, execute: Callable[[list[str]], int]) -> int:
    example = DRAFT_EXAMPLES[resource]
    options = _draft_options(args, resource)
    search = name_search(resource, cast("SearchArgs", cast("object", args)))
    while True:
        name = _pick(search, example, query)
        try:
            path = _destination(name)
            break
        except _BackError:
            query = ""

    command = [resource, "export"]
    output = ["-o", str(path)] if path else []
    flags = ["--debug"] if args.debug else ["--quiet"]
    status = execute([*command, *options, *flags, *output, "--", name])
    if not status:
        if path:
            _show(
                f"Saved {path}\nOpen it in a text editor. Copy the text into the wiki editor and choose Show preview."
            )
        shortcut = ["pypoe", *command, *options, *(["--"] if name.startswith("-") else []), name]
        if os.environ.get("UV_RUN_RECURSION_DEPTH"):
            shortcut = ["uv", "run", "--locked", "--no-dev", *shortcut]
        _show(
            "Print this draft again with "
            + (subprocess.list2cmdline(shortcut) if os.name == "nt" else shlex.join(shortcut))
        )
    return status


def start(args: argparse.Namespace, execute: Callable[[list[str]], int]) -> int:
    _show(
        "PoE 2 wiki drafts\nCreate a local infobox. Nothing is published.\nType back to go back or q to quit.\n"
    )
    typed = cast("_GuideArgs", cast("object", args))
    resource, query = typed.resource, typed.query or ""
    while True:
        try:
            # Resolving a build pins this export, not future menu choices.
            return _draft(copy(typed), resource or _choose_resource(), query, execute)
        except _BackError:
            resource, query = None, ""
        except EOFError:
            _show("Cancelled. No draft saved.")
            return 0
