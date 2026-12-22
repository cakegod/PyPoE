"""Keep imports one-way, including imports inside operations and screen transitions."""

import pytest

from tools.redesign.inventory import inventory


@pytest.mark.obsolete("The check walks Python runtime imports and TYPE_CHECKING statements.")
def test_runtime_imports_are_acyclic() -> None:
    graph = inventory(None)
    assert graph["cycles_without_type_guards"] == []
