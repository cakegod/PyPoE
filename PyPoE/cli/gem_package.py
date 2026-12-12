"""Build a local, editable PoE 2 gem package without accessing the wiki."""

import argparse
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from PyPoE.cli.card_art import CdnFileSystem
from PyPoE.cli.console import console
from PyPoE.cli.data_paths import PatchVersion, resolve_data_root
from PyPoE.cli.fetch import FetchGame, pinned_index_sha256
from PyPoE.game.formats.dat import DatRecord
from PyPoE.wiki.game_id import game_id
from PyPoE.wiki.parser_base import decode_dds, get_language
from PyPoE.wiki.poe2.card_art import asset_stem, card_images
from PyPoE.wiki.poe2.gem_infobox import GEM_FORMAT, GEM_ITEM_CLASSES, format_gem_infobox
from PyPoE.wiki.poe2.items import ItemsParser
from PyPoE.wiki.poe2.parser import DataContext, WikiCondition
from PyPoE.wiki.poe2.runner import BuilderCommand


def add_arguments(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("gem", metavar="NAME_OR_ID", help="Exact name or base metadata ID")
    parser.add_argument("--effect", metavar="ID", help="Select a granted-effect variant by ID")
    parser.add_argument("--patch", required=True, type=PatchVersion.parse, metavar="BUILD")
    parser.add_argument(
        "--data-dir", metavar="DIR", help="Use a local client of the specified build"
    )
    parser.add_argument("-o", "--output-dir", required=True, type=Path, metavar="DIR")
    parser.set_defaults(func=export_gem_package, needs_config=True)


def _variants(source: ItemsParser, base: DatRecord) -> tuple[DatRecord, ...]:
    found = source.rr["SkillGems.dat64"].index["BaseItemType"].get(base.rowid, ())
    return tuple(
        v
        for entry in found
        for v in entry["GemEffects"]
        if v is not None and v["GrantedEffect"] is not None and "[DNT" not in v["Name"]
    )


def select_gem(source: ItemsParser, query: str, effect: str | None) -> tuple[DatRecord, bool]:
    by_id = query.casefold().startswith("metadata/")
    matches = []
    for base in source.rr["BaseItemTypes.dat64"]:
        if game_id(base["ItemClass"]) not in GEM_ITEM_CLASSES:
            continue
        name = base["Name"]
        if not name or "[DNT" in name or "[UNUSED" in name:
            continue
        match_base = game_id(base) == query if by_id else name.casefold() == query.casefold()
        variants = _variants(source, base) if not by_id or (effect and match_base) else ()
        if effect:
            variants = tuple(v for v in variants if game_id(v["GrantedEffect"]) == effect)
            if not variants:
                continue
        match_variant = not by_id and any(
            v["Name"].casefold() == query.casefold() for v in variants
        )
        if match_base or match_variant:
            matches.append((base, match_base))
    if not matches:
        raise ValueError(f"No matching PoE 2 gem: {query!r}")
    if len(matches) > 1:
        ids = ", ".join(game_id(base) for base, _ in matches)
        raise ValueError(f"Ambiguous gem name {query!r}; use an exact metadata ID: {ids}")
    return matches[0]


def export_gem_package(args: argparse.Namespace) -> int:
    root = resolve_data_root(poe2=True, patch=args.patch, data_dir=args.data_dir)
    digest = pinned_index_sha256(root, args.patch)
    output = args.output_dir.expanduser()
    if output.exists() or output.is_symlink():
        raise ValueError(f"Gem package output already exists: {output}")
    output.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(prefix="pypoe-gem-", dir=output.parent) as temp:
        temp = Path(temp)
        context = DataContext(str(root), get_language(), args.patch)
        fs = CdnFileSystem(root, temp / "bundles", FetchGame.POE2.cdn_url(args.patch))
        context.file_system = fs
        args.gem_inventory = True
        args.include_gems = True
        args.store_images = False
        args.english_file_link = False
        args.format = "template"
        command = BuilderCommand(ItemsParser, ItemsParser._export)
        source = command.open(".", args, context)
        base, match_base = select_gem(source, args.gem, args.effect)
        pages = command.build(source, args, [base])
        package = temp / "package"
        package.mkdir()
        image_dir = package / "images"
        image_dir.mkdir()
        variants = _variants(source, base)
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

        for page in pages:
            if not isinstance(page.text, WikiCondition):
                raise ValueError("Gem builder did not produce Item arguments")
            data = dict(page.text.data)
            if args.effect and data.get("skill_id") != args.effect:
                continue
            if not match_base and str(data["name"]).casefold() != args.gem.casefold():
                continue
            skill_id = data.get("skill_id")
            variant = next(
                (
                    v
                    for v in variants
                    if game_id(v["GrantedEffect"]) == skill_id
                    and (v["Name"] or base["Name"]) == data["name"]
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
            (package / filename).write_text(format_gem_infobox(data), encoding="utf-8")
            manifest.append({"infobox": filename, "effect": skill_id, "images": images})
        if not manifest:
            raise ValueError(f"No exportable gem infobox for {args.gem!r}")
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
