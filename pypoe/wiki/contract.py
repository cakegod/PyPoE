"""Typed, shell-independent requests for PyPoE commands.

Building a request does not read settings, access a snapshot, or run the task.
"""

from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Literal, Required, TypedDict, Unpack, cast, overload

from pypoe.export.catalog import (
    ARTWORK_TOPICS,
    MAP_KINDS,
    MODULES,
    RESOURCES,
    SERIES_TOPICS,
    Resource,
    comparisons,
)
from pypoe.game.source.builds import PatchVersion
from pypoe.support.names import is_local_label, is_local_literal

_POE2 = 2

__all__ = ["is_local_label", "is_local_literal"]


def _options(**values: object) -> tuple[str, ...]:
    """Keep repeated options ordered and dash-prefixed values literal.

    Returns:
        The computed value.

    Raises:
        ValueError: Raised when the operation cannot complete.
    """
    args: list[str] = []
    for key, value in values.items():
        flag = "--" + key.replace("_", "-")
        if value is None or value is False:
            continue
        if value is True:
            args.append(flag)
            continue
        items = cast("tuple[object, ...]", value) if isinstance(value, tuple) else (value,)
        for item in items:
            text = str(item)
            if "\0" in text:
                raise ValueError("Command arguments cannot contain NUL.")
            if text.startswith("-"):
                args.append(f"{flag}={text}")
            else:
                args.extend((flag, text))
    return tuple(args)


def _operand(value: str) -> tuple[str, ...]:
    if not value:
        return ()
    return ("--", value) if value.startswith("-") else (value,)


def _validate_options(
    options: Mapping[str, object],
    required: tuple[str, ...],
    allowed: frozenset[str],
    function: str,
) -> None:
    if extra := sorted(options.keys() - allowed):
        raise TypeError(f"{function}() got an unexpected keyword argument {extra[0]!r}")
    missing = [key for key in required if key not in options]
    if missing:
        plural = "" if len(missing) == 1 else "s"
        names = ", ".join(repr(key) for key in missing)
        raise TypeError(
            f"{function}() missing {len(missing)} required keyword-only argument{plural}: {names}"
        )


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
                msg = "A unique search prints names to stdout."
                raise ValueError(msg)
        elif self.action == "export":
            validate_unique_name(self.operand)
        else:
            msg = "Expected a unique search or export."
            raise ValueError(msg)
        if any("\x00" in str(value) for value in (self.operand, self.snapshot, self.output)):
            msg = "Command arguments cannot contain NUL."
            raise ValueError(msg)

    @property
    def argv(self) -> tuple[str, ...]:
        """Canonical arguments without an executable or any shell quoting."""
        return (
            "unique",
            self.action,
            *_options(unique_snapshot=self.snapshot, output=self.output),
            *_operand(self.operand),
        )


def unique_find(query: str, *, snapshot: Path | None = None) -> UniqueInvocation:
    """An empty query lists canonical names, not aliases.

    Returns:
        The computed value.
    """
    return UniqueInvocation("find", query, snapshot)


def unique_export(
    name: str, *, snapshot: Path | None = None, output: Path | None = None
) -> UniqueInvocation:
    """Export one exact unique name; a dash and an omitted output both print.

    Returns:
        The computed value.
    """
    return UniqueInvocation("export", name, snapshot, output)


@dataclass(frozen=True, slots=True)
class TableInvocation:
    """One local schema lookup or a single-table JSON export."""

    argv: tuple[str, ...]

    def __post_init__(self) -> None:
        if any("\x00" in token for token in self.argv):
            raise ValueError("Command arguments cannot contain NUL.")


def _game(game: int) -> None:
    if type(game) is not int or game not in {1, 2}:
        raise ValueError("Choose game 1 or 2.")


def _exact_patch(patch: str | None) -> None:
    if type(patch) is not str:
        raise ValueError("Choose an exact patch.")
    if not PatchVersion(patch).value:
        raise ValueError("Choose an exact patch.")


def _absolute(path: Path, label: str) -> Path:
    try:
        return path.expanduser().absolute()
    except (OSError, RuntimeError) as exc:
        raise ValueError(f"Could not resolve the {label}. Use an absolute path.") from exc


def local_path(value: str | Path, label: str) -> Path:
    text = str(value)
    if (
        not text.strip()
        or "://" in text
        or text.replace("\\", "/").startswith("//")
        or not is_local_literal(text)
        or text == "-"
    ):
        raise ValueError(f"Choose a local {label}.")
    return _absolute(Path(text), label)


@dataclass(frozen=True, slots=True)
class BulkExport:
    argv: tuple[str, ...]
    directory: Path
    report: Path | None = None


def _draft_command(topic: str, game: int) -> str:
    # PoE 1 projects gems through the item exporter, including transfigured variants.
    return "item" if game == 1 and topic == "gem" else topic


def bulk_formats(topic: str, game: int) -> tuple[str, ...]:
    """The first format is the editor default. No choices means no export.

    Returns:
        The computed value.
    """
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


class _BulkExportOptions(TypedDict, total=False):
    game: Required[int]
    patch: Required[str | None]
    data_dir: Required[str | Path | None]
    output_dir: Required[str | Path]
    language: Required[str]
    output_format: str
    module: str | None
    series_id: str | None
    alternate: bool
    config: str | Path | None
    format: str


_BULK_REQUIRED = ("game", "patch", "data_dir", "output_dir", "language")
_BULK_ALLOWED = frozenset(
    {
        "game",
        "patch",
        "data_dir",
        "output_dir",
        "language",
        "output_format",
        "module",
        "series_id",
        "alternate",
        "config",
        "format",
    }
)


@dataclass(frozen=True, slots=True)
class _BulkRequest:
    topic: str
    game: int
    patch: str | None
    data_dir: str | Path | None
    output_dir: str | Path
    language: str
    output_format: str
    module: str | None
    series_id: str | None
    alternate: bool
    config: str | Path | None


@dataclass(frozen=True, slots=True)
class _BulkTarget:
    command: str
    resource: Resource
    topic: str
    formats: tuple[str, ...]


def _bulk_request(topic: str, options: _BulkExportOptions) -> _BulkRequest:
    output_format = options.get("output_format", "wikitext")
    if "format" in options:
        if output_format != "wikitext":
            raise ValueError("Pass either output_format or the legacy format option, not both.")
        output_format = options["format"]
    return _BulkRequest(
        topic,
        options["game"],
        options["patch"],
        options["data_dir"],
        options["output_dir"],
        options["language"],
        output_format,
        options.get("module"),
        options.get("series_id"),
        options.get("alternate", False),
        options.get("config"),
    )


def _bulk_target(request: _BulkRequest) -> _BulkTarget:
    formats = bulk_formats(request.topic, request.game)
    if not formats:
        raise ValueError(f"No bulk export for {request.topic} in PoE {request.game}.")
    if request.output_format not in formats:
        raise ValueError(f"Choose a supported {request.topic} format: {', '.join(formats)}.")
    if request.alternate and request.topic != "passive":
        raise ValueError("Only passive skills have an alternate tree.")
    if request.topic == "module" and request.module not in module_names(request.game):
        raise ValueError(f"Choose a Lua module available for PoE {request.game}.")
    if request.topic != "module" and request.module is not None:
        raise ValueError("Only a module export accepts a module name.")
    if request.series_id is not None and (
        request.topic not in SERIES_TOPICS or not request.series_id.strip()
    ):
        raise ValueError("Choose a map series ID with maps or atlas nodes.")
    command = _draft_command(request.topic, request.game)
    return _BulkTarget(command, RESOURCES[command], request.topic, formats)


def _bulk_draft_export(
    request: _BulkRequest,
    target: _BulkTarget,
    root: Path,
    folder: Path,
) -> BulkExport:
    from pypoe.support.settings import validate

    classes = ()
    if request.game == 1 and request.topic == "gem":
        from pypoe.wiki.poe1 import GEM_CLASSES

        classes = tuple(GEM_CLASSES)
    kind = MAP_KINDS.get(request.topic) if request.topic != "map" else None
    args = _options(
        all=not (request.module or classes or kind),
        class_id=classes,
        kind=kind,
        alternate=request.alternate,
        series_id=request.series_id,
        config=local_path(request.config, "profile") if request.config is not None else None,
        exclude_gems=request.game == 1 and request.topic == "item",
        game=request.game if len(target.resource.games) > 1 and target.command != "gem" else None,
        format=request.output_format if len(target.formats) > 1 else None,
        patch=request.patch if request.game == _POE2 else None,
        data_dir=root,
        language=validate("language", request.language)
        if request.game == _POE2 and target.resource.language
        else None,
        output_dir=folder,
    )
    argv = (
        "map" if kind else target.command,
        "export",
        "--offline",
        *args,
        *_operand(request.module or ""),
    )
    report = folder / "gems.json" if target.command == "gem" else None
    return BulkExport(argv, folder, report)


def bulk_export(topic: str, **options: Unpack[_BulkExportOptions]) -> BulkExport:
    """Save local drafts independently of a wiki comparison.

    Returns:
        The computed value.

    Raises:
        ValueError: Raised when the operation cannot complete.
    """
    _validate_options(options, _BULK_REQUIRED, _BULK_ALLOWED, "bulk_export")
    request = _bulk_request(topic, options)
    target = _bulk_target(request)
    folder = local_path(request.output_dir, "output directory")
    if request.topic == "unique":
        args = _options(all=True, format=request.output_format, output_dir=folder)
        return BulkExport(("unique", "export", "--offline", *args), folder)
    if request.game == _POE2 or request.patch is not None:
        _exact_patch(request.patch)
    if request.data_dir is None:
        raise ValueError("Choose a local game directory.")
    root = local_path(request.data_dir, "game directory")
    if request.topic == "data":
        args = _options(patch=request.patch, data_dir=root, output_dir=folder)
        return BulkExport(("table", "catalog", "--offline", *args), folder, folder / "tables.json")
    return _bulk_draft_export(request, target, root, folder)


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
        args = _options(
            sha256=self.digest, limit=self.limit, run_id=self.directory.name, no_input=True
        )
        return ("wiki", "publish", str(self.approval), *args)


def release_publish(
    preview: ReleasePreview, *, approval: str | Path, digest: str, limit: int, create: bool
) -> ReleasePublication:
    from pypoe.wiki.release import new_run_name, review_digest
    from pypoe.wiki.release.selection import WRITE_TOPICS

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


class _ReleasePreviewOptions(TypedDict, total=False):
    snapshot: str | Path | None
    live: bool
    login_reader: bool
    discovery: str | None
    seed_dump: str | Path | None
    game: int
    create: bool
    reviewed: str | Path | None
    reviewed_sha256: str | None
    cache_file: str | Path | None
    allow_download: bool
    titles: tuple[str, ...]
    fields: tuple[str, ...]
    modules: tuple[str, ...]
    series_id: str | None
    drafts: tuple[Path, ...]
    mappings: tuple[Path, ...]


_RELEASE_PREVIEW_ALLOWED = frozenset(
    {
        "snapshot",
        "live",
        "login_reader",
        "discovery",
        "seed_dump",
        "game",
        "create",
        "reviewed",
        "reviewed_sha256",
        "cache_file",
        "allow_download",
        "titles",
        "fields",
        "modules",
        "series_id",
        "drafts",
        "mappings",
    }
)


@dataclass(frozen=True, slots=True)
class _ReleasePreviewSettings:
    snapshot: str | Path | None = None
    live: bool = False
    login_reader: bool = False
    discovery: str | None = None
    seed_dump: str | Path | None = None
    game: int = 2
    create: bool = False
    reviewed: str | Path | None = None
    reviewed_sha256: str | None = None
    cache_file: str | Path | None = None
    allow_download: bool = False
    titles: tuple[str, ...] = ()
    fields: tuple[str, ...] = ()
    modules: tuple[str, ...] = ()
    series_id: str | None = None
    drafts: tuple[Path, ...] = ()
    mappings: tuple[Path, ...] = ()


def _release_preview_settings(options: _ReleasePreviewOptions) -> _ReleasePreviewSettings:
    _validate_options(options, (), _RELEASE_PREVIEW_ALLOWED, "release_preview")
    return _ReleasePreviewSettings(
        snapshot=options.get("snapshot"),
        live=options.get("live", False),
        login_reader=options.get("login_reader", False),
        discovery=options.get("discovery"),
        seed_dump=options.get("seed_dump"),
        game=options.get("game", 2),
        create=options.get("create", False),
        reviewed=options.get("reviewed"),
        reviewed_sha256=options.get("reviewed_sha256"),
        cache_file=options.get("cache_file"),
        allow_download=options.get("allow_download", False),
        titles=options.get("titles", ()),
        fields=options.get("fields", ()),
        modules=options.get("modules", ()),
        series_id=options.get("series_id"),
        drafts=options.get("drafts", ()),
        mappings=options.get("mappings", ()),
    )


def release_preview(
    topic: str,
    *,
    patch: str,
    data_dir: str | Path,
    state_dir: str | Path,
    **options: Unpack[_ReleasePreviewOptions],
) -> ReleasePreview:
    """Compare one topic against a snapshot or an explicitly requested live read.

    Returns:
        The computed value.

    Raises:
        ValueError: Raised when the operation cannot complete.
    """
    from pypoe.wiki.release import Comparison, new_run_name
    from pypoe.wiki.sites import SITES

    settings = _release_preview_settings(options)
    _game(settings.game)
    _exact_patch(patch)
    if type(settings.live) is not bool or settings.live == (settings.snapshot is not None):
        raise ValueError("Choose a wiki snapshot or explicitly request a live comparison.")
    if settings.cache_file is not None and not settings.live:
        raise ValueError("Choose a live comparison to use a wiki revision cache.")
    if not all(
        type(group) is tuple
        for group in (
            settings.titles,
            settings.fields,
            settings.modules,
            settings.drafts,
            settings.mappings,
        )
    ):
        raise ValueError("Choose separate values for repeated options.")
    root = local_path(data_dir, "game directory")
    state = local_path(state_dir, "state directory")
    name = new_run_name()
    selection = Comparison(
        game=settings.game,
        topics=(topic,),
        modules=settings.modules,
        series_id=settings.series_id,
        snapshot=local_path(settings.snapshot, "wiki snapshot")
        if settings.snapshot is not None
        else None,
        login_reader=settings.login_reader,
        discovery=settings.discovery,
        allow_download=settings.allow_download,
        seed_dump=local_path(settings.seed_dump, "wiki XML dump")
        if settings.seed_dump is not None
        else None,
        titles=settings.titles,
        fields=settings.fields,
        drafts=tuple(local_path(path, "draft") for path in settings.drafts),
        mappings=tuple(local_path(path, "image mapping") for path in settings.mappings),
        check_existing=settings.live
        and (
            topic == "artwork"
            or comparisons(settings.game).get(topic) in ARTWORK_TOPICS[settings.game]
        ),
        create=settings.create,
        marks=local_path(settings.reviewed, "saved review file")
        if settings.reviewed is not None
        else None,
        marks_digest=settings.reviewed_sha256,
    )
    _targets, _scope = selection.targets()
    args = _options(
        live=settings.live,
        offline=not settings.live,
        wiki_snapshot=selection.snapshot,
        game=settings.game,
        patch=patch,
        data_dir=root,
        state_dir=state,
        run_id=name,
        cache_file=local_path(settings.cache_file, "wiki revision cache")
        if settings.cache_file is not None
        else None,
        topic=selection.topics,
        module=selection.modules,
        page=selection.titles,
        field=selection.fields,
        draft=selection.drafts,
        mapping=selection.mappings,
        series_id=selection.series_id,
        discovery=selection.discovery,
        seed_dump=selection.seed_dump,
        allow_download=selection.allow_download,
        login_reader=selection.login_reader,
        check_existing=selection.check_existing,
        marks=selection.marks,
        create=selection.create,
        marks_sha256=selection.marks_digest,
    )
    return ReleasePreview(
        ("wiki", "compare", *args),
        SITES[settings.game].state(state) / patch / name,
        topic,
        patch,
        root,
        settings.live,
        settings.create,
        settings.game,
    )


def release_verify(directory: Path, *, login_reader: bool = False) -> tuple[tuple[str, ...], Path]:
    """Read the recorded publication and save a separate verification report.

    Returns:
        The computed value.
    """
    from pypoe.wiki.release import new_run_name

    run = local_path(directory, "publication directory")
    name = new_run_name()
    argv = ("wiki", "verify", str(run), *_options(run_id=name, login_reader=login_reader))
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
        if not str(self.cache_dir).strip():
            raise ValueError("Choose a local cache parent.")
        parent = _absolute(self.cache_dir, "cache parent")
        if not str(parent).isprintable():
            raise ValueError("Choose a cache parent without control characters.")
        object.__setattr__(self, "cache_dir", parent)
        if type(self.tables) is not tuple or any(
            not name.strip() or not name.isprintable() for name in self.tables
        ):
            raise ValueError("Give each table name as a separate non-blank value.")

    @property
    def argv(self) -> tuple[str, ...]:
        args = _options(
            game=self.game, patch=self.patch, cache_dir=self.cache_dir, table=self.tables
        )
        return ("build", "verify", "--offline", *args)


def build_verify(
    *, game: int, patch: str, cache_dir: str | Path, tables: tuple[str, ...] = ()
) -> BuildVerification:
    """Check CACHE_DIR/PATCH. Omit table filters to verify the whole build.

    Returns:
        The computed value.

    Raises:
        ValueError: Raised when the operation cannot complete.
    """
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


@dataclass(frozen=True, slots=True)
class _LocalExtras:
    patch: str | None
    metadata_id: str | None
    effect: str | None
    output: Path | None


def _local_extras(args: tuple[object, ...], options: dict[str, object]) -> _LocalExtras:
    if len(args) > 1:
        raise TypeError("local_request() takes at most 6 positional arguments")
    if args and "patch" in options:
        raise TypeError("local_request() got multiple values for argument 'patch'")
    if not args and "patch" not in options:
        raise TypeError("local_request() missing required argument: 'patch'")
    patch = args[0] if args else options.pop("patch")
    allowed = {"metadata_id", "effect", "output"}
    if extra := sorted(options.keys() - allowed):
        raise TypeError(f"local_request() got an unexpected keyword argument {extra[0]!r}")
    return _LocalExtras(
        cast("str | None", patch),
        cast("str | None", options.pop("metadata_id", None)),
        cast("str | None", options.pop("effect", None)),
        cast("Path | None", options.pop("output", None)),
    )


@overload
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
) -> LocalRequest: ...


@overload
def local_request(
    *,
    resource: Literal["item", "gem"],
    action: Literal["find", "inspect", "export"],
    name: str | None,
    data_dir: str | Path,
    language: str,
    patch: str | None = None,
    metadata_id: str | None = None,
    effect: str | None = None,
    output: Path | None = None,
) -> LocalRequest: ...


def local_request(
    resource: Literal["item", "gem"],
    action: Literal["find", "inspect", "export"],
    name: str | None,
    data_dir: str | Path,
    language: str,
    *args: object,
    **options: object,
) -> LocalRequest:
    from pypoe.support.settings import validate

    extras = _local_extras(args, options)
    patch = extras.patch
    metadata_id = extras.metadata_id
    effect = extras.effect
    output = extras.output
    if resource not in {"item", "gem"} or action not in {"find", "inspect", "export"}:
        raise ValueError("Choose a local base item or gem operation.")
    if action == "inspect" and resource != "gem":
        raise ValueError("Only gems support source inspection.")
    if action == "find" and (metadata_id is not None or output is not None):
        raise ValueError("A local search accepts a query and prints names to stdout.")
    if effect is not None and (
        (resource, action) != ("gem", "export") or not effect.strip() or not effect.isprintable()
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
    item = resource == "item" and action == "export"
    cli_args = _options(
        data_dir=root,
        language=language,
        patch=patch,
        game=2 if item else None,
        format="wikitext" if item else None,
        effect=effect,
        output=output,
        id=metadata_id,
    )
    argv = (resource, action, "--offline", *cli_args, *_operand("" if metadata_id else value))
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
    """The local forms accept one exact name or an explicit metadata ID.

    Returns:
        The computed value.

    Raises:
        ValueError: Raised when the operation cannot complete.
    """
    if name is None and metadata_id is not None:
        if (
            not metadata_id.startswith("Metadata/")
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


class _GemInspectOptions(TypedDict, total=False):
    gem_id: str | None
    data_dir: Required[str | Path]
    language: Required[str]
    patch: str | None


def gem_inspect(name: str | None = None, **options: Unpack[_GemInspectOptions]) -> LocalRequest:
    """Request source JSON on stdout; the CLI still requires a pinned local index.

    Returns:
        The computed value.
    """
    _validate_options(
        options,
        ("data_dir", "language"),
        frozenset({"gem_id", "data_dir", "language", "patch"}),
        "gem_inspect",
    )
    return local_request(
        "gem",
        "inspect",
        name,
        options["data_dir"],
        options["language"],
        options.get("patch"),
        metadata_id=options.get("gem_id"),
    )


class _ItemExportOptions(TypedDict, total=False):
    item_id: str | None
    output: Path | None
    data_dir: Required[str | Path]
    language: Required[str]
    patch: str | None


def item_export(name: str | None = None, **options: Unpack[_ItemExportOptions]) -> LocalRequest:
    """Print or save one PoE 2 base-item draft without exporting images.

    Returns:
        The computed value.
    """
    _validate_options(
        options,
        ("data_dir", "language"),
        frozenset({"item_id", "output", "data_dir", "language", "patch"}),
        "item_export",
    )
    return local_request(
        "item",
        "export",
        name,
        options["data_dir"],
        options["language"],
        options.get("patch"),
        metadata_id=options.get("item_id"),
        output=options.get("output"),
    )


class _GemExportOptions(TypedDict, total=False):
    gem_id: str | None
    effect: str | None
    output: Path | None
    data_dir: Required[str | Path]
    language: Required[str]
    patch: str | None


def gem_export(name: str | None = None, **options: Unpack[_GemExportOptions]) -> LocalRequest:
    """Print or save matching PoE 2 variants, optionally narrowed to a granted-effect ID.

    Returns:
        The computed value.
    """
    _validate_options(
        options,
        ("data_dir", "language"),
        frozenset({"gem_id", "effect", "output", "data_dir", "language", "patch"}),
        "gem_export",
    )
    return local_request(
        "gem",
        "export",
        name,
        options["data_dir"],
        options["language"],
        options.get("patch"),
        metadata_id=options.get("gem_id"),
        effect=options.get("effect"),
        output=options.get("output"),
    )


def _table_patch(game: int, patch: str | None, error: str) -> str | None:
    if patch is None:
        return None
    if game != _POE2:
        raise ValueError(error)
    return PatchVersion(patch).value


def table_find(query: str, *, game: int, patch: str | None = None) -> TableInvocation:
    """Look up bundled schema labels, not the contents of a game installation.

    Returns:
        The computed value.
    """
    layout = _table_patch(game, patch, "Table names vary by patch only for PoE 2.")
    _game(game)
    return TableInvocation(
        ("table", "find", *_options(game=str(game), patch=layout), *_operand(query))
    )


class _TableExportOptions(TypedDict, total=False):
    game: Required[int]
    data_dir: Required[Path]
    language: Required[str]
    compact: bool
    objects: bool
    patch: str | None
    output: Path | None


def table_export(name: str, **options: Unpack[_TableExportOptions]) -> TableInvocation:
    """Request JSON for exactly one table without consulting saved preferences.

    Returns:
        The computed value.

    Raises:
        ValueError: Raised when the operation cannot complete.
    """
    _validate_options(
        options,
        ("game", "data_dir", "language"),
        frozenset({"game", "data_dir", "language", "compact", "objects", "patch", "output"}),
        "table_export",
    )
    game = options["game"]
    language = options["language"]
    if not name.strip() or not language.strip():
        raise ValueError("Choose one table and a language.")
    _game(game)
    args = _options(
        game=str(game),
        format="json",
        data_dir=options["data_dir"],
        language=language,
        patch=_table_patch(game, options.get("patch"), "An explicit layout requires PoE 2."),
        compact=options.get("compact", False),
        objects=options.get("objects", False),
        output=None if options.get("output") == Path("-") else options.get("output"),
    )
    return TableInvocation(("table", "export", *args, *_operand(name)))
