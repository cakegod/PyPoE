"""Supply original client paths or small in-memory tables to the native inventory."""

from collections.abc import Mapping
from typing import TYPE_CHECKING, cast

from tests._native import _transport

if TYPE_CHECKING:
    from collections.abc import Callable, Iterator
    from pathlib import Path

    import pytest

    from pypoe.export.context import DataContext
    from pypoe.wiki.inventory import Inventory
    from tests._native import Native


def check_inventory(
    native: Native, patch: pytest.MonkeyPatch, module: object, *, resolved: bool
) -> Iterator[None]:
    from tests.unit.wiki._projection import client

    original = cast("Callable[...,Inventory]", module.build_inventory)
    calls: list[set[str]] = []

    def compare(
        context: DataContext, topics: set[str], output: Path, digest: str, **options: object
    ) -> Inventory:
        calls.append(topics)
        inputs = (
            client(context)
            if resolved
            else dict(
                game=context.game,
                root=context.base_path,
                language=str(context.language),
                patch=context.patch.value if context.patch else None,
            )
        )
        config = _transport([inputs, sorted(topics), digest, options])
        expected = original(context, topics, output, digest, **options)
        pages = {
            topic: [[p.title, p.identity, p.text, p.hold, p.titles, p.files] for p in drafts]
            for topic, drafts in expected.pages.items()
        }
        actual = native("client.inventory", config)
        assert isinstance(actual, Mapping)
        assert actual == _transport(
            dict(pages=pages, failures=expected.failures, skipped=expected.skipped)
        )
        return expected

    patch.setattr(module, "build_inventory", compare)
    yield
    assert calls, "No inventory built"
