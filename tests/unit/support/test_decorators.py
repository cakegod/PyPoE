"""Documentation reuse keeps classes and methods intact."""

import pytest

from PyPoE.support.decorators import doc


def _targets():
    """Common documentation."""

    class Reader:
        """Reader"""

        def read(self):
            """Read"""

        @classmethod
        def create(cls):
            """Create"""

    return Reader, Reader.read, Reader.create


@pytest.mark.parametrize("target", _targets())
def test_doc_preserves_target_and_combines_text(target):
    original = target.__doc__
    assert doc(prepend="Before ", append=" after")(target) is target
    assert target.__doc__ == f"Before {original} after"


@pytest.mark.parametrize("target", _targets())
def test_doc_can_reuse_another_docstring(target):
    assert doc(doc=_targets)(target).__doc__ == _targets.__doc__
    assert doc(doc="Explicit")(target).__doc__ == "Explicit"
