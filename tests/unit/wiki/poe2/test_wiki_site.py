from argparse import Namespace
from collections.abc import Callable
from contextlib import redirect_stdout
from dataclasses import replace
from hashlib import sha256
from pathlib import Path
from typing import TypedDict
from unittest.mock import Mock

import msgspec
import pytest

from PyPoE.wiki.api import Snapshot
from PyPoE.wiki.poe2.site import GEM_ASSETS, preview_gem, site_command
from tests.conftest import CliResult

from ._checks import expect_result


class Asset(TypedDict):
    title: str
    path: str
    sha256: str


class Manifest(TypedDict):
    gem_format: int
    assets: list[Asset]


def load_site(path: Path) -> Manifest:
    return msgspec.json.decode(path.read_bytes(), type=Manifest)


def test_offline_site_kit_contains_one_source_for_every_target(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # Model Windows' default text translation, including on the Linux CI runner.
    write_text = Path.write_text

    def crlf_default(
        path: Path,
        data: str,
        *,
        encoding: str | None = None,
        errors: str | None = None,
        newline: str | None = None,
    ) -> int:
        return write_text(
            path,
            data,
            encoding=encoding,
            errors=errors,
            newline="\r\n" if newline is None else newline,
        )

    monkeypatch.setattr(Path, "write_text", crlf_default)
    expect_result(site_command(Namespace(output=tmp_path, live=False)))
    manifest = load_site(tmp_path / "site.json")
    assert manifest["gem_format"] == 1
    assert [row["title"] for row in manifest["assets"]] == [
        "Template:Item/gem-sections.css",
        "Module:Skill",
        "Module:Item",
        "Template:Item",
        "Template:Skill progression",
        "Template:Game data/styles.css",
        "Module:PyPoE",
        "Template:Game data",
    ]
    for asset in manifest["assets"]:
        payload = (tmp_path / asset["path"]).read_bytes()
        assert sha256(payload).hexdigest() == asset["sha256"], asset["path"]
    assert "decorate_gem" in (tmp_path / "Skill.lua").read_text()
    assert "#invoke:Item|main" in (tmp_path / "Item.wiki").read_text()
    with pytest.raises(ValueError, match="empty output"):
        expect_result(site_command(Namespace(output=tmp_path, live=False)))


def test_site_kit_is_complete_when_stdout_cannot_encode_status(
    tmp_path: Path, ascii_pipe_cli: Callable[..., tuple[CliResult, bytes]]
) -> None:
    target = tmp_path / "kit-雪"
    result, output = ascii_pipe_cli("site", "export", "--output-dir", target)
    assert result.returncode == 0, result.stderr
    manifest = load_site(target / "site.json")
    lines = output.decode("ascii").splitlines()
    for asset, line in zip(manifest["assets"], lines, strict=True):
        assert asset["title"] in line
        assert asset["path"] in line
        assert (target / asset["path"]).is_file()


def test_closed_status_pipe_does_not_leave_a_partial_kit(tmp_path: Path) -> None:
    pipe = Mock()
    pipe.write.side_effect = BrokenPipeError
    with redirect_stdout(pipe), pytest.raises(BrokenPipeError):
        expect_result(site_command(Namespace(output=tmp_path, live=False)))
    manifest = load_site(tmp_path / "site.json")
    assert all((tmp_path / asset["path"]).is_file() for asset in manifest["assets"])


def test_automatic_upgrades_require_known_predecessors() -> None:
    css, _, item, wrapper, _ = GEM_ASSETS
    page = Snapshot(item.title, 1, 120, item.text + "\n", "time", 828, "Scribunto")
    assert item.compare(page) == "current"
    assert item.compare(replace(page, text=page.text + "-- editor")) == "site edits"
    assert item.compare(replace(page, title="Module:Other")) == "invalid target"
    assert wrapper.compare(Snapshot(wrapper.title, 2, 1, "custom", "time", 10)) == "keep wrapper"
    assert css.compare(Snapshot(css.title, 0, 0, "", "time", 10)) == "create"
    assert css.compare(Snapshot(css.title, 2, 1, "wrong", "time", 10)) == "wrong content model"


def test_preview_uses_only_infobox_and_requires_correct_rendered_identity() -> None:
    api = Mock()
    article = "{{Item|gem_format=1|gem_effect_id=Spark|gem_level_count=20}}\nArticle prose"
    card = '<span class="item-box -gem" data-gem-format="1" data-gem-effect-id="Spark" data-gem-level-count="20"></span>'
    api._request.return_value = {"parse": {"text": card}}
    preview_gem(api, "Spark", article)
    assert "Article prose" not in api._request.call_args.kwargs["text"]
    for bad in ("", card.replace("Spark", "Other"), card + '<span class="error">Lua error</span>'):
        api._request.return_value = {"parse": {"text": bad}}
        with pytest.raises(ValueError, match="live Item preview"):
            preview_gem(api, "Spark", article)
    api.save.assert_not_called()


def test_mod_reader_preserves_surrounding_code_and_refuses_a_custom_display() -> None:
    from PyPoE.wiki.poe2.site.modifier import reader_draft

    code = """-- editor
        local text = tpl_args[key]
        if type(data.display) == 'function' then
            text = data.display(text)
        end
-- footer"""
    page = Snapshot("Module:Mod", 12, 21, code, "now", 828, "Scribunto")
    new = reader_draft(page)
    assert new.startswith("-- editor\n")
    assert new.endswith("\n-- footer")
    assert "tpl_args.domain_name" in new
    assert "tpl_args.max_level" in new
    assert reader_draft(replace(page, text=new)) == new
    for changed in ("-- custom", code + code, code + "\nlocal max = tpl_args.max_level"):
        with pytest.raises(ValueError, match="manual"):
            expect_result(reader_draft(replace(page, text=changed)))


def test_mod_preflight_renders_one_selected_example_per_shape_and_stops_on_stale_labels() -> None:
    from PyPoE.wiki.poe2.site import preview_modifiers
    from PyPoE.wiki.release.log import Change

    api = Mock()
    base = Snapshot("Modifier:One", 0, 0, "", "now", 10004)
    text = "{{Mod|id=One|domain=36|domain_name=Tablet|required_level=1|max_level=68}}"
    sample = Change("mods", base, text + "\nHistory")
    untouched = Change("mods", base, "{{Mod|id=One|domain=1}}")
    preview_modifiers(api, [untouched])
    api._request.assert_not_called()
    html = '<div class="modbox"><td>Tablet (36)</td><td>1 (client maximum 68)</td></div>'
    api._request.return_value = {"parse": {"text": html}}
    preview_modifiers(api, [sample, sample])
    assert api._request.call_count == 1
    assert api._request.call_args.kwargs["text"] == text
    for bad in ("", html.replace("Tablet", "Vault key"), html + '<span class="scribunto-error">'):
        api._request.return_value = {"parse": {"text": bad}}
        with pytest.raises(ValueError, match=r"Mod\.lua\.diff"):
            preview_modifiers(api, [sample])
    api.save.assert_not_called()
