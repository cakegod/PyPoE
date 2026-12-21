"""CLI for the shared compare, review, publish and verify workflow."""

import argparse
import getpass
import os
import sys
import warnings
from collections.abc import Mapping
from typing import TYPE_CHECKING, Protocol, cast

from pypoe.cli.arguments import (
    CommandGroup,
    add_file,
    add_flag,
    add_output_dir,
    add_text,
    add_wiki_reader,
    add_wiki_source,
    nonblank,
    nonblank_path,
    register_argument,
)
from pypoe.cli.commands.data import add_game, add_patch_option
from pypoe.export.catalog import comparisons
from pypoe.support.bot_login import BotLogin
from pypoe.support.paths import DEFAULT_CACHE_POE2
from pypoe.support.shell import format_command_line
from pypoe.wiki.release import DISCOVERY, Comparison, run_name
from pypoe.wiki.sites import SITES, Site

if TYPE_CHECKING:
    from pathlib import Path

    from pypoe.game.source.builds import PatchVersion
    from pypoe.wiki.release.review import Decision, Review


def _positive(value: str) -> int:
    n = int(value)
    if n < 1:
        raise argparse.ArgumentTypeError("expected a positive integer")
    return n


class CompareArgs(Protocol):
    """Typed values produced by argparse for wiki compare."""

    all: bool
    allow_download: bool
    cache: Path
    check_existing: bool
    create: bool
    data_dir: str | None
    debug: bool
    discovery: str | None
    draft: list[Path] | None
    field: list[str] | None
    game: int
    login_reader: bool
    mapping: list[Path] | None
    marks: Path | None
    marks_sha256: str | None
    module: list[str] | None
    output: Path
    page: list[str] | None
    patch: PatchVersion | None
    run_id: str | None
    seed_dump: Path | None
    series_id: str | None
    snapshot: Path | None
    topic: list[str] | None


class ReviewArgs(Protocol):
    """Typed values produced by argparse for wiki review."""

    approve: list[str] | None
    approve_all: bool
    approve_marks: Path | None
    diff: bool
    icon: list[str] | None
    page: str | None
    run: Path


class PublishArgs(Protocol):
    """Typed values produced by argparse for wiki publish."""

    approval: Path
    batch_size: int
    debug: bool
    limit: int | None
    no_input: bool
    run_id: str | None
    sha256: str


class VerifyArgs(Protocol):
    """Typed values produced by argparse for wiki verify."""

    login_reader: bool
    run: Path
    run_id: str | None


class LoginArgs(Protocol):
    """Typed values produced by argparse for wiki login."""

    forget: bool
    game: int
    offline: bool


def add_commands(actions: CommandGroup) -> None:
    compare = actions.add_parser(
        "compare",
        help="Find changes without editing the wiki",
        description="Compare a pinned English build with live pages or an offline audit. Review the saved run before publishing.",
        epilog='Examples:\n  pypoe wiki compare --game 1 --topic mod --live\n  pypoe wiki compare --topic item --page "Crude Bow" --live\n  pypoe wiki compare --topic implicit --create --live',
    )
    add_wiki_source(compare)
    add_patch_option(compare)
    add_text(compare, "--data-dir", "DIR", "Use this local game directory")
    register_argument(
        compare,
        "--discovery",
        choices=DISCOVERY,
        help="Live item discovery. Quick can miss renamed or duplicate pages",
    )
    add_file(compare, "--seed-dump", "Seed the revision cache with a trusted site XML dump")
    add_output_dir(
        compare,
        "Reports, approvals and journal (default: %(default)s)",
        dest="output",
        default=DEFAULT_CACHE_POE2 / "releases",
        flag="--state-dir",
    )
    scope = compare.add_mutually_exclusive_group()
    choices = tuple(comparisons(2) | comparisons(1))
    register_argument(
        scope,
        "--topic",
        action="append",
        choices=choices,
        metavar="TOPIC",
        help="Choose one or more topics: " + ", ".join(choices),
    )
    add_flag(scope, "--all", "All standard topics (default)")
    add_text(
        compare, "--series-id", "ID", "PoE 1 map series for --topic map or atlas (default: latest)"
    )
    add_flag(compare, "--create", "Include missing pages as creation-only proposals")
    add_flag(compare, "--allow-download", "Download missing artwork bundles for this build")
    for flag, metavar, help_text in (
        ("module", "GROUP", "Limit --topic module to named Lua groups"),
        ("page", "TITLE", "Compare specific wiki pages"),
        ("field", "FIELD", "Limit an existing Item page to selected fields"),
        (
            "draft",
            "FILE",
            "Check artwork in a draft file, a folder of .wiki or exported .txt drafts, or unheld JSONL",
        ),
        ("mapping", "FILE", "Read PNG names and Art/...dds paths from JSON"),
    ):
        register_argument(
            compare,
            "--" + flag,
            action="append",
            type=nonblank_path if metavar == "FILE" else nonblank,
            metavar=metavar,
            help=help_text + " (repeatable)",
        )
    add_flag(compare, "--check-existing", "Compare existing image pixels for manual review")
    add_file(compare, "--marks", "Recheck saved article or Lua page marks")
    register_argument(compare, "--marks-sha256", metavar="HASH", help="Digest of the saved marks")
    compare.set_defaults(func=_compare)
    review = actions.add_parser(
        "review",
        help="Inspect a comparison or approve selected changes",
        description="Review local changes. Approval saves a file and prints the exact publish command. This step never writes to the wiki.",
        epilog='Examples:\n  pypoe wiki review RUN --page "Crude Bow"\n  pypoe wiki review RUN --approve "Crude Bow"\n  pypoe wiki review RUN --approve-all',
    )
    register_argument(review, "run", type=nonblank_path, metavar="RUN", help="Comparison directory")
    add_flag(review, "--diff", "Show all changes in detail")
    choice = review.add_mutually_exclusive_group()
    add_text(choice, "--page", "TITLE", "Inspect one page or File: name")
    add_text(choice, "--approve", "TITLE", "Approve this exact title (repeatable)", action="append")
    add_flag(choice, "--approve-all", "Approve all eligible changes in this run")
    add_file(choice, "--approve-marks", "Approve saved marks from this run")
    register_argument(
        review,
        "--icon",
        action="append",
        metavar="NAME",
        help="Choose a shared inventory PNG name (repeatable)",
    )
    review.set_defaults(func=_review)
    publish = actions.add_parser(
        "publish",
        help="Recheck and publish an approved selection",
        description="Regenerate every approved change. Stop if anything changed or verification fails. Retry the same approval to resume.",
    )
    register_argument(
        publish,
        "approval",
        type=nonblank_path,
        metavar="APPROVAL",
        help="File saved by wiki review",
    )
    register_argument(
        publish,
        "--sha256",
        required=True,
        metavar="HASH",
        help="Exact approval digest printed by wiki review",
    )
    register_argument(
        publish,
        "--limit",
        type=_positive,
        metavar="N",
        help="Maximum writes, including PNGs (default: approved selection)",
    )
    register_argument(
        publish,
        "--batch-size",
        type=_positive,
        choices=range(1, 51),
        default=25,
        metavar="N",
        help="Verify every N saves (1-50, default: 25)",
    )
    add_flag(publish, "--no-input", "Use environment credentials without prompting")
    publish.set_defaults(func=_publish, live=True)
    verify = actions.add_parser(
        "verify",
        help="Recheck saved revisions, rendering, indexing and files",
        description="Verify the attempted writes for an approval without saving any wiki changes.",
    )
    verify.epilog = "Example:\n  pypoe wiki verify RUN"
    register_argument(verify, "run", type=nonblank_path, metavar="RUN", help="Publishing directory")
    add_wiki_reader(verify)
    verify.set_defaults(func=_verify, live=True)
    login = actions.add_parser(
        "login",
        help="Manage the CLI publishing login",
        description="Save a Bot Password in the OS keyring for interactive publishing. This login is separate from the TUI account.",
    )
    add_flag(login, "--forget", "Delete the saved publishing login")
    login.set_defaults(func=_login)
    add_game(login)
    add_game(compare)
    for task in (compare, publish, verify):
        register_argument(
            task,
            "--run-id",
            type=run_name,
            metavar="NAME",
            help="New report folder name (default: automatic)",
        )


def _compare(args: CompareArgs) -> int:
    from pypoe.wiki.workflow import compare

    topics = tuple(args.topic or ())
    if not bool(topics) and not args.all:
        if bool(args.draft) or bool(args.mapping) or args.check_existing:
            topics = ("artwork",)
        elif bool(args.page):
            topics = ("item", "gem")
    return compare(
        Comparison(
            game=args.game,
            patch=args.patch,
            data_dir=args.data_dir,
            topics=topics,
            modules=tuple(args.module or ()),
            series_id=args.series_id,
            output=args.output,
            cache=args.cache,
            run_id=args.run_id,
            snapshot=args.snapshot,
            create=args.create,
            login_reader=args.login_reader,
            discovery=args.discovery,
            seed_dump=args.seed_dump,
            allow_download=args.allow_download,
            titles=tuple(args.page or ()),
            fields=tuple(args.field or ()),
            drafts=tuple(args.draft or ()),
            mappings=tuple(args.mapping or ()),
            check_existing=args.check_existing,
            marks=args.marks,
            marks_digest=args.marks_sha256,
            debug=args.debug,
        )
    )


def _print_review_rows(review: Review, args: ReviewArgs) -> None:
    rows = [
        r
        for r in review.changes + review.problems + review.references
        if not bool(args.page) or r.title == args.page
    ]
    if bool(args.page) and not bool(rows):
        raise ValueError(f"No change or issue for {args.page}.")
    for row in rows:
        print(f"{row.status} · {row.title}")
        if bool(args.diff or args.page):
            print(review.detail(row))


def _print_review_causes(review: Review) -> None:
    causes = review.report.get("causes")
    if not isinstance(causes, Mapping):
        return
    for reason, count in cast("Mapping[str, object]", causes).items():
        if isinstance(count, int) and count > 1:
            print(f"{count:,} cases · {reason}")


def _show_review(review: Review, args: ReviewArgs) -> int:
    if bool(args.icon):
        raise ValueError("Choose shared icons when approving the changes.")
    _print_review_rows(review, args)
    _print_review_causes(review)
    if "snapshot" in review.report:
        print("Offline comparison. Compare live revisions before approving.")
    elif bool(review.changes):
        print("Inspect with --page TITLE or --diff. Approve with --approve TITLE or --approve-all.")
    return 0


def _choose_review_changes(review: Review, args: ReviewArgs) -> set[Decision]:
    chosen = {change for change in review.changes if change.selectable}
    if bool(args.approve_marks):
        chosen, _ = review.restore(args.approve_marks)
    elif bool(args.approve):
        titles = set(args.approve)
        chosen = {change for change in chosen if change.title in titles}
        if len(chosen) != len(titles) or {change.title for change in chosen} != titles:
            raise ValueError("Choose unique, eligible titles from this comparison.")
    return chosen


def _select_shared_icons(chosen: set[Decision], args: ReviewArgs) -> dict[str, str]:
    from pypoe.wiki.release.shared_icons import shared_icons

    icons: dict[str, str] = {}
    names = set(args.icon or ())
    for digest, files in shared_icons(chosen).items():
        selected = names.intersection(files)
        if len(selected) != 1:
            raise ValueError("Use --icon with one shared file name from " + ", ".join(files))
        icons[digest] = selected.pop()
    if names != set(icons.values()):
        raise ValueError("Unknown shared inventory icon.")
    return icons


def _print_approved_diff(review: Review, args: ReviewArgs, chosen: set[Decision]) -> None:
    if not args.diff:
        return
    for row in review.changes:
        if row in chosen:
            print(review.detail(row))


def _review(args: ReviewArgs) -> int:
    from pypoe.wiki.release.approval import approve
    from pypoe.wiki.release.review import Review

    review = Review.read(args.run.expanduser())
    if not review.completed:
        raise ValueError(" ".join(review.errors) or "Choose a completed comparison.")
    print(f"{review.report.get('site', '')} · {review.report['build']}\n{review.totals}")
    if not (bool(args.approve_all or bool(args.approve) or args.approve_marks)):
        return _show_review(review, args)
    chosen = _choose_review_changes(review, args)
    icons = _select_shared_icons(chosen, args)
    _print_approved_diff(review, args, chosen)
    approval = approve(review, chosen, icons=icons)
    print(
        f"Approved {approval.selection.edit_count:,} page edits and {len(approval.selection.uploads):,} missing files."
    )
    words = ["pypoe", "wiki", "publish", str(approval.path), "--sha256", approval.digest]
    print(_command_line(words))
    return 0


def _command_line(words: list[str]) -> str:
    return format_command_line(words)


def _publish(args: PublishArgs) -> int:
    from pypoe.wiki.workflow import publish

    interactive = not args.no_input and sys.stdin.isatty() and sys.stdout.isatty()
    return publish(
        args.approval.expanduser(),
        args.sha256,
        lambda site: _credentials(interactive=interactive, site=site),
        limit=args.limit,
        batch_size=args.batch_size,
        run_id=args.run_id,
        debug=args.debug,
    )


def _verify(args: VerifyArgs) -> int:
    from pypoe.wiki.workflow import verify

    return verify(args.run, login_reader=args.login_reader, run_id=args.run_id)


def _prompt_login(user: str = "", password: str = "") -> tuple[str, str]:
    user = user or input("Bot login (Account@Bot): ").strip()
    if user.count("@") != 1 or not all(part.strip() for part in user.split("@")):
        raise ValueError("Use a Bot Password login (Account@Bot)")
    if not bool(password):
        with warnings.catch_warnings():
            warnings.simplefilter("error", getpass.GetPassWarning)
            try:
                password = getpass.getpass("Bot password: ")
            except getpass.GetPassWarning as exc:
                raise ValueError("Cannot hide password input on this terminal") from exc
    if not bool(password):
        raise ValueError("Enter the generated Bot Password")
    return user, password


def _login(args: LoginArgs) -> int:
    from pypoe.wiki.api import WikiAPI

    site = SITES[args.game]
    if args.forget:
        if BotLogin.PUBLISHER.for_game(site.game).forget():
            print(f"{site.label} publishing login removed from the OS keyring.")
        else:
            print(f"No saved {site.label} publishing login in the OS keyring.")
    else:
        if args.offline:
            raise ValueError("This operation needs network access and cannot run with --offline.")
        login = _prompt_login()
        api = WikiAPI(site.game)
        with api.session:
            rights = api.login_reader(*login)
            if type(rights) is frozenset and "" in rights:
                raise ValueError("Invalid empty right from wiki login")
        BotLogin.PUBLISHER.for_game(site.game).save(*login)
        print(f"{site.label} publishing login saved in the OS keyring for interactive use.")
    return 0


def _credentials(*, interactive: bool, site: Site) -> tuple[str, str]:
    user = os.environ.get(f"{site.env}_BOT_USER", "")
    password = os.environ.get(f"{site.env}_BOT_PASSWORD", "")
    if interactive:
        if not bool(user) and not bool(password):
            try:
                saved = BotLogin.PUBLISHER.for_game(site.game).load()
            except ValueError:
                saved = None
            if bool(saved):
                return saved
        return _prompt_login(user, password)
    if not bool(user) or not bool(password):
        raise ValueError(
            f"Use a Bot Password login, or set {site.env}_BOT_USER and {site.env}_BOT_PASSWORD in your environment"
        )
    return user, password
