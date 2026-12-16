"""Typed, shell-independent requests for PyPoE commands.

Building a request does not read settings, access a snapshot, or run the task.
"""

from dataclasses import dataclass
from pathlib import Path
from typing import Literal

from PyPoE.export.catalog import MODULES, RESOURCES
from PyPoE.game.source.builds import PatchVersion
from PyPoE.support.names import is_local_label as is_local_label
from PyPoE.support.names import is_local_literal as is_local_literal


def _option(flag: str, value: str | Path | None) -> tuple[str, ...]:
    if value is None:
        return ()
    text = str(value)
    return (f"{flag}={text}",) if text.startswith("-") else (flag, text)


def _operand(value: str) -> tuple[str, ...]:
    if not value:
        return ()
    return ("--", value) if value.startswith("-") else (value,)


def validate_unique_name(name: str) -> None:
    if not name.strip():
        raise ValueError("Choose one unique name to export.")


@dataclass(frozen=True, slots=True)
class UniqueInvocation:
    """One unique lookup or single-draft export. None means bundled / stdout."""

    action: Literal["find", "export"]
    operand: str
    snapshot: Path | None = None
    output: Path | None = None

    def __post_init__(self) -> None:
        if self.output == Path("-"):
            object.__setattr__(self, "output", None)
        if self.action == "find":
            if self.output is not None:
                raise ValueError("A unique search prints names to stdout.")
        elif self.action == "export":
            validate_unique_name(self.operand)
        else:
            raise ValueError("Expected a unique search or export.")
        if any("\x00" in str(value) for value in (self.operand, self.snapshot, self.output)):
            raise ValueError("Command arguments cannot contain NUL.")

    @property
    def argv(self) -> tuple[str, ...]:
        """Canonical arguments without an executable or any shell quoting."""
        return (
            "unique",
            self.action,
            *_option("--unique-snapshot", self.snapshot),
            *_option("--output", self.output),
            *_operand(self.operand),
        )


def unique_find(query: str, *, snapshot: Path | None = None) -> UniqueInvocation:
    """An empty query lists canonical names, not aliases."""
    return UniqueInvocation("find", query, snapshot)


def unique_export(
    name: str, *, snapshot: Path | None = None, output: Path | None = None
) -> UniqueInvocation:
    """Export one exact unique name; a dash and an omitted output both print."""
    return UniqueInvocation("export", name, snapshot, output)


@dataclass(frozen=True, slots=True)
class TableInvocation:
    """One local schema lookup or a single-table JSON export."""

    argv: tuple[str, ...]

    def __post_init__(self) -> None:
        if any("\x00" in token for token in self.argv):
            raise ValueError("Command arguments cannot contain NUL.")


def _game(game: int) -> str:
    if type(game) is not int or game not in (1, 2):
        raise ValueError("Choose game 1 or 2.")
    return str(game)


def _exact_patch(patch: str | None) -> None:
    if not isinstance(patch, str):
        raise ValueError("Choose an exact patch.")
    PatchVersion(patch)


def _absolute(path: Path, label: str) -> Path:
    try:
        return path.expanduser().absolute()
    except (OSError, RuntimeError) as exc:
        raise ValueError(f"Could not resolve the {label}. Use an absolute path.") from exc


def local_path(value: str | Path, label: str) -> Path:
    text = str(value) if isinstance(value, (str, Path)) else ""
    if (
        not text.strip()
        or "://" in text
        or text.replace("\\", "/").startswith("//")
        or not is_local_literal(text)
        or text == "-"
    ):
        raise ValueError(f"Choose a local {label}.")
    return _absolute(Path(value), label)


@dataclass(frozen=True, slots=True)
class BulkExport:
    argv: tuple[str, ...]
    directory: Path
    report: Path | None = None


def bulk_formats(topic: str, game: int) -> tuple[str, ...]:
    """The first format is the editor default. No choices means no export."""
    _game(game)
    resource = RESOURCES.get(topic)
    if not resource or game not in resource.games:
        return ()
    if not resource.builder and topic not in {"gem", "module", "data"}:
        return ()
    return resource.formats


def module_names(game: int) -> tuple[str, ...]:
    _game(game)
    return tuple(sorted(MODULES[game]))


def bulk_export(
    topic: str,
    *,
    game: int,
    patch: str | None,
    data_dir: str | Path | None,
    output_dir: str | Path,
    language: str,
    format: str = "wikitext",
    module: str | None = None,
    config: str | Path | None = None,
) -> BulkExport:
    """Save local drafts independently of a wiki comparison."""
    from PyPoE.support.settings import validate

    formats = bulk_formats(topic, game)
    if not formats:
        raise ValueError(f"No bulk export for {topic} in PoE {game}.")
    if format not in formats:
        raise ValueError(f"Choose a supported {topic} format: {', '.join(formats)}.")
    if topic == "module" and module not in module_names(game):
        raise ValueError(f"Choose a Lua module available for PoE {game}.")
    if topic != "module" and module is not None:
        raise ValueError("Only a module export accepts a module name.")
    resource = RESOURCES[topic]
    folder = local_path(output_dir, "output directory")
    destination = ("--output-dir", str(folder))
    if topic == "unique":
        return BulkExport(
            ("unique", "export", "--offline", "--all", "--format", format, *destination), folder
        )
    if game == 2:
        _exact_patch(patch)
    elif patch is not None:
        PatchVersion(patch)
    if data_dir is None:
        raise ValueError("Choose a local game directory.")
    root = local_path(data_dir, "game directory")
    source = (*_option("--patch", patch if game == 2 else None), "--data-dir", str(root))
    if topic == "data":
        return BulkExport(
            ("table", "catalog", "--offline", *source, *destination), folder, folder / "tables.json"
        )
    lang = game == 2 and resource.language
    return BulkExport(
        (
            topic,
            "export",
            "--offline",
            *(("--all",) if not module else ()),
            *_option("--config", local_path(config, "profile") if config else None),
            *(("--exclude-gems",) if game == 1 and topic == "item" else ()),
            *_option("--game", str(game) if len(resource.games) > 1 else None),
            *_option("--format", format if len(formats) > 1 else None),
            *source,
            *_option("--language", validate("language", language) if lang else None),
            *destination,
            *((module,) if module else ()),
        ),
        folder,
        folder / "gems.json" if topic == "gem" else None,
    )


@dataclass(frozen=True, slots=True)
class ReleaseRun:
    """An exact report location, known before the command starts."""

    argv: tuple[str, ...]
    directory: Path

    @property
    def report(self) -> Path:
        return self.directory / "report.json"


@dataclass(frozen=True, slots=True)
class ReleasePreview(ReleaseRun):
    topic: str
    patch: str
    data_dir: Path
    live: bool
    create: bool
    cache_file: Path | None = None
    allow_download: bool = False
    game: int = 2


@dataclass(frozen=True, slots=True)
class ReleasePublication:
    """The supervisor can check the approval without interpreting command-line flags."""

    approval: Path
    digest: str
    limit: int
    directory: Path
    game: int

    @property
    def report(self) -> Path:
        return self.directory / "report.json"

    @property
    def argv(self) -> tuple[str, ...]:
        return (
            "wiki",
            "publish",
            str(self.approval),
            "--sha256",
            self.digest,
            "--limit",
            str(self.limit),
            "--run-id",
            self.directory.name,
            "--no-input",
        )


def _release_scope(topic: str, patch: str, root: Path, state: Path, name: str) -> tuple[str, ...]:
    """Preview and publish pin the same inputs, but each run has a distinct report."""
    return (
        "--topic",
        topic,
        "--patch",
        patch,
        "--data-dir",
        str(root),
        "--state-dir",
        str(state),
        "--run-id",
        name,
    )


def _review_digest(digest: str) -> str:
    import re

    if not isinstance(digest, str) or not re.fullmatch(r"[a-f0-9]{64}", digest):
        raise ValueError("Choose a verified selection of reviewed changes.")
    return digest


def release_publish(
    preview: ReleasePreview, *, approval: str | Path, digest: str, limit: int, create: bool
) -> ReleasePublication:
    from PyPoE.wiki.release import TOPICS, new_run_name
    from PyPoE.wiki.release.selection import WRITE_TOPICS

    if not preview.live or TOPICS.get(preview.topic) not in WRITE_TOPICS:
        raise ValueError("Choose a live comparison before publishing.")
    if type(create) is not bool or (create and not preview.create):
        raise ValueError("New pages require a comparison with creation enabled.")
    if type(limit) is not int or limit < 1:
        raise ValueError("Choose a positive edit limit.")
    path = local_path(approval, "approval file")
    if path.parent != preview.directory:
        raise ValueError("Choose the approval from this comparison.")
    return ReleasePublication(
        path, _review_digest(digest), limit, preview.directory.parent / new_run_name(), preview.game
    )


def release_preview(
    topic: str,
    *,
    patch: str,
    data_dir: str | Path,
    state_dir: str | Path,
    snapshot: str | Path | None = None,
    live: bool = False,
    login_reader: bool = False,
    discovery: str | None = None,
    seed_dump: str | Path | None = None,
    game: int = 2,
    create: bool = False,
    reviewed: str | Path | None = None,
    reviewed_sha256: str | None = None,
    cache_file: str | Path | None = None,
    allow_download: bool = False,
    titles: tuple[str, ...] = (),
    drafts: tuple[Path, ...] = (),
    mappings: tuple[Path, ...] = (),
) -> ReleasePreview:
    """Compare one topic against a snapshot or an explicitly requested live read."""
    from PyPoE.wiki.release import TOPICS, new_run_name
    from PyPoE.wiki.release.selection import ARTWORK_TOPICS

    if _game(game) != "2":
        raise ValueError("Release previews are only available for PoE 2.")
    if not isinstance(topic, str) or topic not in TOPICS:
        raise ValueError("Choose one release topic.")
    _exact_patch(patch)
    if type(live) is not bool or live == (snapshot is not None):
        raise ValueError("Choose a wiki snapshot or explicitly request a live comparison.")
    if type(allow_download) is not bool or (
        allow_download and (not live or TOPICS[topic] not in ARTWORK_TOPICS | {"artwork"})
    ):
        raise ValueError("Artwork downloads require a live article comparison.")
    if discovery is not None and (
        not live
        or topic not in ("item", "gem")
        or discovery not in ("smart", "quick", "exhaustive")
    ):
        raise ValueError("Choose smart, quick or exhaustive for live gem/item discovery.")
    if seed_dump is not None:
        if not live or topic not in ("gem", "item", "todo") or discovery == "quick":
            raise ValueError("XML dumps require live item, gem or todo discovery, not Quick.")
        seed_dump = local_path(seed_dump, "wiki XML dump")
    if cache_file is not None:
        if not live:
            raise ValueError("Choose a live comparison to use a wiki revision cache.")
        cache_file = local_path(cache_file, "wiki revision cache")
    if type(login_reader) is not bool or (login_reader and not live):
        raise ValueError("Reader login requires a live preview.")
    if type(create) is not bool:
        raise ValueError("Choose whether to include new pages.")
    if reviewed_sha256 is not None:
        if reviewed is None:
            raise ValueError("Choose a saved selection before checking its digest.")
        _review_digest(reviewed_sha256)
    if reviewed is not None:
        from PyPoE.wiki.release.selection import ARTICLE_TOPICS

        if TOPICS[topic] not in ARTICLE_TOPICS:
            raise ValueError("Choose an article topic for a reviewed selection.")
        reviewed = local_path(reviewed, "saved review file")
    root = local_path(data_dir, "game directory")
    state = local_path(state_dir, "state directory")
    mode = (
        ("--live",)
        if snapshot is None
        else ("--offline", "--wiki-snapshot", str(local_path(snapshot, "wiki snapshot")))
    )
    name = new_run_name()
    return ReleasePreview(
        (
            "wiki",
            "compare",
            *mode,
            *_release_scope(topic, patch, root, state, name),
            *_option("--cache-file", cache_file),
            *_option("--discovery", discovery),
            *_option("--seed-dump", seed_dump),
            *(("--allow-download",) if allow_download else ()),
            *(("--login-reader",) if login_reader else ()),
            *(arg for title in titles for arg in ("--page", title)),
            *(arg for path in drafts for arg in ("--draft", str(path))),
            *(arg for path in mappings for arg in ("--mapping", str(path))),
            *(("--check-existing",) if topic == "artwork" else ()),
            *_option("--marks", reviewed),
            *_option("--marks-sha256", reviewed_sha256),
            *(("--create",) if create else ()),
        ),
        state / patch / name,
        topic,
        patch,
        root,
        live,
        create,
        cache_file,
        allow_download,
    )


@dataclass(frozen=True, slots=True)
class BuildVerification:
    """One read-only build check, independent of the child process's cwd."""

    game: int
    patch: str
    cache_dir: Path
    tables: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        _game(self.game)
        _exact_patch(self.patch)
        if not isinstance(self.cache_dir, Path) or not str(self.cache_dir).strip():
            raise ValueError("Choose a local cache parent.")
        parent = _absolute(self.cache_dir, "cache parent")
        if not str(parent).isprintable():
            raise ValueError("Choose a cache parent without control characters.")
        object.__setattr__(self, "cache_dir", parent)
        if not isinstance(self.tables, tuple) or any(
            not isinstance(name, str) or not name.strip() or not name.isprintable()
            for name in self.tables
        ):
            raise ValueError("Give each table name as a separate non-blank value.")

    @property
    def argv(self) -> tuple[str, ...]:
        options = [word for name in self.tables for word in _option("--table", name)]
        return (
            "build",
            "verify",
            "--offline",
            "--game",
            str(self.game),
            "--patch",
            self.patch,
            "--cache-dir",
            str(self.cache_dir),
            *options,
        )


def build_verify(
    *, game: int, patch: str, cache_dir: str | Path, tables: tuple[str, ...] = ()
) -> BuildVerification:
    """Check CACHE_DIR/PATCH. Omit table filters to verify the whole build."""
    if isinstance(cache_dir, str):
        # Path("") would silently turn a blank form field into the current directory.
        if not cache_dir.strip() or "://" in cache_dir:
            raise ValueError("Choose a local cache parent.")
        cache_dir = Path(cache_dir)
    return BuildVerification(game, patch, cache_dir, tables)


@dataclass(frozen=True, slots=True)
class LocalRequest:
    """One explicit offline PoE 2 source and its canonical command."""

    data_dir: Path
    language: str
    patch: str | None
    argv: tuple[str, ...]


def _local_request(
    resource: Literal["item", "gem"],
    action: Literal["find", "inspect", "export"],
    value: str,
    data_dir: str | Path,
    language: str,
    patch: str | None,
    *,
    by_id: bool = False,
    effect: str | None = None,
    output: Path | None = None,
) -> LocalRequest:
    from PyPoE.support.settings import validate

    if not isinstance(data_dir, (str, Path)) or not str(data_dir).strip() or "://" in str(data_dir):
        raise ValueError("Choose a local data directory.")
    root = _absolute(Path(data_dir), "data directory")
    valid_operand = str.isprintable if by_id else is_local_literal
    if not isinstance(value, str) or not valid_operand(value) or not is_local_literal(str(root)):
        raise ValueError("Names and directories cannot contain control characters.")
    language = validate("language", language)
    if patch is not None:
        _exact_patch(patch)
    item_options = (
        ("--game", "2", "--format", "wikitext") if resource == "item" and action == "export" else ()
    )
    argv = (
        resource,
        action,
        "--offline",
        "--data-dir",
        str(root),
        "--language",
        language,
        *_option("--patch", patch),
        *item_options,
        *_option("--effect", effect),
        *_option("--output", output),
        *(_option("--id", value) if by_id else _operand(value)),
    )
    return LocalRequest(root, language, patch, argv)


def item_find(
    query: str, *, data_dir: str | Path, language: str, patch: str | None = None
) -> LocalRequest:
    return _local_request("item", "find", query, data_dir, language, patch)


def gem_find(
    query: str, *, data_dir: str | Path, language: str, patch: str | None = None
) -> LocalRequest:
    return _local_request("gem", "find", query, data_dir, language, patch)


def _selector(kind: str, name: str | None, metadata_id: str | None) -> str:
    """The local forms accept one exact name or an explicit metadata ID."""
    if name is None and metadata_id is not None:
        if (
            not isinstance(metadata_id, str)
            or not metadata_id.startswith("Metadata/")
            or not metadata_id.removeprefix("Metadata/").strip()
        ):
            raise ValueError("--id needs the exact Metadata/... identifier.")
        return metadata_id
    if (
        metadata_id is not None
        or not isinstance(name, str)
        or not name.strip()
        or name.casefold().startswith("metadata/")
    ):
        raise ValueError(f"Give one {kind} name or use --id Metadata/… for an exact game ID.")
    return name


def gem_selector(name: str | None, gem_id: str | None) -> str:
    return _selector("gem", name, gem_id)


def gem_inspect(
    name: str | None = None,
    *,
    gem_id: str | None = None,
    data_dir: str | Path,
    language: str,
    patch: str | None = None,
) -> LocalRequest:
    """Request source JSON on stdout; the CLI still requires a pinned local index."""
    value = gem_selector(name, gem_id)
    return _local_request(
        "gem", "inspect", value, data_dir, language, patch, by_id=gem_id is not None
    )


def item_export(
    name: str | None = None,
    *,
    item_id: str | None = None,
    output: Path | None = None,
    data_dir: str | Path,
    language: str,
    patch: str | None = None,
) -> LocalRequest:
    """Print or save one PoE 2 base-item draft without exporting images."""
    value = _selector("item", name, item_id)
    return _local_request(
        "item", "export", value, data_dir, language, patch, by_id=item_id is not None, output=output
    )


def gem_export(
    name: str | None = None,
    *,
    gem_id: str | None = None,
    effect: str | None = None,
    output: Path | None = None,
    data_dir: str | Path,
    language: str,
    patch: str | None = None,
) -> LocalRequest:
    """Print or save matching PoE 2 variants, optionally narrowed to a granted-effect ID."""
    value = gem_selector(name, gem_id)
    if effect is not None and (
        not isinstance(effect, str) or not effect.strip() or not effect.isprintable()
    ):
        raise ValueError("Give a non-blank granted-effect ID or omit the effect filter.")
    return _local_request(
        "gem",
        "export",
        value,
        data_dir,
        language,
        patch,
        by_id=gem_id is not None,
        effect=effect,
        output=output,
    )


def _table_patch(game: int, patch: str | None, error: str) -> tuple[str, ...]:
    if patch is None:
        return ()
    if game != 2:
        raise ValueError(error)
    return _option("--patch", PatchVersion(patch).value)


def table_find(query: str, *, game: int, patch: str | None = None) -> TableInvocation:
    """Look up bundled schema labels, not the contents of a game installation."""
    layout = _table_patch(game, patch, "Table names vary by patch only for PoE 2.")
    return TableInvocation(("table", "find", "--game", _game(game), *layout, *_operand(query)))


def table_export(
    name: str,
    *,
    game: int,
    data_dir: Path,
    language: str,
    compact: bool = False,
    objects: bool = False,
    patch: str | None = None,
    output: Path | None = None,
) -> TableInvocation:
    """Request JSON for exactly one table without consulting saved preferences."""
    if not name.strip() or not language.strip():
        raise ValueError("Choose one table and a language.")
    args = [
        "table",
        "export",
        "--game",
        _game(game),
        "--format",
        "json",
        *_option("--data-dir", data_dir),
        *_option("--language", language),
        *_table_patch(game, patch, "An explicit layout requires PoE 2."),
    ]
    if compact:
        args.append("--compact")
    if objects:
        args.append("--objects")
    if output != Path("-"):
        args.extend(_option("--output", output))
    return TableInvocation((*args, *_operand(name)))
