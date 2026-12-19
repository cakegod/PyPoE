"""Build a local review folder for wiki artwork; publish only selected missing files."""

from __future__ import annotations

import hashlib
import json
import re
from collections import Counter, defaultdict
from dataclasses import dataclass, replace
from io import BytesIO
from itertools import chain
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import TYPE_CHECKING, Protocol, TypedDict, TypeGuard, cast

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
from PyPoE.wiki.assets import article_art
from PyPoE.wiki.images import Artwork, decode_dds, file_name, flask_icon
from PyPoE.wiki.poe2.article import ArticleTemplate, article_fields
from PyPoE.wiki.sites import POE2, Site

__all__ = [
    "Artwork",
    "ArtworkFile",
    "AssetPlan",
    "ComparisonCache",
    "PixelHashes",
    "article_art",
    "check_uploads",
    "drafts",
    "load_plan",
    "pixel_change",
    "pixel_hashes",
    "read_image",
    "require_distinct_images",
    "stage",
    "stage_assets",
    "write_plan",
]

PAIR_SIZE = 2
POE2_GAME = 2
FLASK_MIN_WIDTH = 315
FLASK_MIN_HEIGHT = 212
MAX_IMAGE_PIXELS = 8_388_608
BULK_HASH_THRESHOLD = 5
MAX_LIST_LIMIT = 5000

if TYPE_CHECKING:
    from collections.abc import Callable, Iterable, Iterator, Mapping, Sequence

    from PyPoE.wiki.api import Snapshot, WikiAPI


class ArtworkFile(TypedDict, total=False):
    name: str
    owners: list[str]
    remote_sha1: str | None
    sources: list[tuple[str, ...] | list[str]]
    targets: list[str]
    status: str
    error: str
    dimensions: tuple[int, int]
    sha1: str
    sha256: str
    pixel_change: str
    wiki_sha256: str


class AssetPlan(TypedDict):
    format: int
    wiki: str
    build: str
    index_sha256: str
    revisions: dict[str, int]
    issues: list[list[str]]
    files: Sequence[Mapping[str, object]]


class ComparisonCache(Protocol):
    bulk: bool

    def compare(
        self, name: str, remote: str, data: bytes, api: WikiAPI, url: str | None
    ) -> tuple[str, bytes | None]: ...


def _is_dict(value: object) -> TypeGuard[dict[object, object]]:
    return isinstance(value, dict)


def _is_list(value: object) -> TypeGuard[list[object]]:
    return isinstance(value, list)


def _json_value(text: str | bytes, *, pairs: bool = False) -> object:
    return cast("object", json.loads(text, object_pairs_hook=list if pairs else None))


def _object(value: object, error: str) -> dict[str, object]:
    if not _is_dict(value):
        raise ValueError(error)
    result: dict[str, object] = {}
    for key, item in value.items():
        if not isinstance(key, str):
            raise ValueError(error)
        result[key] = item
    return result


def _mapping(path: Path) -> list[Artwork]:
    pairs = _json_value(path.read_text(encoding="utf-8"), pairs=True)
    if not _is_list(pairs) or not pairs:
        msg = "Expected a JSON object mapping PNG filenames to Art/...dds paths"
        raise ValueError(msg)
    artworks: list[Artwork] = []
    for pair in pairs:
        if not isinstance(pair, (list, tuple)):
            msg = "Expected a JSON object mapping PNG filenames to Art/...dds paths"
            raise ValueError(msg)
        items = cast("Sequence[object]", pair)
        if len(items) != PAIR_SIZE:
            msg = "Expected a JSON object mapping PNG filenames to Art/...dds paths"
            raise ValueError(msg)
        first, second = items[0], items[1]
        if not isinstance(first, str) or not isinstance(second, str):
            msg = "Expected a JSON object mapping PNG filenames to Art/...dds paths"
            raise ValueError(msg)
        artworks.append(Artwork(first, second, "explicit"))
    return artworks


def _batch(file: Path, patch: PatchVersion) -> Iterator[tuple[str, str]]:
    count = 0
    with file.open(encoding="utf-8") as stream:
        for count, line in enumerate(stream, 1):
            error = f"{file}:{count}: expected an unheld draft for build {patch.value}"
            row = _object(_json_value(line), error)
            title, text = row.get("title"), row.get("text")
            if (
                row.get("build") != patch.value
                or row.get("status") != "unheld"
                or any(row.get(k) for k in ("hold", "review", "match_only", "local_only"))
                or not isinstance(title, str)
                or not title.strip()
                or not isinstance(text, str)
                or not text.strip()
            ):
                raise ValueError(error)
            yield f"{file}:{count} ({title})", text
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


def _draft_files(path: Path) -> list[Path]:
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


def _gem_checks(
    folder: Path, patch: PatchVersion, game: int, digest: str | None
) -> dict[ItemKey, bool]:
    """Bind package and bulk gem drafts to client identities, not display filenames.

    Returns:
        The computed value.

    Raises:
        ValueError: Raised for invalid or unsupported input."""
    checks: dict[ItemKey, bool] = {}
    for name in ("manifest.json", "gems.json"):
        path = folder / name
        if not path.is_file():
            continue
        try:
            report = _object(
                _json_value(path.read_text(encoding="utf-8")),
                f"{path}: expected a gem export object",
            )
        except json.JSONDecodeError as exc:
            msg = f"{path}: malformed gem export metadata"
            raise ValueError(msg) from exc
        package = name == "manifest.json"
        marker = "gem_format" if package else "audit_version"
        if marker not in report:
            msg = f"{path}: missing {marker}; regenerate with pypoe gem package"
            raise ValueError(msg)
        if (
            game != POE2_GAME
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
        if not _is_list(rows) or not rows:
            msg = f"{path}: incomplete gem export"
            raise ValueError(msg)
        for row in rows:
            fields = _object(row, f"{path}: incomplete gem export")
            status = fields.get("status")
            if status not in {"checked", "review", "internal"}:
                msg = f"{path}: missing review status; regenerate with pypoe gem package"
                raise ValueError(msg)
            metadata = report.get("metadata_id")
            variant, effect = fields.get("variant"), fields.get("effect")
            if (
                not isinstance(metadata, str)
                or not isinstance(variant, (str, type(None)))
                or not isinstance(effect, (str, type(None)))
            ):
                msg = f"{path}: missing gem identity"
                raise ValueError(msg)
            key = ItemKey(metadata, effect or "", variant or "")
            if key in checks:
                msg = f"{path}: duplicate gem identity {key}"
                raise ValueError(msg)
            checks[key] = (
                status == "checked"
                and not fields.get("findings")
                and not fields.get("internal_reason")
            )
    return checks


def drafts(
    paths: Iterable[Path], patch: PatchVersion, *, game: int = 2, digest: str | None = None
) -> Iterator[tuple[str, str]]:
    gems: dict[Path, dict[ItemKey, bool]] = {}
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


_drafts = drafts


def _render(context: DataContext, art: Artwork) -> tuple[bytes, tuple[int, int]]:
    fs = context.file_system
    if fs.index is None:
        msg = "The game index is unavailable"
        raise FileNotFoundError(msg)
    record = fs.index.get_file_record(art.path)
    del record
    image = decode_dds(fs.dds(art.path))
    if context.game == 1:
        from PyPoE.wiki.poe1.assets import compose

        image = compose(context, art, image)
    elif art.role == "flask":
        if image.width < FLASK_MIN_WIDTH or image.height < FLASK_MIN_HEIGHT:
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

    def difference(self, other: PixelHashes) -> str:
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
    """Fingerprint visible pixels independently of file compression or palette.

    Returns:
        The computed value.

    Raises:
        ValueError: Raised for invalid or unsupported input."""
    with Image.open(BytesIO(data), formats=["PNG"]) as source:
        if getattr(source, "is_animated", False) or source.width * source.height > MAX_IMAGE_PIXELS:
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
    """Classify visible RGBA differences without a tolerance for small changes.

    Returns:
        The computed value."""
    return pixel_hashes(data).difference(pixel_hashes(raw))


def stage(
    folder: Path,
    api: WikiAPI,
    context: DataContext,
    pages: Sequence[Snapshot],
    drafts: Iterable[tuple[str, str]],
    mappings: Iterable[Path],
    check_existing: bool,
    keep_identical: bool = False,
    shared_icons: Mapping[str, str] | None = None,
    image_index: dict[str, str] | None = None,
    links: Iterable[tuple[str, str]] | None = None,
    supplied: Iterable[Artwork] = (),
    attachments: Mapping[str, tuple[str, Sequence[tuple[str, str]]]] | None = None,
    previous: ComparisonCache | None = None,
    report_empty: bool = True,
) -> tuple[list[ArtworkFile], list[list[str]]]:
    shared = dict(shared_icons or {})
    shared_names = set(shared.values())
    owners: defaultdict[str, set[str]] = defaultdict(set)
    targets: defaultdict[str, set[str]] = defaultdict(set)
    sources: defaultdict[str, set[tuple[str, ...]]] = defaultdict(set)
    issues: list[list[str]] = []
    for owner, name in api.linked_images(pages) if links is None else links:
        owners[file_name(name)].add(owner)

    def add(owner: str, art: Artwork) -> None:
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
            role, attachment_files = attachments[owner]
            for name, path in attachment_files:
                try:
                    add(owner, Artwork(name, path, role))
                except ValueError as exc:
                    issues.append([owner, str(exc)])
            continue
        try:
            target = shared.get(owner)
            if target:
                # The editor approved this specific shared link. Re-resolve
                # every contributing default texture from the current client.
                article = ArticleTemplate.read(text)
                if "inventory_icon" in article.params:
                    article.template.remove("inventory_icon")
                article_text = str(article.code)
            else:
                article_text = text
            found = list(article_art(context, article_text))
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
            if owner in shared:
                msg = f"Cannot verify the shared icon for {owner}: {exc}"
                raise ValueError(msg) from exc
            issues.append([owner, str(exc)])
    urls: dict[str, str] = {}
    # A missing index entry can still be a redirect or reserved File: page.
    states: dict[str, str | None] = {}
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
    files: list[ArtworkFile] = []
    for number, name in enumerate(sorted(owners)):
        report_progress("Checking artwork", number, len(owners), "files")
        remote = states[name]
        row: ArtworkFile = {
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
        is_shared = name in shared_names
        if len(sources[name]) > 1 and not is_shared:
            row["status"] = "conflict"
        elif isinstance(remote, str) and not remote:
            row["status"] = "reserved"
        elif remote and not is_shared and (not check_existing or not sources[name]):
            row["status"] = "present"
        elif not sources[name]:
            row["status"] = "unmapped"
        else:
            source = row["sources"][0]
            try:
                data, size = _render(context, Artwork(name, *source))
                if is_shared:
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
                    if difference and original is not None:
                        row["pixel_change"] = difference
                        originals = folder / "wiki" / "images"
                        originals.mkdir(parents=True, exist_ok=True)
                        written = (originals / name).write_bytes(original)
                        if written != len(original):
                            msg = f"Incomplete write for {name}"
                            raise OSError(msg)
                        row["wiki_sha256"] = hashlib.sha256(original).hexdigest()
            row.update(
                status=status,
                dimensions=size,
                sha1=sha1,
                sha256=hashlib.sha256(data).hexdigest(),
            )
            if keep_identical or row.get("status") != "identical":
                with (images / name).open("xb") as f:
                    written = f.write(data)
                    if written != len(data):
                        msg = f"Incomplete write for {name}"
                        raise OSError(msg)
    return files, issues


def stage_assets(
    api: WikiAPI,
    root: Path,
    patch: PatchVersion,
    output: Path,
    pages: Sequence[Snapshot],
    *,
    drafts: Iterable[Path] = (),
    mappings: Iterable[Path] = (),
    allow_download: bool = False,
    check_existing: bool = False,
    keep_identical: bool = False,
    proposals: Iterable[tuple[str, str]] = (),
    shared_icons: Mapping[str, str] | None = None,
    image_index: dict[str, str] | None = None,
    links: Iterable[tuple[str, str]] | None = None,
    supplied: Iterable[Artwork] = (),
    attachments: Mapping[str, tuple[str, Sequence[tuple[str, str]]]] | None = None,
    previous: ComparisonCache | None = None,
    report_empty: bool = True,
    log: Callable[[str], None] = print,
) -> tuple[AssetPlan, str]:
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
        files, issues = stage(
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
        plan: AssetPlan = {
            "format": 1,
            "wiki": site.api,
            "build": patch.value,
            "index_sha256": digest,
            "revisions": {p.title: p.revision for p in pages},
            "issues": issues,
            "files": files,
        }
        plan_digest = write_plan(folder, plan)
    counts = Counter(r.get("status", "") for r in files)
    log(
        f"Asset preview: {dict(counts)}, {len(issues)} source notes. See {output / 'plan.json'}. No uploads."
    )
    for row in files:
        if row.get("status") == "missing":
            log(f"  Missing: {row.get('name', '')}")
    return plan, plan_digest


def write_plan(folder: Path, plan: Mapping[str, object]) -> str:
    raw = (json.dumps(plan, ensure_ascii=False, indent=2) + "\n").encode()
    with (folder / "plan.json").open("xb") as stream:
        written = stream.write(raw)
        if written != len(raw):
            msg = f"Incomplete write for {folder / 'plan.json'}"
            raise OSError(msg)
    return hashlib.sha256(raw).hexdigest()


def read_image(folder: Path, row: Mapping[str, object]) -> bytes:
    name = row["name"]
    if not isinstance(name, str) or file_name(name) != name:
        msg = "Invalid image name"
        raise ValueError(msg)
    path = folder / "images" / name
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


def load_plan(folder: Path, site: Site = POE2) -> tuple[AssetPlan, str]:
    raw = (folder / "plan.json").read_bytes()
    parsed = _json_value(raw)
    if not _is_dict(parsed):
        msg = "Invalid asset preview"
        raise ValueError(msg)
    plan = _object(parsed, "Invalid asset preview")
    if plan.get("format") != 1 or plan.get("wiki") != site.api:
        msg = f"Expected an asset preview for {site.domain}."
        raise ValueError(msg)
    build = plan.get("build")
    if not isinstance(build, str):
        msg = "Invalid asset preview"
        raise ValueError(msg)
    version = PatchVersion(build)
    revisions = plan.get("revisions")
    if revisions is not None and not _is_dict(revisions):
        msg = "Invalid asset preview"
        raise ValueError(msg)
    files = plan.get("files")
    if files is not None and not _is_list(files):
        msg = "Invalid asset preview"
        raise ValueError(msg)
    issues = plan.get("issues")
    if issues is not None and not _is_list(issues):
        msg = "Invalid asset preview"
        raise ValueError(msg)
    index_sha256 = plan.get("index_sha256")
    revision_map: dict[str, int] = {}
    if _is_dict(revisions):
        revision_map.update(
            {
                key: value
                for key, value in revisions.items()
                if isinstance(key, str) and isinstance(value, int)
            }
        )
    issue_rows: list[list[str]] = []
    if _is_list(issues):
        for issue in issues:
            if _is_list(issue):
                issue_rows.append(list(map(str, issue)))
    file_rows: list[dict[str, object]] = []
    if _is_list(files):
        for row in files:
            if _is_dict(row):
                validated = _object(row, "Invalid asset preview")
                file_rows.append(validated)
    result: AssetPlan = {
        "format": 1,
        "wiki": site.api,
        "build": version.value,
        "index_sha256": index_sha256 if isinstance(index_sha256, str) else "",
        "revisions": revision_map,
        "issues": issue_rows,
        "files": file_rows,
    }
    return result, hashlib.sha256(raw).hexdigest()


def require_distinct_images(rows: Iterable[Mapping[str, object]]) -> None:
    """Different filenames do not justify uploading the same file more than once.

    Raises:
        ValueError: Raised for invalid or unsupported input."""
    seen: dict[object, object] = {}
    for row in rows:
        name = row["name"]
        other = seen.setdefault(row["sha256"], name)
        if other != name:
            msg = f"Identical PNGs: {other} and {name}. Choose one filename and reuse it."
            raise ValueError(msg)


def check_uploads(
    api: WikiAPI,
    folder: Path,
    selection: Iterable[str],
    digest: str,
    build: str,
) -> dict[str, Mapping[str, object]]:
    """Check every reviewed PNG and wiki revision before any upload.

    Returns:
        The computed value.

    Raises:
        ValueError: Raised for invalid or unsupported input."""
    plan, current_digest = load_plan(folder, api.site)
    if digest != current_digest or plan.get("build") != build:
        msg = "Asset plan changed. Reopen the preview before uploading."
        raise ValueError(msg)
    selected = {file_name(name) for name in selection}
    pending: dict[str, Mapping[str, object]] = {}
    seen: set[str] = set()
    plan_files = plan.get("files")
    for row in plan_files:
        raw_name = row.get("name")
        name = file_name(raw_name)
        if name != raw_name or name in seen:
            msg = f"Invalid or repeated filename {name}"
            raise ValueError(msg)
        seen.add(name)
        if row.get("status") != "missing" or name not in selected:
            continue
        sources = row.get("sources")
        if (
            row.get("remote_sha1") is not None
            or not name.endswith(".png")
            or not _is_list(sources)
            or len(sources) != 1
        ):
            msg = f"Not a missing client PNG: {name}"
            raise ValueError(msg)
        image = read_image(folder, row)
        if not image:
            msg = f"Empty client PNG: {name}"
            raise ValueError(msg)
        pending[name] = row
    if selected - pending.keys():
        msg = "Select only missing filenames in this plan"
        raise ValueError(msg)
    if not pending:
        return {}
    revisions = plan.get("revisions", {})
    pages = api.snapshots(revisions) if revisions else {}
    if set(pages) != set(revisions):
        msg = "Incomplete article lookups for the reviewed artwork."
        raise ValueError(msg)
    for title, page in pages.items():
        if page is None or page.missing or page.revision != revisions[title] or page.title != title:
            msg = f"{title} changed; preview assets again"
            raise ValueError(msg)
    states = api.file_states(pending)
    if set(states) != set(pending):
        msg = "Incomplete file lookup."
        raise ValueError(msg)
    for name, current in states.items():
        if current == pending[name].get("sha1"):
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
    by_hash: dict[str, str] = {}
    if len(pending) >= BULK_HASH_THRESHOLD and api.list_limit == MAX_LIST_LIMIT:
        for filename, file_digest in api.image_index().items():
            if file_digest not in by_hash:
                by_hash[file_digest] = filename
    for name, row in pending.items():
        raw_sha1 = row.get("sha1")
        row_sha1 = raw_sha1 if isinstance(raw_sha1, str) else ""
        match = by_hash.get(row_sha1) if by_hash else api.image_for_sha1(row_sha1)
        if match:
            msg = f"{name} already exists as File:{match}. Reuse it or review the article links."
            raise ValueError(msg)
    return pending
