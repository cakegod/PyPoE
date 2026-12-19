"""Installable PoE2Wiki readers, in dependency order."""

import json
from collections.abc import Iterable
from dataclasses import dataclass, replace
from difflib import unified_diff
from html.parser import HTMLParser
from importlib.resources import files
from pathlib import Path
from typing import Protocol, TypeGuard

from typing_extensions import override

from PyPoE.support.diagnostics import summary_line
from PyPoE.wiki.api import API_URL, Snapshot, WikiAPI
from PyPoE.wiki.poe2.article import ArticleTemplate
from PyPoE.wiki.poe2.gems.infobox import GEM_FORMAT
from PyPoE.wiki.poe2.site import modifier
from PyPoE.wiki.wikitext import content_digest


@dataclass(frozen=True, slots=True)
class Asset:
    title: str
    filename: str
    model: str
    predecessors: tuple[str, ...] = ()
    draft: str | None = None

    @property
    def text(self) -> str:
        if self.draft is not None:
            return self.draft
        return files(__name__).joinpath(self.filename).read_text(encoding="utf-8").rstrip()

    def compare(self, page: Snapshot | None) -> str:
        if (
            page is None
            or page.title != self.title
            or page.namespace != (828 if self.model == "Scribunto" else 10)
        ):
            return "invalid target"
        if page.missing:
            return "create"
        if page.model != self.model:
            return "wrong content model"
        current = page.text.replace("\r\n", "\n").rstrip()
        if current == self.text:
            return "current"
        if self.model == "wikitext":
            # Never replace the wiki's own documentation, categories or wrapper code.
            return "keep wrapper"
        if content_digest(current) in self.predecessors:
            return "upgrade"
        return "site edits"


# Only byte-identical prior releases can be upgraded without a three-way merge.
GEM_ASSETS = (
    Asset(
        "Template:Item/gem-sections.css",
        "gem-sections.css",
        "sanitized-css",
        ("7992712cbae831aa982d85b0dc8e88997f3dacc26a8ce3a552701eb7212fe8d4",),
    ),
    Asset(
        "Module:Skill",
        "Skill.lua",
        "Scribunto",
        (
            # PoE2Wiki revision 136153, prior to the compact gem reader.
            "34c4276df6776986599eb1389a1ca54c08595ef0ccd74412abae9e4e2606c110",
            "daa6f40b3cc8e3bf3c2167b2615208601977e3004e13b6eff09a3007861c4eef",
            "502210ffc37c90837d5e97136483d7f1216260a39f86cfaf6f09033cbb1fa7de",
            "e5356fa3e9e8c4d8dc15546acb27deed8f12c511d4b76200a77261e3bf664c47",
            "60b0d417a63799a0affdbcfe693aecb3c29994a1f86a56599a193bd803c85c7a",
            "0108ca50abb78c8c17ac9e258e0a3ec76a23553e787fb6c48dd05d0f1337aee8",
            "287e03e6207f72f1506794f1778093adad2ab16ffeaec57c7dc195ae4c89f23a",
            "5c5efd52c12f24faf85fd9b002f1639c9bcbb08a66438d7e130f2565e6d4e90f",
            "e5b078d42586eeb72eb941de3e2a7378f522b8e96d1c2616d234954eda92e456",
            "3bbbc372c848fe79f17e50867f42ab4a77fba059c149895d96f75bea14108f57",
        ),
    ),
    Asset(
        "Module:Item",
        "Item.lua",
        "Scribunto",
        (
            # PoE2Wiki revision 135736. Its existing wrapper calls p.item.
            "ca281e2400235a0399372a444b7c5e0b1ab8eb2cadece8c873941f98d0e0809f",
            "4f906d6e213e3f0a31cbab13fe622f08c76f50c53baa3c1984827260611248a8",
            "e5a1478a21fd6c11f76471e44451e5e03435e7f5c5afad2401b7f1b047e23ed8",
            "9d04d9ebdaadca724f48f46b52ee2bbf1d235bf985ffe74bde82581353080f02",
            "c0512df7ee68ea182918af7d29a08645556d2aba76af90bf96054a686e49a416",
            "1d25cb0932db8988da8631261cf5443c904e65402b5c401cb03a131fbb689483",
            "dbc1a7857c0e5dc0e8f33c575b8030edbe89d560ba639df23182a4e1b2679572",
        ),
    ),
    Asset("Template:Item", "Item.wiki", "wikitext"),
    Asset("Template:Skill progression", "Skill-progression.wiki", "wikitext"),
)
DATA_ASSETS = (
    Asset("Template:Game data/styles.css", "Game-data.css", "sanitized-css"),
    Asset(
        "Module:PyPoE",
        "PyPoE.lua",
        "Scribunto",
        ("03869fc248220d2890752ad4e265a8874f1e124786eb04118aeb65b29e38008c",),
    ),
    Asset("Template:Game data", "Game-data.wiki", "wikitext"),
)
ASSETS = GEM_ASSETS + DATA_ASSETS


def inspect_site(
    api: WikiAPI, assets: tuple[Asset, ...] = ASSETS
) -> list[tuple[Asset, Snapshot | None, str]]:
    pages = api.snapshots(asset.title for asset in assets)
    results: list[tuple[Asset, Snapshot | None, str]] = []
    for asset in assets:
        page = pages[asset.title]
        status = asset.compare(page)
        if page and page.missing:
            page = replace(page, model=asset.model)
        results.append((asset, page, status))
    return results


class _SiteOptions(Protocol):
    output: Path
    live: bool


def _write_text(path: Path, text: str) -> None:
    written = path.write_text(text, encoding="utf-8", newline="\n")
    if written != len(text):
        msg = f"Incomplete write: {path}"
        raise OSError(msg)


def site_command(args: _SiteOptions) -> int:
    """
    Extract a portable admin kit, optionally with diffs from live revisions.

    Returns:
        The computed value.

    Raises:
        ValueError: If the input is invalid.
    """
    output = args.output
    output.mkdir(parents=True, exist_ok=True)
    if any(output.iterdir()):
        msg = f"Use an empty output directory: {output}"
        raise ValueError(msg)
    if args.live:
        api = WikiAPI()
        rows = inspect_site(api)
        page = api.snapshots([modifier.TITLE]).get(modifier.TITLE)
        if page and not page.missing:
            try:
                draft = modifier.reader_draft(page)
            except ValueError as exc:
                summary_line(str(exc))
            else:
                asset = Asset(modifier.TITLE, "Mod.lua", "Scribunto", draft=draft)
                rows.append((asset, page, "current" if draft == page.text else "manual merge"))
    else:
        rows = [(asset, None, "packaged") for asset in ASSETS]
    manifest: list[dict[str, object]] = []
    for asset, page, status in rows:
        path = output / asset.filename
        # The bytes on disk must match the manifest digest on every platform.
        text = asset.text
        _write_text(path, text)
        manifest.append(
            {
                "title": asset.title,
                "path": asset.filename,
                "model": asset.model,
                "sha256": content_digest(text),
                "status": status,
                "revision": page.revision if page else None,
            }
        )
        if page and status not in {"keep wrapper", "current"}:
            diff = unified_diff(
                page.text.splitlines(),
                text.splitlines(),
                page.title,
                asset.filename,
                lineterm="",
            )
            _write_text(path.with_suffix(path.suffix + ".diff"), "\n".join(diff) + "\n")
    _write_text(
        output / "site.json",
        json.dumps({"wiki": API_URL, "gem_format": GEM_FORMAT, "assets": manifest}, indent=2)
        + "\n",
    )
    # A closed status pipe must not interrupt the extraction partway through.
    for asset, _, status in rows:
        summary_line(f"{asset.title} · {status} · {output / asset.filename}")
    return 0


class Rendered(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.cards: list[dict[str, str | None]] = []
        self.error: bool = False
        self.mod_box: bool = False
        self.labels: set[str] = set()

    @override
    def handle_data(self, data: str) -> None:
        if data.strip():
            self.labels.add(data.strip())

    @override
    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        del tag
        attributes = dict(attrs)
        classes = (attributes.get("class") or "").split()
        if "modbox" in classes:
            self.mod_box = True
        if "item-box" in classes and "data-gem-format" in attributes:
            self.cards.append(attributes)
        if "scribunto-error" in classes or "error" in classes:
            self.error = True


def _is_object_dict(value: object) -> TypeGuard[dict[str, object]]:
    return isinstance(value, dict)


class _ArticleChange(Protocol):
    title: str
    text: str


def _render(api: WikiAPI, title: str, block: ArticleTemplate) -> Rendered:
    result = api.request(
        "POST",
        action="parse",
        title=title,
        text=str(block.template),
        contentmodel="wikitext",
        prop="text",
        disableeditsection=1,
    )
    parsed = result.get("parse")
    text = parsed.get("text") if _is_object_dict(parsed) else None
    if not isinstance(text, str):
        msg = "Wiki parser returned no rendered text"
        raise ValueError(msg)
    parser = Rendered()
    parser.feed(text)
    return parser


def preview_modifiers(api: WikiAPI, changes: Iterable[_ArticleChange]) -> None:
    """
    Render one selected article per reader feature before the first save.

    Raises:
        ValueError: If the input is invalid.
    """
    seen: set[tuple[str | None, bool]] = set()
    for change in changes:
        if "domain_name" not in change.text and "max_level" not in change.text:
            continue
        block = ArticleTemplate.read(change.text, "Mod")
        fields = block.fields
        features = (fields.get("domain_name"), bool(fields.get("max_level")))
        if features == (None, False) or features in seen:
            continue
        seen.add(features)
        parser = _render(api, change.title, block)
        labels: set[str] = set()
        if fields.get("domain_name"):
            labels.add(f"{fields['domain_name']} ({fields['domain']})")
        if fields.get("max_level"):
            labels.add(f"{fields['required_level']} (client maximum {fields['max_level']})")
        if parser.error or not parser.mod_box or not labels <= parser.labels:
            msg = (
                f"{change.title}: live Module:Mod did not display the client domain or level. "
                "Run 'pypoe site export --live' and review Mod.lua.diff before publishing."
            )
            raise ValueError(msg)


def preview_gem(api: WikiAPI, title: str, article: str) -> None:
    """
    Probe the real wrapper, both modules and an actual proposed infobox without saving.

    Raises:
        ValueError: If the input is invalid.
    """
    block = ArticleTemplate.read(article)
    parser = _render(api, title, block)
    fields = block.fields
    expected = {
        "data-gem-format": str(GEM_FORMAT),
        "data-gem-effect-id": fields.get("gem_effect_id"),
        "data-gem-level-count": fields.get("gem_level_count"),
        "data-gem-fixed-level": fields.get("gem_fixed_level"),
    }
    if parser.error or not any(
        all(card.get(k) == v for k, v in expected.items()) for card in parser.cards
    ):
        msg = (
            f"{title}: live Item preview did not render the expected format-{GEM_FORMAT} gem. "
            "Run 'pypoe site export --live' to compare the installed readers."
        )
        raise ValueError(msg)
