from argparse import Namespace
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from mwparserfromhell import parse

from PyPoE.cli.exporter.poe2wiki.admin.unique import UniqueCopy as Poe2UniqueCopy
from PyPoE.cli.exporter.wiki.admin.unique import UniqueCopy as Poe1UniqueCopy


@pytest.mark.parametrize("copy_type", [Poe1UniqueCopy, Poe2UniqueCopy])
@pytest.mark.parametrize("has_translation", [True, False])
def test_unique_copy_retains_publish_gates_and_fields(copy_type, has_translation):
    copier = object.__new__(copy_type)
    args = Namespace(page=["Sample"], copy_upgraded_from=False, ignore_drop_text=True)
    copier.parsed_args = args
    source = Mock(exists=True)
    source.text.return_value = (
        "{{Item\n|name=Sample\n|base_item=Short Bow\n|class_id=Bow\n"
        "|upgraded_from1=Old\n|upgraded_from_disabled=1\n|drop_text=Keep me\n}}"
    )
    target = Mock()
    copier.site_english = SimpleNamespace(pages={"Sample": source})
    copier.site_other = SimpleNamespace(pages={"Translated": target})
    copier.words = []
    copier.cache = {"Bow": []}
    copier.fuzzy_find_text = Mock(
        side_effect=["Translated", "Localized Bow"] if has_translation else [None]
    )

    copier.run(args)
    if not has_translation:
        target.save.assert_not_called()
        return

    target.save.assert_called_once()
    (text,) = target.save.call_args.args
    assert text.endswith("\n\n[[en:Sample]]")
    (template,) = parse(text).filter_templates()
    assert template.get("name").value.strip() == "Translated"
    assert template.get("base_item").value.strip() == "Localized Bow"
    assert template.get("inventory_icon").value.strip() == "Sample"
    assert template.get("upgraded_from_disabled").value.strip() == "1"
    assert not template.has("upgraded_from1")
    assert template.get("drop_text").value.strip() == "Keep me"
