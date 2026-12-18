"""Build a local review folder for wiki artwork; publish only selected missing files."""

import hashlib
import json
import re
from collections import Counter, defaultdict
from dataclasses import dataclass, replace
from io import BytesIO
from itertools import chain
from pathlib import Path
from tempfile import TemporaryDirectory

from PIL import Image

from PyPoE.export.context import DataContext
from PyPoE.export.draft import ItemKey
from PyPoE.game.formats.common import ParserError
from PyPoE.game.formats.identity import Language
from PyPoE.game.installation import matching_steam_client
from PyPoE.game.source.builds import PatchVersion
from PyPoE.game.source.cdn_filesystem import CdnFileSystem
from PyPoE.game.source.fetch import FetchGame
from PyPoE.game.source.manifest import pinned_index_sha256
from PyPoE.support.atomic import new_directory, require_new
from PyPoE.support.progress import report_progress
from PyPoE.wiki.assets import Artwork, article_art, file_name
from PyPoE.wiki.images import decode_dds, flask_icon
from PyPoE.wiki.poe2.article import ArticleTemplate, article_fields
from PyPoE.wiki.sites import POE2, Site


def _mapping(path: Path) -> list[Artwork]:
    pairs = json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=list)
    if (
        not isinstance(pairs, list)
        or not pairs
        or not all(isinstance(pair, tuple) for pair in pairs)
    ):
        msg = "Expected a JSON object mapping PNG filenames to Art/...dds paths"
        raise ValueError(msg)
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
                or any(row.get(k) for k in ("hold", "review", "match_only", "local_only"))
                or not all(
                    isinstance(row.get(k), str) and row[k].strip() for k in ("title", "text")
                )
            ):
                msg = f"{file}:{count}: expected an unheld draft for build {patch.value}"
                raise ValueError(msg)
            yield f"{file}:{count} ({row['title']})", row["text"]
    if not count:
        msg = f"Empty draft batch: {file}"
        raise ValueError(msg)


_SPLIT_ARTICLES = (
    "area_",
    "incursion_room_",
    "item_",
    "map_",
    "mastery_",
    "passive_skill_",
    "skill_",
)


def _draft_files(path: Path):
    if path.is_symlink():
        msg = f"{path}: select the original draft, not a symlink"
        raise ValueError(msg)
    if not path.is_dir():
        if path.stem.endswith(" - review"):
            msg = f"{path}: resolve the draft's review issues before checking artwork"
            raise ValueError(msg)
        return [path]
    files = sorted(
        file
        for file in path.rglob("*")
        if (
            file.suffix == ".wiki"
            or (file.suffix == ".txt" and file.name.startswith(_SPLIT_ARTICLES))
        )
        and not file.stem.endswith(" - review")
        and not file.is_symlink()
        and file.is_file()
    )
    if not files:
        msg = f"No unheld .wiki or exported .txt drafts in {path}"
        raise ValueError(msg)
    return files


def _gem_checks(folder, patch, game, digest):
    """Bind package and bulk gem drafts to client identities, not display filenames."""
    checks = {}
    for name in ("manifest.json", "gems.json"):
        path = folder / name
        if not path.is_file():
            continue
        try:
            report = json.loads(path.read_text(encoding="utf-8"))
        except json.JSONDecodeError as exc:
            msg = f"{path}: malformed gem export metadata"
            raise ValueError(msg) from exc
        package = name == "manifest.json"
        marker = "gem_format" if package else "audit_version"
        if not isinstance(report, dict):
            msg = f"{path}: expected a gem export object"
            raise ValueError(msg)
        if marker not in report:
            msg = f"{path}: missing {marker}; regenerate with pypoe gem package"
            raise ValueError(msg)
        if (
            game != 2
            or report.get("build") != patch.value
            or not report.get("bundle_index_sha256")
            or (digest is not None and report["bundle_index_sha256"] != digest)
        ):
            msg = f"{path}: expected PoE 2 gem drafts for the pinned build {patch.value}"
            raise ValueError(msg)
        if not package:
            from PyPoE.wiki.poe2.gems.comparison import Baseline

            baseline = Baseline.parse(report, "English")
            if checks.keys() & baseline.artwork.keys():
                msg = f"{path}: duplicate gem identity across package and audit"
                raise ValueError(msg)
            checks.update(baseline.artwork)
            continue
        rows = report.get("variants")
        if not isinstance(rows, list) or not rows:
            msg = f"{path}: incomplete gem export"
            raise ValueError(msg)
        for row in rows:
            if not isinstance(row, dict) or row.get("status") not in (
                "checked",
                "review",
                "internal",
            ):
                msg = f"{path}: missing review status; regenerate with pypoe gem package"
                raise ValueError(msg)
            metadata = report.get("metadata_id")
            if not isinstance(metadata, str) or not all(
                isinstance(row.get(key, False), str | None) for key in ("variant", "effect")
            ):
                msg = f"{path}: missing gem identity"
                raise ValueError(msg)
            key = ItemKey(metadata, row["effect"] or "", row["variant"] or "")
            if key in checks:
                msg = f"{path}: duplicate gem identity {key}"
                raise ValueError(msg)
            checks[key] = (
                row["status"] == "checked"
                and not row.get("findings")
                and not row.get("internal_reason")
            )
    return checks


def _drafts(paths, patch, *, game=2, digest=None):
    gems = {}
    for path in paths:
        files = _draft_files(path)
        numbered = {f.parent for f in files if re.fullmatch(r"\d{5,}_.*\.wiki", f.name)}
        for folder in sorted({file.parent for file in files}):
            if (folder / "pages.stream").is_file() or (
                folder in numbered and (folder / "pages.jsonl").is_file()
            ):
                msg = (
                    f"{folder}: batch export does not bind drafts to a build; "
                    "use a resource's --output-dir for artwork"
                )
                raise ValueError(msg)
            if folder not in gems:
                gems[folder] = _gem_checks(folder, patch, game, digest)
        found = False
        for file in files:
            if file.suffix == ".jsonl":
                yield from _batch(file, patch)
            else:
                text = file.read_text(encoding="utf-8")
                if checks := gems[file.parent]:
                    key = ItemKey.from_fields(article_fields(text))
                    if key not in checks:
                        msg = f"{file}: draft does not match its gem export"
                        raise ValueError(msg)
                    if not checks[key]:
                        if path.is_dir():
                            continue
                        msg = f"{file}: resolve the gem review before checking artwork"
                        raise ValueError(msg)
                yield str(file), text
            found = True
        if not found:
            msg = f"No unheld drafts in {path}"
            raise ValueError(msg)


def _render(context, art):
    fs = context.file_system
    fs.index.get_file_record(art.path)
    image = decode_dds(fs.dds(art.path))
    if context.game == 1:
        from PyPoE.wiki.poe1.assets import compose

        image = compose(context, art, image)
    elif art.role == "flask":
        if image.width < 315 or image.height < 212:
            msg = "Not a three-layer flask texture"
            raise ValueError(msg)
        image = flask_icon(image.convert("RGBA"), 105, 212)
    buf = BytesIO()
    image.save(buf, format="PNG")
    return buf.getvalue(), image.size


@dataclass(frozen=True, slots=True)
class PixelHashes:
    size: tuple[int, int]
    outline: bytes
    alpha: bytes
    rgba: bytes

    def difference(self, other: "PixelHashes") -> str:
        for field, kind in (
            ("size", "size"),
            ("outline", "outline"),
            ("alpha", "opacity"),
            ("rgba", "color"),
        ):
            if getattr(self, field) != getattr(other, field):
                return kind
        return ""


def pixel_hashes(data: bytes) -> PixelHashes:
    """Fingerprint visible pixels independently of file compression or palette."""
    with Image.open(BytesIO(data), formats=["PNG"]) as source:
        if getattr(source, "is_animated", False) or source.width * source.height > 8_388_608:
            msg = "Cannot compare an animated or oversized image"
            raise ValueError(msg)
        image = source.convert("RGBA")
        alpha = image.getchannel("A")
        hidden = alpha.point([255] + [0] * 255)
        image.paste((0, 0, 0, 0), mask=hidden)
        return PixelHashes(
            image.size,
            hashlib.sha256(hidden.tobytes()).digest(),
            hashlib.sha256(alpha.tobytes()).digest(),
            hashlib.sha256(image.tobytes()).digest(),
        )


def pixel_change(data: bytes, raw: bytes) -> str:
    """Classify visible RGBA differences without a tolerance for small changes."""
    return pixel_hashes(data).difference(pixel_hashes(raw))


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
    supplied=(),
    attachments=None,
    previous=None,
    report_empty=True,
):
    shared_icons = shared_icons or {}
    shared_names = set(shared_icons.values())
    owners = defaultdict(set)
    targets = defaultdict(set)
    sources = defaultdict(set)
    issues = []
    for owner, name in api.linked_images(pages) if links is None else links:
        owners[file_name(name)].add(owner)

    def add(owner, art):
        name = file_name(art.name)
        owners[name].add(owner)
        targets[name].add(owner)
        sources[name].add(art.source)

    for art in supplied:
        add("client", art)
    for path in mappings:
        for art in _mapping(path):
            add(str(path), art)
    for owner, text in drafts:
        if attachments and owner in attachments:
            role, files = attachments[owner]
            for name, path in files:
                try:
                    add(owner, Artwork(name, path, role))
                except ValueError as exc:
                    issues.append([owner, str(exc)])
            continue
        try:
            target = shared_icons.get(owner)
            if target:
                # The editor approved this specific shared link. Re-resolve
                # every contributing default texture from the current client.
                article = ArticleTemplate.read(text)
                if "inventory_icon" in article.params:
                    article.template.remove("inventory_icon")
                text = str(article.code)
            found = list(article_art(context, text))
            if target:
                if sum(a.role in {"inventory_icon", "flask"} for a in found) != 1:
                    msg = f"No unique client inventory icon for {owner}"
                    raise ValueError(msg)
                found = [
                    replace(art, name=target) if art.role in {"inventory_icon", "flask"} else art
                    for art in found
                ]
            if not found and report_empty:
                issues.append(
                    [owner, "No automatic client artwork; use --mapping for missing files"]
                )
            for art in found:
                add(owner, art)
        except (ValueError, LookupError, OSError, ParserError) as exc:
            if owner in shared_icons:
                msg = f"Cannot verify the shared icon for {owner}: {exc}"
                raise ValueError(msg) from exc
            issues.append([owner, str(exc)])
    urls = {}
    # A missing index entry can still be a redirect or reserved File: page.
    states = {}
    bulk = previous is not None and previous.bulk
    if image_index is not None and (not check_existing or bulk) and len(owners) > api.title_limit:
        image_index.update(api.image_index(preview=True))
        states.update((name, image_index[name]) for name in owners if name in image_index)
    unresolved = sorted(owners.keys() - states.keys())
    if unresolved:
        states.update(
            api.file_states(unresolved, urls=urls if check_existing and not bulk else None)
        )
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
        if targets[name] and targets[name] != owners[name]:
            # Linked pictures also include other articles' icons, for example
            # the full currency table transcluded on an item page.
            row["targets"] = sorted(targets[name])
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
            source = row["sources"][0]
            try:
                data, size = _render(context, Artwork(name, *source))
                if shared:
                    for other in row["sources"][1:]:
                        pixels, _ = _render(context, Artwork(name, *other))
                        if data != pixels:
                            msg = "The selected icons are no longer identical."
                            raise ValueError(msg)
                    # A single verified rendering supplies the upload.
                    row["sources"] = [source]
            except (ValueError, LookupError, OSError, ParserError, NotImplementedError) as exc:
                row.update(status="unavailable", error=str(exc))
                continue
            sha1 = hashlib.sha1(data, usedforsecurity=False).hexdigest()
            status = "missing" if remote is None else "identical"
            if remote and remote != sha1:
                try:
                    if previous is not None:
                        difference, original = previous.compare(
                            name, remote, data, api, urls.get(name)
                        )
                    else:
                        if not (url := urls.get(name)):
                            msg = "Wiki image URL unavailable"
                            raise ValueError(msg)
                        original = api.image_bytes(url, remote)
                        difference = pixel_change(data, original)
                except (OSError, ValueError, LookupError, Image.DecompressionBombError) as exc:
                    # The files differ. A failed pixel check proves neither a match
                    # nor a visual change and cannot authorize replacing the file.
                    status = "different"
                    row["error"] = "Pixels not compared: " + str(exc).removeprefix(
                        "Pixels not compared: "
                    )
                else:
                    status = "pixel_mismatch" if difference else "pixel_match"
                    if difference:
                        row["pixel_change"] = difference
                        originals = folder / "wiki" / "images"
                        originals.mkdir(parents=True, exist_ok=True)
                        (originals / name).write_bytes(original)
                        row["wiki_sha256"] = hashlib.sha256(original).hexdigest()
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
    supplied=(),
    attachments=None,
    previous=None,
    report_empty=True,
    log=print,
):
    require_new(output)
    digest = pinned_index_sha256(root, patch)
    with new_directory(output) as folder, TemporaryDirectory(dir=folder) as temp:
        site = api.site
        context = DataContext(str(root), Language("English"), patch, game=site.game)
        context.file_system = CdnFileSystem(
            root,
            Path(temp),
            FetchGame(site.game).cdn_url(patch) if allow_download else None,
            fallback=matching_steam_client(root, site.game, digest),
        )
        texts = [(p.title, p.text) for p in pages]
        files, issues = _stage(
            folder,
            api,
            context,
            pages,
            chain(texts, proposals, _drafts(drafts, patch, game=site.game, digest=digest)),
            mappings,
            check_existing,
            keep_identical,
            shared_icons,
            image_index,
            links,
            supplied,
            attachments,
            previous=previous,
            report_empty=report_empty,
        )
        plan = {
            "format": 1,
            "wiki": site.api,
            "build": patch.value,
            "index_sha256": digest,
            "revisions": {p.title: p.revision for p in pages},
            "issues": issues,
            "files": files,
        }
        plan_digest = write_plan(folder, plan)
    counts = Counter(r["status"] for r in files)
    log(
        f"Asset preview: {dict(counts)}, {len(issues)} source notes. See {output / 'plan.json'}. No uploads."
    )
    for row in files:
        if row["status"] == "missing":
            log(f"  Missing: {row['name']}")
    return plan, plan_digest


def write_plan(folder, plan):
    raw = (json.dumps(plan, ensure_ascii=False, indent=2) + "\n").encode()
    with (folder / "plan.json").open("xb") as stream:
        stream.write(raw)
    return hashlib.sha256(raw).hexdigest()


def read_image(folder, row):
    if file_name(row["name"]) != row["name"]:
        msg = "Invalid image name"
        raise ValueError(msg)
    path = folder / "images" / row["name"]
    if path.is_symlink() or path.parent.is_symlink() or folder.is_symlink():
        msg = f"Refusing image symlink: {path}"
        raise ValueError(msg)
    data = path.read_bytes()
    if (
        hashlib.sha256(data).hexdigest() != row["sha256"]
        or hashlib.sha1(data, usedforsecurity=False).hexdigest() != row["sha1"]
    ):
        msg = f"Image changed since preview: {path}"
        raise ValueError(msg)
    with Image.open(BytesIO(data), formats=["PNG"]) as image:
        image.verify()
    return data


def load_plan(folder, site: Site = POE2):
    raw = (folder / "plan.json").read_bytes()
    plan = json.loads(raw)
    if not isinstance(plan, dict):
        msg = "Invalid asset preview"
        raise ValueError(msg)
    if plan["format"] != 1 or plan["wiki"] != site.api:
        msg = f"Expected an asset preview for {site.domain}."
        raise ValueError(msg)
    PatchVersion(plan["build"])
    return plan, hashlib.sha256(raw).hexdigest()


def require_distinct_images(rows):
    """Different filenames do not justify uploading the same file more than once."""
    seen = {}
    for row in rows:
        name = row["name"]
        other = seen.setdefault(row["sha256"], name)
        if other != name:
            msg = f"Identical PNGs: {other} and {name}. Choose one filename and reuse it."
            raise ValueError(msg)


def check_uploads(api, folder, selection, digest, build):
    """Check every reviewed PNG and wiki revision before any upload."""
    plan, current_digest = load_plan(folder, api.site)
    if digest != current_digest or plan["build"] != build:
        msg = "Asset plan changed. Reopen the preview before uploading."
        raise ValueError(msg)
    selected = {file_name(name) for name in selection}
    pending = {}
    seen = set()
    for row in plan["files"]:
        name = file_name(row["name"])
        if name != row["name"] or name in seen:
            msg = f"Invalid or repeated filename {name}"
            raise ValueError(msg)
        seen.add(name)
        if row["status"] != "missing" or name not in selected:
            continue
        if row["remote_sha1"] is not None or not name.endswith(".png") or len(row["sources"]) != 1:
            msg = f"Not a missing client PNG: {name}"
            raise ValueError(msg)
        read_image(folder, row)
        pending[name] = row
    if selected - pending.keys():
        msg = "Select only missing filenames in this plan"
        raise ValueError(msg)
    if not pending:
        return {}
    pages = api.snapshots(plan["revisions"]) if plan["revisions"] else {}
    if set(pages) != set(plan["revisions"]):
        msg = "Incomplete article lookups for the reviewed artwork."
        raise ValueError(msg)
    for title, page in pages.items():
        if (
            page is None
            or page.missing
            or page.revision != plan["revisions"][title]
            or page.title != title
        ):
            msg = f"{title} changed; preview assets again"
            raise ValueError(msg)
    states = api.file_states(pending)
    if set(states) != set(pending):
        msg = "Incomplete file lookup."
        raise ValueError(msg)
    for name, current in states.items():
        if current == pending[name]["sha1"]:
            del pending[name]
        elif current is not None:
            msg = f"{name} is no longer missing; preview again"
            raise ValueError(msg)
    if not pending:
        return {}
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
            msg = f"{name} already exists as File:{match}. Reuse it or review the article links."
            raise ValueError(msg)
    return pending
