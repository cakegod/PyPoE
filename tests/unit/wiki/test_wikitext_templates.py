import pytest

from PyPoE.wiki.wikitext import find_template


def test_ignores_hidden_and_nested_templates() -> None:
    source = (
        "<!-- {{Item|name=hidden}} --> <nowiki>{{Item}}</nowiki> {{Other|{{Item|name=nested}}}}"
    )
    assert find_template(source, "Item") == {"texts": [source], "args": [], "kwargs": {}}


@pytest.mark.parametrize("tag", ["onlyinclude", "includeonly", "noinclude"])
def test_template_inside_include_tag_preserves_surrounding_markup(tag: str) -> None:
    before, after = f"\nTitle<{tag}>  ", f"</{tag}>\n[[Category:Items]] \n"
    match = find_template(before + "{{item|name=Page}}" + after, "Item")
    assert match["texts"] == [before, after]
    assert match["kwargs"] == {"name": "Page"}


def test_literal_and_nested_content_are_kept_as_parameter_values() -> None:
    source = "{{Item|desc=<nowiki>a|b=c</nowiki>|nested={{Item|one=two}}|empty=|[[A|B]]}}"
    assert find_template(source, "Item") == {
        "texts": ["", ""],
        "args": [["[[A|B]]"]],
        "kwargs": {"desc": "<nowiki>a|b=c</nowiki>", "nested": "{{Item|one=two}}", "empty": ""},
    }
