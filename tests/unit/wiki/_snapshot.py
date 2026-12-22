"""Run native snapshot imports exclusively against injected, offline API responses."""

from typing import TYPE_CHECKING, cast

import msgspec

from pypoe.wiki import audit
from pypoe.wiki.api import Snapshot, WikiAPI
from pypoe.wiki.preview_cache import PreviewCache
from tests._exchange import console, exchange, service

if TYPE_CHECKING:
    from collections.abc import Callable, Iterable, Iterator
    from pathlib import Path

    import pytest

    from tests._native import Native


def install(native: Native, patch: pytest.MonkeyPatch, module: object) -> Iterator[None]:
    calls: list[str] = []

    def run(
        operation: str, api: WikiAPI, arguments: object, cache: PreviewCache | None = None
    ) -> object:
        calls.append(operation)
        request = cast("Callable[...,object]", vars(api)["_request"])
        if cache is None:
            cache = api.preview_cache
        state = [
            api.site.game,
            api.title_limit,
            api.list_limit,
            [cache.path, cache.owner] if cache else None,
        ]
        response = exchange(
            native, "snapshot." + operation, [state, arguments], service({"request": request})
        )
        assert isinstance(response, list)
        error, value, reused = cast("list[object]", response)
        if error:
            raise ValueError(str(error))
        if cache:
            cache.reused.extend(msgspec.convert(reused, type=list[int]))
        return value

    def pages(
        api: WikiAPI, cache: Path, namespaces: Iterable[int], **options: object
    ) -> Iterator[Snapshot]:
        result = run("import", api, [cache, list(namespaces), options])
        yield from msgspec.convert(result, type=list[Snapshot])

    def index(api: WikiAPI, *, preview: bool = False) -> object:
        return run("index", api, preview)

    def load(cache: PreviewCache, api: WikiAPI, ns: int) -> object:
        return run("load", api, ns, cache)

    patch.setattr(module, "import_wiki", pages)
    patch.setattr(PreviewCache, "load", load)
    patch.setattr(WikiAPI, "image_index", index)
    yield
    assert calls, "No native snapshot request"


def install_cli(native: Native, patch: pytest.MonkeyPatch, module: object) -> Iterator[None]:
    calls: list[str] = []

    def cli(argv: list[str]) -> int:
        calls.append(argv[1])

        def serve(name: str, args: list[object], kwargs: dict[str, object]) -> object:
            nonlocal client
            if name == "open":
                assert "--live" in argv
                assert audit.WikiAPI.__module__.startswith("tests.")
                client = audit.WikiAPI(int(str(args[0])))
                return [client.title_limit, client.list_limit]
            assert client is not None
            if name == "close":
                client.session.close()
                return None
            if name == "capture":
                from pathlib import Path

                assert audit.import_wiki.__module__.startswith("tests.")
                return list(
                    audit.import_wiki(
                        client,
                        Path(str(args[0])),
                        client.site.namespaces
                        if args[1] == list(client.site.namespaces)
                        else cast("list[int]", args[1]),
                    )
                )
            assert name in {"listings", "login_reader"}
            return cast("Callable[...,object]", getattr(client, name))(*args, **kwargs)

        client: WikiAPI | None = None
        return console(native, "audit.cli", argv, serve)

    patch.setattr(module, "main_cli", cli)
    yield
    assert calls
