"""Read-only field projection must agree with the editable wikitext tree."""

import re

import pytest

from pypoe.wiki.poe2 import article
lazy from tests._native import Native

from ._checks import expect_result


@pytest.mark.parametrize("generated", [True, False])
@pytest.mark.parametrize(
    "text",
    [
        "{{Item\n|name   = Test\n|rarity_id = normal\n}}\n",
        "{{Item|a=foo|b=[[alt|X]]<br>{{c|gold|[[A]]}}|c=|d=1=2}}",
        "{{Item|a=<!-- note -->|b=<nowiki>{{Item|x=y}}</nowiki>}}",
        "{{Item|a=&#123;|b='''test'''|c={{{x|default}}}}}",
        "{{Item|a=ok}}\nMore text\n{{Versions|a=b}}",
        "{{Item|a=ok}}\n{{template:Item|name=Other}}",
        "{{Item|a=ok}}\n{{It<!-- note -->em|name=Other}}",
        "{{Item|a={{Item|x=y}}}}",
        "{{Item|a=[[one|two]]}}{{item|b=bad}}",
        "{{Item|a=bad| a =repeated}}",
        "{{Item|1=one|positional}}",
        "{{Item| =empty}}",
        "{{Item|x=<ref name='weird'>x|a=1</ref>}}",
        "{{Other|a={{Item|x=y}}}}",
        "{{Item|{{name}}=x}}",
        "{{Item|x=1}}\n<!-- Unrelated editor note -->",
        "No template",
        "",
    ],
)
@pytest.mark.shared_native
def test_projection_and_parser_agree_even_for_ambiguous_values(
    native: Native | None, text: str, *, generated: bool
) -> None:
    read = article.ArticleTemplate.generated if generated else article.ArticleTemplate.read
    try:
        expected = read(text).fields
    except ValueError as exc:
        if native is not None:
            assert native.reject("article.fields", text, generated) == str(exc)
            return
        with pytest.raises(ValueError, match=re.escape(str(exc))):
            expect_result(article.comparison_fields(text, generated=generated))
    else:
        if native is not None:
            for _ in range(2):
                assert native("article.fields", text, generated) == expected
            return
        fields = article.comparison_fields(text, generated=generated)
        assert fields == expected
        fields.clear()
        assert article.comparison_fields(text, generated=generated) == expected


@pytest.mark.shared_native
def test_repeated_checks_do_not_build_a_second_editable_tree(
    native: Native | None,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from mwparserfromhell import parser

    if not parser.use_c:
        pytest.skip("Optional C tokenizer unavailable")
    text = "{{Item\n|name = Test\n|class_id = MapFragment\n|notes = [[one|two]]<br>ok\n}}"

    def unexpected(*_args: object) -> None:
        pytest.fail("No full AST required")

    monkeypatch.setattr(article.ArticleTemplate, "read", unexpected)
    assert article.comparison_fields(text)["notes"] == "[[one|two]]<br>ok"
    assert article.comparison_fields(text)["name"] == "Test"
    if native is not None:
        assert native("article.fields", text, False) == {
            "name": "Test",
            "class_id": "MapFragment",
            "notes": "[[one|two]]<br>ok",
        }
