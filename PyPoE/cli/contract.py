"""Typed, shell-independent requests for PyPoE commands.

Building a request does not read settings, access a snapshot, or run the task.
"""

from dataclasses import dataclass
from pathlib import Path
from typing import Literal

from PyPoE.export.catalog import MAP_KINDS, MODULES, RESOURCES, SERIES_TOPICS, comparisons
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


def _draft_command(topic: str, game: int) -> str:
    # PoE 1 projects gems through the item exporter, including transfigured variants.
    return "item" if game == 1 and topic == "gem" else topic


def bulk_formats(topic: str, game: int) -> tuple[str, ...]:
    """The first format is the editor default. No choices means no export."""
    _game(game)
    resource = RESOURCES.get(_draft_command(topic, game))
    if not resource or game not in resource.games:
        return ()
    if not resource.builder and topic not in {"gem", "module", "data", *MAP_KINDS}:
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
    series_id: str | None = None,
    alternate: bool = False,
    config: str | Path | None = None,
) -> BulkExport:
    """Save local drafts independently of a wiki comparison."""
    from PyPoE.support.settings import validate

    formats = bulk_formats(topic, game)
    if not formats:
        raise ValueError(f"No bulk export for {topic} in PoE {game}.")
    if format not in formats:
        raise ValueError(f"Choose a supported {topic} format: {', '.join(formats)}.")
    if alternate and topic != "passive":
        raise ValueError("Only passive skills have an alternate tree.")
    if topic == "module" and module not in module_names(game):
        raise ValueError(f"Choose a Lua module available for PoE {game}.")
    if topic != "module" and module is not None:
        raise ValueError("Only a module export accepts a module name.")
    if series_id is not None and (topic not in SERIES_TOPICS or not series_id.strip()):
        raise ValueError("Choose a map series ID with maps or atlas nodes.")
    command = _draft_command(topic, game)
    resource = RESOURCES[command]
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
    selector = () if module else ("--all",)
    if command == "item" and topic == "gem":
        from PyPoE.wiki.poe1 import GEM_CLASSES

        selector = tuple(word for name in GEM_CLASSES for word in ("--class-id", name))
    elif topic in MAP_KINDS and topic != "map":
        selector = ("--kind", MAP_KINDS[topic])
        command = "map"
    return BulkExport(
        (
            command,
            "export",
            "--offline",
            *selector,
            *(("--alternate",) if alternate else ()),
            *_option("--series-id", series_id),
            *_option("--config", local_path(config, "profile") if config else None),
            *(("--exclude-gems",) if game == 1 and topic == "item" else ()),
            *_option("--game", str(game) if len(resource.games) > 1 and command != "gem" else None),
            *_option("--format", format if len(formats) > 1 else None),
            *source,
            *_option("--language", validate("language", language) if lang else None),
            *destination,
            *((module,) if module else ()),
        ),
        folder,
        folder / "gems.json" if command == "gem" else None,
    )


@dataclass(frozen=True, slots=True)
class ReleasePreview:
    """An exact report location, known before the command starts."""

    argv: tuple[str, ...]
    directory: Path
    topic: str
    patch: str
    data_dir: Path
    live: bool
    create: bool
    game: int = 2

    @property
    def report(self) -> Path:
        return self.directory / "report.json"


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


def release_publish(
    preview: ReleasePreview, *, approval: str | Path, digest: str, limit: int, create: bool
) -> ReleasePublication:
    from PyPoE.wiki.release import new_run_name, review_digest
    from PyPoE.wiki.release.selection import WRITE_TOPICS

    if not preview.live or comparisons(preview.game).get(preview.topic) not in WRITE_TOPICS:
        raise ValueError("Choose a live comparison before publishing.")
    if type(create) is not bool or (create and not preview.create):
        raise ValueError("New pages require a comparison with creation enabled.")
    if type(limit) is not int or limit < 1:
        raise ValueError("Choose a positive edit limit.")
    path = local_path(approval, "approval file")
    if path.parent != preview.directory:
        raise ValueError("Choose the approval from this comparison.")
    return ReleasePublication(
        path, review_digest(digest), limit, preview.directory.parent / new_run_name(), preview.game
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
    fields: tuple[str, ...] = (),
    modules: tuple[str, ...] = (),
    series_id: str | None = None,
    drafts: tuple[Path, ...] = (),
    mappings: tuple[Path, ...] = (),
) -> ReleasePreview:
    """Compare one topic against a snapshot or an explicitly requested live read."""
    from PyPoE.wiki.release import Comparison, new_run_name
    from PyPoE.wiki.sites import SITES

    game_arg = _game(game)
    if not isinstance(topic, str):
        raise ValueError("Choose one release topic.")
    _exact_patch(patch)
    if type(live) is not bool or live == (snapshot is not None):
        raise ValueError("Choose a wiki snapshot or explicitly request a live comparison.")
    if cache_file is not None:
        if not live:
            raise ValueError("Choose a live comparison to use a wiki revision cache.")
        cache_file = local_path(cache_file, "wiki revision cache")
    if seed_dump is not None:
        seed_dump = local_path(seed_dump, "wiki XML dump")
    if reviewed is not None:
        reviewed = local_path(reviewed, "saved review file")
    if snapshot is not None:
        snapshot = local_path(snapshot, "wiki snapshot")
    drafts = tuple(local_path(path, "draft") for path in drafts)
    mappings = tuple(local_path(path, "image mapping") for path in mappings)
    Comparison(
        game=game,
        topics=(topic,),
        modules=modules,
        series_id=series_id,
        snapshot=snapshot,
        login_reader=login_reader,
        discovery=discovery,
        allow_download=allow_download,
        seed_dump=seed_dump,
        titles=titles,
        fields=fields,
        drafts=drafts,
        mappings=mappings,
        create=create,
        marks=reviewed,
        marks_digest=reviewed_sha256,
    ).targets()
    root = local_path(data_dir, "game directory")
    state = local_path(state_dir, "state directory")
    mode = ("--live",) if live else ("--offline", "--wiki-snapshot", str(snapshot))
    name = new_run_name()
    return ReleasePreview(
        (
            "wiki",
            "compare",
            *mode,
            "--game",
            game_arg,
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
            *_option("--cache-file", cache_file),
            *(arg for group in modules for arg in _option("--module", group)),
            *_option("--series-id", series_id),
            *_option("--discovery", discovery),
            *_option("--seed-dump", seed_dump),
            *(("--allow-download",) if allow_download else ()),
            *(("--login-reader",) if login_reader else ()),
            *(arg for title in titles for arg in _option("--page", title)),
            *(arg for field in fields for arg in _option("--field", field)),
            *(arg for path in drafts for arg in ("--draft", str(path))),
            *(arg for path in mappings for arg in ("--mapping", str(path))),
            *(("--check-existing",) if topic == "artwork" else ()),
            *_option("--marks", reviewed),
            *_option("--marks-sha256", reviewed_sha256),
            *(("--create",) if create else ()),
        ),
        SITES[game].state(state) / patch / name,
        topic,
        patch,
        root,
        live,
        create,
        game,
    )


def release_verify(directory: Path, *, login_reader: bool = False) -> tuple[tuple[str, ...], Path]:
    """Read the recorded publication and save a separate verification report."""
    from PyPoE.wiki.release import new_run_name

    run = local_path(directory, "publication directory")
    name = new_run_name()
    argv = (
        "wiki",
        "verify",
        str(run),
        "--run-id",
        name,
        *(("--login-reader",) if login_reader else ()),
    )
    return argv, run.parent / name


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
    metadata_id: str | None = None


def local_request(
    resource: Literal["item", "gem"],
    action: Literal["find", "inspect", "export"],
    name: str | None,
    data_dir: str | Path,
    language: str,
    patch: str | None,
    *,
    metadata_id: str | None = None,
    effect: str | None = None,
    output: Path | None = None,
) -> LocalRequest:
    from PyPoE.support.settings import validate

    if resource not in ("item", "gem") or action not in ("find", "inspect", "export"):
        raise ValueError("Choose a local base item or gem operation.")
    if action == "inspect" and resource != "gem":
        raise ValueError("Only gems support source inspection.")
    if action == "find" and (metadata_id is not None or output is not None):
        raise ValueError("A local search accepts a query and prints names to stdout.")
    if effect is not None and (
        (resource, action) != ("gem", "export")
        or not isinstance(effect, str)
        or not effect.strip()
        or not effect.isprintable()
    ):
        raise ValueError("Give a non-blank granted-effect ID or omit the effect filter.")
    value = name if action == "find" else selector(resource, name, metadata_id)
    valid_operand = str.isprintable if metadata_id else is_local_literal
    if (
        not isinstance(value, str)
        or not valid_operand(value)
        or not is_local_literal(str(data_dir))
    ):
        raise ValueError("Names and directories cannot contain control characters.")
    root = local_path(data_dir, "data directory")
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
        *(_option("--id", metadata_id) if metadata_id else _operand(value)),
    )
    return LocalRequest(root, language, patch, argv, metadata_id)


def item_find(
    query: str, *, data_dir: str | Path, language: str, patch: str | None = None
) -> LocalRequest:
    return local_request("item", "find", query, data_dir, language, patch)


def gem_find(
    query: str, *, data_dir: str | Path, language: str, patch: str | None = None
) -> LocalRequest:
    return local_request("gem", "find", query, data_dir, language, patch)


def selector(kind: str, name: str | None, metadata_id: str | None) -> str:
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


def gem_inspect(
    name: str | None = None,
    *,
    gem_id: str | None = None,
    data_dir: str | Path,
    language: str,
    patch: str | None = None,
) -> LocalRequest:
    """Request source JSON on stdout; the CLI still requires a pinned local index."""
    return local_request("gem", "inspect", name, data_dir, language, patch, metadata_id=gem_id)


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
    return local_request(
        "item", "export", name, data_dir, language, patch, metadata_id=item_id, output=output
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
    return local_request(
        "gem",
        "export",
        name,
        data_dir,
        language,
        patch,
        metadata_id=gem_id,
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
