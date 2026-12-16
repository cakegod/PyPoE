"""Only complete reports for the requested resource may be shown."""

import json

import pytest

from PyPoE.cli import contract
from PyPoE.tui.runner import LIMIT

GEM_ID = "Metadata/Items/Test/Gem"


def _report(**changes):
    report = {
        "report_version": 1,
        "patch": "1.2",
        "language": "French",
        "bundle_index_sha256": "a" * 64,
        "source_sha256": "b" * 64,
        "source": {"item": {"Id": GEM_ID}, "tables": {"BaseItemTypes.dat64": [{"row": 1}]}},
    }
    return json.dumps(report | changes).encode()


def test_invalid_or_clipped_json_never_becomes_a_source_summary():
    pytest.importorskip("textual")
    from PyPoE.tui.preview import _inspect

    request = contract.gem_inspect(gem_id=GEM_ID, data_dir=".", language="French", patch="1.2")
    valid = _report()
    for data in (
        b"",
        valid[:-2],
        b"\xff",
        b"[]",
        b'{"patch":"1.2",' + valid[1:],
        _report(report_version=True),
        _report(article={"diff": "not a source-only report"}),
        _report(extra=float("nan")),
        _report(source={"item": {"Id": GEM_ID}, "tables": {"bad": "not rows"}}),
        _report(patch="2.0"),
        _report(language="English"),
        _report(source_sha256="bad"),
        _report(source=None),
        _report(source={"tables": {}}),
    ):
        with pytest.raises(ValueError, match="complete gem source"):
            _inspect(data, request, GEM_ID)
    with pytest.raises(ValueError, match="complete gem source"):
        _inspect(valid, request, "Metadata/Other")
    with pytest.raises(ValueError, match="No partial report"):
        _inspect(valid.ljust(LIMIT + 1), request, GEM_ID)
    result = _inspect(valid.ljust(LIMIT), request, GEM_ID)
    assert result == valid.decode().ljust(LIMIT)
