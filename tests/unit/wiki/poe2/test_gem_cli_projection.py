"""Follow a multi-effect gem from keyed client rows through export and audit."""

import json
from base64 import b64decode
from pathlib import Path
from typing import TYPE_CHECKING, Protocol, cast

import msgspec
import mwparserfromhell
import pytest

from pypoe.export.context import DataContext
from pypoe.game.formats.identity import Language
from pypoe.game.source.builds import DEFAULT_BUILD, PatchVersion
from pypoe.wiki import artwork as _artwork
from pypoe.wiki.assets import article_art
from pypoe.wiki.poe2.article import article_fields
lazy from tests.conftest import CliResult

from ._access import get_attribute
from ._checks import expect_result
from ._io import write_bytes as _write_bytes
from ._io import write_text as _write_text

if TYPE_CHECKING:
    from collections.abc import Callable, Iterable


_drafts = cast("Callable[..., Iterable[tuple[str, str]]]", get_attribute(_artwork, "_drafts"))


TWO = 2


class _TemplateFilter(Protocol):
    def filter_templates(self, *, recursive: bool = ...) -> list[object]: ...


def _json(raw: str | bytes) -> dict[str, object]:
    data = raw.encode() if isinstance(raw, str) else raw
    return msgspec.json.decode(data, type=dict[str, object])


def _seq(value: object) -> list[object]:
    if not isinstance(value, list):
        raise TypeError(f"Expected a list, got {type(value).__name__}")
    return cast("list[object]", value)


def _text(value: object) -> str:
    if not isinstance(value, str):
        raise TypeError(f"Expected text, got {type(value).__name__}")
    return value


def _template_filter(code: object) -> _TemplateFilter:
    return cast("_TemplateFilter", code)


def _install_art_client(root: Path) -> None:
    fixtures = Path(__file__).resolve().parents[4] / "goose/tests/fixtures/artwork"
    for line in (fixtures / "prism-secondary.tsv").read_text().splitlines():
        name, encoded = line.split("\t")
        dest = root / name
        dest.parent.mkdir(parents=True, exist_ok=True)
        _write_bytes(dest, b64decode(encoded))
    (root / "Bundles2").mkdir()
    _write_bytes(root / "Bundles2/_.index.bin", (fixtures / "prism-effects.index.bin").read_bytes())
    _write_bytes(root / "Bundles2/test.bundle.bin", (fixtures / "prism.bundle.bin").read_bytes())


def _pages(text: str) -> dict[str, dict[str, str]]:
    templates = _template_filter(mwparserfromhell.parse(text)).filter_templates(recursive=False)
    pages = [article_fields(str(template)) for template in templates]
    by_variant = {fields["gem_effect_id"]: fields for fields in pages}
    assert len(by_variant) == len(pages), "duplicate emitted gem variant"
    return by_variant


def _check_artwork_drafts(report: Path, held: Path) -> None:
    folder = report.parent
    digest = _text(_json(report.read_bytes())["bundle_index_sha256"])
    (checked,) = [file for file in folder.glob("*.wiki") if file != held]
    held = held.rename(folder / "renamed.wiki")
    for path in (folder, checked):
        assert list(_drafts([path], DEFAULT_BUILD, digest=digest)) == [
            (str(checked), checked.read_text(encoding="utf-8"))
        ]
        with pytest.raises(ValueError, match="pinned build"):
            expect_result(list(_drafts([path], PatchVersion("1.0.0.2.1"))))
    with pytest.raises(ValueError, match="review"):
        expect_result(list(_drafts([held], DEFAULT_BUILD)))
    with pytest.raises(ValueError, match="pinned build"):
        expect_result(list(_drafts([checked], DEFAULT_BUILD, game=1)))
    with pytest.raises(ValueError, match="pinned build"):
        expect_result(list(_drafts([folder], DEFAULT_BUILD, digest="wrong-index")))
    _write_text(
        checked,
        checked.read_text(encoding="utf-8").replace("PrismCold", "OtherVariant"),
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="does not match"):
        expect_result(list(_drafts([checked], DEFAULT_BUILD)))
    checked.unlink()
    with pytest.raises(ValueError, match="No unheld"):
        expect_result(list(_drafts([folder], DEFAULT_BUILD)))


@pytest.mark.parametrize("effect", ["", " \t"])
@pytest.mark.ported("validation.goose")
def test_empty_effect_does_not_expand_to_every_variant(
    exporter_cli: Callable[..., CliResult],
    effect: str,
    tmp_path: Path,
) -> None:
    target = tmp_path / "draft"
    result = exporter_cli(
        "gem",
        "package",
        "Prism",
        "--data-dir",
        tmp_path / "missing",
        "--patch",
        DEFAULT_BUILD.value,
        "--effect",
        effect,
        "--output-dir",
        target,
    )
    assert result.returncode == TWO
    assert not result.stdout
    assert "--effect" in result.stderr
    assert "non-blank" in result.stderr
    assert not target.exists()


def _check_package_manifest(out: Path) -> None:
    manifest_data = _json((out / "manifest.json").read_bytes())
    variants = cast("list[dict[str, object]]", _seq(manifest_data["variants"]))
    icons: dict[str, list[tuple[object, object]]] = {}
    for row in variants:
        images = cast("list[dict[str, object]]", _seq(row["images"]))
        icons[_text(row["infobox"])] = [(art["effect"], art["game_path"]) for art in images]
    assert icons == {
        "Prism.wiki": [("HotPrismPlayer", "Art/HotPrism.dds"), ("PulsePlayer", "Art/Pulse.dds")],
        "Cold Prism.wiki": [("ColdPrismPlayer", "Art/ColdPrism.dds")],
    }
    assert all(
        (out / _text(art["file"])).is_file()
        for row in variants
        for art in cast("list[dict[str, object]]", _seq(row["images"]))
    )


def _check_package_artwork(out: Path, client: Path) -> None:
    hot = _pages((out / "Prism.wiki").read_text(encoding="utf-8"))["PrismHot"]
    assert hot["skill_icon"] == "Prism"
    manifest = out / "manifest.json"
    [(_, text)] = _drafts([out], DEFAULT_BUILD)
    context = DataContext(str(client), Language("English"), DEFAULT_BUILD)
    [icon] = article_art(context, text)
    assert (icon.name, icon.path) == ("Cold Prism skill icon.png", "Art/ColdPrism.dds")
    _check_artwork_drafts(manifest, out / "Prism.wiki")
    legacy = _json(manifest.read_bytes())
    legacy_variants = cast("list[dict[str, object]]", _seq(legacy["variants"]))
    for row in legacy_variants:
        del row["status"], row["variant"]
    _write_text(manifest, json.dumps(legacy), encoding="utf-8")
    with pytest.raises(ValueError, match="regenerate with pypoe gem package"):
        expect_result(list(_drafts([out], DEFAULT_BUILD)))


def test_package_keeps_primary_and_secondary_icons_when_a_bound_name_is_normalized(
    exporter_cli: Callable[..., CliResult],
    tmp_path: Path,
) -> None:
    client = tmp_path / "synthetic-client"
    _install_art_client(client)
    out = tmp_path / "package"
    result = exporter_cli(
        "gem",
        "package",
        "Prism",
        "--quiet",
        "--data-dir",
        client,
        "--patch",
        DEFAULT_BUILD.value,
        "--output-dir",
        out,
    )
    assert result.returncode == 0, result.stderr
    assert "Review Prism (PrismHot)" in result.stderr
    assert "Unprojected primary levels: 5" in result.stderr
    assert "PrismCold" not in result.stderr
    assert not result.stdout
    _check_package_manifest(out)
    _check_package_artwork(out, client)
