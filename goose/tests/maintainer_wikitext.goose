import json;
import dictionary;
import maintainer from "../maintainer";
import profiling from "../profiling";
import source from "../source";
import game from "../game";
import testing from "../../tools/vendor/goose-test/testing";
import std;

fn test_wiki_lexical_spans(t: Test&) {
    let text = "{{Item\n|id=abc\n|name=[[A|b]]\n|stat={{C|foo=bar}}\n|description=<nowiki>{{X}} | =</nowiki>}}";
    var names = str("");
    var args = str("");
    var parsed = false;
    t.truth(maintainer::each_construct(text) { span =>
        if span.kind == maintainer::WikiKind.Template {
            format(names, trim(text[span.head_start..span.head_end]), ";");
            if span.top {
                parsed = maintainer::each_argument(text, span) { arg =>
                    format(args, trim(text[arg.key_start..arg.key_end]), "=", trim(text[arg.value_start..arg.value_end]), ";");
                };
            }
        }
    });
    t.truth(parsed);
    t.equal(names[..], "C;Item;");
    t.equal(args[..], "id=abc;name=[[A|b]];stat={{C|foo=bar}};description=<nowiki>{{X}} | =</nowiki>;");
}

fn test_wiki_dependencies(t: Test&) {
    let source = "<!-- {{Fake}} [[Fake]] -->\n{{item_name|x={{Nested}}}} [[item_name#stats|label]]\n{{#invoke:skill_link|main}} [[Image:foo_bar.png]]\n<NoWiki title='a>b'>{{Bogus}}[[Bogus]]</NOWIKI>\n{{PAGENAME}} {{#if:1|{{Other}}}} {{:main_page}}\n{{{{{name}}}|x}} {{subst:Later}} [[w:Other]]\n";
    var facts = profiling::Facts {}; var evidence = str("");
    t.truth(maintainer::scan_wikitext(facts, evidence, "template:source_test", 123, source));
    t.truth(find(facts.rows, "Page:Template:Source test\ttranscludes\tPage:Template:Nested\n") >= 0);
    t.truth(find(facts.rows, "Page:Template:Source test\ttranscludes\tPage:Template:Item name\n") >= 0);
    t.truth(find(facts.rows, "\tlinks\tPage:Item name\n") >= 0);
    t.truth(find(facts.rows, "\tinvokes\tPage:Module:Skill link\n") >= 0);
    t.truth(find(facts.rows, "\tlinks\tPage:File:Foo bar.png\n") >= 0);
    t.truth(find(facts.rows, "\ttranscludes\tPage:Main page\n") >= 0);
    t.truth(find(facts.rows, "\tparameter\t=name\n") >= 0);
    t.truth(find(facts.rows, "Page:Template:PAGENAME") < 0);
    t.truth(find(facts.rows, "Page:Template:Fake") < 0);
    t.truth(find(facts.rows, "Page:Template:Bogus") < 0);
    t.truth(find(facts.rows, "Page:Template:Later") < 0);
    t.truth(find(facts.rows, "Page:w:Other") < 0);
    t.truth(find(evidence, "Page:Template:Source test\tinvokes\tPage:Module:Skill link\tTemplate:Source test\t123\t3\tdirect\n") >= 0);
    let rows = split(facts.rows, '\n'); let proofs = split(evidence, '\n');
    t.equal(rows.len, proofs.len);
    for row, i in rows {
        if row.len == 0 { continue; }
        t.truth(starts_with(proofs[i], str(row, "\tTemplate:Source test\t123\t")));
        t.equal(split(proofs[i], '\t').len, 7);
    }
}

fn test_wiki_redirect_and_malformed(t: Test&) {
    var facts = profiling::Facts {}; var evidence = str("");
    t.truth(maintainer::scan_wikitext(facts, evidence, "Old", 7, "<!-- redirect marker -->\n#redirect: [[new_page#Anchor]]\n"));
    t.equal(facts.rows[..], "Page:Old\tredirects\tPage:New page\n");
    t.equal(evidence[..], "Page:Old\tredirects\tPage:New page\tOld\t7\t2\tdirect\n");
    facts.rows.clear(); evidence.clear();
    t.truth(maintainer::scan_wikitext(facts, evidence, "Broken", 8, "{{Good}}\n{{Unclosed\n<!-- {{Bad}}"));
    t.truth(find(facts.rows, "\ttranscludes\tPage:Template:Good\n") >= 0);
    t.truth(find(facts.rows, "Page:Template:Unclosed") < 0);
    t.truth(find(facts.rows, "Page:Template:Bad") < 0);
    t.truth(find(evidence, "\tBroken\t8\t2\tunresolved\n") >= 0);
    let initial = facts.rows.len;
    t.is_false(maintainer::scan_wikitext(facts, evidence, "Invalid\ttitle", 9, "{{Item}}"));
    t.is_false(maintainer::scan_wikitext(facts, evidence, "Invalid revision", 0, "{{Item}}"));
    t.equal(facts.rows.len, initial);
    facts.rows.clear(); evidence.clear();
    t.truth(maintainer::scan_wikitext(facts, evidence, "Malformed", 8, "Intro\n<!-- incomplete comment"));
    t.equal(evidence[..], "Page:Malformed\tunresolved\t=incomplete lexical construct\tMalformed\t8\t2\tunresolved\n");
    facts.rows.clear(); evidence.clear();
    t.truth(maintainer::scan_wikitext(facts, evidence, "Empty", 9, ""));
    t.equal(facts.rows.len, 0); t.equal(evidence.len, 0);
}

fn test_wiki_identity_scope(t: Test&) {
    let text = "<div>{{Item|a=wrapped}}</div><ref>{{Item|x=ref}}</ref>{{Item|url=[https://x/?a=b label]|v=<ref>a=b|c</ref>}}";
    var top = 0;
    var args = str("");
    var parsed = false;
    t.truth(maintainer::each_construct(text, true) { span =>
        if span.kind == maintainer::WikiKind.Template && span.top {
            top++;
            parsed = maintainer::each_argument(text, span) { arg =>
                format(args, text[arg.key_start..arg.key_end], "=", text[arg.value_start..arg.value_end], ";");
            };
        }
    });
    t.truth(parsed);
    t.equal(top, 1);
    t.equal(args[..], "url=[https://x/?a=b label];v=<ref>a=b|c</ref>;");
}

fn test_wiki_template_declarations(t: Test&) {
    let source = "<templatedata>{\"params\":{\"first\":{},\"second\":{\"label\":\"{{Ignored}}\"}}}</templatedata>\n{{{first|0}}}";
    var facts = profiling::Facts {}; var evidence = str("");
    t.truth(maintainer::scan_wikitext(facts, evidence, "Template:Box", 44, source));
    t.equal(facts.rows[..], "Page:Template:Box\tparameter declaration\t=first\nPage:Template:Box\tparameter declaration\t=second\nPage:Template:Box\tparameter\t=first\n");
    t.truth(find(evidence, "\tparameter declaration\t=first\tTemplate:Box\t44\t1\tdirect\n") >= 0);
    t.truth(find(evidence, "\tparameter\t=first\tTemplate:Box\t44\t2\tcandidate\n") >= 0);
    facts.rows.clear(); evidence.clear();
    t.truth(maintainer::scan_wikitext(facts, evidence, "Template:Box", 45, "<TemplateData>{\"params\":{\"x\":{},\"x\":{}}}</TemplateData>"));
    t.truth(find(facts.rows, "\tparameter declaration\t") < 0);
    t.truth(find(facts.rows, "\tunresolved\t=") >= 0);
}

fn test_wiki_titles_and_fragments(t: Test&) {
    t.equal(maintainer::wiki_title("  _image_talk:_foo__bar  "), "File talk:Foo bar");
    t.equal(maintainer::wiki_title("project:local"), "Project:local");
    var facts = profiling::Facts {}; var evidence = str("");
    t.truth(maintainer::scan_wikitext(facts, evidence, "A", 6, "{{I<!-- ignored -->tem}} [[foo_bar#{{Header}}]] [[/Child]] {{../Other}} [[#Local]] {{Int}}"));
    t.truth(find(facts.rows, "\ttranscludes\tPage:Template:Item\n") >= 0);
    t.truth(find(facts.rows, "\tlinks\tPage:Foo bar\n") >= 0);
    t.truth(find(facts.rows, "\ttranscludes\tPage:Template:Int\n") >= 0);
    t.truth(find(facts.rows, "Page:/Child") < 0);
    t.truth(find(facts.rows, "Page:Template:../Other") < 0);
    facts.rows.clear(); evidence.clear();
    t.truth(maintainer::scan_wikitext(facts, evidence, "A", 6, "#REDIRECT <!--x--> [[foo]]"));
    t.equal(facts.rows[..], "Page:A\tredirects\tPage:Foo\n");
}

fn test_wiki_nested_html_argument_separators(t: Test&) {
    let source = "{{Item|class_id=Ring|notes=<span>x|metadata_id=Metadata/Items/Fake|tail=x</span>}}";
    var fields = str("");
    var arguments = false;
    t.truth(maintainer::each_construct(source, true) { span =>
        if span.kind == maintainer::WikiKind.Template && span.top {
            arguments = maintainer::each_argument(source, span) { arg =>
                format(fields, source[arg.key_start..arg.key_end], "=", source[arg.value_start..arg.value_end], ";");
            };
        }
    });
    t.truth(arguments);
    t.equal(fields[..], "class_id=Ring;notes=<span>x|metadata_id=Metadata/Items/Fake|tail=x</span>;");
    let wrapped = "<noinclude>{{Item}}</noinclude>\n== {{Item}} ==\n* {{Item}}\n{| class=\"wikitable\"\n| {{Item}}\n|}\n<custom-tag>{{Item}}</custom-tag>\n{{Item}}";
    var top = 0;
    var nested = 0;
    t.truth(maintainer::each_construct(wrapped, true) { span =>
        if span.kind == maintainer::WikiKind.Template {
            if span.top { top++; } else { nested++; }
        }
    });
    t.equal(top, 1); t.equal(nested, 5);
    t.is_false(maintainer::each_construct("<span>{{Item}}</div>", true) { span => });
}

fn test_wiki_custom_namespaces_and_documentation(t: Test&) {
    var f = profiling::Facts {}; var e = str("");
    t.equal(maintainer::wiki_title("passive_skill:foo_bar"), "Passive Skill:Foo bar");
    t.equal(maintainer::wiki_title("path_of_exile_2_wiki:notice"), "Path of Exile 2 Wiki:Notice");
    t.truth(maintainer::scan_wikitext(f, e, "Template:Example", 11, "{{modifier:damage}} <noinclude>{{Documentation}}</noinclude> [[area:riverbank]] [[w:Other]]"));
    t.truth(find(f.rows, "\ttranscludes\tPage:Modifier:Damage\n") >= 0);
    t.truth(find(f.rows, "\tlinks\tPage:Area:Riverbank\n") >= 0);
    t.truth(find(e, "\ttranscludes\tPage:Template:Documentation\tTemplate:Example\t11\t1\tcandidate\n") >= 0);
    t.truth(find(f.rows, "\tlinks\tPage:w:Other\n") < 0);
}
