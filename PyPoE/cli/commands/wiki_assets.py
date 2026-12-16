"""Build a local review folder for wiki artwork; publish only selected missing files."""

import argparse
import hashlib
import json
import sys
from collections import Counter, defaultdict
from dataclasses import replace
from io import BytesIO
from itertools import chain
from pathlib import Path
from tempfile import TemporaryDirectory

from PIL import Image

from PyPoE.cli.arguments import new_directory, require_new
from PyPoE.cli.cdn_filesystem import CdnFileSystem
from PyPoE.cli.commands.wiki_update import _credentials
from PyPoE.cli.data_paths import gem_source
from PyPoE.game.formats.common import ParserError
from PyPoE.game.formats.identity import Language
from PyPoE.game.source.builds import DEFAULT_BUILD, PatchVersion
from PyPoE.game.source.fetch import FetchGame
from PyPoE.game.source.manifest import pinned_index_sha256
from PyPoE.support.progress import report_progress
from PyPoE.wiki.images import decode_dds, flask_icon
from PyPoE.wiki.poe2.article import ArticleTemplate
from PyPoE.wiki.poe2.assets import Artwork, article_art, file_name
from PyPoE.wiki.poe2.parser import DataContext
from PyPoE.wiki.poe2.publishing.update_api import API_URL, WikiAPI, sign_in_reader


def _mapping(path: Path) -> list[Artwork]:
    pairs = json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=list)
    if (
        not isinstance(pairs, list)
        or not pairs
        or not all(isinstance(pair, tuple) for pair in pairs)
    ):
        raise ValueError("Expected a JSON object mapping PNG filenames to Art/...dds paths")
    return [Artwork(name, source, "explicit") for name, source in pairs]


def _batch(file: Path, patch: PatchVersion):
    count = 0
    with file.open(encoding="utf-8") as stream:
        for count, line in enumerate(stream, 1):
            row = json.loads(line)
            if (
                not isinstance(row, dict)
                or row.get("build") != patch.value
                or row.get("status") != "unheld"
                or row.get("hold")
                or row.get("match_only")
                or not all(
                    isinstance(row.get(k), str) and row[k].strip() for k in ("title", "text")
                )
            ):
                raise ValueError(
                    f"{file}:{count}: expected an unheld draft for build {patch.value}"
                )
            yield f"{file}:{count} ({row['title']})", row["text"]
    if not count:
        raise ValueError(f"Empty draft batch: {file}")


def _drafts(paths, patch):
    for path in paths:
        if path.is_file() and path.suffix == ".jsonl":
            yield from _batch(path, patch)
            continue
        files = sorted(path.rglob("*.wiki")) if path.is_dir() else [path]
        if not files:
            raise ValueError(f"No .wiki drafts in {path}")
        for file in files:
            yield str(file), file.read_text(encoding="utf-8")


def _render(fs, art):
    fs.index.get_file_record(art.path)
    image = decode_dds(fs.dds(art.path))
    if art.role == "flask":
        if image.width < 315 or image.height < 212:
            raise ValueError("Not a three-layer flask texture")
        image = flask_icon(image.convert("RGBA"), 105, 212)
    buf = BytesIO()
    image.save(buf, format="PNG")
    return buf.getvalue(), image.size


def _compare_png(api, url, remote, data):
    # File digests also cover compression and metadata, not just the artwork.
    if not url:
        raise ValueError("Wiki image URL unavailable")
    raw = api.image_bytes(url, remote)
    with (
        Image.open(BytesIO(raw), formats=["PNG"]) as wiki,
        Image.open(BytesIO(data), formats=["PNG"]) as client,
    ):
        if getattr(wiki, "is_animated", False) or wiki.width * wiki.height > 8_388_608:
            raise ValueError("Cannot compare an animated or oversized image")
        return (
            wiki.size == client.size
            and wiki.convert("RGBA").tobytes() == client.convert("RGBA").tobytes()
        )


def _stage(
    folder,
    api,
    context,
    pages,
    drafts,
    mappings,
    check_existing,
    keep_identical=False,
    shared_icons=None,
    image_index=None,
    links=None,
):
    shared_icons = shared_icons or {}
    shared_names = set(shared_icons.values())
    owners = defaultdict(set)
    sources = defaultdict(set)
    issues = []
    for owner, name in api.linked_images(pages) if links is None else links:
        owners[file_name(name)].add(owner)

    def add(owner, art):
        name = file_name(art.name)
        owners[name].add(owner)
        sources[name].add((art.path, art.role))

    for path in mappings:
        for art in _mapping(path):
            add(str(path), art)
    for owner, text in drafts:
        try:
            target = shared_icons.get(owner)
            if target:
                # The editor approved this specific shared link. Re-resolve
                # every contributing default texture from the current client.
                article = ArticleTemplate.read(text)
                if "inventory_icon" in article.params:
                    article.template.remove("inventory_icon")
                text = str(article.code)
            found = list(article_art(context.rr, context.file_system.index, text))
            if target:
                if sum(a.role in {"inventory_icon", "flask"} for a in found) != 1:
                    raise ValueError(f"No unique client inventory icon for {owner}")
                found = [
                    replace(art, name=target) if art.role in {"inventory_icon", "flask"} else art
                    for art in found
                ]
            if not found:
                issues.append(
                    [owner, "No automatic client artwork; use --mapping for missing files"]
                )
            for art in found:
                add(owner, art)
        except ValueError as exc:
            if owner in shared_icons:
                raise ValueError(f"Cannot verify the shared icon for {owner}: {exc}") from exc
            issues.append([owner, str(exc)])
    urls = {}
    # A missing index entry can still be a redirect or reserved File: page.
    states = {}
    if image_index is not None and not check_existing and len(owners) > api.title_limit:
        image_index.update(api.image_index(preview=True))
        states.update((name, image_index[name]) for name in owners if name in image_index)
    unresolved = sorted(owners.keys() - states.keys())
    if unresolved:
        states.update(api.file_states(unresolved, urls=urls if check_existing else None))
    images = folder / "images"
    images.mkdir()
    files = []
    for number, name in enumerate(sorted(owners)):
        report_progress("Checking artwork", number, len(owners), "files")
        remote = states[name]
        row = {
            "name": name,
            "owners": sorted(owners[name]),
            "remote_sha1": remote,
            "sources": sorted(sources[name]),
        }
        files.append(row)
        shared = name in shared_names
        if len(sources[name]) > 1 and not shared:
            row["status"] = "conflict"
        elif remote == "":
            row["status"] = "reserved"
        elif remote and not shared and (not check_existing or not sources[name]):
            row["status"] = "present"
        elif not sources[name]:
            row["status"] = "unmapped"
        else:
            path, role = row["sources"][0]
            try:
                data, size = _render(context.file_system, Artwork(name, path, role))
                if shared:
                    for other, other_role in row["sources"][1:]:
                        pixels, _ = _render(context.file_system, Artwork(name, other, other_role))
                        if data != pixels:
                            raise ValueError("The selected icons are no longer identical.")
                    # A single verified rendering supplies the upload.
                    row["sources"] = [(path, role)]
            except (ValueError, OSError, ParserError, NotImplementedError) as exc:
                row.update(status="unavailable", error=str(exc))
                continue
            sha1 = hashlib.sha1(data, usedforsecurity=False).hexdigest()
            status = "missing" if remote is None else "identical"
            if remote and remote != sha1:
                try:
                    matches = _compare_png(api, urls.get(name), remote, data)
                except (OSError, ValueError, Image.DecompressionBombError) as exc:
                    status = "present"
                    row["error"] = f"Pixels not compared: {exc}"
                else:
                    status = "pixel_match" if matches else "pixel_mismatch"
            row.update(
                status=status,
                dimensions=size,
                sha1=sha1,
                sha256=hashlib.sha256(data).hexdigest(),
            )
            if keep_identical or row["status"] != "identical":
                with (images / name).open("xb") as f:
                    f.write(data)
    return files, issues


def stage_assets(
    api,
    root,
    patch,
    output,
    pages,
    *,
    drafts=(),
    mappings=(),
    allow_download=False,
    check_existing=False,
    keep_identical=False,
    proposals=(),
    shared_icons=None,
    image_index=None,
    links=None,
    log=print,
):
    require_new(output)
    digest = pinned_index_sha256(root, patch)
    with new_directory(output) as folder, TemporaryDirectory(dir=folder) as temp:
        context = DataContext(str(root), Language("English"), patch)
        context.file_system = CdnFileSystem(
            root, Path(temp), FetchGame.POE2.cdn_url(patch) if allow_download else None
        )
        texts = [(p.title, p.text) for p in pages]
        files, issues = _stage(
            folder,
            api,
            context,
            pages,
            chain(texts, proposals, _drafts(drafts, patch)),
            mappings,
            check_existing,
            keep_identical,
            shared_icons,
            image_index,
            links,
        )
        plan = {
            "format": 1,
            "wiki": API_URL,
            "build": patch.value,
            "index_sha256": digest,
            "revisions": {p.title: p.revision for p in pages},
            "issues": issues,
            "files": files,
        }
        raw = (json.dumps(plan, ensure_ascii=False, indent=2) + "\n").encode()
        (folder / "plan.json").write_bytes(raw)
    counts = Counter(r["status"] for r in files)
    log(
        f"Asset preview: {dict(counts)}, {len(issues)} source notes. See {output / 'plan.json'}. No uploads."
    )
    for row in files:
        if row["status"] == "missing":
            log(f"  Missing: {row['name']}")
    return plan, hashlib.sha256(raw).hexdigest()


def preview(args: argparse.Namespace) -> int:
    if not (args.pages or args.draft or args.mapping):
        raise ValueError("Choose wiki pages, --draft files or --mapping JSON")
    require_new(args.output_dir)
    if not args.data_dir and not args.patch:
        args.patch = DEFAULT_BUILD
    root, patch = gem_source(args)
    api = WikiAPI()
    with api.session:
        if args.login_reader:
            sign_in_reader(api)
        pages = []
        links = set()
        for title, page in api.snapshots(args.pages, images=links).items():
            if not page or page.missing:
                raise ValueError(f"{title!r} is missing; use --draft for new articles")
            pages.append(page)
        stage_assets(
            api,
            root,
            patch,
            args.output_dir,
            pages,
            links=links,
            drafts=args.draft,
            mappings=args.mapping,
            allow_download=args.allow_download,
            check_existing=args.check_existing,
        )
    return 0


def read_image(folder, row):
    if file_name(row["name"]) != row["name"]:
        raise ValueError("Invalid image name")
    path = folder / "images" / row["name"]
    if path.is_symlink() or path.parent.is_symlink():
        raise ValueError(f"Refusing image symlink: {path}")
    data = path.read_bytes()
    if (
        hashlib.sha256(data).hexdigest() != row["sha256"]
        or hashlib.sha1(data, usedforsecurity=False).hexdigest() != row["sha1"]
    ):
        raise ValueError(f"Image changed since preview: {path}")
    with Image.open(BytesIO(data), formats=["PNG"]) as image:
        image.verify()
    return data


def _apply(api, folder, selection, interactive):
    apply_assets(api, folder, selection, authorize=lambda: api.login(*_credentials(interactive)))


def load_plan(folder):
    raw = (folder / "plan.json").read_bytes()
    plan = json.loads(raw)
    if not isinstance(plan, dict):
        raise ValueError("Invalid asset preview")
    if plan["format"] != 1 or plan["wiki"] != API_URL:
        raise ValueError("Not a PoE2Wiki asset preview")
    PatchVersion(plan["build"])
    return plan, hashlib.sha256(raw).hexdigest()


def require_distinct_images(rows):
    """Different filenames do not justify uploading the same file more than once."""
    seen = {}
    for row in rows:
        name = row["name"]
        other = seen.setdefault(row["sha256"], name)
        if other != name:
            raise ValueError(
                f"Identical PNGs: {other} and {name}. Choose one filename and reuse it."
            )


def apply_assets(
    api,
    folder,
    selection,
    *,
    authorize,
    digest=None,
    log=print,
    verified=None,
    batch_size=25,
):
    """Revalidate the reviewed plan and its selected images before obtaining an edit token."""
    if not 1 <= batch_size <= 50:
        raise ValueError("Verify between 1 and 50 uploads at a time.")
    plan, current_digest = load_plan(folder)
    if digest is not None and digest != current_digest:
        raise ValueError("Asset plan changed. Reopen the preview before uploading.")
    build = PatchVersion(plan["build"])
    selected = {file_name(name) for name in selection}
    pending = {}
    seen = set()
    for row in plan["files"]:
        name = file_name(row["name"])
        if name != row["name"] or name in seen:
            raise ValueError(f"Invalid or repeated filename {name}")
        seen.add(name)
        if row["status"] != "missing" or (selected and name not in selected):
            continue
        if row["remote_sha1"] is not None or not name.endswith(".png") or len(row["sources"]) != 1:
            raise ValueError(f"Not a missing client PNG: {name}")
        read_image(folder, row)
        pending[name] = row
    if selected - pending.keys():
        raise ValueError("Select only missing filenames in this plan")
    if not pending:
        log("No missing files selected.")
        return
    for title, page in api.snapshots(plan["revisions"]).items():
        if (
            page is None
            or page.missing
            or page.revision != plan["revisions"][title]
            or page.title != title
        ):
            raise ValueError(f"{title} changed; preview assets again")
    for name, current in api.file_states(pending).items():
        if current == pending[name]["sha1"]:
            del pending[name]
            if verified:
                verified(name)
        elif current is not None:
            raise ValueError(f"{name} is no longer missing; preview again")
    if not pending:
        log("All selected files are already present.")
        return
    require_distinct_images(pending.values())
    # For larger selections, check all hashes against one fresh listing. A
    # preview index is never authoritative for publishing. MediaWiki's own
    # duplicate warnings remain enabled for races after this check.
    by_hash = {}
    if len(pending) >= 5 and api.list_limit == 5000:
        for filename, digest in api.image_index().items():
            by_hash.setdefault(digest, filename)
    for name, row in pending.items():
        match = by_hash.get(row["sha1"]) if by_hash else api.image_for_sha1(row["sha1"])
        if match:
            raise ValueError(
                f"{name} already exists as File:{match}. Reuse it or review the article links."
            )
    authorize()
    names = list(pending)
    for start in range(0, len(names), batch_size):
        saved = []
        try:
            for i, name in enumerate(names[start : start + batch_size], start):
                report_progress("Uploading artwork", i, len(names), "files", detail=name)
                api.upload_png(name, read_image(folder, pending[name]), build.value)
                saved.append(name)
        finally:
            # Even a failed upload can follow successful ones. Record only
            # confirmed matches, and never retry an uncertain write.
            if saved:
                states = api.file_states(saved)
                failed = []
                for name in saved:
                    if states.get(name) != pending[name]["sha1"]:
                        failed.append(name)
                        continue
                    if verified:
                        verified(name)
                    log(f"Uploaded and verified File:{name}")
                if failed:
                    raise ValueError(
                        f"Cannot verify {', '.join(failed)} after upload. Inspect the wiki before retrying."
                    )


def upload(args: argparse.Namespace) -> int:
    api = WikiAPI()
    with api.session:
        try:
            _apply(
                api,
                args.folder,
                args.file,
                not args.no_input and sys.stdin.isatty() and sys.stdout.isatty(),
            )
        except (KeyError, TypeError, IndexError) as exc:
            raise ValueError("Invalid asset plan or wiki response") from exc
    return 0
