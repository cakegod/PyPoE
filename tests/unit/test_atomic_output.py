from collections.abc import Iterator
from pathlib import Path

import pytest

from PyPoE.cli.arguments import new_directory, write_output
from PyPoE.support.atomic import atomic_output


def _interrupted_write(path: Path) -> None:
    _ = path.write_text("new export", encoding="utf-8")
    raise ValueError("incomplete")


def test_failed_write_leaves_previous_result_in_place(tmp_path: Path) -> None:
    target = tmp_path / "export.json"
    _ = target.write_text("previous export", encoding="utf-8")
    with pytest.raises(ValueError, match="incomplete"), atomic_output(target) as temporary:
        _ = _interrupted_write(temporary)
    assert target.read_text(encoding="utf-8") == "previous export"
    assert list(tmp_path.iterdir()) == [target]


def test_multiple_pages_match_on_disk_and_stdout(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    target = tmp_path / "drafts" / "pages.wiki"
    pages = ["First\npage", "Deuxième page"]
    _ = write_output(iter(pages), target)
    _ = write_output(iter(pages), None)
    assert (
        target.read_text(encoding="utf-8") == capsys.readouterr().out == "\n\n".join(pages) + "\n"
    )


def test_late_render_failure_never_publishes_partial_text(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    def pages() -> Iterator[str]:
        yield "First page"
        raise ValueError("Second page failed")

    target = tmp_path / "pages.wiki"
    _ = target.write_text("Old export", encoding="utf-8")
    for path in (None, target):
        with pytest.raises(ValueError, match="Second page failed"):
            _ = write_output(pages(), path)
    assert target.read_text(encoding="utf-8") == "Old export"
    assert list(tmp_path.iterdir()) == [target]
    assert not capsys.readouterr().out


def test_staged_drafts_leave_no_partial_folder_and_keep_a_racing_destination(
    tmp_path: Path,
) -> None:
    destination = tmp_path / "drafts"
    with pytest.raises(ValueError, match="incomplete"), new_directory(destination) as folder:
        _ = _interrupted_write(folder / "first.wiki")
    assert not list(tmp_path.iterdir())

    def competing_save(folder: Path) -> None:
        _ = (folder / "first.wiki").write_text("new draft")
        assert not destination.exists()
        _ = destination.mkdir()
        _ = (destination / "first.wiki").write_text("editor notes")

    with pytest.raises(ValueError, match="already exists"), new_directory(destination) as folder:
        _ = competing_save(folder)
    assert (destination / "first.wiki").read_text() == "editor notes"
    assert list(tmp_path.iterdir()) == [destination]


def test_staged_artwork_keeps_a_racing_directory(tmp_path: Path) -> None:
    from PyPoE.cli.commands.export import _image_workspace

    images = tmp_path / "art"

    def competing_save(workspace: str | Path) -> None:
        staged = Path(workspace, "img")
        _ = staged.mkdir()
        _ = (staged / "icon.png").write_bytes(b"fresh")
        _ = images.mkdir()
        _ = (images / "icon.png").write_bytes(b"editor")

    with (
        pytest.raises(ValueError, match="Choose a new --images-dir"),
        _image_workspace(images, None) as workspace,
    ):
        _ = competing_save(workspace)
    assert (images / "icon.png").read_bytes() == b"editor"
    assert list(tmp_path.iterdir()) == [images]
