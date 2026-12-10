import pytest

from PyPoE.support.atomic import atomic_output


def _interrupted_write(path):
    path.write_text("new export", encoding="utf-8")
    raise ValueError("incomplete")


def test_failed_write_leaves_previous_result_in_place(tmp_path):
    target = tmp_path / "export.json"
    target.write_text("previous export", encoding="utf-8")
    with pytest.raises(ValueError, match="incomplete"), atomic_output(target) as temporary:
        _interrupted_write(temporary)
    assert target.read_text(encoding="utf-8") == "previous export"
    assert list(tmp_path.iterdir()) == [target]
