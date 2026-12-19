"""Build a local, editable PoE 2 gem package without accessing the wiki."""

import argparse
import json
from collections.abc import Mapping
from contextlib import nullcontext
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Protocol, cast

from PyPoE.cli.arguments import (
    add_destination,
    add_flag,
    add_output_dir,
    add_text,
    file_or_stdout,
    new_directory,
    page_filename,
    write_output,
)
from PyPoE.cli.data_paths import add_read_language, gem_source, read_language
from PyPoE.cli.destinations import Destination
from PyPoE.export.catalog import BuilderCommand
from PyPoE.export.context import DataContext
from PyPoE.export.options import BuilderOptions
from PyPoE.game.formats.dat import DatRecord
from PyPoE.game.formats.identity import Language
from PyPoE.game.source.builds import PatchVersion
from PyPoE.game.source.cdn_filesystem import CdnFileSystem
from PyPoE.game.source.fetch import FetchGame
from PyPoE.game.source.manifest import pinned_index_sha256
from PyPoE.support.diagnostics import console, review
from PyPoE.wiki.game_id import game_id
from PyPoE.wiki.images import decode_dds
from PyPoE.wiki.poe2.card_art import asset_stem, card_images
from PyPoE.wiki.poe2.gem_projection import build_gem_drafts
from PyPoE.wiki.poe2.gems import cache as gem_cache
from PyPoE.wiki.poe2.gems.infobox import GEM_FORMAT
from PyPoE.wiki.poe2.gems.source import gem_variants
from PyPoE.wiki.poe2.item_infobox import format_item_infobox


class GemPackageArgs(Protocol):
    """Typed values produced by argparse for gem package exports."""

    all: bool
    allow_download: bool
    data_dir: str | None
    debug: bool
    effect: str | None
    gem: str
    language: Language | None
    output: Path | None
    output_dir: Path | None
    patch: PatchVersion | None


def add_arguments(parser: argparse.ArgumentParser, *, package: bool) -> None:
    add_text(
        parser,
        "--effect",
        "ID",
        "Select one exact granted-effect ID (default: all matching variants)",
    )
    if package:
        add_output_dir(parser, "Save wikitext and art in a new directory", required=True)
        add_read_language(parser)
        add_flag(
            parser,
            "--allow-download",
            "Download missing artwork bundles from the matching game CDN",
        )
        parser.set_defaults(output=None)
    else:
        add_destination(parser, directory=True)
        add_read_language(parser)
        parser.set_defaults(allow_download=False)
    parser.set_defaults(func=export_gem_package, needs_config=True)


def _export_all(context: DataContext, output: Path, digest: str, *, debug: bool) -> int:
    from PyPoE.wiki.inventory import build_inventory

    with new_directory(output) as folder:
        inventory = build_inventory(context, {"gems"}, folder, digest, debug=debug)
        pages = inventory.pages["gems"]
        for index, page in enumerate(pages, 1):
            # Display names repeat even when the underlying variants are distinct.
            name = page_filename(page.title, "Gem")[:55].rstrip(" .")
            flag = " - review" if page.hold else ""
            with (folder / f"{name} ({index:04d}){flag}.wiki").open("x", encoding="utf-8") as file:
                line = page.text.rstrip() + "\n"
                if file.write(line) != len(line):
                    msg = f"Short write for {name}"
                    raise OSError(msg)
    if held := sum(bool(page.hold) for page in pages):
        review(
            f"needed: {held:,} of {len(pages):,} gem drafts. Check {output / 'gems.json'} for details."
        )
    console(f"Saved {len(pages):,} gem drafts in {output}. Check gems.json before publishing.")
    if inventory.failures or not pages:
        console(f"Incomplete export. Check {output / 'gems.json'} for missing gems.")
        return 1
    return 0


class _RowLike(Protocol):
    def __getitem__(self, key: str, /) -> object: ...


def _record(value: object, field: str) -> _RowLike:
    if not isinstance(value, (DatRecord, Mapping)):
        msg = f"Expected a record for {field}, got {type(value).__name__}"
        raise TypeError(msg)
    return cast("_RowLike", value)


def export_gem_package(args: GemPackageArgs) -> int:
    target = file_or_stdout(args.output)
    output = args.output_dir
    package_destination = Destination(
        output, kind="directory", message="Gem output already exists: {path}"
    )
    package_destination.before_work()
    destination = Destination(target)
    if target and getattr(args, "all", False):
        destination.before_work()
    root, patch = gem_source(args)
    args.patch = patch
    language = read_language(args)
    version = query = None
    if not (output or args.data_dir or args.debug):
        query = gem_cache.query_key(args.gem, args.effect)
        version = gem_cache.fingerprint(root, patch.value, language)
        if cached := gem_cache.read(root, version, query):
            destination.check()
            write_output(cached, target, overwrite=False)
            return 0
    from PyPoE.wiki.poe2.items import ItemsParser

    digest = pinned_index_sha256(root, patch)
    context = DataContext(str(root), language, patch)
    if getattr(args, "all", False):
        if output is None:
            msg = "Choose --output-dir DIR for --all."
            raise ValueError(msg)
        return _export_all(context, output, digest, debug=args.debug)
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
            item_scope="gems",
            english_file_link=False,
        )
        command = BuilderCommand(ItemsParser, ItemsParser.export)
        source = cast("ItemsParser", cast("object", command.open(".", options, context)))
        reviews: list[str] = []
        base, selected = build_gem_drafts(
            command,
            source,
            options,
            on_review=reviews.append,
            before_render=destination.check,
        )
        for message in reviews:
            review(message)
        if temp is None:
            text = "\n\n".join(page.text.rstrip() for page in selected)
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
            msg = "Gem packages need the pinned build's Bundles2 index"
            raise ValueError(msg)
        manifest: list[dict[str, object]] = []
        written: dict[str, str] = {}
        filenames: set[str] = set()

        def save_image(
            asset: str, upload_name: str, role: str, owner: str | None = None
        ) -> dict[str, str | None]:
            key = upload_name.casefold()
            if key in written and written[key] != asset:
                msg = f"Multiple textures map to {upload_name!r}"
                raise ValueError(msg)
            if key not in written:
                decode_dds(fs.dds(asset)).save(image_dir / upload_name, format="PNG")
                written[key] = asset
            return {
                "file": "images/" + upload_name,
                "game_path": asset,
                "role": role,
                "effect": owner,
            }

        base_record = _record(base, "base item")
        for page in selected:
            data = dict(page.fields or {})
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
                msg = f"Multiple gem variants map to {filename!r}"
                raise ValueError(msg)
            filenames.add(filename.casefold())
            images: list[dict[str, str | None]] = []

            visual_value = base_record["ItemVisualIdentity"]
            if isinstance(visual_value, (DatRecord, Mapping)):
                path = visual_value["DDSFile"]
                if isinstance(path, str) and path:
                    try:
                        record = index.get_file_record(path)
                        if record.file_size < 0:
                            msg = f"Invalid bundle record for {path}"
                            raise ValueError(msg)
                    except FileNotFoundError:
                        console(f"Inventory texture is not in this build's index: {path}")
                    else:
                        images.append(
                            save_image(path, stem + " inventory icon.png", "inventory_icon")
                        )
                        data["inventory_icon"] = stem
            if variant is not None:
                variant_record = _record(variant, "gem variant")
                granted = _record(variant_record["GrantedEffect"], "GrantedEffect")
                additional = variant_record["AdditionalGrantedEffects"]
                if not isinstance(additional, (list, tuple)):
                    msg = "AdditionalGrantedEffects must be a sequence"
                    raise TypeError(msg)
                extra_items = cast("list[object] | tuple[object, ...]", additional)
                effects = (
                    granted,
                    *(_record(item, "AdditionalGrantedEffects") for item in extra_items),
                )
                for i, effect in enumerate(effects):
                    active_value = effect["ActiveSkill"]
                    effect_id = game_id(effect)
                    if not isinstance(active_value, (DatRecord, Mapping)):
                        continue
                    active = _record(cast("object", active_value), "ActiveSkill")
                    icon = active["Icon_DDSFile"]
                    if not isinstance(icon, str):
                        msg = "ActiveSkill Icon_DDSFile must be a string"
                        raise TypeError(msg)
                    art_name = stem if i == 0 else asset_stem(f"{stem} ({effect_id})")
                    for art in card_images(
                        index,
                        game_id(base_record) if i == 0 else "",
                        art_name,
                        icon,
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
            page_text = format_item_infobox(data) + "\n"
            if (package / filename).write_text(page_text, encoding="utf-8") != len(page_text):
                msg = f"Short write for {filename}"
                raise OSError(msg)
            manifest.append(
                {
                    "infobox": filename,
                    "variant": data.get("gem_effect_id"),
                    "effect": skill_id,
                    "status": "review" if page.hold else "checked",
                    "images": images,
                }
            )
        manifest_text = (
            json.dumps(
                {
                    "build": args.patch.value,
                    "bundle_index_sha256": digest,
                    "metadata_id": game_id(base_record),
                    "gem_format": GEM_FORMAT,
                    "variants": manifest,
                },
                ensure_ascii=False,
                indent=2,
            )
            + "\n"
        )
        if (package / "manifest.json").write_text(manifest_text, encoding="utf-8") != len(
            manifest_text
        ):
            msg = "Short write for manifest.json"
            raise OSError(msg)
        package_destination.check()
        if output is None:
            msg = "Choose --output-dir DIR for a gem package."
            raise ValueError(msg)
        renamed = package.rename(output)
        if renamed != output:
            msg = "Could not publish gem package"
            raise OSError(msg)
    console(f"Gem package: {output}")
    return 0
