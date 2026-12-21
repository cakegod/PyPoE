"""Only complete reports for the requested resource may be shown."""

import json
from typing import TYPE_CHECKING

import pytest

from pypoe.tui.runner import LIMIT
from pypoe.wiki import contract

if TYPE_CHECKING:
    from pathlib import Path

GEM_ID = "Metadata/Items/Test/Gem"


def test_local_source_keeps_the_requested_game_and_exact_id(tmp_path: Path) -> None:
    from pypoe.tui.session import Source

    source = Source(2, tmp_path, "1.2", "French")
    report = source.gem_report(GEM_ID)
    assert report.metadata_id == GEM_ID
    assert report.argv[-2:] == ("--id", GEM_ID)
    assert source.gem_report("Spark").metadata_id is None
    assert source.export("item", GEM_ID)[-2:] == report.argv[-2:]
    first = Source(1, tmp_path, "3.30.0.9.2")
    with pytest.raises(ValueError, match="PoE 2"):
        assert bool(first.gem_report(GEM_ID))
    with pytest.raises(ValueError, match="PoE 2"):
        assert bool(first.export("item", GEM_ID))


def _report(**changes: object) -> bytes:
    report = {
        "report_version": 1,
        "patch": "1.2",
        "language": "French",
        "bundle_index_sha256": "a" * 64,
        "source_sha256": "b" * 64,
        "source": {"item": {"Id": GEM_ID}, "tables": {"BaseItemTypes.dat64": [{"row": 1}]}},
    }
    return json.dumps(report | changes).encode()


def test_invalid_or_clipped_json_never_becomes_a_source_summary() -> None:
    pytest.importorskip("textual")
    from pypoe.tui.preview import inspect_report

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
            assert bool(inspect_report(data, request))
    with pytest.raises(ValueError, match="complete gem source"):
        assert bool(
            inspect_report(
                _report(
                    source={
                        "item": {"Id": "Metadata/Other"},
                        "tables": {"Items": [{"row": 1}]},
                    }
                ),
                request,
            )
        )
    with pytest.raises(ValueError, match="No partial report"):
        assert bool(inspect_report(valid.ljust(LIMIT + 1), request))
    result = inspect_report(valid.ljust(LIMIT), request)
    assert result == valid.decode().ljust(LIMIT)
