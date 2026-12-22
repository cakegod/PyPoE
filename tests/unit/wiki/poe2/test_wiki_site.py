from argparse import Namespace
from contextlib import redirect_stdout
from dataclasses import replace
from hashlib import sha256
from io import StringIO
from pathlib import Path
from typing import TYPE_CHECKING, TypedDict, cast, override

import msgspec
import pytest

from pypoe.wiki.api import Snapshot, WikiAPI
from pypoe.wiki.poe2.site import GEM_ASSETS, preview_gem, site_command
lazy from tests._native import Native
lazy from tests.conftest import CliResult

from ._checks import expect_result

if TYPE_CHECKING:
    from collections.abc import Callable, Iterable

_site_command = cast("Callable[[object], int]", site_command)


class _FakeAPI:
    def __init__(self) -> None:
        self.response: dict[str, object] = {}
        self.calls: list[tuple[tuple[object, ...], dict[str, object]]] = []
        self.save_calls: int = 0

    def request(self, *args: object, **kwargs: object) -> dict[str, object]:
        self.calls.append((args, kwargs))
        return self.response

    def save(self, *_args: object, **_kwargs: object) -> None:
        self.save_calls += 1


class BrokenPipe(StringIO):
    @override
    def write(self, _text: str) -> int:
        raise BrokenPipeError


class Asset(TypedDict):
    title: str
    path: str
    sha256: str


class Manifest(TypedDict):
    gem_format: int
    assets: list[Asset]


def load_site(path: Path) -> Manifest:
    return msgspec.json.decode(path.read_bytes(), type=Manifest)


@pytest.mark.shared_native
def test_offline_site_kit_contains_one_source_for_every_target(
    native: Native | None, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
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
    expect_result(_site_command(Namespace(output=tmp_path, live=False)))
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
        expect_result(_site_command(Namespace(output=tmp_path, live=False)))
    if native is not None:
        out = tmp_path / "native"
        assert native("site.export", str(out), False) == "complete"
        assert load_site(out / "site.json") == manifest
        for entry in manifest["assets"]:
            assert (out / entry["path"]).read_bytes() == (tmp_path / entry["path"]).read_bytes()
        assert "empty output" in native.reject("site.export", str(out), False)


@pytest.mark.shared_cli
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


@pytest.mark.shared_native
def test_closed_status_pipe_does_not_leave_a_partial_kit(
    native: Native | None, tmp_path: Path
) -> None:
    pipe = BrokenPipe()
    with redirect_stdout(pipe), pytest.raises(BrokenPipeError):
        expect_result(_site_command(Namespace(output=tmp_path, live=False)))
    manifest = load_site(tmp_path / "site.json")
    assert all((tmp_path / asset["path"]).is_file() for asset in manifest["assets"])
    if native is not None:
        out = tmp_path / "native"
        assert native("site.export", str(out), True) == "broken pipe"
        assert load_site(out / "site.json") == manifest
        for entry in manifest["assets"]:
            assert (out / entry["path"]).read_bytes() == (tmp_path / entry["path"]).read_bytes()
        assert "empty output" in native.reject("site.export", str(out), False)


@pytest.mark.shared_native
def test_automatic_upgrades_require_known_predecessors(native: Native | None) -> None:
    css, _, item, wrapper, _ = GEM_ASSETS
    page = Snapshot(item.title, 1, 120, item.text + "\n", "time", 828, "Scribunto")
    assert item.compare(page) == "current"
    assert item.compare(replace(page, text=page.text + "-- editor")) == "site edits"
    assert item.compare(replace(page, title="Module:Other")) == "invalid target"
    assert wrapper.compare(Snapshot(wrapper.title, 2, 1, "custom", "time", 10)) == "keep wrapper"
    assert css.compare(Snapshot(css.title, 0, 0, "", "time", 10)) == "create"
    assert css.compare(Snapshot(css.title, 2, 1, "wrong", "time", 10)) == "wrong content model"
    if native is not None:
        for source, target in (
            (item, page),
            (item, replace(page, text=page.text + "-- editor")),
            (item, replace(page, title="Module:Other")),
            (wrapper, Snapshot(wrapper.title, 2, 1, "custom", "time", 10)),
            (css, Snapshot(css.title, 0, 0, "", "time", 10)),
            (css, Snapshot(css.title, 2, 1, "wrong", "time", 10)),
        ):
            assert native("site.compare", source.title, target) == source.compare(target)


@pytest.mark.shared_native
def test_preview_uses_only_infobox_and_requires_correct_rendered_identity(
    native: Native | None,
) -> None:
    fake = _FakeAPI()
    api = cast("WikiAPI", cast("object", fake))
    article = "{{Item|gem_format=1|gem_effect_id=Spark|gem_level_count=20}}\nArticle prose"
    card = '<span class="item-box -gem" data-gem-format="1" data-gem-effect-id="Spark" data-gem-level-count="20"></span>'
    fake.response = {"parse": {"text": card}}
    preview_gem(api, "Spark", article)
    assert len(fake.calls) == 1
    request_text = fake.calls[0][1]["text"]
    assert isinstance(request_text, str)
    assert "Article prose" not in request_text
    if native is not None:
        assert native("site.gem", "Spark", article, card) == [request_text, 0]
    for bad in ("", card.replace("Spark", "Other"), card + '<span class="error">Lua error</span>'):
        if native is not None:
            assert "live Item preview" in native.reject("site.gem", "Spark", article, bad)
        fake.response = {"parse": {"text": bad}}
        with pytest.raises(ValueError, match="live Item preview"):
            preview_gem(api, "Spark", article)
    assert fake.save_calls == 0


@pytest.mark.shared_native
def test_mod_reader_preserves_surrounding_code_and_refuses_a_custom_display(
    native: Native | None,
) -> None:
    from pypoe.wiki.poe2.site.modifier import reader_draft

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
    if native is not None:
        assert native("site.mod", page) == new
        assert native("site.mod", replace(page, text=new)) == new
    for changed in ("-- custom", code + code, code + "\nlocal max = tpl_args.max_level"):
        if native is not None:
            assert "manual" in native.reject("site.mod", replace(page, text=changed))
        with pytest.raises(ValueError, match="manual"):
            expect_result(reader_draft(replace(page, text=changed)))


@pytest.mark.shared_native
def test_mod_preflight_renders_one_selected_example_per_shape_and_stops_on_stale_labels(
    native: Native | None,
) -> None:
    from pypoe.wiki.poe2.site import preview_modifiers
    from pypoe.wiki.release.log import Change

    preview = cast("Callable[[object, Iterable[object]], None]", preview_modifiers)
    fake = _FakeAPI()
    api = cast("WikiAPI", cast("object", fake))
    base = Snapshot("Modifier:One", 0, 0, "", "now", 10004)
    text = "{{Mod|id=One|domain=36|domain_name=Tablet|required_level=1|max_level=68}}"
    sample = Change("mods", base, text + "\nHistory")
    untouched = Change("mods", base, "{{Mod|id=One|domain=1}}")
    preview(api, [untouched])
    assert not fake.calls
    html = '<div class="modbox"><td>Tablet (36)</td><td>1 (client maximum 68)</td></div>'
    fake.response = {"parse": {"text": html}}
    preview(api, [sample, sample])
    assert len(fake.calls) == 1
    assert fake.calls[0][1]["text"] == text
    if native is not None:
        assert native("site.preflight", [untouched], html) == []
        assert native("site.preflight", [sample, sample], html) == [text]
    for bad in ("", html.replace("Tablet", "Vault key"), html + '<span class="scribunto-error">'):
        if native is not None:
            assert "Mod.lua.diff" in native.reject("site.preflight", [sample], bad)
        fake.response = {"parse": {"text": bad}}
        with pytest.raises(ValueError, match=r"Mod\.lua\.diff"):
            preview(api, [sample])
    assert fake.save_calls == 0
