import json
from argparse import Namespace
from dataclasses import replace
from unittest.mock import Mock

import pytest

from PyPoE.wiki.poe2.publishing.update_api import Snapshot
from PyPoE.wiki.poe2.site import GEM_ASSETS, preview_gem, site_command


def test_offline_site_kit_contains_one_source_for_every_target(tmp_path):
    site_command(Namespace(output=tmp_path, check=False))
    manifest = json.loads((tmp_path / "site.json").read_text())
    assert manifest["gem_format"] == 3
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
    assert all((tmp_path / r["path"]).is_file() for r in manifest["assets"])
    assert "decorate_gem" in (tmp_path / "Skill.lua").read_text()
    assert "#invoke:Item|main" in (tmp_path / "Item.wiki").read_text()
    with pytest.raises(ValueError, match="empty output"):
        site_command(Namespace(output=tmp_path, check=False))


def test_automatic_upgrades_require_known_predecessors():
    css, _, item, wrapper, _ = GEM_ASSETS
    page = Snapshot(item.title, 1, 120, item.text + "\n", "time", 828, "Scribunto")
    assert item.compare(page) == "current"
    assert item.compare(replace(page, text=page.text + "-- editor")) == "site edits"
    assert item.compare(replace(page, title="Module:Other")) == "invalid target"
    assert wrapper.compare(Snapshot(wrapper.title, 2, 1, "custom", "time", 10)) == "keep wrapper"
    assert css.compare(Snapshot(css.title, 0, 0, "", "time", 10)) == "create"
    assert css.compare(Snapshot(css.title, 2, 1, "wrong", "time", 10)) == "wrong content model"


def test_preview_uses_only_infobox_and_requires_correct_rendered_identity():
    api = Mock()
    article = "{{Item|gem_format=3|gem_effect_id=Spark|gem_level_count=20}}\nArticle prose"
    card = '<span class="item-box -gem" data-gem-format="3" data-gem-effect-id="Spark" data-gem-level-count="20"></span>'
    api._request.return_value = {"parse": {"text": card}}
    preview_gem(api, "Spark", article)
    assert "Article prose" not in api._request.call_args.kwargs["text"]
    for bad in ("", card.replace("Spark", "Other"), card + '<span class="error">Lua error</span>'):
        api._request.return_value = {"parse": {"text": bad}}
        with pytest.raises(ValueError, match="live Item preview"):
            preview_gem(api, "Spark", article)
    api.save.assert_not_called()
