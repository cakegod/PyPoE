"""One guided path from game build to a reviewed PoE2Wiki edit."""

import argparse
import getpass
import os
import re
import sys
import time
import warnings
from collections.abc import Mapping, Sequence
from pathlib import Path

from PyPoE.cli import fetch
from PyPoE.cli.console import console
from PyPoE.cli.data_paths import PatchVersion
from PyPoE.game.formats.identity import Language
from PyPoE.wiki.poe2.gem_review import (
    GEM_CLASSES,
    article_fields,
    editable_field,
    item_identity,
    require_guided_item,
    review_article,
)
from PyPoE.wiki.poe2.items import ItemsParser, ItemWikiCondition
from PyPoE.wiki.poe2.parser import DataContext
from PyPoE.wiki.poe2.runner import BuilderCommand
from PyPoE.wiki.poe2.update_api import Snapshot, WikiAPI
from PyPoE.wiki.poe2.update_plan import Edit, Plan


def _cached_patch(patch: PatchVersion) -> Path:
    game = fetch.FetchGame.POE2
    request = fetch.FetchRequest(
        game, patch, game.cache_root.absolute(), None, fetch.FetchMode.REUSE
    )
    if fetch.fetch(request) != 0:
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
    for page in builder.build(source, args):
        if isinstance(page.text, ItemWikiCondition):
            record = page.text.data
            if (
                item_id in (record.get("metadata_id"), record.get("base_item_id"))
                and record.get("class_id") == existing.get("class_id")
                and record.get("skill_id") == existing.get("skill_id")
            ):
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


def _credentials(interactive: bool) -> tuple[str, str]:
    user = os.environ.get("PYPOE_BOT_USER", "")
    password = os.environ.get("PYPOE_BOT_PASSWORD", "")
    if interactive:
        user = user or input("Bot login (Account@Bot): ").strip()
        if user and not password:
            with warnings.catch_warnings():
                warnings.simplefilter("error", getpass.GetPassWarning)
                try:
                    password = getpass.getpass("Bot password: ")
                except getpass.GetPassWarning as exc:
                    raise ValueError("Cannot hide password input on this terminal") from exc
    if not user or not password:
        raise ValueError(
            "Use a Bot Password login, or set PYPOE_BOT_USER and PYPOE_BOT_PASSWORD in your environment"
        )
    return user, password


def _apply(api: WikiAPI, plan: Plan, interactive: bool) -> None:
    pending = []
    for edit in plan.edits:
        base = api.snapshot(edit.title)
        proposed = edit.check(base)
        if proposed is not None:
            require_guided_item(article_fields(base.text))
        if proposed is None:
            print(f"Already up to date: {base.title} (revision {base.revision})")
        else:
            pending.append((edit, base, proposed))
    if not pending:
        return
    api.login(*_credentials(interactive))
    for i, (edit, base, proposed) in enumerate(pending):
        if i:
            time.sleep(1)
        api.save(base, proposed, plan.patch.value)
        current = api.snapshot(base.title)
        if edit.check(current) is not None:
            raise ValueError(
                f"Could not verify {base.title} after saving; check the wiki before retrying"
            )
        print(f"Published {base.title}: revision {base.revision} → {current.revision}")


def update(args: argparse.Namespace) -> int:
    interactive = not args.no_input and sys.stdin.isatty() and sys.stdout.isatty()
    if args.apply_plan is not None:
        if args.pages or args.patch or args.field:
            raise ValueError("--apply-plan uses the pages, patch and fields already in the plan")
        _apply(WikiAPI(), Plan.read(args.apply_plan), interactive)
        return 0

    if not interactive and (not args.patch or not args.pages):
        raise ValueError(
            'Specify a wiki page and --patch BUILD, or run "pypoe update" in a terminal'
        )
    try:
        patch = args.patch or PatchVersion(input("PoE 2 game build: ").strip())
        pages = args.pages or [input("Wiki page title: ").strip()]
    except EOFError:
        return 1
    api = WikiAPI()
    snapshots = [api.snapshot(title) for title in pages]
    if len({base.page_id for base in snapshots}) != len(snapshots):
        raise ValueError("The page list contains duplicate titles or aliases")
    # Fail before fetching large game data for obviously unsupported article shapes.
    for base in snapshots:
        try:
            existing = article_fields(base.text)
            require_guided_item(existing)
            item_identity(existing)
        except ValueError as exc:
            raise ValueError(f"{base.title}: {exc}. Use the wiki editor for this article.") from exc
    console(f"Checking local game data for {patch.value}…", raw=True)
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
    plan = Plan(patch, tuple(edits))
    print(
        f"\nPoE 2 build {patch.value}: {len(edits)} existing page(s) to update; no pages created."
    )
    if args.save_plan is not None:
        plan.write(args.save_plan)
        print(f"Plan saved to {args.save_plan}; nothing published.")
    elif interactive and edits and not args.preview:
        if input("Publish exactly these changes to PoE2Wiki? [y/N] ").strip().casefold() in {
            "y",
            "yes",
        }:
            _apply(api, plan, interactive)
        else:
            print("Nothing published.")
    else:
        print("Nothing published.")
    return 0
