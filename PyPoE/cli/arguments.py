"""Shared command-line conventions for PyPoE.

Supported Python range: CPython 3.11-3.15 (the CI matrix). argparse has no
public hooks for the custom usage grouping, duplicate-option detection,
negative-number lookahead, hidden-flag checks or completion metadata used
below, so CommandParser checks the required private hooks when it is created.
A different argparse implementation fails there with a clear RuntimeError.
"""

from __future__ import annotations

import argparse
import codecs
import re
import sys
import textwrap
from collections.abc import Callable, Generator, Iterable, Mapping, Sequence
from contextlib import contextmanager
from contextvars import ContextVar
from difflib import get_close_matches
from pathlib import Path
from typing import NoReturn, Protocol, TextIO, TypedDict, Unpack, overload

from PyPoE.support.atomic import atomic_output
from PyPoE.support.atomic import new_directory as new_directory
from PyPoE.support.atomic import require_new as require_new
from PyPoE.support.diagnostics import console

# Argparse parses subcommands in separate namespaces. Track explicit options
# across those nested parses, never across independent calls or tasks.
_seen_options: ContextVar[set[str] | None] = ContextVar("seen_options", default=None)


# argparse's default negative-number pattern, kept locally instead of reading
# the private parser attribute during option validation.
_NEGATIVE_NUMBER = re.compile(r"^-\d+$|^-\d*\.\d+$")


class UsageError(ValueError):
    """The operands or options conflict, before any work can begin."""


class ArgumentOptions(TypedDict, total=False):
    action: str | type[argparse.Action]
    nargs: int | str | None
    choices: Iterable[object]
    required: bool
    dest: str
    default: object
    const: object


class CommandGroup(Protocol):
    """Typed view of the argparse subcommand container."""

    @property
    def choices(self) -> Mapping[str, CommandParser]: ...

    def add_parser(
        self,
        name: str,
        *,
        usage: str | None = ...,
        description: str | None = ...,
        epilog: str | None = ...,
        help: str | None = ...,
        configure: Callable[[CommandParser], None] | None = ...,
    ) -> CommandParser: ...
    def _get_subactions(self) -> list[argparse.Action]: ...


class ParserTarget(Protocol):
    """Public surface shared by argparse parsers, argument groups and scopes."""

    def add_argument(
        self,
        *name_or_flags: str,
        action: str | type[argparse.Action] = ...,
        nargs: int | str | None = None,
        const: object = ...,
        default: object = ...,
        type: Callable[[str], object] | str = ...,
        choices: Iterable[object] | None = ...,
        required: bool = ...,
        help: str | None = ...,
        metavar: str | tuple[str, ...] | None = ...,
        dest: str | None = ...,
        version: str = ...,
        **kwargs: object,
    ) -> argparse.Action: ...
    @overload
    def add_argument_group(
        self,
        title: str | None = None,
        description: str | None = None,
        *,
        argument_default: object = ...,
        conflict_handler: str = ...,
    ) -> ParserTarget: ...
    @overload
    def add_argument_group(
        self,
        title: str | None = None,
        description: str | None = None,
        *,
        prefix_chars: str,
        argument_default: object = ...,
        conflict_handler: str = ...,
    ) -> ParserTarget: ...
    def add_mutually_exclusive_group(self, *, required: bool = False) -> ParserTarget: ...
    def set_defaults(self, **kwargs: object) -> None: ...


def _require_argparse_hooks(parser: argparse.ArgumentParser) -> None:
    """Fail clearly when a different argparse lacks hooks used by this module."""
    missing = [
        f"ArgumentParser.{name}"
        for name in (
            "_actions",
            "_action_groups",
            "_option_string_actions",
            "_optionals",
            "_positionals",
            "_defaults",
        )
        if not hasattr(parser, name)
    ]
    for name, attributes in (
        ("_ActionsContainer", ()),
        ("_SubParsersAction", ("_get_subactions",)),
        ("_AppendAction", ()),
        ("ArgumentParser", ("_get_values",)),
    ):
        cls = getattr(argparse, name, None)
        if cls is None:
            missing.append(f"argparse.{name}")
        else:
            missing.extend(
                f"argparse.{name}.{attribute}"
                for attribute in attributes
                if not hasattr(cls, attribute)
            )
    formatter = argparse.HelpFormatter(prog="pypoe")
    missing.extend(
        f"HelpFormatter.{name}"
        for name in ("_prog", "_format_args")
        if not hasattr(formatter, name)
    )
    groups = getattr(parser, "_action_groups", ())
    if groups and not hasattr(groups[0], "_group_actions"):
        missing.append("argparse._ArgumentGroup._group_actions")
    if missing:
        raise RuntimeError(
            "Unsupported argparse implementation for PyPoE CLI "
            "(supported: CPython 3.11-3.15): missing " + ", ".join(missing)
        )


def add_flag(parser: ParserTarget, name: str, help_text: str) -> None:
    _ = parser.add_argument(name, action="store_true", help=help_text)


def add_text(
    parser: ParserTarget,
    name: str,
    metavar: str,
    help_text: str,
    **options: Unpack[ArgumentOptions],
) -> None:
    _ = parser.add_argument(name, metavar=metavar, type=nonblank, help=help_text, **options)


def add_file(
    parser: ParserTarget,
    name: str,
    help_text: str,
    **options: Unpack[ArgumentOptions],
) -> None:
    _ = parser.add_argument(name, type=nonblank_path, metavar="FILE", help=help_text, **options)


def add_output_dir(
    parser: ParserTarget,
    help_text: str,
    *,
    flag: str = "--output-dir",
    **options: Unpack[ArgumentOptions],
) -> None:
    _ = parser.add_argument(flag, type=output_directory, metavar="DIR", help=help_text, **options)


def add_destination(parser: argparse.ArgumentParser, *, directory: bool = False) -> None:
    """One document goes to stdout or a file. Multi-file exports require a directory."""
    target = parser.add_mutually_exclusive_group() if directory else parser
    target.add_argument(
        "-o",
        "--output",
        type=nonblank_path,
        metavar="FILE",
        help="Write one new file (default: stdout; - also means stdout)",
    )
    if directory:
        add_output_dir(target, "Write separate files in a new directory")


def add_wiki_reader(parser: argparse.ArgumentParser) -> None:
    add_flag(
        parser,
        "--login-reader",
        "Use PYPOE_READ_USER and PYPOE_READ_PASSWORD (PYPOE1_READ_USER and PYPOE1_READ_PASSWORD for PoE 1)",
    )


def add_wiki_source(parser: argparse.ArgumentParser) -> None:
    from PyPoE.game.source.builds import DEFAULT_CACHE_POE2

    source = parser.add_mutually_exclusive_group(required=True)
    add_flag(source, "--live", "Read current revisions from the wiki")
    add_file(source, "--wiki-snapshot", "Read a saved wiki audit offline", dest="snapshot")
    add_wiki_reader(parser)
    add_file(
        parser,
        "--cache-file",
        "Reuse previously downloaded wiki revisions after checking their IDs",
        dest="cache",
        default=DEFAULT_CACHE_POE2 / "wiki-pages.sqlite3",
    )


def nonblank(value: str) -> str:
    """An explicitly empty selector or path must not silently choose a default."""
    if not value.strip():
        msg = "expected a non-blank value"
        raise argparse.ArgumentTypeError(msg)
    return value


def nonblank_path(value: str) -> Path:
    return Path(nonblank(value)).expanduser()


def output_directory(value: str | Path) -> Path:
    path = nonblank_path(str(value)).expanduser()
    if path == Path("-"):
        msg = "this command needs an output directory, not stdout"
        raise argparse.ArgumentTypeError(msg)
    if path.exists() and not path.is_dir():
        msg = f"expected a directory, found a file: {path}"
        raise argparse.ArgumentTypeError(msg)
    return path


def file_or_stdout(path: Path | None) -> Path | None:
    if path is None or path == Path("-"):
        return None
    path = path.expanduser()
    if path.is_dir():
        msg = f"Expected an output file, found a directory: {path}"
        raise ValueError(msg)
    return path


def json_needs_ascii(path: Path | None) -> bool:
    """Let JSON escape Unicode before a legacy stdout codec can lose or reject it."""
    encoding = getattr(sys.stdout, "encoding", None)
    return path is None and bool(encoding) and not codecs.lookup(encoding).name.startswith("utf-")


def page_filename(name: str | None, fallback: str) -> str:
    return re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", name or fallback).strip(" .") or fallback


def suggested_file(name: str, suffix: str, folder: Path = Path()) -> Path:
    """Offer the same unused, portable filename in the guide and the browser."""
    stem = page_filename(name, "draft").replace("\u00a0", " ").replace("\u202f", " ")
    # Leave room for a numbered suffix even on filesystems with byte limits.
    stem = stem.encode("utf-8")[:200].decode("utf-8", "ignore").rstrip(" .") or "draft"
    if re.fullmatch(r"(?i)(con|prn|aux|nul|com[1-9]|lpt[1-9])", stem.partition(".")[0]):
        stem = "_" + stem
    path = folder / f"{stem}{suffix}"
    number = 1
    while path.exists() or path.is_symlink():
        number += 1
        path = folder / f"{stem} ({number}){suffix}"
    return path


def single_value(value: str) -> str:
    """Accept surrounding shell quotes without interpreting shell syntax."""
    value = value.strip()
    if len(value) >= 2 and value[0] == value[-1] and value[0] in ("'", '"'):
        return value[1:-1]
    return value


@contextmanager
def text_output(path: Path | None, *, overwrite: bool = True) -> Generator[TextIO]:
    """Publish a file only after the entire export succeeds."""
    if path is None:
        yield sys.stdout
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    with (
        atomic_output(path, overwrite=overwrite) as temporary,
        temporary.open("w", encoding="utf-8") as stream,
    ):
        yield stream


def write_output(text: str | Iterable[str], path: Path | None, *, overwrite: bool = True) -> None:
    """Separate pages with a blank line and finish with one newline."""
    pages = (text,) if isinstance(text, str) else text
    # Render before printing. Unlike a temporary file, stdout cannot roll back.
    if path is None:
        pages = tuple(pages)
    with text_output(path, overwrite=overwrite) as stream:
        for i, page in enumerate(pages):
            if i:
                stream.write("\n")
            print(page, file=stream)
    if path is not None:
        console(f"Saved to {path}")


class HelpFormatter(argparse.HelpFormatter):
    """Keep usage short, with full flag details in the sections below it."""

    def add_usage(self, usage, actions, groups, prefix=None):
        if usage is None:
            parts = [self._prog]
            if any(a.option_strings and a.help != argparse.SUPPRESS for a in actions):
                parts.append("[OPTIONS]")

            def label(action):
                if not action.option_strings:
                    return action.metavar or action.dest
                option = action.option_strings[0]
                if action.nargs != 0:
                    option += " " + self._format_args(action, action.dest)
                return option

            required = {
                action: group
                for group in groups
                if group.required
                for action in group._group_actions
            }
            for action in actions:
                if group := required.get(action):
                    if action is group._group_actions[0]:
                        parts.append("(" + " | ".join(map(label, group._group_actions)) + ")")
                elif isinstance(action, argparse._SubParsersAction):
                    parts.append("COMMAND ...")
                elif not action.option_strings:
                    parts.append(self._format_args(action, action.dest))
                elif action.required:
                    parts.append(label(action))
            usage = " ".join(parts)
        super().add_usage(usage, actions, groups, prefix="Usage: ")

    def add_argument(self, action):
        # Align subcommands like options, without argparse's extra COMMAND row.
        if isinstance(action, argparse._SubParsersAction):
            if groups := getattr(action, "display_groups", None):
                choices = {item.dest: item for item in action._get_subactions()}
                for heading, names in groups.items():
                    self.start_section(heading)
                    self.add_arguments(choices[name] for name in names)
                    self.end_section()
            else:
                self.add_arguments(action._get_subactions())
        else:
            super().add_argument(action)

    def _format_action_invocation(self, action):
        if len(action.option_strings) > 1 and action.nargs != 0:
            return (
                ", ".join(action.option_strings)
                + " "
                + self._format_args(action, action.dest.upper())
            )
        return super()._format_action_invocation(action)

    def _split_lines(self, text, width):
        return textwrap.wrap(text, width, break_on_hyphens=False, break_long_words=False)

    def _fill_text(self, text, width, indent):
        # Preserve copyable examples and wrap prose even in a narrow terminal.
        return "\n".join(
            line
            if line.startswith("  pypoe ")
            else textwrap.fill(
                line,
                width=width,
                initial_indent=indent,
                subsequent_indent=indent + ("    " if line.startswith("  ") else ""),
                break_long_words=False,
                break_on_hyphens=False,
            )
            for line in text.splitlines()
        )


class CommandParser(argparse.ArgumentParser):
    def __init__(
        self,
        *,
        prog: str | None = None,
        usage: str | None = None,
        description: str | None = None,
        epilog: str | None = None,
        color: bool = True,
        configure: Callable[[CommandParser], None] | None = None,
    ) -> None:
        super().__init__(
            prog=prog,
            usage=usage,
            description=description,
            epilog=epilog,
            allow_abbrev=False,
            formatter_class=HelpFormatter,
            add_help=False,
        )
        _require_argparse_hooks(self)
        # Python 3.14+ propagates this option to each subparser.
        if sys.version_info >= (3, 14):
            self.color = color
            self.suggest_on_error = False

        # Path("") means cwd, never a safe fallback for a missing CLI operand.
        self.register("type", Path, nonblank_path)
        self.set_defaults(command_parser=self)
        self._configure = configure
        self._commands: CommandGroup | None = None
        self._positionals.title = "Arguments"
        self._optionals.title = "Options"
        self.add_argument(
            "-h",
            "--help",
            action="help",
            help="Show this help" if prog == "pypoe" else argparse.SUPPRESS,
        )

        # Global flags work anywhere, but only the home screen lists them.
        def general(text: str) -> str:
            return text if self.prog == "pypoe" else argparse.SUPPRESS

        add_file(
            self, "--config", general("Use a different settings file"), default=argparse.SUPPRESS
        )
        for flags, summary in (
            (("--debug",), "Show diagnostics and tracebacks"),
            (("-q", "--quiet"), "Hide progress messages"),
            (("--offline",), "Reject network operations, including optional downloads"),
        ):
            self.add_argument(
                *flags, default=argparse.SUPPRESS, action="store_true", help=general(summary)
            )
        self.add_argument(
            "--mem",
            default=argparse.SUPPRESS,
            type=int,
            metavar="MIB",
            help=general("Limit memory in MiB (Linux only)"),
        )

    def error(self, message: str) -> NoReturn:
        hint = f"Try: {self.prog} --help"
        if message.startswith(("the following arguments are required: ", "one of the arguments ")):
            if message.startswith("the following"):
                message = "missing " + message.split(": ", 1)[1]
            # Do not suggest a write command as a shortcut for a missing plan.
            if self.epilog and self.prog != "pypoe wiki publish":
                example = next(
                    (
                        line.strip()
                        for line in self.epilog.splitlines()
                        if line.startswith("  pypoe ")
                    ),
                    None,
                )
                if example:
                    hint = f"Example: {example}"
        elif message.startswith("unrecognized arguments: ") and not message.partition(": ")[
            2
        ].startswith("-"):
            if self.prog.endswith(" find") or self.prog in {
                "pypoe start",
                "pypoe gem inspect",
                "pypoe gem export",
                "pypoe gem package",
            }:
                hint = f"Quote a name or search phrase as one argument. Try: {self.prog} --help"
        elif "ignored explicit argument" in message:
            message = message.partition(": ignored explicit argument")[0] + ": no value expected"
        elif match := re.search(r"argument COMMAND: invalid choice: '([^']+)'", message):
            value = match[1]
            message = f"invalid choice: {value!r}"
            if near := get_close_matches(value, self.children, n=1):
                hint = f"Did you mean '{self.prog} {near[0]}'?"
        elif match := re.search(r"argument [^:]+: invalid choice: '([^']+)'", message):
            value = match[1]
            for action in self._actions:
                label = (
                    action.option_strings[-1]
                    if action.option_strings
                    else action.metavar or action.dest
                )
                if action.choices and message.startswith(f"argument {label}:"):
                    if near := get_close_matches(value, [str(c) for c in action.choices], n=1):
                        message = f"invalid {label}: {value!r}"
                        hint = f"Did you mean '{near[0]}'?"
                    break
        elif match := re.search(r"unrecognized arguments: (--[\w-]+)", message):
            if self.prog == "pypoe map export" and match[1] == "--all-series":
                hint = "For the full series catalogue, use: pypoe map export --kind series"
            elif match[1] == "--game" and self.prog in {"pypoe item find", "pypoe gem find"}:
                hint = "This search supports PoE 2 only. Omit --game for PoE 2."
            else:
                # The shared '--' prefix makes unrelated short names look similar.
                flags = (flag[2:] for flag in self._option_string_actions if flag.startswith("--"))
                if near := get_close_matches(match[1][2:], flags, n=1, cutoff=0.75):
                    hint = f"Did you mean '--{near[0]}'?"
        self.exit(2, f"{self.prog}: {message}\n{hint}\n")

    def _load(self) -> None:
        # argparse calls parse_known_args on the selected subparser. Load that
        # branch only, including when a caller asks for its help directly.
        if self._configure:
            self._configure(self)
            self._configure = None

    def _check_flags(self, args: Sequence[str]) -> None:
        # Without this check argparse can consume an unknown flag's value as
        # a command or a choice, then print it in an error. Check parent flags
        # up to the command word; only its own parser knows the rest.
        tokens = iter(args)
        for word in tokens:
            if word == "--" or word == "-h":
                break
            if not word.startswith("--"):
                if self._commands and not word.startswith("-"):
                    break
                if word.startswith("-") and not _NEGATIVE_NUMBER.match(word):
                    # In -qoFILE, q is a switch and FILE is a value. An unknown
                    # switch in -qwVALUE must not expose the rest of the token.
                    for char in word[1:]:
                        flag = "-" + char
                        short = self._option_string_actions.get(flag)
                        if short is None:
                            self.error(f"unrecognized arguments: {flag}")
                        if short.nargs != 0:
                            break
                continue
            flag, equals, _ = word.partition("=")
            action = self._option_string_actions.get(flag)
            if action is None:
                self.error(f"unrecognized arguments: {flag}")
            if flag in {"--help", "--version", "--completion"}:
                break
            if self._commands and not equals and action.nargs is None:
                next(tokens, None)  # --config FILE or --mem MIB

    def _get_values(self, action, arg_strings):
        # Check actual parsed actions, including -ofile and --output=file.
        # A raw token count would mistake literal operands after -- for flags.
        seen = _seen_options.get()
        if (
            seen is not None
            and action.option_strings
            and not isinstance(action, argparse._AppendAction)
        ):
            flag = action.option_strings[-1]
            if flag in seen:
                raise argparse.ArgumentError(action, "can only be supplied once")
            seen.add(flag)
        return super()._get_values(action, arg_strings)

    def parse_known_args(self, args=None, namespace=None):
        self._load()
        self._check_flags(sys.argv[1:] if args is None else args)
        if _seen_options.get() is not None:
            return super().parse_known_args(args, namespace)
        token = _seen_options.set(set())
        try:
            return super().parse_known_args(args, namespace)
        finally:
            _seen_options.reset(token)

    def format_help(self) -> str:
        self._load()
        return super().format_help()

    @property
    def children(self) -> Mapping[str, CommandParser]:
        self._load()
        return self._commands.choices if self._commands else {}

    def has_route(self) -> bool:
        """Return whether a route marker exists, including reference-only None handlers."""
        return "func" in self._defaults

    def command_index(self) -> Iterable[tuple[CommandParser, str]]:
        """Expose the CLI's actual routes and summaries without configuring leaf commands."""

        def summaries(parent: CommandParser) -> Iterable[tuple[CommandParser, str]]:
            parent._load()
            if parent._commands:
                titles = {action.dest: action.help for action in parent._commands._get_subactions()}
                groups = getattr(parent._commands, "display_groups", None)
                sections = groups.values() if groups else (titles,)
                for section in sections:
                    for name in section:
                        yield parent.children[name], titles[name]

        for resource, summary in summaries(self):
            if resource.has_route():
                yield resource, summary
            yield from summaries(resource)

    def commands(
        self, dest: str = argparse.SUPPRESS, *, groups: Mapping[str, Sequence[str]] | None = None
    ) -> CommandGroup:
        tasks = self.add_subparsers(prog=self.prog, title="Commands", metavar="COMMAND", dest=dest)
        if groups:
            vars(tasks)["display_groups"] = groups
        self._commands = tasks
        self._action_groups.insert(0, self._action_groups.pop())
        return tasks

    def show_help(self, path: Sequence[str]) -> None:
        """Walk only registered command names. Never dispatch a task in help mode."""
        task = self
        for word in path:
            if word in ("-h", "--help"):
                break
            if word.startswith("-"):
                flag = word.partition("=")[0] if word.startswith("--") else word[:2]
                task.error(f"help expects command names, not options: {flag}")
            choices = task.children
            if word not in choices:
                task.error(f"argument COMMAND: invalid choice: {word!r}")
            task = choices[word]
        task.print_help()


class Completion(argparse.Action):
    """Generate a static script from the same tree as --help."""

    def __call__(self, parser, namespace, values, option_string=None):
        del option_string
        import shtab

        def prepare(task: CommandParser) -> None:
            for child in task.children.values():
                prepare(child)
            for action in task._actions:
                if action.help == argparse.SUPPRESS and action.option_strings:
                    action.help = parser._option_string_actions[action.option_strings[0]].help
                if action.metavar == "DIR":
                    vars(action)["complete"] = shtab.DIRECTORY
                elif action.type is Path or action.metavar in ("FILE", "PATH", "SOURCE"):
                    vars(action)["complete"] = shtab.FILE

        prepare(parser)
        print(shtab.complete(parser, shell=values))
        parser.exit()
