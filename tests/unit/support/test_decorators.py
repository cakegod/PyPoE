"""Documentation reuse keeps classes and methods intact."""

from collections.abc import Callable

import pytest

from pypoe.support.decorators import doc


class Reader:
    """Reader"""

    def read(self) -> None:
        """Read"""

    @classmethod
    def create(cls) -> Reader:
        """Create.

        Returns:
            A new reader instance.
        """
        return cls()


_DocTarget = type[Reader] | Callable[..., object]


def _targets() -> tuple[_DocTarget, _DocTarget, _DocTarget]:
    """Common documentation.

    Returns:
        The class, method and classmethod targets.
    """
    return Reader, Reader.read, Reader.create


@pytest.mark.parametrize("target", _targets())
@pytest.mark.obsolete("Goose has no runtime Python docstring decorators.")
def test_doc_preserves_target_and_combines_text(target: _DocTarget) -> None:
    original = target.__doc__
    assert doc(prepend="Before ", append=" after")(target) is target
    assert target.__doc__ == f"Before {original} after"


@pytest.mark.parametrize("target", _targets())
@pytest.mark.obsolete("Goose has no runtime Python docstring decorators.")
def test_doc_can_reuse_another_docstring(target: _DocTarget) -> None:
    assert doc(doc=_targets)(target).__doc__ == _targets.__doc__
    assert doc(doc="Explicit")(target).__doc__ == "Explicit"
