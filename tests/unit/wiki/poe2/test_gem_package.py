from argparse import Namespace
from types import SimpleNamespace
from typing import cast

import pytest

from PyPoE.wiki.poe2.gem_source import select_gem
from PyPoE.wiki.poe2.items import ItemsParser, ItemWikiCondition


class Record(dict):
    def __init__(self, rowid, **fields):
        super().__init__(fields)
        self.rowid = rowid


def test_selects_distinct_gem_ids_and_named_variants():
    item_class = {"Id": "Active Skill Gem"}
    first = Record(1, Id="Metadata/Gem1", Name="Gem", ItemClass=item_class)
    second = Record(2, Id="Metadata/Gem2", Name="Gem", ItemClass=item_class)
    match = {"Name": "Named Variant", "GrantedEffect": {"Id": "VariantPlayer"}}
    base_effect = {"Name": "", "GrantedEffect": {"Id": "BasePlayer"}}
    variant_index = {
        1: [{"GemEffects": [base_effect, match, None]}],
        2: [{"GemEffects": [{"Name": "", "GrantedEffect": {"Id": "OtherPlayer"}}]}],
    }
    source = SimpleNamespace(
        rr={
            "BaseItemTypes.dat64": [first, second],
            "SkillGems.dat64": SimpleNamespace(
                index={"BaseItemType": variant_index}, ensure_index=lambda _: None
            ),
        }
    )
    source = cast(ItemsParser, source)
    with pytest.raises(ValueError, match=r"Ambiguous gem name.*Metadata/Gem1, Metadata/Gem2"):
        select_gem(source.rr, "gem", None)
    assert select_gem(source.rr, "Metadata/Gem2", None) == (second, True)
    assert select_gem(source.rr, "named variant", None) == (first, False)
    assert select_gem(source.rr, "Gem", "VariantPlayer") == (first, True)
    with pytest.raises(ValueError, match="No matching"):
        select_gem(source.rr, "Named Variant", "BasePlayer")


def test_legacy_bulk_writer_cannot_match_opted_in_article():
    legacy = ItemWikiCondition({"name": "Gem"}, Namespace(format="template"))
    assert legacy.match("{{Item\n|name=Gem\n}}") is not None
    assert legacy.match("{{Item\n|name=Gem\n|gem_format=1\n}}") is None


def test_gem_item_condition_has_no_alternate_serialization():
    fields = {"name": "Gem", "gem_format": 1, "gem_levels": "\nlevel; cost_amounts\n1; 0"}
    card = ItemWikiCondition(fields, Namespace(format="template"))
    assert card.render().startswith("{{Item\n    |name = Gem\n    |gem_format = 1\n")
    assert "        1     ; 0" in card.render()
    with pytest.raises(ValueError, match="only as compact Item wikitext"):
        ItemWikiCondition(fields, Namespace(format="module")).render()
