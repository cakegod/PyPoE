"""Build a local, editable PoE 2 gem package without accessing the wiki."""

import json
from collections.abc import Generator, Mapping, Sequence
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Protocol, cast, final
lazy import argparse

from pypoe.cli.arguments import (
    add_destination,
    add_flag,
    add_output_dir,
    add_text,
    file_or_stdout,
    new_directory,
    page_filename,
    write_output,
)
from pypoe.cli.data_paths import add_read_language, gem_source, read_language
from pypoe.cli.destinations import Destination
from pypoe.export import context as export_context
from pypoe.export.catalog import BuilderCommand
from pypoe.export.options import BuilderOptions
from pypoe.game.formats.dat import DatRecord, RelationalReader
from pypoe.game.source.cdn_filesystem import CdnFileSystem
from pypoe.game.source.fetch import FetchGame
from pypoe.game.source.manifest import pinned_index_sha256
from pypoe.support.diagnostics import console, review
from pypoe.wiki.game_id import game_id
from pypoe.wiki.images import decode_dds
from pypoe.wiki.poe2.card_art import asset_stem, card_images
from pypoe.wiki.poe2.gem_projection import build_gem_drafts
from pypoe.wiki.poe2.gems import cache as gem_cache
from pypoe.wiki.poe2.gems.infobox import GEM_FORMAT
from pypoe.wiki.poe2.gems.source import RowLike, gem_variants
from pypoe.wiki.poe2.item_infobox import format_item_infobox
lazy from pypoe.export.context import DataContext
lazy from pypoe.export.draft import Draft
lazy from pypoe.game.formats.identity import Language
lazy from pypoe.game.source.builds import PatchVersion
lazy from pypoe.game.storage.bundle import Index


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
    from pypoe.wiki.inventory import build_inventory

    with new_directory(output) as folder:
        inventory = build_inventory(context, {"gems"}, folder, digest, debug=debug)
        pages = inventory.pages["gems"]
        for index, page in enumerate(pages, 1):
            # Display names repeat even when the underlying variants are distinct.
            name = page_filename(page.title, "Gem")[:55].rstrip(" .")
            flag = " - review" if bool(page.hold) else ""
            with (folder / f"{name} ({index:04d}){flag}.wiki").open("x", encoding="utf-8") as file:
                line = page.text.rstrip() + "\n"
                if file.write(line) != len(line):
                    raise OSError(f"Short write for {name}")
    if bool(held := sum(bool(page.hold) for page in pages)):
        review(
            f"needed: {held:,} of {len(pages):,} gem drafts. Check {output / 'gems.json'} for details."
        )
    console(f"Saved {len(pages):,} gem drafts in {output}. Check gems.json before publishing.")
    if bool(inventory.failures) or not bool(pages):
        console(f"Incomplete export. Check {output / 'gems.json'} for missing gems.")
        return 1
    return 0


class _RowLike(Protocol):
    def __getitem__(self, key: str, /) -> object: ...


def _record(value: object, field: str) -> _RowLike:
    if not isinstance(value, (DatRecord, Mapping)):
        raise TypeError(f"Expected a record for {field}, got {type(value).__name__}")
    return cast("_RowLike", value)


@dataclass(slots=True)
class _ExportSetup:
    target: Path | None
    output: Path | None
    package_destination: Destination
    destination: Destination
    root: Path
    patch: PatchVersion
    language: Language


def _prepare_export(args: GemPackageArgs) -> _ExportSetup:
    target = file_or_stdout(args.output)
    output = args.output_dir
    package_destination = Destination(
        output, kind="directory", message="Gem output already exists: {path}"
    )
    package_destination.check()
    destination = Destination(target)
    if bool(target) and getattr(args, "all", False):
        destination.check()
    root, patch = gem_source(args)
    args.patch = patch
    language = read_language(args)
    return _ExportSetup(target, output, package_destination, destination, root, patch, language)


@contextmanager
def _workspace(
    args: GemPackageArgs, setup: _ExportSetup, context: DataContext
) -> Generator[Path | None]:
    if setup.output is None:
        yield None
        return
    setup.output.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(prefix="pypoe-gem-", dir=setup.output.parent) as temp:
        context.file_system = CdnFileSystem(
            setup.root,
            Path(temp) / "bundles",
            FetchGame.POE2.cdn_url(setup.patch) if args.allow_download else None,
        )
        yield Path(temp)


def _build_drafts(
    context: DataContext, args: GemPackageArgs, destination: Destination
) -> tuple[RelationalReader, DatRecord, list[Draft], bool]:
    from pypoe.wiki.poe2.items import ItemsParser

    options = BuilderOptions(
        gem=args.gem,
        effect=args.effect,
        debug=args.debug,
        item_scope="gems",
        english_file_link=False,
    )
    command = BuilderCommand(ItemsParser, ItemsParser.export)
    source = command.open(".", options, context)
    if not isinstance(source, ItemsParser):
        raise TypeError("Expected the item parser.")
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
    return source.rr, base, selected, bool(reviews)


@final
class _PackageWriter:
    context: DataContext
    image_dir: Path
    package: Path
    variants: Sequence[RowLike]
    base_record: _RowLike
    index: Index
    written: dict[str, str]
    filenames: set[str]
    manifest: list[dict[str, object]]

    def __init__(
        self,
        context: DataContext,
        image_dir: Path,
        variants: Sequence[RowLike],
        base: DatRecord,
    ) -> None:
        index = context.file_system.index
        if index is None:
            raise ValueError("Gem packages need the pinned build's Bundles2 index")
        self.context = context
        self.image_dir = image_dir
        self.package = image_dir.parent
        self.variants = variants
        self.base_record = _record(base, "base item")
        self.index = index
        self.written = {}
        self.filenames = set()
        self.manifest = []

    def save_image(
        self, asset: str, upload_name: str, role: str, owner: str | None = None
    ) -> dict[str, str | None]:
        key = upload_name.casefold()
        if key in self.written and self.written[key] != asset:
            raise ValueError(f"Multiple textures map to {upload_name!r}")
        if key not in self.written:
            decode_dds(self.context.file_system.dds(asset)).save(
                self.image_dir / upload_name, format="PNG"
            )
            self.written[key] = asset
        return {
            "file": "images/" + upload_name,
            "game_path": asset,
            "role": role,
            "effect": owner,
        }

    def _variant(self, data: dict[str, object], skill_id: object) -> RowLike | None:
        return next(
            (
                variant
                for variant in self.variants
                if game_id(variant["GrantedEffect"]) == skill_id
                and game_id(variant) == data.get("gem_effect_id")
            ),
            None,
        )

    def _filename(self, data: dict[str, object], skill_id: object) -> tuple[str, str]:
        stem = asset_stem(str(data["name"]))
        if (stem + ".wiki").casefold() in self.filenames:
            stem = asset_stem(f"{stem} ({skill_id})")
        filename = stem + ".wiki"
        if filename.casefold() in self.filenames:
            raise ValueError(f"Multiple gem variants map to {filename!r}")
        self.filenames.add(filename.casefold())
        return stem, filename

    def _inventory_image(self, data: dict[str, object], stem: str) -> list[dict[str, str | None]]:
        visual = self.base_record["ItemVisualIdentity"]
        if not isinstance(visual, (DatRecord, Mapping)):
            return []
        path = visual["DDSFile"]
        if not isinstance(path, str) or not bool(path):
            return []
        try:
            record = self.index.get_file_record(path)
        except FileNotFoundError:
            console(f"Inventory texture is not in this build's index: {path}")
            return []
        if record.file_size < 0:
            raise ValueError(f"Invalid bundle record for {path}")
        image = self.save_image(path, stem + " inventory icon.png", "inventory_icon")
        data["inventory_icon"] = stem
        return [image]

    @staticmethod
    def _effects(variant: RowLike) -> tuple[_RowLike, ...]:
        variant_record = _record(variant, "gem variant")
        granted = _record(variant_record["GrantedEffect"], "GrantedEffect")
        additional = variant_record["AdditionalGrantedEffects"]
        if not isinstance(additional, (list, tuple)):
            raise TypeError("AdditionalGrantedEffects must be a sequence")
        extra_items = cast("list[object] | tuple[object, ...]", additional)
        return (granted, *(_record(item, "AdditionalGrantedEffects") for item in extra_items))

    def _effect_images(
        self, data: dict[str, object], stem: str, index: int, effect: _RowLike
    ) -> list[dict[str, str | None]]:
        active_value = effect["ActiveSkill"]
        effect_id = game_id(effect)
        if not isinstance(active_value, (DatRecord, Mapping)):
            return []
        active = _record(cast("object", active_value), "ActiveSkill")
        icon = active["Icon_DDSFile"]
        if not isinstance(icon, str):
            raise TypeError("ActiveSkill Icon_DDSFile must be a string")
        art_name = stem if index == 0 else asset_stem(f"{stem} ({effect_id})")
        images: list[dict[str, str | None]] = []
        for art in card_images(
            self.index,
            game_id(self.base_record) if index == 0 else "",
            art_name,
            icon,
            cover_ids=(game_id(active), effect_id),
        ):
            images.append(
                self.save_image(
                    art.asset,
                    art.filename,
                    art.field.removeprefix("skill_card_"),
                    effect_id,
                )
            )
            if index == 0 and art.field == "skill_card_icon":
                data["skill_icon"] = stem
            elif index == 0 and art.field == "skill_card_cover":
                data[art.field] = art.filename
        return images

    def _variant_images(
        self, data: dict[str, object], stem: str, variant: RowLike
    ) -> list[dict[str, str | None]]:
        images: list[dict[str, str | None]] = []
        for index, effect in enumerate(self._effects(variant)):
            images.extend(self._effect_images(data, stem, index, effect))
        return images

    def write_page(self, page: Draft) -> None:
        data = dict(page.fields or {})
        skill_id = data.get("skill_id")
        stem, filename = self._filename(data, skill_id)
        images = self._inventory_image(data, stem)
        variant = self._variant(data, skill_id)
        if variant is not None:
            images.extend(self._variant_images(data, stem, variant))
        page_text = format_item_infobox(data) + "\n"
        if (self.package / filename).write_text(page_text, encoding="utf-8") != len(page_text):
            raise OSError(f"Short write for {filename}")
        self.manifest.append(
            {
                "infobox": filename,
                "variant": data.get("gem_effect_id"),
                "effect": skill_id,
                "status": "review" if bool(page.hold) else "checked",
                "images": images,
            }
        )

    def write_manifest(self, build: str, digest: str) -> None:
        text = (
            json.dumps(
                {
                    "build": build,
                    "bundle_index_sha256": digest,
                    "metadata_id": game_id(self.base_record),
                    "gem_format": GEM_FORMAT,
                    "variants": self.manifest,
                },
                ensure_ascii=False,
                indent=2,
            )
            + "\n"
        )
        if (self.package / "manifest.json").write_text(text, encoding="utf-8") != len(text):
            raise OSError("Short write for manifest.json")


def _build_package(
    context: DataContext,
    temp: Path,
    variants: Sequence[RowLike],
    base: DatRecord,
    selected: Sequence[Draft],
) -> _PackageWriter:
    package = temp / "package"
    package.mkdir()
    image_dir = package / "images"
    image_dir.mkdir()
    writer = _PackageWriter(context, image_dir, variants, base)
    for page in selected:
        writer.write_page(page)
    return writer


def export_gem_package(args: GemPackageArgs) -> int:
    setup = _prepare_export(args)
    version = query = None
    if not (bool(setup.output) or bool(args.data_dir) or args.debug):
        query = gem_cache.query_key(args.gem, args.effect)
        version = gem_cache.fingerprint(setup.root, setup.patch.value, setup.language)
        if bool(cached := gem_cache.read(setup.root, version, query)):
            setup.destination.check()
            write_output(cached, setup.target, overwrite=False)
            return 0
    digest = pinned_index_sha256(setup.root, setup.patch)
    context = export_context.DataContext(str(setup.root), setup.language, setup.patch)
    if getattr(args, "all", False):
        if setup.output is None:
            raise ValueError("Choose --output-dir DIR for --all.")
        return _export_all(context, setup.output, digest, debug=args.debug)
    with _workspace(args, setup, context) as temp:
        rr, base, selected, reviewed = _build_drafts(context, args, setup.destination)
        if temp is None:
            text = "\n\n".join(page.text.rstrip() for page in selected)
            if bool(version) and bool(query) and not reviewed:
                gem_cache.store(setup.root, version, {query: text})
            write_output(text, setup.target, overwrite=False)
            return 0
        variants = gem_variants(rr, base)
        writer = _build_package(context, temp, variants, base, selected)
        writer.write_manifest(setup.patch.value, digest)
        setup.package_destination.check()
        if setup.output is None:
            raise ValueError("Choose --output-dir DIR for a gem package.")
        renamed = writer.package.rename(setup.output)
        if renamed != setup.output:
            raise OSError("Could not publish gem package")
    console(f"Gem package: {setup.output}")
    return 0
