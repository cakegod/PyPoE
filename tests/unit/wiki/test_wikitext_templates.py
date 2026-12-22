import pytest

from pypoe.wiki.wikitext import find_template
lazy from tests._native import Native


@pytest.mark.shared_native
def test_ignores_hidden_and_nested_templates(native: Native | None) -> None:
    source = (
        "<!-- {{Item|name=hidden}} --> <nowiki>{{Item}}</nowiki> {{Other|{{Item|name=nested}}}}"
    )
    assert find_template(source, "Item") == {"texts": [source], "args": [], "kwargs": {}}
    if native is not None:
        assert native("article.find", source, "Item") == find_template(source, "Item")


@pytest.mark.parametrize("tag", ["onlyinclude", "includeonly", "noinclude"])
@pytest.mark.shared_native
def test_template_inside_include_tag_preserves_surrounding_markup(
    native: Native | None, tag: str
) -> None:
    before, after = f"\nTitle<{tag}>  ", f"</{tag}>\n[[Category:Items]] \n"
    match = find_template(before + "{{item|name=Page}}" + after, "Item")
    assert match["texts"] == [before, after]
    assert match["kwargs"] == {"name": "Page"}
    if native is not None:
        assert native("article.find", before + "{{item|name=Page}}" + after, "Item") == match


@pytest.mark.shared_native
def test_literal_and_nested_content_are_kept_as_parameter_values(native: Native | None) -> None:
    source = "{{Item|desc=<nowiki>a|b=c</nowiki>|nested={{Item|one=two}}|empty=|[[A|B]]}}"
    assert find_template(source, "Item") == {
        "texts": ["", ""],
        "args": [["[[A|B]]"]],
        "kwargs": {"desc": "<nowiki>a|b=c</nowiki>", "nested": "{{Item|one=two}}", "empty": ""},
    }
    if native is not None:
        assert native("article.find", source, "Item") == find_template(source, "Item")
