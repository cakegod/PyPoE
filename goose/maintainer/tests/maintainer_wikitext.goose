import storage from "../../storage";
import formats from "../../formats";
import gems from "../../gems";
import json;
import dictionary;
import maintainer from "..";
import profiling from "../../profiling";
import source from "../../source";
import game from "../../game";
import testing from "../../../tools/vendor/goose-test/testing";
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
    t.equal(facts.rows[..], "Page:Template:Box\tparameter declaration\t=first\nTemplateParam:Template:Box#first\tdeclared_by\tPage:Template:Box\nPage:Template:Box\tparameter declaration\t=second\nTemplateParam:Template:Box#second\tdeclared_by\tPage:Template:Box\nPage:Template:Box\tparameter\t=first\nPage:Template:Box\tuses parameter\tTemplateParam:Template:Box#first\n");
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

fn test_real_ascendancy_call_contract(t: Test&) {
    let source = "<includeonly>{{#invoke:Passive skill table|passive_skill_table\n|q_tables=passive_skill_stats\n|q_join=passive_skills._pageID=passive_skill_stats._pageID\n|q_where=\n  passive_skills.is_in_game = true\n  AND passive_skills.ascendancy_class > \"\"\n  AND passive_skills.stat_text > \"\"\n  {{#if: {{{where|}}}|AND ({{{where}}})|}}\n|q_orderBy={{{q_orderBy|passive_skills.ascendancy_class, passive_skills.is_notable, passive_skills.name}}}\n|ascendancy=1\n|stat_text=1\n|large=1\n}}</includeonly><noinclude>\n{{Documentation}}\n</noinclude>";
    var f = profiling::Facts {}; var e = str("");
    let origin = "Template:Query ascendancy passive skills";
    t.truth(maintainer::scan_wikitext(f, e, origin, 50, source));
    let function = "LuaFunction:Module:Passive skill table#passive_skill_table";
    t.truth(find(f.rows, str("Page:", origin, "\tcalls function\t", function, "\n")) >= 0);
    t.truth(find(e, str("Page:", origin, "\tcalls function\t", function, "\t", origin, "\t50\t1\tcandidate\n")) >= 0);
    for key in ["q_tables", "q_join", "q_where", "q_orderBy", "ascendancy", "stat_text", "large"] {
        t.truth(find(f.rows, str("Page:", origin, "\tpasses function argument:", key, "\t", function, "\n")) >= 0);
    }
    t.truth(find(e, str("Page:", origin, "\tpasses function argument:q_tables\t", function, "\t", origin, "\t50\t2\tcandidate\n")) >= 0);
    t.truth(find(e, str("Page:", origin, "\tpasses function argument:q_orderBy\t", function, "\t", origin, "\t50\t9\tcandidate\n")) >= 0);
    t.truth(find(f.rows, str("Page:", origin, "\tuses parameter\tTemplateParam:", origin, "#where\n")) >= 0);
    t.truth(find(f.rows, str("Page:", origin, "\tuses parameter\tTemplateParam:", origin, "#q_orderBy\n")) >= 0);
    t.truth(find(f.rows, "TemplateParam:Template:Query ascendancy passive skills#q_tables") < 0);
    t.truth(find(f.rows, "\tdeclared_by\t") < 0);
    t.equal(split(f.rows, '\n').len, split(e, '\n').len);
}

fn test_named_arguments_shadow_and_conditional(t: Test&) {
    let source = "{{Box\n|Name=A\n|name=B\n|x={{C|nested=[[P|label]]}}\n|Name=C\n|1=explicit\n|implicit\n|{{Key}}=dynamic\n|notes=<span>x|fake=spoof</span>\n}}\n{{#if:yes|{{Box|branch=value}}}}\n{{#invoke:Code|a_function|v=1|v=2}}\n{{#invoke:Code|{{Computed}}|v=3}}";
    var f = profiling::Facts {}; var e = str("");
    t.truth(maintainer::scan_wikitext(f, e, "Caller", 51, source));
    let template = "TemplateParam:Template:Box#";
    for key in ["Name", "name", "x", "1", "notes"] {
        t.truth(find(f.rows, str("Page:Caller\tpasses parameter\t", template, key, "\n")) >= 0);
    }
    t.truth(find(e, str("Page:Caller\tpasses parameter\t", template, "Name\tCaller\t51\t2\tcandidate\n")) >= 0);
    t.truth(find(e, str("Page:Caller\tpasses parameter\t", template, "Name\tCaller\t51\t5\tcandidate\n")) >= 0);
    t.truth(find(e, str("Page:Caller\tpasses parameter\t", template, "1\tCaller\t51\t6\tcandidate\n")) >= 0);
    t.truth(find(e, str("Page:Caller\tpasses parameter\t", template, "name\tCaller\t51\t3\tcandidate\n")) >= 0);
    t.truth(find(e, str("Page:Caller\tpasses parameter\t", template, "branch\tCaller\t51\t11\tcandidate\n")) >= 0);
    t.truth(find(e, "Page:Caller\tpasses parameter\tTemplateParam:Template:C#nested\tCaller\t51\t4\tcandidate\n") >= 0);
    t.truth(find(f.rows, "TemplateParam:Template:Box#fake") < 0);
    t.truth(find(f.rows, "\tunresolved\t=call argument key:") >= 0);
    t.truth(find(e, "Page:Caller\tcalls function\tLuaFunction:Module:Code#a_function\tCaller\t51\t12\tdirect\n") >= 0);
    t.truth(find(e, "Page:Caller\tpasses function argument:v\tLuaFunction:Module:Code#a_function\tCaller\t51\t12\tcandidate\n") >= 0);
    t.truth(find(f.rows, "LuaFunction:Module:Code#{{Computed}}") < 0);
    t.truth(find(f.rows, "\tunresolved\t=invoke function:") >= 0);
    // A genuinely unique, static named key remains direct.
    f.rows.clear(); e.clear();
    t.truth(maintainer::scan_wikitext(f, e, "Caller", 52, "{{Box|case_sensitive=1|Case_sensitive=2}}"));
    t.truth(find(e, "\tpasses parameter\tTemplateParam:Template:Box#case_sensitive\tCaller\t52\t1\tdirect\n") >= 0);
    t.truth(find(e, "\tpasses parameter\tTemplateParam:Template:Box#Case_sensitive\tCaller\t52\t1\tdirect\n") >= 0);
}

fn test_template_parameter_alias_contract(t: Test&) {
    var f = profiling::Facts {}; var e = str("");
    let source = "<templatedata>{\"params\":{\"display name\":{\"aliases\":[\"name\",\"Name\"]},\"amount\":{}}}</templatedata>\n{{{display name|}}}";
    t.truth(maintainer::scan_wikitext(f, e, "Template:Card", 99, source));
    t.truth(find(e, "TemplateParam:Template:Card#display name\tdeclared_by\tPage:Template:Card\tTemplate:Card\t99\t1\tdirect\n") >= 0);
    t.truth(find(e, "TemplateParam:Template:Card#name\taliases\tTemplateParam:Template:Card#display name\tTemplate:Card\t99\t1\tdirect\n") >= 0);
    t.truth(find(e, "TemplateParam:Template:Card#Name\taliases\tTemplateParam:Template:Card#display name\tTemplate:Card\t99\t1\tdirect\n") >= 0);
    t.truth(find(e, "Page:Template:Card\tuses parameter\tTemplateParam:Template:Card#display name\tTemplate:Card\t99\t2\tcandidate\n") >= 0);
    f.rows.clear(); e.clear();
    t.truth(maintainer::scan_wikitext(f, e, "Template:Card", 100, "<templatedata>{\"params\":{\"a\":{\"aliases\":[\"b\",\"x\"]},\"b\":{\"aliases\":[\"x\"]}}}</templatedata>"));
    t.truth(find(f.rows, "TemplateParam:Template:Card#a\tdeclared_by\tPage:Template:Card") >= 0);
    t.truth(find(f.rows, "\taliases\t") < 0);
    t.truth(find(f.rows, "\tunresolved\t=templatedata aliases:") >= 0);
}

fn test_call_contract_large_and_bounded(t: Test&) {
    var f = profiling::Facts {}; var e = str("");
    let large = "{{Big|a=1|b=2|c=3|d=4|e=5|f=6|g=7|h=8|i=9|j=10|a=11}}";
    t.truth(maintainer::scan_wikitext(f, e, "Caller", 77, large));
    t.truth(find(e, "\tpasses parameter\tTemplateParam:Template:Big#a\tCaller\t77\t1\tcandidate\n") >= 0);
    t.truth(find(e, "\tpasses parameter\tTemplateParam:Template:Big#j\tCaller\t77\t1\tdirect\n") >= 0);
    f.rows.clear(); e.clear();
    var nested = str("");
    for n in 600 { nested.append("{{T|x="); }
    nested.append("value");
    for n in 600 { nested.append("}}"); }
    t.truth(maintainer::scan_wikitext(f, e, "Caller", 78, nested));
    // Preserve all lexical page-level occurrences, and make the partial
    // call contract explicit rather than rescanning quadratic nested input.
    var page_links = 0; var warnings = 0;
    for row in split(f.rows, '\n') {
        if row == "Page:Caller\ttranscludes\tPage:Template:T" { page_links++; }
        if row == "Page:Caller\tunresolved\t=call arguments: scan budget exceeded" { warnings++; }
    }
    t.equal(page_links, 600); t.equal(warnings, 1);
    t.equal(split(f.rows, '\n').len, split(e, '\n').len);
}

fn test_call_contract_malformed_inclusion_scope(t: Test&) {
    var f = profiling::Facts {}; var e = str("");
    t.truth(maintainer::scan_wikitext(f, e, "Caller", 79, "<noinclude>\n{{T|x=1}}\n</includeonly>{{T|x=2}}"));
    t.truth(find(e, "\tpasses parameter\tTemplateParam:Template:T#x\tCaller\t79\t2\tcandidate\n") >= 0);
    t.truth(find(e, "\tpasses parameter\tTemplateParam:Template:T#x\tCaller\t79\t3\tdirect\n") < 0);
    t.truth(find(e, "\tunresolved\t=incomplete lexical construct\tCaller\t79\t3\tunresolved\n") >= 0);
}
