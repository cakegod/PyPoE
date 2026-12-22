"""Public export contracts from 9f2b69fd. Never regenerate expected hashes during tests."""

import json
from hashlib import sha256
from pathlib import Path

import msgspec
import pytest

from pypoe.export.page_stream import PageDigest, encode_page

lazy from ._typing import ExporterCli

pytestmark = pytest.mark.slow
_EXPECTED_PAGES = 1383


class _Counts(msgspec.Struct):
    review: int
    checked: int
    internal: int


class _GemReport(msgspec.Struct):
    counts: _Counts


def _require(root: str | Path, build: str) -> None:
    manifest = Path(root) / "manifest.json"
    if not manifest.is_file() or json.loads(manifest.read_bytes())["patch"] != build:
        pytest.skip(f"Requires the English {build} cache")


@pytest.mark.ported("arguments.goose")
def test_poe1_modifier_file(poe1_data: str, exporter_cli: ExporterCli, tmp_path: Path) -> None:
    _poe1_file(
        poe1_data,
        exporter_cli,
        tmp_path,
        ("mod", "Strength1", "30a03a8ce6f63e0fbeba6a83e013e5332bbac82054c48369ee7e8f0106c2877f"),
    )


@pytest.mark.parametrize(
    "case",
    [
        ("area", "1_1_1", "2e8be15e883d253e8786bdc18e21b46315ff1dd4634305d2235b3c54b698f69f"),
        (
            "item",
            "Metadata/Items/Gems/SkillGemFireball",
            "271fbb7d9cd4b2f83115a990342e2cb1b0d041e1b994b7dc2c11f218ec45292d",
        ),
        ("skill", "Fireball", "f9c0e0c7b5ebfb053a3ac5e99d8d2fc619ffbad770870c8b21164e15ea882837"),
    ],
)
def test_poe1_files(
    poe1_data: str,
    exporter_cli: ExporterCli,
    tmp_path: Path,
    case: tuple[str, str, str],
) -> None:
    _poe1_file(poe1_data, exporter_cli, tmp_path, case)


def _poe1_file(
    poe1_data: str,
    exporter_cli: ExporterCli,
    tmp_path: Path,
    case: tuple[str, str, str],
) -> None:
    topic, key, digest = case
    _require(poe1_data, "3.30.0.9.2")
    output = tmp_path / "draft.txt"
    result = exporter_cli(
        topic,
        "export",
        "--offline",
        "--game",
        "1",
        "--data-dir",
        poe1_data,
        "--id",
        key,
        "-o",
        output,
    )
    assert result.returncode == 0, result.stderr
    assert sha256(output.read_bytes().replace(b"\r\n", b"\n")).hexdigest() == digest


@pytest.mark.shared_cli
def test_poe2_gem_files(poe_path: str, exporter_cli: ExporterCli, tmp_path: Path) -> None:
    _require(poe_path, "1.0.0.4.3")
    output = tmp_path / "gems"
    result = exporter_cli(
        "gem",
        "export",
        "--offline",
        "--all",
        "--data-dir",
        poe_path,
        "--patch",
        "1.0.0.4.3",
        "--output-dir",
        output,
    )
    assert result.returncode == 0, result.stderr
    report = msgspec.json.decode((output / "gems.json").read_bytes(), type=_GemReport)
    assert report.counts == _Counts(review=370, checked=1013, internal=58)
    digest = PageDigest()
    for path in sorted(output.glob("*.wiki"), key=lambda path: path.name):
        digest.update(encode_page(path.name, path.read_bytes().replace(b"\r\n", b"\n")))
    assert digest.pages == _EXPECTED_PAGES
    assert digest.sha256 == "f76f5bc1b9a4362c89f8e22efe0ab71aab884cc65054988b55af2d551da15fd1"


@pytest.mark.ported("arguments.goose")
def test_poe1_alternate_tree_modifiers(poe1_data: str, exporter_cli: ExporterCli) -> None:
    _require(poe1_data, "3.30.0.9.2")
    result = exporter_cli(
        "mod",
        "export",
        "--offline",
        "--game",
        "1",
        "--data-dir",
        poe1_data,
        "--id",
        "UniqueJewelAlternateTreeInRadiusVaal",
        "--id",
        "UniqueJewelAlternateTreeAbyssMurderous",
    )
    assert result.returncode == 0, result.stderr
    assert "sacrificed in the name of &lt;random Historical Figure&gt;" in result.stdout
    # The modifier requests revision 1, but only revision 0 names Tecrod.
    assert "souls in the thrall of &lt;random Historical Figure&gt;" in result.stdout
