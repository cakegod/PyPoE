from collections.abc import Callable, Iterator
from contextlib import AbstractContextManager
from pathlib import Path
from typing import cast

import pytest

from pypoe.cli.arguments import new_directory, write_output
from pypoe.support.atomic import atomic_output
from tests.conftest import write_bytes, write_text
lazy from tests._native import Native

type _ImageWorkspace = Callable[[Path | None, Path | None], AbstractContextManager[str]]


def _private_attribute(obj: object, name: str) -> object:
    return cast("object", getattr(obj, name))


def _interrupted_write(path: Path) -> None:
    write_text(path, "new export", encoding="utf-8")
    raise ValueError("incomplete")


@pytest.mark.shared_native
def test_failed_write_leaves_previous_result_in_place(
    native: Native | None, tmp_path: Path
) -> None:
    target = tmp_path / "export.json"
    write_text(target, "previous export", encoding="utf-8")
    with pytest.raises(ValueError, match="incomplete"), atomic_output(target) as temporary:
        _interrupted_write(temporary)
    assert target.read_text(encoding="utf-8") == "previous export"
    assert list(tmp_path.iterdir()) == [target]
    if native is not None:
        assert "incomplete" in native.reject(
            "output.pages", str(target), ["new export"], "incomplete"
        )
        assert target.read_text() == "previous export"
        assert list(tmp_path.iterdir()) == [target]


@pytest.mark.shared_native
def test_multiple_pages_match_on_disk_and_stdout(
    native: Native | None, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    target = tmp_path / "drafts" / "pages.wiki"
    pages = ["First\npage", "Deuxième page"]
    write_output(iter(pages), target)
    write_output(iter(pages), None)
    assert (
        target.read_text(encoding="utf-8") == capsys.readouterr().out == "\n\n".join(pages) + "\n"
    )
    if native is not None:
        path = tmp_path / "native" / "pages.wiki"
        assert native("output.pages", str(path), pages, "") == ""
        assert native("output.pages", None, pages, "") == path.read_text() == target.read_text()


@pytest.mark.shared_native
def test_late_render_failure_never_publishes_partial_text(
    native: Native | None, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    def pages() -> Iterator[str]:
        yield "First page"
        raise ValueError("Second page failed")

    target = tmp_path / "pages.wiki"
    write_text(target, "Old export", encoding="utf-8")
    for path in (None, target):
        with pytest.raises(ValueError, match="Second page failed"):
            write_output(pages(), path)
    assert target.read_text(encoding="utf-8") == "Old export"
    assert list(tmp_path.iterdir()) == [target]
    assert not capsys.readouterr().out
    if native is not None:
        for dest in (None, str(target)):
            assert "Second page failed" in native.reject(
                "output.pages", dest, ["First page"], "Second page failed"
            )
        assert target.read_text() == "Old export"
        assert list(tmp_path.iterdir()) == [target]


@pytest.mark.shared_native
def test_staged_drafts_leave_no_partial_folder_and_keep_a_racing_destination(
    native: Native | None,
    tmp_path: Path,
) -> None:
    destination = tmp_path / "drafts"
    with pytest.raises(ValueError, match="incomplete"), new_directory(destination) as folder:
        _interrupted_write(folder / "first.wiki")
    assert not list(tmp_path.iterdir())

    def competing_save(folder: Path) -> None:
        write_text(folder / "first.wiki", "new draft")
        assert not destination.exists()
        destination.mkdir()
        write_text(destination / "first.wiki", "editor notes")

    with pytest.raises(ValueError, match="already exists"), new_directory(destination) as folder:
        competing_save(folder)
    assert (destination / "first.wiki").read_text() == "editor notes"
    assert list(tmp_path.iterdir()) == [destination]
    if native is not None:
        root = tmp_path / "new"
        assert "incomplete" in native.reject(
            "output.directory", str(root), "first.wiki", "incomplete", False
        )
        assert list(tmp_path.iterdir()) == [destination]
        assert "already exists" in native.reject(
            "output.directory", str(root), "first.wiki", "editor notes", True
        )
        assert (root / "first.wiki").read_text() == "editor notes"
        assert set(tmp_path.iterdir()) == {root, destination}


@pytest.mark.shared_native
def test_staged_artwork_defers_destination_conflict_until_validation_passes(
    native: Native | None,
    tmp_path: Path,
) -> None:
    from pypoe.cli.commands import export as export_commands

    image_workspace = cast(
        "_ImageWorkspace",
        _private_attribute(export_commands, "_image_workspace"),
    )
    images = tmp_path / "art"
    images.mkdir()
    nested = tmp_path / "missing" / "art"
    with (
        pytest.raises(ValueError, match="semantic"),
        image_workspace(images, None),
    ):
        raise ValueError("semantic")
    with (
        pytest.raises(ValueError, match="semantic"),
        image_workspace(nested, None),
    ):
        raise ValueError("semantic")
    assert not nested.parent.exists()
    with (
        pytest.raises(ValueError, match="Choose a new --images-dir"),
        image_workspace(images, None),
    ):
        pass
    assert list(tmp_path.iterdir()) == [images]
    if native is not None:
        for root in (images, nested):
            assert "semantic" in native.reject("output.art", str(root), "semantic", False)
        assert "Choose a new --images-dir" in native.reject("output.art", str(images), "", False)
        assert list(tmp_path.iterdir()) == [images]


@pytest.mark.shared_native
def test_staged_artwork_keeps_a_racing_directory(native: Native | None, tmp_path: Path) -> None:
    from pypoe.cli.commands import export as export_commands

    image_workspace = cast(
        "_ImageWorkspace",
        _private_attribute(export_commands, "_image_workspace"),
    )
    images = tmp_path / "art"

    def competing_save(workspace: str | Path) -> None:
        staged = Path(workspace, "img")
        staged.mkdir()
        write_bytes(staged / "icon.png", b"fresh")
        images.mkdir()
        write_bytes(images / "icon.png", b"editor")

    with (
        pytest.raises(ValueError, match="Choose a new --images-dir"),
        image_workspace(images, None) as workspace,
    ):
        competing_save(workspace)
    assert (images / "icon.png").read_bytes() == b"editor"
    assert list(tmp_path.iterdir()) == [images]
    if native is not None:
        root = tmp_path / "new"
        assert "Choose a new --images-dir" in native.reject("output.art", str(root), "editor", True)
        assert (root / "icon.png").read_bytes() == b"editor"
        assert set(tmp_path.iterdir()) == {root, images}
