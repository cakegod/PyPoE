"""One guided path from game build to a reviewed PoE2Wiki edit."""

import argparse
import getpass
import os
import re
import sys
import warnings
from collections.abc import Mapping, Sequence
from dataclasses import replace
from pathlib import Path

from PyPoE.cli.arguments import file_or_stdout
from PyPoE.game.formats.identity import Language
from PyPoE.game.source import fetch
from PyPoE.game.source.builds import PatchVersion
from PyPoE.support.bot_login import BotLogin
from PyPoE.support.diagnostics import console
from PyPoE.wiki.poe2.article import article_fields
from PyPoE.wiki.poe2.batch_jobs import BuilderCommand
from PyPoE.wiki.poe2.gems.infobox import GEM_CLASSES
from PyPoE.wiki.poe2.items import ItemsParser, ItemWikiCondition
from PyPoE.wiki.poe2.page_results import ExporterResult
from PyPoE.wiki.poe2.parser import DataContext
from PyPoE.wiki.poe2.publishing.article_review import (
    editable_field,
    item_identity,
    require_guided_item,
    review_article,
)
from PyPoE.wiki.poe2.publishing.update_api import Snapshot, WikiAPI, require_article, sign_in_reader
from PyPoE.wiki.poe2.publishing.update_plan import Edit, Plan


def _cached_patch(patch: PatchVersion) -> Path:
    game = fetch.FetchGame.POE2
    request = fetch.FetchRequest(
        game, patch, game.cache_root.absolute(), None, fetch.FetchMode.CHECK
    )
    if fetch.fetch(request, report=console) != 0:
        raise ValueError(
            f"Game data could not be verified for build {patch.value}; no wiki edits were made"
        )
    return request.cache


def _projection(
    builder: BuilderCommand, source: ItemsParser, args: argparse.Namespace, base: Snapshot
) -> Mapping[str, object]:
    existing = article_fields(base.text)
    item_id = item_identity(existing)
    args.id = [item_id]
    matches = []
    pages = builder.build(source, args)
    if isinstance(pages, ExporterResult) and (issues := pages.failures or pages.skipped):
        raise ValueError(f"{base.title}: incomplete Item export for {item_id}: {issues[0][1]}")
    for page in pages:
        if isinstance(page.text, ItemWikiCondition):
            record = page.text.data
            if (
                item_id in (record.get("metadata_id"), record.get("base_item_id"))
                and record.get("class_id") == existing.get("class_id")
                and record.get("skill_id") == existing.get("skill_id")
            ):
                if page.hold:
                    raise ValueError(f"{base.title}: {page.hold}")
                matches.append(record)
    if len(matches) != 1:
        raise ValueError(
            f"{base.title}: no unambiguous Item export for {item_id}; no edit prepared"
        )
    return matches[0]


def _fields(
    existing: Mapping[str, str], candidate: Mapping[str, object], requested: Sequence[str]
) -> list[str]:
    gem = existing["class_id"] in GEM_CLASSES
    after = {key: str(value).strip() for key, value in candidate.items() if value is not None}
    if len(set(requested)) != len(requested):
        raise ValueError("Select a field at most once")
    if requested:
        for key in requested:
            if not editable_field(key, gem=gem) or not after.get(key):
                raise ValueError(f"{key} is not a supported field with a generated value")
        selected = set(requested)
    else:
        selected = {
            key
            for key in existing
            if editable_field(key, gem=gem)
            and after.get(key)
            and after[key] != existing[key]
            and "<!--" not in existing[key]
            and not re.fullmatch(r"level\d+", key)
            and not key.startswith("quality_type")
        }

    # ID/value pairs, cost vectors and quality groups must stay aligned.
    # A removed dependency can make another selected field unsafe.
    def dependencies(key: str) -> list[str]:
        if group := re.match(r"quality_type\d+_", key):
            return [k for k in existing.keys() | after.keys() if k.startswith(group[0])]
        if match := re.fullmatch(r"(.+stat\d+_)(id|value)", key):
            return [match[1] + ("value" if match[2] == "id" else "id")]
        if key.endswith("_cost_amounts"):
            return ["static_cost_types"]
        if key == "static_cost_types":
            return [k for k in existing.keys() | after.keys() if k.endswith("_cost_amounts")]
        return []

    while blocked := {
        key
        for key in selected
        if any(
            dep not in selected and existing.get(dep) != after.get(dep) for dep in dependencies(key)
        )
    }:
        if requested:
            raise ValueError(
                f"{', '.join(sorted(blocked))} and related fields must be reviewed together"
            )
        selected -= blocked
    return sorted(selected)


def _prepare_edit(
    base: Snapshot, candidate: Mapping[str, object], requested: Sequence[str]
) -> Edit | None:
    existing = article_fields(base.text)
    fields = _fields(existing, candidate, requested)
    review = review_article(base.text, candidate, item_identity(existing), fields, gem_only=False)
    print(f"\n{base.title} (revision {base.revision})")
    unselected = [change["field"] for change in review.changes if change["field"] not in fields]
    if unselected:
        names = ", ".join(str(key) for key in unselected[:5])
        extra = f", and {len(unselected) - 5} more" if len(unselected) > 5 else ""
        print(f"  Left untouched: {names}{extra}. Review those separately if needed.")
    if not review.diff:
        print("  No selected changes.")
        return None
    print(review.diff, end="\n" if not review.diff.endswith("\n") else "")
    return Edit.from_review(
        base, review.proposed, {key: str(candidate[key]).strip() for key in fields}
    )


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


def manage_login(forget: bool) -> int:
    if forget:
        BotLogin.PUBLISHER.forget()
        print("Publishing login removed from the OS keyring.")
    else:
        login = _prompt_login()
        api = WikiAPI()
        with api.session:
            api.login(*login)
        BotLogin.PUBLISHER.save(*login)
        print("Publishing login saved in the OS keyring for interactive use.")
    return 0


def _credentials(interactive: bool) -> tuple[str, str]:
    user = os.environ.get("PYPOE_BOT_USER", "")
    password = os.environ.get("PYPOE_BOT_PASSWORD", "")
    if interactive:
        if not user and not password:
            try:
                saved = BotLogin.PUBLISHER.load()
            except ValueError:
                saved = None
            if saved:
                return saved
        return _prompt_login(user, password)
    if not user or not password:
        raise ValueError(
            "Use a Bot Password login, or set PYPOE_BOT_USER and PYPOE_BOT_PASSWORD in your environment"
        )
    return user, password


def _articles(api: WikiAPI, titles: Sequence[str]) -> list[Snapshot]:
    if len(titles) == 1:
        return [api.snapshot(titles[0])]
    pages = api.snapshots(titles)
    return [require_article(title, pages[title]) for title in titles]


def _apply(plan: Plan, interactive: bool) -> None:
    plan.require_current()
    if not plan.edits:
        print("No changes to publish.")
        return
    api = WikiAPI()
    pending = []
    bases = _articles(api, [edit.title for edit in plan.edits])
    for edit, base in zip(plan.edits, bases, strict=True):
        proposed = edit.check(base)
        if proposed is None:
            print(f"Already up to date: {base.title} (revision {base.revision})")
        else:
            pending.append((edit, base, proposed))
    if not pending:
        return
    api.login(*_credentials(interactive))
    for offset in range(0, len(pending), 25):
        saved = []
        try:
            for edit, base, proposed in pending[offset : offset + 25]:
                api.save(base, proposed, plan.patch.value)
                saved.append((edit, base))
        finally:
            if saved:
                pages = _articles(api, [base.title for _, base in saved])
                for (edit, base), current in zip(saved, pages, strict=True):
                    if edit.check(current) is not None:
                        raise ValueError(
                            f"Could not verify {base.title} after saving; check the wiki before retrying"
                        )
                    print(f"Published {base.title}: revision {base.revision} → {current.revision}")


def update(args: argparse.Namespace) -> int:
    if args.plan is not None:
        interactive = not args.no_input and sys.stdin.isatty() and sys.stdout.isatty()
        _apply(Plan.read(args.plan.expanduser()), interactive)
        return 0

    if args.output is not None:
        args.output = file_or_stdout(args.output)
        if not args.output:
            raise ValueError(
                "Save the plan to a new file with --save-plan FILE, or omit --save-plan to preview only."
            )
        if args.output.exists() or args.output.is_symlink():
            raise ValueError(f"Plan already exists: {args.output}. Choose a new file.")
    patch, pages = args.patch, args.pages
    api = WikiAPI()
    if args.login_reader:
        sign_in_reader(api)
    snapshots = _articles(api, pages)
    if len({base.page_id for base in snapshots}) != len(snapshots):
        raise ValueError("The page list contains duplicate titles or aliases")
    # Fail before checking the game data for obviously unsupported article shapes.
    for base in snapshots:
        try:
            existing = article_fields(base.text)
            require_guided_item(existing, base.text)
            item_identity(existing)
        except ValueError as exc:
            raise ValueError(f"{base.title}: {exc}. Use the wiki editor for this article.") from exc
    console(f"Checking local game data for {patch.value}…")
    root = _cached_patch(patch)
    context = DataContext(str(root), Language("English"), patch)
    builder = BuilderCommand(ItemsParser, ItemsParser.by_id)
    args.format = "template"
    args.include_gems = False
    args.store_images = False
    args.english_file_link = False
    source = builder.open(".", args, data_context=context)
    edits = []
    for base in snapshots:
        record = _projection(builder, source, args, base)
        if edit := _prepare_edit(base, record, args.field or ()):
            edits.append(edit)
    if getattr(args, "assets_dir", None):
        from PyPoE.cli.commands.wiki_assets import stage_assets

        proposed = {edit.page_id: edit.after for edit in edits}
        stage_assets(
            api,
            root,
            patch,
            args.assets_dir,
            [replace(p, text=proposed.get(p.page_id, p.text)) for p in snapshots],
            allow_download=args.allow_download,
            check_existing=args.check_existing,
        )
    plan = Plan(patch, tuple(edits))
    print(
        f"\nPoE 2 build {patch.value}: {len(edits)} existing page(s) to update; no pages created."
    )
    if args.output is not None:
        plan.write(args.output)
        print(f"Plan saved to {args.output}; nothing published.")
    else:
        print(
            "Nothing published." + (" Add --save-plan edits.json to save a plan." if edits else "")
        )
    return 0
