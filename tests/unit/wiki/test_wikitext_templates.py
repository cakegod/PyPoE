from argparse import Namespace

import pytest

from PyPoE.wiki.poe2.page import PageCandidate, PageResult
from PyPoE.wiki.poe2.parser import WikiCondition
from PyPoE.wiki.wikitext import find_template


def test_ignores_hidden_and_nested_templates():
    source = (
        "<!-- {{Item|name=hidden}} --> <nowiki>{{Item}}</nowiki> {{Other|{{Item|name=nested}}}}"
    )
    assert find_template(source, "Item") == {"texts": [source], "args": [], "kwargs": {}}


@pytest.mark.parametrize("tag", ["onlyinclude", "includeonly", "noinclude"])
def test_template_inside_include_tag_preserves_surrounding_markup(tag):
    before, after = f"\nTitle<{tag}>  ", f"</{tag}>\n[[Category:Items]] \n"
    match = find_template(before + "{{item|name=Page}}" + after, "Item")
    assert match["texts"] == [before, after]
    assert match["kwargs"] == {"name": "Page"}


def test_literal_and_nested_content_are_kept_as_parameter_values():
    source = "{{Item|desc=<nowiki>a|b=c</nowiki>|nested={{Item|one=two}}|empty=|[[A|B]]}}"
    assert find_template(source, "Item") == {
        "texts": ["", ""],
        "args": [["[[A|B]]"]],
        "kwargs": {"desc": "<nowiki>a|b=c</nowiki>", "nested": "{{Item|one=two}}", "empty": ""},
    }


def test_duplicate_templates_keep_parameter_merge_and_leave_other_text_in_order():
    old = "Top\n{{Item|id=first|note=keep}}\nMiddle\n{{Item|id=last}}\nBottom"
    assert find_template(old, "Item") == {
        "texts": ["Top\n", "\nMiddle\n", "\nBottom"],
        "args": [],
        "kwargs": {"id": "last", "note": "keep"},
    }

    class ItemCondition(WikiCondition):
        NAME = "Item"
        COPY_KEYS = ("id", "note")

        def _get_text(self, data):
            return f"{{{{Item|id={data['id']}|note={data['note']}}}}}"

    condition = ItemCondition({"id": "new"}, Namespace())
    candidate = PageCandidate("Item page", condition)
    page = PageResult(condition, candidates=(candidate,))
    assert page.render(candidate.match(old)) == "Top\n{{Item|id=last|note=keep}}\nMiddle\n\nBottom"
