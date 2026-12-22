"""Supply the same mocked MediaWiki and client callbacks to native asset checks."""

from base64 import b64decode
from typing import TYPE_CHECKING, cast
from unittest.mock import Mock

import msgspec

from pypoe.wiki import artwork
from pypoe.wiki.api import Snapshot
from pypoe.wiki.images import Artwork
from tests._exchange import exchange

if TYPE_CHECKING:
    from collections.abc import Callable, Collection, Iterator
    from pathlib import Path

    import pytest

    from tests._native import Native


def install(native: Native, patch: pytest.MonkeyPatch, module: object) -> Iterator[None]:
    calls: list[str] = []

    def invoke(api: object, action: str, params: object) -> object:
        assert isinstance(api, Mock)
        calls.append(action)

        def serve(name: str, args: list[object], kwargs: dict[str, object]) -> object:
            if name == "render":
                return cast("Callable[...,object]", vars(artwork)["_render"])(
                    None, msgspec.convert(args[0], type=Artwork)
                )
            if name == "resolve":
                assert artwork.article_art.__module__.startswith("tests.")
                return list(artwork.article_art(cast("object", None), str(args[0])))
            assert name in {
                "login_reader",
                "enable_edits",
                "linked_images",
                "snapshots",
                "file_states",
                "image_bytes",
                "image_index",
                "image_for_sha1",
                "upload_png",
            }
            if name == "upload_png":
                args[1] = b64decode(str(args[1]), validate=True)
            if name == "linked_images":
                args[0] = msgspec.convert(args[0], type=list[Snapshot])
            result = cast("Callable[...,object]", getattr(api, name))(*args, **kwargs)
            if name == "file_states":
                return [result, kwargs.get("urls")]
            return None if isinstance(result, Mock) else result

        limit = getattr(api, "list_limit", None)
        game = getattr(getattr(api, "site", None), "game", 2)
        return exchange(
            native,
            "art." + action,
            [
                game if isinstance(game, int) else 2,
                limit if isinstance(limit, int) else 500,
                params,
            ],
            serve,
        )

    def publish(
        api: object,
        folder: Path,
        names: Collection[str] | None = None,
        *,
        batch_size: int = 25,
        verified: list[str] | None = None,
    ) -> None:
        result = invoke(
            api, "publish", [folder, list(names) if names is not None else None, batch_size]
        )
        error, files = msgspec.convert(result, type=tuple[str, list[str]])
        if verified is not None:
            verified.extend(files)
        if error:
            raise ValueError(error)

    def check(api: object, folder: Path, names: Collection[str], digest: str, build: str) -> object:
        result = invoke(api, "check", [folder, list(names), digest, build])
        assert isinstance(result, list)
        error, value = cast("list[object]", result)
        if error:
            raise ValueError(str(error))
        return value

    def stage(
        folder: Path,
        api: object,
        context: object,
        pages: object,
        drafts: object,
        mappings: object,
        *,
        check_existing: bool,
        **options: object,
    ) -> object:
        del context
        previous = options.get("previous")
        result = invoke(
            api, "stage", [folder, pages, drafts, mappings, check_existing, previous is not None]
        )
        assert isinstance(result, list)
        rows, issues, deferred, requests = cast("list[object]", result)
        if previous is not None:
            previous.deferred = deferred
            previous.requests = requests
        return rows, issues

    patch.setattr(module, "publish_files", publish)
    patch.setattr(artwork, "check_uploads", check)
    patch.setattr(artwork, "stage", stage)
    yield
    assert calls, "No native artwork checks"
