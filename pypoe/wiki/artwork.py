"""Build a local review folder for wiki artwork; publish only selected missing files."""

import hashlib
import json
import re
from collections import Counter, defaultdict
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, replace
from io import BytesIO
from itertools import chain
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import (
    TYPE_CHECKING,
    Protocol,
    TypedDict,
    TypeGuard,
    Unpack,
    cast,
    overload,
    runtime_checkable,
)

from PIL import Image

from pypoe.export import context as export_context
from pypoe.export.draft import ItemKey
from pypoe.game.formats.identity import Language
from pypoe.game.source.builds import PatchVersion
from pypoe.game.source.cdn_filesystem import CdnFileSystem
from pypoe.game.source.fetch import FetchGame
from pypoe.game.source.manifest import pinned_index_sha256
from pypoe.game.source.steam import matching_steam_client
from pypoe.game.storage.common import ParserError
from pypoe.support.atomic import new_directory, require_new
from pypoe.support.guards import is_sequence
from pypoe.support.invalid import invalid
from pypoe.support.options import validate_options
from pypoe.support.progress import report_progress
from pypoe.wiki.assets import article_art
from pypoe.wiki.images import Artwork, decode_dds, file_name, flask_icon
from pypoe.wiki.poe2.article import ArticleTemplate, article_fields
from pypoe.wiki.sites import POE2, Site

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

type Flag = bool

if TYPE_CHECKING:
    from collections.abc import Callable, Iterator, Sequence

    from pypoe.export.context import DataContext
    from pypoe.wiki.api import Snapshot, WikiAPI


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


@runtime_checkable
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
            invalid(error)
        result[key] = item
    return result


def _mapping(path: Path) -> list[Artwork]:
    pairs = _json_value(path.read_text(encoding="utf-8"), pairs=True)
    if not _is_list(pairs) or not pairs:
        raise ValueError("Expected a JSON object mapping PNG filenames to Art/...dds paths")
    artworks: list[Artwork] = []
    for pair in pairs:
        if not is_sequence(pair):
            invalid("Expected a JSON object mapping PNG filenames to Art/...dds paths")
        if len(pair) != PAIR_SIZE:
            raise ValueError("Expected a JSON object mapping PNG filenames to Art/...dds paths")
        first, second = pair[0], pair[1]
        if not isinstance(first, str) or not isinstance(second, str):
            invalid("Expected a JSON object mapping PNG filenames to Art/...dds paths")
        artworks.append(Artwork(first, second, "explicit"))
    return artworks


def _batch_fields(row: Mapping[str, object], patch: PatchVersion, error: str) -> tuple[str, str]:
    title, text = row.get("title"), row.get("text")
    if row.get("build") != patch.value or row.get("status") != "unheld":
        raise ValueError(error)
    if any(row.get(key) for key in ("hold", "review", "match_only", "local_only")):
        raise ValueError(error)
    if not isinstance(title, str) or not title.strip():
        raise ValueError(error)
    if not isinstance(text, str) or not text.strip():
        raise ValueError(error)
    return title, text


def _batch(file: Path, patch: PatchVersion) -> Iterator[tuple[str, str]]:
    count = 0
    with file.open(encoding="utf-8") as stream:
        for count, line in enumerate(stream, 1):
            error = f"{file}:{count}: expected an unheld draft for build {patch.value}"
            row = _object(_json_value(line), error)
            title, text = _batch_fields(row, patch, error)
            yield f"{file}:{count} ({title})", text
    if not count:
        raise ValueError(f"Empty draft batch: {file}")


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
        raise ValueError(f"{path}: select the original draft, not a symlink")
    if not path.is_dir():
        if path.stem.endswith(" - review"):
            raise ValueError(f"{path}: resolve the draft's review issues before checking artwork")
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
        raise ValueError(f"No unheld .wiki or exported .txt drafts in {path}")
    return files


def _gem_report(path: Path) -> dict[str, object]:
    try:
        raw = _json_value(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise ValueError(f"{path}: malformed gem export metadata") from exc
    return _object(raw, f"{path}: expected a gem export object")


def _package_gem_checks(report: Mapping[str, object], path: Path) -> dict[ItemKey, bool]:
    checks: dict[ItemKey, bool] = {}
    rows = report.get("variants")
    if not _is_list(rows) or not rows:
        raise ValueError(f"{path}: incomplete gem export")
    for row in rows:
        fields = _object(row, f"{path}: incomplete gem export")
        status = fields.get("status")
        if status not in {"checked", "review", "internal"}:
            raise ValueError(f"{path}: missing review status; regenerate with pypoe gem package")
        metadata = report.get("metadata_id")
        variant, effect = fields.get("variant"), fields.get("effect")
        if (
            not isinstance(metadata, str)
            or not isinstance(variant, (str, type(None)))
            or not isinstance(effect, (str, type(None)))
        ):
            invalid(f"{path}: missing gem identity")
        key = ItemKey(metadata, effect or "", variant or "")
        if key in checks:
            raise ValueError(f"{path}: duplicate gem identity {key}")
        checks[key] = (
            status == "checked" and not fields.get("findings") and not fields.get("internal_reason")
        )
    return checks


def _gem_checks(
    folder: Path, patch: PatchVersion, game: int, digest: str | None
) -> dict[ItemKey, bool]:
    # Bind package and bulk gem drafts to client identities, not display filenames.
    checks: dict[ItemKey, bool] = {}
    for name in ("manifest.json", "gems.json"):
        path = folder / name
        if not path.is_file():
            continue
        report = _gem_report(path)
        package = name == "manifest.json"
        marker = "gem_format" if package else "audit_version"
        if marker not in report:
            raise ValueError(f"{path}: missing {marker}; regenerate with pypoe gem package")
        if (
            game != POE2_GAME
            or report.get("build") != patch.value
            or not report.get("bundle_index_sha256")
            or (digest is not None and report["bundle_index_sha256"] != digest)
        ):
            raise ValueError(
                f"{path}: expected PoE 2 gem drafts for the pinned build {patch.value}"
            )
        if not package:
            from pypoe.wiki.poe2.gems.comparison import Baseline

            baseline = Baseline.parse(report, "English")
            if checks.keys() & baseline.artwork.keys():
                raise ValueError(f"{path}: duplicate gem identity across package and audit")
            checks.update(baseline.artwork)
            continue
        checks.update(_package_gem_checks(report, path))
    return checks


def _is_batch_folder(folder: Path, numbered: set[Path]) -> bool:
    return (folder / "pages.stream").is_file() or (
        folder in numbered and (folder / "pages.jsonl").is_file()
    )


def _gem_draft_allowed(file: Path, text: str, checks: Mapping[ItemKey, bool], path: Path) -> bool:
    key = ItemKey.from_fields(article_fields(text))
    if key not in checks:
        raise ValueError(f"{file}: draft does not match its gem export")
    if checks[key]:
        return True
    if path.is_dir():
        return False
    raise ValueError(f"{file}: resolve the gem review before checking artwork")


def drafts(
    paths: Iterable[Path], patch: PatchVersion, *, game: int = 2, digest: str | None = None
) -> Iterator[tuple[str, str]]:
    gems: dict[Path, dict[ItemKey, bool]] = {}
    for path in paths:
        files = _draft_files(path)
        numbered = {f.parent for f in files if re.fullmatch(r"\d{5,}_.*\.wiki", f.name)}
        for folder in sorted({file.parent for file in files}):
            if _is_batch_folder(folder, numbered):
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
                if (checks := gems[file.parent]) and not _gem_draft_allowed(
                    file, text, checks, path
                ):
                    continue
                yield str(file), text
            found = True
        if not found:
            raise ValueError(f"No unheld drafts in {path}")


_drafts = drafts


def _render(context: DataContext, art: Artwork) -> tuple[bytes, tuple[int, int]]:
    fs = context.file_system
    if fs.index is None:
        raise FileNotFoundError("The game index is unavailable")
    record = fs.index.get_file_record(art.path)
    del record
    image = decode_dds(fs.dds(art.path))
    if context.game == 1:
        from pypoe.wiki.poe1.assets import compose

        image = compose(context, art, image)
    elif art.role == "flask":
        if image.width < FLASK_MIN_WIDTH or image.height < FLASK_MIN_HEIGHT:
            raise ValueError("Not a three-layer flask texture")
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
    # Fingerprint visible pixels independently of file compression or palette.
    with Image.open(BytesIO(data), formats=["PNG"]) as source:
        if getattr(source, "is_animated", False) or source.width * source.height > MAX_IMAGE_PIXELS:
            raise ValueError("Cannot compare an animated or oversized image")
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
    # Classify visible RGBA differences without a tolerance for small changes.
    return pixel_hashes(data).difference(pixel_hashes(raw))


class _ArtworkCollector:
    def __init__(
        self,
        *,
        context: DataContext,
        shared: Mapping[str, str],
        report_empty: bool,
        attachments: Mapping[str, tuple[str, Sequence[tuple[str, str]]]] | None,
    ) -> None:
        self.context: DataContext = context
        self.shared: Mapping[str, str] = shared
        self.report_empty: bool = report_empty
        self.attachments: Mapping[str, tuple[str, Sequence[tuple[str, str]]]] | None = attachments
        self.owners: defaultdict[str, set[str]] = defaultdict(set)
        self.targets: defaultdict[str, set[str]] = defaultdict(set)
        self.sources: defaultdict[str, set[tuple[str, ...]]] = defaultdict(set)
        self.issues: list[list[str]] = []

    def add(self, owner: str, art: Artwork) -> None:
        name = file_name(art.name)
        self.owners[name].add(owner)
        self.targets[name].add(owner)
        self.sources[name].add(art.source)

    def add_links(self, links: Iterable[tuple[str, str]]) -> None:
        for owner, name in links:
            self.owners[file_name(name)].add(owner)

    def add_drafts(self, drafts: Iterable[tuple[str, str]]) -> None:
        for owner, text in drafts:
            self._add_draft(owner, text)

    def _add_attachments(
        self,
        owner: str,
        attachments: Mapping[str, tuple[str, Sequence[tuple[str, str]]]],
    ) -> None:
        role, attachment_files = attachments[owner]
        for name, path in attachment_files:
            try:
                self.add(owner, Artwork(name, path, role))
            except ValueError as exc:
                self.issues.append([owner, str(exc)])

    @staticmethod
    def _shared_found(owner: str, found: list[Artwork], target: str) -> list[Artwork]:
        if sum(art.role in {"inventory_icon", "flask"} for art in found) != 1:
            raise ValueError(f"No unique client inventory icon for {owner}")
        return [
            replace(art, name=target) if art.role in {"inventory_icon", "flask"} else art
            for art in found
        ]

    def _find_art(self, owner: str, text: str) -> list[Artwork]:
        target = self.shared.get(owner)
        if target:
            # The editor approved this specific shared link. Re-resolve
            # every contributing default texture from the current client.
            article = ArticleTemplate.read(text)
            if "inventory_icon" in article.params:
                article.template.remove("inventory_icon")
            article_text = str(article.code)
        else:
            article_text = text
        found = list(article_art(self.context, article_text))
        return self._shared_found(owner, found, target) if target else found

    def _add_draft(self, owner: str, text: str) -> None:
        attachments = self.attachments
        if attachments and owner in attachments:
            self._add_attachments(owner, attachments)
            return
        try:
            found = self._find_art(owner, text)
        except (ValueError, LookupError, OSError, ParserError) as exc:
            if owner in self.shared:
                raise ValueError(f"Cannot verify the shared icon for {owner}: {exc}") from exc
            self.issues.append([owner, str(exc)])
            return
        if not found and self.report_empty:
            self.issues.append(
                [owner, "No automatic client artwork; use --mapping for missing files"]
            )
        for art in found:
            self.add(owner, art)


@dataclass(slots=True)
class _StageState:
    api: WikiAPI
    context: DataContext
    folder: Path
    check_existing: bool
    keep_identical: bool
    previous: ComparisonCache | None
    shared_names: set[str]
    owners: Mapping[str, set[str]]
    targets: Mapping[str, set[str]]
    sources: Mapping[str, set[tuple[str, ...]]]
    states: Mapping[str, str | None]
    urls: Mapping[str, str]
    images: Path

    def process(self, name: str) -> ArtworkFile:
        remote = self.states[name]
        row: ArtworkFile = {
            "name": name,
            "owners": sorted(self.owners[name]),
            "remote_sha1": remote,
            "sources": sorted(self.sources[name]),
        }
        if self.targets[name] and self.targets[name] != self.owners[name]:
            # Linked pictures also include other articles' icons, for example
            # the full currency table transcluded on an item page.
            row["targets"] = sorted(self.targets[name])
        is_shared = name in self.shared_names
        if len(self.sources[name]) > 1 and not is_shared:
            row["status"] = "conflict"
        elif isinstance(remote, str) and not remote:
            row["status"] = "reserved"
        elif remote and not is_shared and (not self.check_existing or not self.sources[name]):
            row["status"] = "present"
        elif not self.sources[name]:
            row["status"] = "unmapped"
        else:
            row = self._rendered_row(name, row, remote, is_shared=is_shared)
        return row

    def _verify_shared(self, name: str, row: ArtworkFile, data: bytes) -> None:
        sources = _row_sources(row)
        for other in sources[1:]:
            pixels, _ = _render(self.context, Artwork(name, *other))
            if data != pixels:
                raise ValueError("The selected icons are no longer identical.")
        # A single verified rendering supplies the upload.
        row["sources"] = [sources[0]]

    def _remote_pixels(
        self, name: str, remote: str, data: bytes, url: str | None
    ) -> tuple[str, bytes | None]:
        if self.previous is not None:
            return self.previous.compare(name, remote, data, self.api, url)
        if not url:
            raise ValueError("Pixels not compared: Wiki image URL unavailable")
        original = self.api.image_bytes(url, remote)
        return pixel_change(data, original), original

    def _compare_remote(self, name: str, row: ArtworkFile, remote: str, data: bytes) -> str:
        url = self.urls.get(name)
        if self.previous is None and not url:
            row["error"] = "Pixels not compared: Wiki image URL unavailable"
            return "different"
        try:
            difference, original = self._remote_pixels(name, remote, data, url)
        except (OSError, ValueError, LookupError, Image.DecompressionBombError) as exc:
            # The files differ. A failed pixel check proves neither a match
            # nor a visual change and cannot authorize replacing the file.
            row["error"] = "Pixels not compared: " + str(exc).removeprefix("Pixels not compared: ")
            return "different"
        if difference and original is not None:
            row["pixel_change"] = difference
            originals = self.folder / "wiki" / "images"
            originals.mkdir(parents=True, exist_ok=True)
            written = (originals / name).write_bytes(original)
            if written != len(original):
                raise OSError(f"Incomplete write for {name}")
            row["wiki_sha256"] = hashlib.sha256(original).hexdigest()
        return "pixel_mismatch" if difference else "pixel_match"

    def _rendered_row(
        self, name: str, row: ArtworkFile, remote: str | None, *, is_shared: bool
    ) -> ArtworkFile:
        sources = _row_sources(row)
        source = sources[0]
        try:
            data, size = _render(self.context, Artwork(name, *source))
            if is_shared:
                self._verify_shared(name, row, data)
        except (ValueError, LookupError, OSError, ParserError, NotImplementedError) as exc:
            row.update(status="unavailable", error=str(exc))
            return row
        sha1 = hashlib.sha1(data, usedforsecurity=False).hexdigest()
        status = "missing" if remote is None else "identical"
        if remote and remote != sha1:
            status = self._compare_remote(name, row, remote, data)
        row.update(
            status=status,
            dimensions=size,
            sha1=sha1,
            sha256=hashlib.sha256(data).hexdigest(),
        )
        if self.keep_identical or row.get("status") != "identical":
            with (self.images / name).open("xb") as f:
                written = f.write(data)
                if written != len(data):
                    raise OSError(f"Incomplete write for {name}")
        return row


class _StageRequired(TypedDict):
    drafts: Iterable[tuple[str, str]]
    mappings: Iterable[Path]
    check_existing: Flag


class _StageOptions(_StageRequired, total=False):
    keep_identical: bool
    shared_icons: Mapping[str, str] | None
    image_index: dict[str, str] | None
    links: Iterable[tuple[str, str]] | None
    supplied: Iterable[Artwork]
    attachments: Mapping[str, tuple[str, Sequence[tuple[str, str]]]] | None
    previous: ComparisonCache | None
    report_empty: bool


_STAGE_POSITIONAL = ("drafts", "mappings", "check_existing")


@dataclass(frozen=True, slots=True)
class _StageSettings:
    drafts: Iterable[tuple[str, str]] = ()
    mappings: Iterable[Path] = ()
    check_existing: Flag = False
    keep_identical: bool = False
    shared_icons: Mapping[str, str] | None = None
    image_index: dict[str, str] | None = None
    links: Iterable[tuple[str, str]] | None = None
    supplied: Iterable[Artwork] = ()
    attachments: Mapping[str, tuple[str, Sequence[tuple[str, str]]]] | None = None
    previous: ComparisonCache | None = None
    report_empty: bool = True


def _row_sources(row: ArtworkFile) -> list[tuple[str, ...] | list[str]]:
    sources = row.get("sources")
    if sources is None:
        raise ValueError("Artwork row has no sources")
    return sources


def _stage_bool(values: Mapping[str, object], name: str, *, default: bool | None = None) -> bool:
    value = values.get(name, default)
    if not isinstance(value, bool):
        raise TypeError(f"stage() option {name!r} must be a bool")
    return value


def _stage_pairs(value: object, name: str) -> Iterator[tuple[str, str]]:
    if isinstance(value, (str, bytes)) or not isinstance(value, Iterable):
        raise TypeError(f"stage() option {name!r} must be an iterable of string pairs")
    for item in value:
        if not is_sequence(item) or len(item) != PAIR_SIZE:
            raise TypeError(f"stage() option {name!r} must be an iterable of string pairs")
        first, second = item[0], item[1]
        if not isinstance(first, str) or not isinstance(second, str):
            raise TypeError(f"stage() option {name!r} must be an iterable of string pairs")
        yield first, second


def _stage_paths(value: object) -> Iterator[Path]:
    if isinstance(value, (str, bytes)) or not isinstance(value, Iterable):
        raise TypeError("stage() option 'mappings' must be an iterable of paths")
    for item in value:
        if not isinstance(item, Path):
            raise TypeError("stage() option 'mappings' must be an iterable of paths")
        yield item


def _is_string_mapping(value: object) -> TypeGuard[Mapping[str, str]]:
    return isinstance(value, Mapping)


def _stage_strings(value: object, name: str) -> Mapping[str, str] | None:
    if value is None:
        return None
    if not _is_string_mapping(value):
        raise TypeError(f"stage() option {name!r} must be a string mapping")
    return value


def _is_string_index(value: object) -> TypeGuard[dict[str, str]]:
    return isinstance(value, dict)


def _stage_image_index(value: object) -> dict[str, str] | None:
    if value is None:
        return None
    if not _is_string_index(value):
        raise TypeError("stage() option 'image_index' must be a string dictionary")
    return value


def _stage_attachments(
    value: object,
) -> Mapping[str, tuple[str, Sequence[tuple[str, str]]]] | None:
    if value is None:
        return None
    if not _is_string_mapping(value):
        raise TypeError("stage() option 'attachments' must be an attachment mapping")
    result: dict[str, tuple[str, Sequence[tuple[str, str]]]] = {}
    for owner, entry in value.items():
        if not is_sequence(entry) or len(entry) != PAIR_SIZE:
            raise TypeError("stage() option 'attachments' must be an attachment mapping")
        category, pairs = entry[0], entry[1]
        if not isinstance(category, str):
            raise TypeError("stage() option 'attachments' must be an attachment mapping")
        result[owner] = (category, tuple(_stage_pairs(pairs, "attachments")))
    return result


def _stage_supplied(value: object) -> Iterator[Artwork]:
    if isinstance(value, (str, bytes)) or not isinstance(value, Iterable):
        raise TypeError("stage() option 'supplied' must be an iterable of Artwork")
    for item in value:
        if not isinstance(item, Artwork):
            raise TypeError("stage() option 'supplied' must be an iterable of Artwork")
        yield item


def _stage_previous(value: object) -> ComparisonCache | None:
    if value is not None and not isinstance(value, ComparisonCache):
        raise TypeError("stage() option 'previous' must be a comparison cache")
    return value


def _stage_settings(args: tuple[object, ...], options: dict[str, object]) -> _StageSettings:
    if len(args) > len(_STAGE_POSITIONAL):
        raise TypeError("stage() takes at most 7 positional arguments")
    values: dict[str, object] = dict(options)
    for name, value in zip(_STAGE_POSITIONAL, args, strict=False):
        if name in values:
            raise TypeError(f"stage() got multiple values for argument {name!r}")
        values[name] = value
    validate_options("stage", values, _StageOptions, argument_label="required argument")
    links = values.get("links")
    return _StageSettings(
        drafts=_stage_pairs(values["drafts"], "drafts"),
        mappings=_stage_paths(values["mappings"]),
        check_existing=_stage_bool(values, "check_existing"),
        keep_identical=_stage_bool(values, "keep_identical", default=False),
        shared_icons=_stage_strings(values.get("shared_icons"), "shared_icons"),
        image_index=_stage_image_index(values.get("image_index")),
        links=None if links is None else _stage_pairs(links, "links"),
        supplied=_stage_supplied(values.get("supplied", ())),
        attachments=_stage_attachments(values.get("attachments")),
        previous=_stage_previous(values.get("previous")),
        report_empty=_stage_bool(values, "report_empty", default=True),
    )


def _stage_request(
    folder: Path,
    api: WikiAPI,
    context: DataContext,
    pages: Sequence[Snapshot],
    settings: _StageSettings,
) -> tuple[list[ArtworkFile], list[list[str]]]:
    shared = dict(settings.shared_icons or {})
    shared_names = set(shared.values())
    collector = _ArtworkCollector(
        context=context,
        shared=shared,
        report_empty=settings.report_empty,
        attachments=settings.attachments,
    )
    collector.add_links(api.linked_images(pages) if settings.links is None else settings.links)
    for art in settings.supplied:
        collector.add("client", art)
    for path in settings.mappings:
        for art in _mapping(path):
            collector.add(str(path), art)
    collector.add_drafts(settings.drafts)
    owners, issues = collector.owners, collector.issues
    urls: dict[str, str] = {}
    # A missing index entry can still be a redirect or reserved File: page.
    states: dict[str, str | None] = {}
    bulk = settings.previous is not None and settings.previous.bulk
    index = settings.image_index
    if (
        index is not None
        and (not settings.check_existing or bulk)
        and len(owners) > api.title_limit
    ):
        index.update(api.image_index(preview=True))
        states.update((name, index[name]) for name in owners if name in index)
    unresolved = sorted(owners.keys() - states.keys())
    if unresolved:
        states.update(
            api.file_states(unresolved, urls=urls if settings.check_existing and not bulk else None)
        )
    images = folder / "images"
    images.mkdir()
    state = _StageState(
        api=api,
        context=context,
        folder=folder,
        check_existing=settings.check_existing,
        keep_identical=settings.keep_identical,
        previous=settings.previous,
        shared_names=shared_names,
        owners=owners,
        targets=collector.targets,
        sources=collector.sources,
        states=states,
        urls=urls,
        images=images,
    )
    files: list[ArtworkFile] = []
    for number, name in enumerate(sorted(owners)):
        report_progress("Checking artwork", number, len(owners), "files")
        files.append(state.process(name))
    return files, issues


@overload
def stage(
    folder: Path,
    api: WikiAPI,
    context: DataContext,
    pages: Sequence[Snapshot],
    drafts: Iterable[tuple[str, str]],
    mappings: Iterable[Path],
    check_existing: Flag,
    *,
    keep_identical: bool = False,
    shared_icons: Mapping[str, str] | None = None,
    image_index: dict[str, str] | None = None,
    links: Iterable[tuple[str, str]] | None = None,
    supplied: Iterable[Artwork] = (),
    attachments: Mapping[str, tuple[str, Sequence[tuple[str, str]]]] | None = None,
    previous: ComparisonCache | None = None,
    report_empty: bool = True,
) -> tuple[list[ArtworkFile], list[list[str]]]: ...


@overload
def stage(
    folder: Path,
    api: WikiAPI,
    context: DataContext,
    pages: Sequence[Snapshot],
    *args: object,
    **options: object,
) -> tuple[list[ArtworkFile], list[list[str]]]: ...


def stage(
    folder: Path,
    api: WikiAPI,
    context: DataContext,
    pages: Sequence[Snapshot],
    *args: object,
    **options: object,
) -> tuple[list[ArtworkFile], list[list[str]]]:
    return _stage_request(folder, api, context, pages, _stage_settings(args, options))


class _StageAssetOptions(TypedDict, total=False):
    drafts: Iterable[Path]
    mappings: Iterable[Path]
    allow_download: bool
    check_existing: bool
    keep_identical: bool
    proposals: Iterable[tuple[str, str]]
    shared_icons: Mapping[str, str] | None
    image_index: dict[str, str] | None
    links: Iterable[tuple[str, str]] | None
    supplied: Iterable[Artwork]
    attachments: Mapping[str, tuple[str, Sequence[tuple[str, str]]]] | None
    previous: ComparisonCache | None
    report_empty: bool
    log: Callable[[str], None]


@dataclass(frozen=True, slots=True)
class _StageAssetSettings:
    drafts: Iterable[Path] = ()
    mappings: Iterable[Path] = ()
    allow_download: bool = False
    check_existing: bool = False
    keep_identical: bool = False
    proposals: Iterable[tuple[str, str]] = ()
    shared_icons: Mapping[str, str] | None = None
    image_index: dict[str, str] | None = None
    links: Iterable[tuple[str, str]] | None = None
    supplied: Iterable[Artwork] = ()
    attachments: Mapping[str, tuple[str, Sequence[tuple[str, str]]]] | None = None
    previous: ComparisonCache | None = None
    report_empty: bool = True
    log: Callable[[str], None] = print


def _stage_asset_settings(options: _StageAssetOptions) -> _StageAssetSettings:
    validate_options("stage_assets", options, _StageAssetOptions)
    return _StageAssetSettings(
        drafts=options.get("drafts", ()),
        mappings=options.get("mappings", ()),
        allow_download=options.get("allow_download", False),
        check_existing=options.get("check_existing", False),
        keep_identical=options.get("keep_identical", False),
        proposals=options.get("proposals", ()),
        shared_icons=options.get("shared_icons"),
        image_index=options.get("image_index"),
        links=options.get("links"),
        supplied=options.get("supplied", ()),
        attachments=options.get("attachments"),
        previous=options.get("previous"),
        report_empty=options.get("report_empty", True),
        log=options.get("log", print),
    )


def stage_assets(
    api: WikiAPI,
    root: Path,
    patch: PatchVersion,
    output: Path,
    pages: Sequence[Snapshot],
    **options: Unpack[_StageAssetOptions],
) -> tuple[AssetPlan, str]:
    settings = _stage_asset_settings(options)
    require_new(output)
    digest = pinned_index_sha256(root, patch)
    with new_directory(output) as folder, TemporaryDirectory(dir=folder) as temp:
        site = api.site
        context = export_context.DataContext(str(root), Language("English"), patch, game=site.game)
        context.file_system = CdnFileSystem(
            root,
            Path(temp),
            FetchGame(site.game).cdn_url(patch) if settings.allow_download else None,
            fallback=matching_steam_client(root, site.game, digest),
        )
        texts = [(p.title, p.text) for p in pages]
        files, issues = stage(
            folder,
            api,
            context,
            pages,
            chain(
                texts,
                settings.proposals,
                _drafts(settings.drafts, patch, game=site.game, digest=digest),
            ),
            settings.mappings,
            settings.check_existing,
            keep_identical=settings.keep_identical,
            shared_icons=settings.shared_icons,
            image_index=settings.image_index,
            links=settings.links,
            supplied=settings.supplied,
            attachments=settings.attachments,
            previous=settings.previous,
            report_empty=settings.report_empty,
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
    settings.log(
        f"Asset preview: {dict(counts)}, {len(issues)} source notes. See {output / 'plan.json'}. No uploads."
    )
    for row in files:
        if row.get("status") == "missing":
            settings.log(f"  Missing: {row.get('name', '')}")
    return plan, plan_digest


def write_plan(folder: Path, plan: Mapping[str, object]) -> str:
    raw = (json.dumps(plan, ensure_ascii=False, indent=2) + "\n").encode()
    with (folder / "plan.json").open("xb") as stream:
        written = stream.write(raw)
        if written != len(raw):
            raise OSError(f"Incomplete write for {folder / 'plan.json'}")
    return hashlib.sha256(raw).hexdigest()


def read_image(folder: Path, row: Mapping[str, object]) -> bytes:
    name = row["name"]
    if not isinstance(name, str) or file_name(name) != name:
        raise ValueError("Invalid image name")
    path = folder / "images" / name
    if path.is_symlink() or path.parent.is_symlink() or folder.is_symlink():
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


def _plan_version(plan: Mapping[str, object], site: Site) -> PatchVersion:
    if plan.get("format") != 1 or plan.get("wiki") != site.api:
        raise ValueError(f"Expected an asset preview for {site.domain}.")
    build = plan.get("build")
    if not isinstance(build, str):
        invalid("Invalid asset preview")
    return PatchVersion(build)


def _plan_revisions(revisions: object) -> dict[str, int]:
    if revisions is None:
        return {}
    if not _is_dict(revisions):
        raise ValueError("Invalid asset preview")
    return {
        key: value
        for key, value in revisions.items()
        if isinstance(key, str) and isinstance(value, int)
    }


def _plan_issues(issues: object) -> list[list[str]]:
    if issues is None:
        return []
    if not _is_list(issues):
        raise ValueError("Invalid asset preview")
    return [list(map(str, issue)) for issue in issues if _is_list(issue)]


def _plan_files(files: object) -> list[dict[str, object]]:
    if files is None:
        return []
    if not _is_list(files):
        raise ValueError("Invalid asset preview")
    return [_object(row, "Invalid asset preview") for row in files if _is_dict(row)]


def load_plan(folder: Path, site: Site = POE2) -> tuple[AssetPlan, str]:
    raw = (folder / "plan.json").read_bytes()
    plan = _object(_json_value(raw), "Invalid asset preview")
    version = _plan_version(plan, site)
    revision_map = _plan_revisions(plan.get("revisions"))
    issue_rows = _plan_issues(plan.get("issues"))
    file_rows = _plan_files(plan.get("files"))
    index_sha256 = plan.get("index_sha256")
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
            raise ValueError(
                f"Identical PNGs: {other} and {name}. Choose one filename and reuse it."
            )


def _valid_plan_name(row: Mapping[str, object], seen: set[str]) -> str:
    raw_name = row.get("name")
    name = file_name(raw_name)
    if name != raw_name or name in seen:
        raise ValueError(f"Invalid or repeated filename {name}")
    seen.add(name)
    return name


def _missing_client_png(row: Mapping[str, object], name: str, sources: object) -> bool:
    if row.get("remote_sha1") is not None or not name.endswith(".png"):
        return False
    return _is_list(sources) and len(sources) == 1


def _selected_pending(
    folder: Path, rows: Sequence[Mapping[str, object]], selected: set[str]
) -> dict[str, Mapping[str, object]]:
    pending: dict[str, Mapping[str, object]] = {}
    seen: set[str] = set()
    for row in rows:
        name = _valid_plan_name(row, seen)
        if row.get("status") != "missing" or name not in selected:
            continue
        sources = row.get("sources")
        if not _missing_client_png(row, name, sources):
            raise ValueError(f"Not a missing client PNG: {name}")
        image = read_image(folder, row)
        if not image:
            raise ValueError(f"Empty client PNG: {name}")
        pending[name] = row
    if selected - pending.keys():
        raise ValueError("Select only missing filenames in this plan")
    return pending


def _check_revisions(api: WikiAPI, revisions: Mapping[str, int]) -> None:
    pages = api.snapshots(revisions) if revisions else {}
    if set(pages) != set(revisions):
        raise ValueError("Incomplete article lookups for the reviewed artwork.")
    for title, page in pages.items():
        if page is None or page.missing or page.revision != revisions[title] or page.title != title:
            raise ValueError(f"{title} changed; preview assets again")


def _filter_existing(api: WikiAPI, pending: dict[str, Mapping[str, object]]) -> None:
    states = api.file_states(pending)
    if set(states) != set(pending):
        raise ValueError("Incomplete file lookup.")
    for name, current in states.items():
        if current == pending[name].get("sha1"):
            del pending[name]
        elif current is not None:
            raise ValueError(f"{name} is no longer missing; preview again")


def _check_hash_duplicates(api: WikiAPI, pending: Mapping[str, Mapping[str, object]]) -> None:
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
            raise ValueError(
                f"{name} already exists as File:{match}. Reuse it or review the article links."
            )


def check_uploads(
    api: WikiAPI,
    folder: Path,
    selection: Iterable[str],
    digest: str,
    build: str,
) -> dict[str, Mapping[str, object]]:
    # Check every reviewed PNG and wiki revision before any upload.
    plan, current_digest = load_plan(folder, api.site)
    if digest != current_digest or plan.get("build") != build:
        raise ValueError("Asset plan changed. Reopen the preview before uploading.")
    selected = {file_name(name) for name in selection}
    pending = _selected_pending(folder, plan["files"], selected)
    if not pending:
        return {}
    revisions = plan.get("revisions", {})
    _check_revisions(api, revisions)
    _filter_existing(api, pending)
    if not pending:
        return {}
    _check_hash_duplicates(api, pending)
    return pending
