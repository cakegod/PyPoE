"""Supply the test client's own file callbacks to the native art resolver."""

from base64 import b64decode
from typing import TYPE_CHECKING, cast
from unittest.mock import Mock

import msgspec

from pypoe.wiki.images import Artwork
from pypoe.wiki.poe2 import assets
from tests._exchange import exchange, service

from ._builders import _copy

if TYPE_CHECKING:
    from collections.abc import Callable, Iterator

    import pytest

    from pypoe.export.context import DataContext
    from tests._native import Native


def install(native: Native, patch: pytest.MonkeyPatch, module: object) -> Iterator[None]:
    calls: list[str] = []

    def run(context: DataContext, mode: str, input_value: object) -> object:
        calls.append(mode)
        fs = context.file_system
        handlers: dict[str, Callable[..., object]] = {"get_file": fs.get_file, "dds": fs.dds}
        if context.game == 2 and assets.gem_variants.__module__.startswith("tests."):
            handlers["variants"] = assets.gem_variants
        result = exchange(
            native,
            "art." + mode,
            [
                context.game,
                _copy(context.rr, {}),
                input_value,
                isinstance(fs.index, Mock),
                list(handlers),
            ],
            service(handlers),
        )
        assert isinstance(result, list)
        error, value = cast("list[object]", result)
        if error:
            raise ValueError(str(error))
        return value

    def resolve(context: DataContext, text: str) -> Iterator[Artwork]:
        yield from msgspec.convert(run(context, "resolve", text), type=list[Artwork])

    def render(context: DataContext, art: Artwork) -> tuple[bytes, tuple[int, int]]:
        encoded, size = msgspec.convert(
            run(context, "render", art), type=tuple[str, tuple[int, int]]
        )
        return b64decode(encoded, validate=True), size

    if hasattr(module, "_render_artwork"):
        patch.setattr(module, "_render_artwork", render)
        patch.setattr(module, "article_art", resolve)
    else:
        patch.setattr(module, "resolve_art", resolve)
    yield
    assert calls, "No native article art resolution"
