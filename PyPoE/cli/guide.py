"""A local first draft for editors who don't know the command names."""

import argparse
import os
import shlex
import subprocess
import sys
from collections.abc import Callable
from pathlib import Path

from PyPoE.cli.arguments import page_filename
from PyPoE.cli.commands.data import name_search
from PyPoE.cli.frontend import main_cli
from PyPoE.game.source.builds import DEFAULT_BUILD, DEFAULT_CACHE_POE2
from PyPoE.game.source.discovery import resolve_data_root

_CHOICES = {
    "1": ("uniques", "Unique item", "Widowhail", ["unique", "export"]),
    "2": ("items", "Base item", "Crude Bow", ["item", "export"]),
    "3": ("gems", "Gem", "Ice Nova", ["gem", "export"]),
}


def _show(text: str) -> None:
    print(text, file=sys.stderr, flush=True)


def _ask(prompt: str, default: str = "") -> str:
    print(prompt + " ", end="", file=sys.stderr, flush=True)
    line = sys.stdin.readline()
    if not line or line.strip().casefold() in {"q", "quit"}:
        raise EOFError
    return line.strip() or default


def _pick(search: Callable[[str], list[str]], example: str) -> str:
    query = _ask(f"Name or part of a name [{example}]", example)
    while True:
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
        for offset in range(0, len(matches), 8):
            group = matches[offset : offset + 8]
            for i, name in enumerate(group, 1):
                _show(f"  {i}  {name}")
            more = offset + len(group) < len(matches)
            answer = _ask(
                "Pick a number or type a new search." + (" Enter for more." if more else "")
            )
            if not answer and more:
                continue
            if answer in {str(i) for i in range(1, len(group) + 1)}:
                return group[int(answer) - 1]
            query = answer or query
            break


def _destination(name: str) -> Path | None:
    stem = page_filename(name, "draft")
    target = Path(f"{stem}.wiki")
    number = 1
    while target.exists() or target.is_symlink():
        number += 1
        target = Path(f"{stem} ({number}).wiki")
    _show(f"\nSelected {name}\nSave in {Path.cwd()}")
    while True:
        answer = _ask(f"File name, full path or - to print [{target}]", str(target))
        if answer == "-":
            return None
        path = Path(answer.strip('"')).expanduser()
        if path.is_dir():
            path /= target
        if not path.exists() and not path.is_symlink():
            return path.absolute()
        _show(f"{path} already exists. Choose a new name to keep your old draft.")


def _local_data(args: argparse.Namespace, *, needs_build: bool) -> bool:
    from PyPoE.game.source.manifest import download_needed, poe2_build
    from PyPoE.support.settings import config

    config.load(args.config)
    patch = args.patch or DEFAULT_BUILD
    cache = (DEFAULT_CACHE_POE2 / patch.value).absolute()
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
        root == cache
        and not args.data_dir
        and not (root / "Data/Balance").is_dir()
        and download_needed(cache)
    ):
        if args.offline:
            _show(f"No complete local build {patch.value}. Downloads are disabled by --offline.")
            return False
        _show(f"This draft needs PoE 2 game data. Build {patch.value} will go in {cache}.")
        prompt = (
            "Resume downloading the missing game files? [y/N]"
            if (cache / "Bundles2").is_dir()
            else "Download game data now (about 710 MiB)? [y/N]"
        )
        if _ask(prompt).casefold() not in {"y", "yes"}:
            return False
        from PyPoE.game.source import fetch

        # A standalone download prints its result. In the guide stdout belongs
        # exclusively to the requested draft, even if the user later cancels.
        request = fetch.FetchRequest(
            fetch.FetchGame.POE2, patch, cache.parent, None, fetch.FetchMode.REUSE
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


def start(args: argparse.Namespace) -> int:
    _show("PoE 2 wiki drafts\nCreate a local infobox. Nothing is published. Type q to quit.\n")
    for number, (kind, label, example, _) in _CHOICES.items():
        source = "included" if kind == "uniques" else "game data"
        _show(f"  {number}  {label:<12} {example} ({source})")
    try:
        options = []
        while True:
            choice = _ask("\nChoose 1, 2 or 3 [1]", "1")
            if choice not in _CHOICES:
                continue
            kind, label, example, command = _CHOICES[choice]
            if kind == "uniques":
                break
            if not _local_data(args, needs_build=kind == "gems"):
                _show("Download skipped. Choose 1 to try an included item offline.")
                continue
            if args.patch:
                options = ["--patch", args.patch.value]
            if args.data_dir:
                options.extend(["--data-dir", args.data_dir])
            if args.config:
                options.extend(["--config", str(args.config)])
            break
        name = _pick(name_search(kind, args, label.lower()), example)
        path = _destination(name)
    except EOFError:
        _show("Cancelled. No draft saved.")
        return 0

    output = ["-o", str(path)] if path else []
    flags = ["--debug"] if args.debug else ["--quiet"]
    status = main_cli([*command, *options, *flags, *output, "--", name])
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
