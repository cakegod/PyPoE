"""Build a local, editable PoE 2 gem package without accessing the wiki."""

import argparse
import json
from collections.abc import Callable
from contextlib import nullcontext
from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory

from PyPoE.cli import gem_cache
from PyPoE.cli.arguments import (
    add_destination,
    file_or_stdout,
    new_directory,
    nonblank,
    output_directory,
    page_filename,
    write_output,
)
from PyPoE.cli.cdn_filesystem import CdnFileSystem
from PyPoE.cli.data_paths import add_read_language, gem_source, read_language
from PyPoE.export.context import DataContext
from PyPoE.export.jobs import BuilderCommand
from PyPoE.export.options import BuilderOptions
from PyPoE.game.source.fetch import FetchGame
from PyPoE.game.source.manifest import pinned_index_sha256
from PyPoE.support.diagnostics import console, review
from PyPoE.wiki.game_id import game_id
from PyPoE.wiki.parser_base import decode_dds
from PyPoE.wiki.poe2.card_art import asset_stem, card_images
from PyPoE.wiki.poe2.gems.checks import finding_label
from PyPoE.wiki.poe2.gems.infobox import GEM_FORMAT, gem_name
from PyPoE.wiki.poe2.gems.projection import check_gem_page, source_variants
from PyPoE.wiki.poe2.gems.source import gem_name_matches, gem_variants, select_gem
from PyPoE.wiki.poe2.item_infobox import format_item_infobox
from PyPoE.wiki.poe2.parser import WikiCondition


def add_arguments(parser: argparse.ArgumentParser, *, package: bool) -> None:
    parser.add_argument(
        "--effect",
        type=nonblank,
        metavar="ID",
        help="Select one exact granted-effect ID (default: all matching variants)",
    )
    if package:
        parser.add_argument(
            "--output-dir",
            type=output_directory,
            metavar="DIR",
            required=True,
            help="Save wikitext and art in a new directory",
        )
        parser.add_argument(
            "--allow-download",
            action="store_true",
            help="Download missing artwork bundles from the matching game CDN",
        )
        parser.set_defaults(output=None)
    else:
        add_destination(parser, directory=True)
        add_read_language(parser)
        parser.set_defaults(allow_download=False)
    parser.set_defaults(func=export_gem_package, needs_config=True)


def _finding_text(finding) -> str:
    reason = finding.get("message") or finding_label(finding["check"])
    if owner := finding.get("owner"):
        reason += f" ({owner})"
    if levels := finding.get("levels"):
        reason += ": " + ", ".join(map(str, levels))
    return reason


def build_gem_drafts(
    command: BuilderCommand,
    source,
    args: BuilderOptions,
    *,
    on_review: Callable[[str], None] = review,
):
    """Select the same variants for CLI export and the reusable TUI reader."""
    base, match_base = select_gem(source.rr, args.gem, args.effect)
    variants = source_variants(
        source.rr["SkillGems.dat64"].index["BaseItemType"].get(base.rowid, ())
    )
    # Select from the source, not the output being checked. An omitted or
    # mislabelled sibling must not turn a partial result into a cache hit.
    expected: set[str | None] = {
        key
        for key, (_, variant) in variants.items()
        if (not args.effect or game_id(variant["GrantedEffect"]) == args.effect)
        and (match_base or gem_name_matches(args.gem.casefold(), gem_name(variant["Name"]), base))
    }
    if not variants:
        expected.add(None)  # Uncut gems have no effect.
    evidence = {}
    args = replace(args, section_sources=evidence)
    pages = command.build(source, args, [base])
    selected = []
    seen = set()
    for page in pages:
        if not isinstance(page.text, WikiCondition):
            raise ValueError("Gem builder did not produce Item arguments")
        data = dict(page.text.data)
        key = data.get("gem_effect_id")
        if key in variants and key not in expected:
            continue
        record, _ = check_gem_page(source, base, variants, page, evidence)
        key = record["variant"]
        if key in seen or key not in expected:
            raise ValueError(f"Unexpected or duplicate gem variant {key!r}")
        seen.add(key)
        label = f"{record['name']} ({key or record['id']})"
        reasons = []
        if internal := record.get("internal_reason"):
            reasons.append(internal)
        for finding in record["findings"]:
            if finding["severity"] == "error":
                raise ValueError(f"{label}: {_finding_text(finding)}")
            reasons.append(_finding_text(finding))
        if reasons:
            on_review(f"{label} · {'; '.join(reasons)}")
        selected.append(data)
    if not selected:
        raise ValueError(f"No exportable gem infobox for {args.gem!r}")
    if missing := expected - seen:
        raise ValueError(f"Missing gem variants: {sorted(map(str, missing))}")
    return base, selected


def _export_all(context: DataContext, output: Path, digest: str, debug: bool) -> int:
    from PyPoE.cli.release_inventory import build_inventory

    with new_directory(output) as folder:
        inventory = build_inventory(context, {"gems"}, folder, digest, debug)
        pages = inventory.pages["gems"]
        for index, page in enumerate(pages, 1):
            # Display names repeat even when the underlying variants are distinct.
            name = page_filename(page.title, "Gem")[:55].rstrip(" .")
            flag = " - review" if page.hold else ""
            with (folder / f"{name} ({index:04d}){flag}.wiki").open("x", encoding="utf-8") as file:
                file.write(page.text.rstrip() + "\n")
    if held := sum(bool(page.hold) for page in pages):
        review(
            f"needed: {held:,} of {len(pages):,} gem drafts. Check {output / 'gems.json'} for details."
        )
    console(f"Saved {len(pages):,} gem drafts in {output}. Check gems.json before publishing.")
    if inventory.failures or not pages:
        console(f"Incomplete export. Check {output / 'gems.json'} for missing gems.")
        return 1
    return 0


def export_gem_package(args: argparse.Namespace) -> int:
    target = file_or_stdout(args.output)
    output = args.output_dir
    if output and (output.exists() or output.is_symlink()):
        raise ValueError(f"Gem output already exists: {output}")
    root, args.patch = gem_source(args)
    language = read_language(args)
    version = query = None
    if not (output or args.data_dir or args.debug):
        query = gem_cache.query_key(args.gem, args.effect)
        version = gem_cache.fingerprint(root, args.patch.value, language)
        if cached := gem_cache.read(root, version, query):
            write_output(cached, target, overwrite=False)
            return 0
    from PyPoE.wiki.poe2.items import ItemsParser

    digest = pinned_index_sha256(root, args.patch)
    context = DataContext(str(root), language, args.patch)
    if getattr(args, "all", False):
        return _export_all(context, output, digest, args.debug)
    if output:
        output.parent.mkdir(parents=True, exist_ok=True)
        workspace = TemporaryDirectory(prefix="pypoe-gem-", dir=output.parent)
    else:
        workspace = nullcontext()
    with workspace as temp:
        if temp is not None:
            context.file_system = CdnFileSystem(
                root,
                Path(temp) / "bundles",
                FetchGame.POE2.cdn_url(args.patch) if args.allow_download else None,
            )
        options = BuilderOptions(
            gem=args.gem,
            effect=args.effect,
            debug=args.debug,
            gem_inventory=True,
            include_gems=True,
            english_file_link=False,
        )
        command = BuilderCommand(ItemsParser, ItemsParser.export)
        source = command.open(".", options, context)
        reviews: list[str] = []
        base, selected = build_gem_drafts(command, source, options, on_review=reviews.append)
        for message in reviews:
            review(message)
        if temp is None:
            text = "\n\n".join(format_item_infobox(data).rstrip() for data in selected)
            if version and query and not reviews:
                gem_cache.store(root, version, {query: text})
            write_output(text, target, overwrite=False)
            return 0
        fs = context.file_system
        package = Path(temp) / "package"
        package.mkdir()
        image_dir = package / "images"
        image_dir.mkdir()
        variants = gem_variants(source.rr, base)
        index = fs.index
        if index is None:
            raise ValueError("Gem packages need the pinned build's Bundles2 index")
        manifest = []
        written = {}
        filenames = set()

        def save_image(asset, upload_name, role, owner=None):
            key = upload_name.casefold()
            if key in written and written[key] != asset:
                raise ValueError(f"Multiple textures map to {upload_name!r}")
            if key not in written:
                decode_dds(fs.dds(asset)).save(image_dir / upload_name, format="PNG")
                written[key] = asset
            return {
                "file": "images/" + upload_name,
                "game_path": asset,
                "role": role,
                "effect": owner,
            }

        for data in selected:
            skill_id = data.get("skill_id")
            # Bound gems omit the runtime ": {0}" suffix from their display name.
            variant = next(
                (
                    v
                    for v in variants
                    if game_id(v["GrantedEffect"]) == skill_id
                    and game_id(v) == data.get("gem_effect_id")
                ),
                None,
            )
            stem = asset_stem(str(data["name"]))
            if (stem + ".wiki").casefold() in filenames:
                stem = asset_stem(f"{stem} ({skill_id})")
            filename = stem + ".wiki"
            if filename.casefold() in filenames:
                raise ValueError(f"Multiple gem variants map to {filename!r}")
            filenames.add(filename.casefold())
            images = []

            visual = base["ItemVisualIdentity"]
            if visual and (path := visual["DDSFile"]):
                try:
                    index.get_file_record(path)
                except FileNotFoundError:
                    console(f"Inventory texture is not in this build's index: {path}")
                else:
                    images.append(save_image(path, stem + " inventory icon.png", "inventory_icon"))
                    data["inventory_icon"] = stem
            if variant is not None:
                effects = (variant["GrantedEffect"], *variant["AdditionalGrantedEffects"])
                for i, effect in enumerate(effects):
                    active = effect["ActiveSkill"]
                    effect_id = game_id(effect)
                    if not active:
                        continue
                    art_name = stem if i == 0 else asset_stem(f"{stem} ({effect_id})")
                    for art in card_images(
                        index,
                        game_id(base) if i == 0 else "",
                        art_name,
                        active["Icon_DDSFile"],
                        cover_ids=(game_id(active), effect_id),
                    ):
                        images.append(
                            save_image(
                                art.asset,
                                art.filename,
                                art.field.removeprefix("skill_card_"),
                                effect_id,
                            )
                        )
                        if i == 0 and art.field == "skill_card_icon":
                            data["skill_icon"] = stem
                        elif i == 0 and art.field == "skill_card_cover":
                            data[art.field] = art.filename
            (package / filename).write_text(format_item_infobox(data) + "\n", encoding="utf-8")
            manifest.append({"infobox": filename, "effect": skill_id, "images": images})
        (package / "manifest.json").write_text(
            json.dumps(
                {
                    "build": args.patch.value,
                    "bundle_index_sha256": digest,
                    "metadata_id": game_id(base),
                    "gem_format": GEM_FORMAT,
                    "variants": manifest,
                },
                ensure_ascii=False,
                indent=2,
            )
            + "\n",
            encoding="utf-8",
        )
        package.rename(output)
    console(f"Gem package: {output}")
    return 0
