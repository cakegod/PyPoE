"""Use the in-memory wiki fixtures as I/O for the native release engine."""

from base64 import b64decode
from pathlib import Path
from typing import TYPE_CHECKING, cast

import msgspec

from pypoe.wiki import artwork, inventory, snapshot, workflow
from pypoe.wiki.api import Snapshot
from tests._exchange import console

if TYPE_CHECKING:
    from collections.abc import Callable, Iterator

    import pytest

    from tests._native import Native

_WIKI_METHODS = frozenset(
    {
        "login",
        "login_reader",
        "enable_edits",
        "listings",
        "snapshots",
        "request",
        "save",
        "file_states",
        "image_bytes",
        "image_index",
        "linked_images",
        "image_for_sha1",
        "upload_png",
        "replace_png",
        "close",
    }
)


def backend(
    driver: Native,
    patch: pytest.MonkeyPatch,
    module: object,
    wiki: object,
    root: Path,
    game: int,
) -> Iterator[None]:
    def serve(name: str, args: list[object], kwargs: dict[str, object]) -> object:
        if name == "inventory":
            build = cast("Callable[...,object]", inventory.build_inventory)
            return build(None, args[0], root, args[1], **kwargs)
        if name == "import":
            assert game == 2
            imported = cast("Callable[...,object]", snapshot.import_wiki)
            return list(cast("Iterator[Snapshot]", imported(wiki, **kwargs)))
        if name == "artwork":
            assert game == 2
            return cast("Callable[...,object]", artwork.article_art)(None, *args)
        if name == "dds":
            bundle = wiki.bundle
            return cast("Callable[...,object]", bundle.dds)(*args)
        if name == "digest":
            return cast("Callable[...,object]", artwork.pinned_index_sha256)(*args)
        assert name in _WIKI_METHODS, f"Unexpected wiki operation {name}"
        if name == "save":
            args[0] = msgspec.convert(args[0], type=Snapshot)
        elif name == "upload_png":
            args[1] = b64decode(str(args[1]), validate=True)
        elif name == "linked_images":
            args[0] = msgspec.convert(args[0], type=list[Snapshot])
        if name == "snapshots":
            for key in ("images", "script_errors"):
                if key in kwargs:
                    kwargs[key] = set()
        method = cast("Callable[...,object]", getattr(wiki, name))
        result = method(*args, **kwargs)
        if name == "snapshots":
            return [result, kwargs.get("images"), kwargs.get("script_errors")]
        return result

    calls: list[str] = []

    def run(action: str, args: object, options: object = None) -> int:
        calls.append(action)
        return console(driver, "release.run", [game, str(root), action, args, options], serve)

    def cli(argv: object) -> int:
        return run("cli", argv)

    def compare(request: object) -> int:
        return run("compare", request)

    def publish(path: Path, digest: str, login: Callable[..., object], **kwargs: object) -> int:
        del login
        return run("publish", [str(path), digest], kwargs)

    def verify(*args: object, **kwargs: object) -> int:
        return run("verify", args, kwargs)

    patch.setattr(module, "main_cli", cli)
    if game == 1:
        patch.setattr(workflow, "compare", compare)
        patch.setattr(workflow, "publish", publish)
        patch.setattr(workflow, "verify", verify)
    yield
    assert calls, "The test did not make a release request"
