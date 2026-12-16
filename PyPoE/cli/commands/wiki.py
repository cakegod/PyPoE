"""CLI for the shared compare, review, publish and verify workflow."""

import argparse
import getpass
import os
import shlex
import sys
import warnings
from pathlib import Path

from PyPoE.cli.arguments import add_wiki_cache, add_wiki_reader, nonblank, output_directory
from PyPoE.cli.commands.data import add_game, add_patch_option
from PyPoE.export.catalog import comparisons
from PyPoE.game.source.builds import DEFAULT_BUILDS, DEFAULT_CACHE_POE2
from PyPoE.support.bot_login import BotLogin
from PyPoE.wiki.release import DISCOVERY, Comparison, run_name
from PyPoE.wiki.sites import SITES, Site


def _positive(value: str) -> int:
    n = int(value)
    if n < 1:
        raise argparse.ArgumentTypeError("expected a positive integer")
    return n


def add_commands(actions) -> None:
    compare = actions.add_parser(
        "compare",
        help="Find changes without editing the wiki",
        description="Compare a pinned English build with live pages or an offline audit. Review the saved run before publishing.",
        epilog='Examples:\n  pypoe wiki compare --game 1 --topic mod --live\n  pypoe wiki compare --topic item --page "Crude Bow" --live\n  pypoe wiki compare --topic implicit --create --live',
    )
    source = compare.add_mutually_exclusive_group(required=True)
    source.add_argument("--live", action="store_true", help="Read current revisions from the wiki")
    source.add_argument(
        "--wiki-snapshot",
        dest="snapshot",
        type=Path,
        metavar="FILE",
        help="Read a saved wiki audit offline",
    )
    add_patch_option(compare)
    compare.add_argument(
        "--data-dir", type=nonblank, metavar="DIR", help="Use this local game directory"
    )
    add_wiki_reader(compare)
    add_wiki_cache(compare)
    compare.add_argument(
        "--discovery",
        choices=DISCOVERY,
        help="Live item discovery. Quick can miss renamed or duplicate pages",
    )
    compare.add_argument(
        "--seed-dump",
        type=Path,
        metavar="FILE",
        help="Seed the revision cache with a trusted site XML dump",
    )
    compare.add_argument(
        "--state-dir",
        dest="output",
        type=output_directory,
        default=DEFAULT_CACHE_POE2 / "releases",
        metavar="DIR",
        help="Reports, approvals and journal (default: %(default)s)",
    )
    scope = compare.add_mutually_exclusive_group()
    choices = tuple(comparisons(2) | comparisons(1))
    scope.add_argument(
        "--topic",
        action="append",
        choices=choices,
        metavar="TOPIC",
        help="Choose one or more topics: " + ", ".join(choices),
    )
    scope.add_argument("--all", action="store_true", help="All standard topics (default)")
    compare.add_argument(
        "--module",
        action="append",
        type=nonblank,
        metavar="GROUP",
        help="Limit --topic module to named Lua groups (repeatable)",
    )
    compare.add_argument(
        "--series-id",
        type=nonblank,
        metavar="ID",
        help="PoE 1 map series for --topic map or atlas (default: latest)",
    )
    compare.add_argument(
        "--create", action="store_true", help="Include missing pages as creation-only proposals"
    )
    compare.add_argument(
        "--allow-download",
        action="store_true",
        help="Download missing artwork bundles for this build",
    )
    compare.add_argument(
        "--page",
        action="append",
        type=nonblank,
        metavar="TITLE",
        help="Compare specific wiki pages (repeatable)",
    )
    compare.add_argument(
        "--field",
        action="append",
        type=nonblank,
        metavar="FIELD",
        help="Limit an existing Item page to selected fields (repeatable)",
    )
    compare.add_argument(
        "--draft",
        action="append",
        type=Path,
        metavar="FILE",
        help="Check artwork in .wiki drafts or batch JSONL",
    )
    compare.add_argument(
        "--mapping",
        action="append",
        type=Path,
        metavar="FILE",
        help="Read PNG names and Art/...dds paths from JSON",
    )
    compare.add_argument(
        "--check-existing",
        action="store_true",
        help="Compare existing image pixels for manual review",
    )
    compare.add_argument(
        "--marks", type=Path, metavar="FILE", help="Recheck saved article or Lua page marks"
    )
    compare.add_argument("--marks-sha256", metavar="HASH", help="Digest of the saved marks")
    compare.set_defaults(func=_compare)
    review = actions.add_parser(
        "review",
        help="Inspect a comparison or approve selected changes",
        description="Review local changes. Approval saves a file and prints the exact publish command. This step never writes to the wiki.",
        epilog='Examples:\n  pypoe wiki review RUN --page "Crude Bow"\n  pypoe wiki review RUN --approve "Crude Bow"\n  pypoe wiki review RUN --approve-all',
    )
    review.add_argument("run", type=Path, metavar="RUN", help="Comparison directory")
    review.add_argument("--diff", action="store_true", help="Show all changes in detail")
    choice = review.add_mutually_exclusive_group()
    choice.add_argument(
        "--page", type=nonblank, metavar="TITLE", help="Inspect one page or File: name"
    )
    choice.add_argument(
        "--approve",
        action="append",
        type=nonblank,
        metavar="TITLE",
        help="Approve this exact title (repeatable)",
    )
    choice.add_argument(
        "--approve-all", action="store_true", help="Approve all eligible changes in this run"
    )
    choice.add_argument(
        "--approve-marks", type=Path, metavar="FILE", help="Approve saved marks from this run"
    )
    review.add_argument(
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
    publish.add_argument(
        "approval", type=Path, metavar="APPROVAL", help="File saved by wiki review"
    )
    publish.add_argument(
        "--sha256",
        required=True,
        metavar="HASH",
        help="Exact approval digest printed by wiki review",
    )
    publish.add_argument(
        "--limit",
        type=_positive,
        metavar="N",
        help="Maximum writes, including PNGs (default: approved selection)",
    )
    publish.add_argument(
        "--batch-size",
        type=_positive,
        choices=range(1, 51),
        default=25,
        metavar="N",
        help="Verify every N saves (1-50, default: 25)",
    )
    publish.add_argument(
        "--no-input", action="store_true", help="Use environment credentials without prompting"
    )
    publish.set_defaults(func=_publish, live=True)
    verify = actions.add_parser(
        "verify",
        help="Recheck saved revisions, rendering, indexing and files",
        description="Verify the attempted writes for an approval without saving any wiki changes.",
    )
    verify.epilog = "Example:\n  pypoe wiki verify RUN"
    verify.add_argument("run", type=Path, metavar="RUN", help="Publishing directory")
    add_wiki_reader(verify)
    verify.set_defaults(func=_verify, live=True)
    login = actions.add_parser(
        "login",
        help="Manage the CLI publishing login",
        description="Save a Bot Password in the OS keyring for interactive publishing. This login is separate from the TUI account.",
    )
    login.add_argument("--forget", action="store_true", help="Delete the saved publishing login")
    login.set_defaults(func=_login, live=True)
    add_game(login)
    add_game(compare)
    for task in (compare, publish, verify):
        task.add_argument(
            "--run-id",
            type=run_name,
            metavar="NAME",
            help="New report folder name (default: automatic)",
        )


def _compare(args: argparse.Namespace) -> int:
    from PyPoE.wiki.workflow import compare

    topics = tuple(args.topic or ())
    if not topics and not args.all:
        if args.draft or args.mapping or args.check_existing:
            topics = ("artwork",)
        elif args.page:
            topics = ("item", "gem")
    patch = args.patch
    if args.data_dir and not patch:
        from PyPoE.game.source.discovery import resolve_data_root
        from PyPoE.game.source.manifest import client_build

        patch = client_build(resolve_data_root(poe2=args.game == 2, data_dir=args.data_dir))
    return compare(
        Comparison(
            game=args.game,
            patch=patch or DEFAULT_BUILDS[args.game],
            data_dir=args.data_dir,
            output=args.output,
            cache=args.cache,
            run_id=args.run_id,
            topics=topics,
            modules=tuple(args.module or ()),
            series_id=args.series_id,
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


def _review(args: argparse.Namespace) -> int:
    from PyPoE.wiki.release.approval import approve
    from PyPoE.wiki.release.review import Review
    from PyPoE.wiki.release.shared_icons import shared_icons

    review = Review.read(args.run.expanduser())
    if not review.completed:
        raise ValueError(" ".join(review.errors) or "Choose a completed comparison.")
    print(f"{review.report.get('site', '')} · {review.report['build']}\n{review.totals}")
    if not (args.approve_all or args.approve or args.approve_marks):
        if args.icon:
            raise ValueError("Choose shared icons when approving the changes.")
        rows = [
            r
            for r in review.changes + review.problems + review.references
            if not args.page or r.title == args.page
        ]
        if args.page and not rows:
            raise ValueError(f"No change or issue for {args.page}.")
        for r in rows:
            print(f"{r.status} · {r.title}")
            if args.diff or args.page:
                print(review.detail(r))
        for reason, n in review.report.get("causes", {}).items():
            if n > 1:
                print(f"{n:,} cases · {reason}")
        if "snapshot" in review.report:
            print("Offline comparison. Compare live revisions before approving.")
        elif review.changes:
            print(
                "Inspect with --page TITLE or --diff. Approve with --approve TITLE or --approve-all."
            )
        return 0
    chosen = {d for d in review.changes if d.selectable}
    if args.approve_marks:
        chosen, _ = review.restore(args.approve_marks)
    elif args.approve:
        titles = set(args.approve)
        chosen = {d for d in chosen if d.title in titles}
        if len(chosen) != len(titles) or {d.title for d in chosen} != titles:
            raise ValueError("Choose unique, eligible titles from this comparison.")
    icons: dict[str, str] = {}
    names = set(args.icon or ())
    for digest, files in shared_icons(chosen).items():
        selected = names.intersection(files)
        if len(selected) != 1:
            raise ValueError("Use --icon with one shared file name from " + ", ".join(files))
        icons[digest] = selected.pop()
    if names != set(icons.values()):
        raise ValueError("Unknown shared inventory icon.")
    if args.diff:
        for row in review.changes:
            if row in chosen:
                print(review.detail(row))
    approval = approve(review, chosen, icons=icons)
    print(
        f"Approved {approval.selection.edit_count:,} page edits and {len(approval.selection.uploads):,} missing files."
    )
    print(shlex.join(["pypoe", "wiki", "publish", str(approval.path), "--sha256", approval.digest]))
    return 0


def _publish(args: argparse.Namespace) -> int:
    from PyPoE.wiki.workflow import publish

    interactive = not args.no_input and sys.stdin.isatty() and sys.stdout.isatty()
    return publish(
        args.approval.expanduser(),
        args.sha256,
        lambda site: _credentials(interactive, site),
        limit=args.limit,
        batch_size=args.batch_size,
        run_id=args.run_id,
        debug=args.debug,
    )


def _verify(args: argparse.Namespace) -> int:
    from PyPoE.wiki.workflow import verify

    return verify(args.run, login_reader=args.login_reader, run_id=args.run_id)


def _prompt_login(user: str = "", password: str = "") -> tuple[str, str]:
    user = user or input("Bot login (Account@Bot): ").strip()
    if user.count("@") != 1 or not all(part.strip() for part in user.split("@")):
        raise ValueError("Use a Bot Password login (Account@Bot)")
    if not password:
        with warnings.catch_warnings():
            warnings.simplefilter("error", getpass.GetPassWarning)
            try:
                password = getpass.getpass("Bot password: ")
            except getpass.GetPassWarning as exc:
                raise ValueError("Cannot hide password input on this terminal") from exc
    if not password:
        raise ValueError("Enter the generated Bot Password")
    return user, password


def _login(args: argparse.Namespace) -> int:
    from PyPoE.wiki.api import WikiAPI

    site = SITES[args.game]
    if args.forget:
        BotLogin.PUBLISHER.for_game(site.game).forget()
        print(f"{site.label} publishing login removed from the OS keyring.")
    else:
        login = _prompt_login()
        api = WikiAPI(site.game)
        with api.session:
            api.login_reader(*login)
        BotLogin.PUBLISHER.for_game(site.game).save(*login)
        print(f"{site.label} publishing login saved in the OS keyring for interactive use.")
    return 0


def _credentials(interactive: bool, site: Site) -> tuple[str, str]:
    user = os.environ.get(f"{site.env}_BOT_USER", "")
    password = os.environ.get(f"{site.env}_BOT_PASSWORD", "")
    if interactive:
        if not user and not password:
            try:
                saved = BotLogin.PUBLISHER.for_game(site.game).load()
            except ValueError:
                saved = None
            if saved:
                return saved
        return _prompt_login(user, password)
    if not user or not password:
        raise ValueError(
            f"Use a Bot Password login, or set {site.env}_BOT_USER and {site.env}_BOT_PASSWORD in your environment"
        )
    return user, password
