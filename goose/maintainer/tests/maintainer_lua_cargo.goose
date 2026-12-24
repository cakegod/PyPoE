import gems from "../../gems";
import maintainer from "..";
import profiling from "../../profiling";
import source from "../../source";
import game from "../../game";
import storage from "../../storage";
import formats from "../../formats";
import testing from "../../../tools/vendor/goose-test/testing";
import std;

fn observed<T>(t: T&, f: profiling::Facts&, evidence: u8[:], title: u8[:], revision: i64) {
    let facts = split(trim(f.rows), '\n');
    let rows = split(trim(evidence), '\n');
    t.equal(rows.len, facts.len);
    for row, i in rows {
        if row.len == 0 { continue; }
        let fields = split(row, '\t');
        t.equal(fields.len, 7);
        t.equal(str(fields[0], "\t", fields[1], "\t", fields[2]), facts[i]);
        t.equal(fields[3], title); t.equal(fields[4], str(revision));
        let line, ok = parse_int(fields[5]);
        t.truth(ok && line > 0);
        t.truth(fields[6] == "direct" || fields[6] == "candidate" || fields[6] == "unresolved");
        t.equal(starts_with(fields[2], "="), fields[6] == "unresolved");
    }
}
fn test_lua_literal_dependencies(t: Test&) {
    let title = "Module:X";
    let text = "-- require('Module:Comment')\n--[==[mw.loadData('Module:Comment2')]==]\nlocal fake = \"require('Module:String')\"\nlocal long = [=[require('Module:Long')]=]\nrequire 'Module:My_helper'\nlocal a = mw.loadData('Module:A')\nlocal b = mw.loadJsonData([=[Module:Data]=])\nrequire('strict')\nrequire('Module:Dynamic' .. id)\nx.require('Module:Other')";
    var f = profiling::Facts {}; var e: u8[>..] = [];
    t.truth(maintainer::scan_code(f, e, title, 123, text, "Scribunto"));
    t.truth(find(f.rows, "Page:Module:X\trequires\tPage:Module:My helper\n") >= 0);
    t.truth(find(e, "Page:Module:A\tModule:X\t123\t6\tdirect\n") >= 0);
    t.truth(find(f.rows, "loads_json_data\tPage:Module:Data") >= 0);
    t.truth(find(f.rows, "requires_unresolved\t='Module:Dynamic' .. id") >= 0);
    for fake_name in ["Comment", "String", "Long", "Other", "Page:Module:Dynamic", "strict"] { t.truth(find(f.rows, fake_name) < 0); }
    observed(t, f, e, title, 123);
}
fn test_cargo_config_lineage(t: Test&) {
    let title = "Module:Skill";
    let text = "local m = require('Module:Cargo')\ntables.static = {table='skill', fields={a={field='id',type='String'}, b={field='name',type='String'}}}\nm.declare_factory{data=tables.static}\nm.query({tables.static.table}, {'id','name'})\nlocal row = {_table=tables.static.table, name='test'}\nm.store(row)\nmw.ext.cargo.query('skill=s,items', 's.id=Label, COUNT(items.id)=N', {where='s.name = \"items.not_a_field\"'})\nmw.ext.cargo.query({'skill', dynamic}, {'ambiguous','skill.id'})\nlocal a = 'mw.ext.cargo.query(\'fake\', \'id\')'";
    var f = profiling::Facts {}; var e: u8[>..] = [];
    t.truth(maintainer::scan_code(f, e, title, 42, text));
    for wanted in ["CargoTable:skill\tdeclared_by\tPage:Module:Skill", "CargoField:skill.id\tin_table\tCargoTable:skill",
        "CargoField:skill.name\tdeclared_by\tPage:Module:Skill", "Page:Module:Skill\tqueries\tCargoTable:skill",
        "Page:Module:Skill\treads_field\tCargoField:skill.name", "Page:Module:Skill\tstores\tCargoTable:skill",
        "Page:Module:Skill\twrites_field\tCargoField:skill.name", "Page:Module:Skill\treads_field\tCargoField:items.id",
        "cargo_tables_unresolved\t=dynamic", "cargo_fields_unresolved\t=ambiguous"] {
        t.truth(find(f.rows, wanted) >= 0, wanted);
    }
    t.truth(find(f.rows, "CargoField:skill.ambiguous") < 0);
    t.truth(find(f.rows, "CargoField:items.not_a_field") < 0);
    t.truth(find(f.rows, "CargoTable:fake") < 0);
    t.truth(find(e, "CargoTable:skill\tModule:Skill\t42\t4\tcandidate") >= 0);
    t.truth(find(e, "CargoTable:items\tModule:Skill\t42\t7\tdirect") >= 0);
    observed(t, f, e, title, 42);
}
fn test_dynamic_and_mutated_aliases(t: Test&) {
    let text = "local m = require('Module:Cargo')\ntables.static = {table='stale', fields={a={field='id'}}}\ntables.static.table = name\nm.query({tables.static.table}, {'id'})\ntables.a = {table='wrong'}\ntables.a = other\nm.query({tables.a.table}, {'id'})\nm = other\nm.query({'fake'},{'field'})";
    var f = profiling::Facts {}; var e: u8[>..] = [];
    t.truth(maintainer::scan_code(f, e, "Module:X", 9, text));
    // The local alias is reassigned anywhere in the snippet. An observation
    // of require is valid, but using it as a static Cargo binding is not.
    for name in ["CargoTable:", "CargoField:"] { t.truth(find(f.rows, name) < 0); }
    observed(t, f, e, "Module:X", 9);
}
fn test_cargo_wikitext(t: Test&) {
    let text = "<!-- {{#cargo_declare:_table=fake|bad=String}} -->\n<nowiki>{{#cargo_store:_table=alsofake|id=1}}</nowiki>\n{{#cargo_declare:_table=items|name=String|id=Integer}}\n{{#cargo_store:_table=items|name={{{name|}}}|id=1}}\n{{#cargo_query:tables=items=i,mods|fields=i.name=Label,mods.id|where=i.name='mods.fake' AND mods.type='Fire'}}\n{{#cargo_query:tables={{{table|items}}}|fields=id}}\n{{#cargo_attach:_table=items}}\n{{#invoke:Passive skill table|passive_skill_table|q_tables=passive_skill_stats|q_join=passive_skills._pageID=passive_skill_stats._pageID|q_where=passive_skills.is_in_game=true {{#if: {{{where|}}}|AND ({{{where}}})|}}}}";
    var f = profiling::Facts {}; var e: u8[>..] = [];
    t.truth(maintainer::scan_code(f, e, "Template:X", 81, text));
    for wanted in ["CargoTable:items\tdeclared_by\tPage:Template:X", "CargoField:items.name\tin_table\tCargoTable:items",
        "Page:Template:X\tstores\tCargoTable:items", "writes_field\tCargoField:items.name",
        "reads_field\tCargoField:items.name", "reads_field\tCargoField:mods.id", "reads_field\tCargoField:mods.type",
        "attaches\tCargoTable:items", "queries\tCargoTable:passive_skills", "queries\tCargoTable:passive_skill_stats",
        "reads_field\tCargoField:passive_skills._pageID", "reads_field\tCargoField:passive_skills.is_in_game",
        "cargo_condition_unresolved\t={{#if:", "cargo_fields_unresolved\t=id"] { t.truth(find(f.rows, wanted) >= 0, wanted); }
    for bad in ["CargoTable:fake", "CargoTable:alsofake", "CargoField:mods.fake"] { t.truth(find(f.rows, bad) < 0); }
    t.truth(find(e, "CargoTable:items\tTemplate:X\t81\t4\tdirect") >= 0);
    observed(t, f, e, "Template:X", 81);
}
fn test_code_css_js(t: Test&) {
    var f = profiling::Facts {}; var e: u8[>..] = [];
    let css = "/* .fake {} */\n.a > #head, :is(.b, [title='.bad']) { color:#fff; content:'.wrong'; }\n@media (min-width: 20px) { .nest { width: 1.5em } }";
    t.truth(maintainer::scan_code(f, e, "MediaWiki:Common.css", 24, css, "css"));
    for name in ["CSSClass:a", "CSSId:head", "CSSClass:b", "CSSClass:nest"] {
        t.truth(find(f.rows, str(name, "\tstyled_by\tPage:MediaWiki:Common.css")) >= 0, name);
    }
    for name in ["CSSClass:fake", "CSSClass:bad", "CSSId:fff", "CSSClass:wrong"] { t.truth(find(f.rows, name) < 0); }
    observed(t, f, e, "MediaWiki:Common.css", 24);
    f.rows.clear(); e.clear();
    let js = "// mw.loader.using('ext.gadget.fake');\nlet r = /mw.loader.using('fake.regex')/;\nlet s = \"mw.loader.using('fake.string')\";\nmw.loader.using(['ext.gadget.Tool','mediawiki.util']);\nmw.loader.load(base + suffix);\ndocument.querySelector('.a');\n$('#head');";
    t.truth(maintainer::scan_code(f, e, "MediaWiki:Common.js", 25, js, "javascript"));
    for name in ["ResourceLoader:ext.gadget.Tool", "ResourceLoader:mediawiki.util", "CSSClass:a", "CSSId:head"] { t.truth(find(f.rows, name) >= 0, name); }
    t.truth(find(f.rows, "loads_module_unresolved\t=base + suffix") >= 0);
    t.truth(find(f.rows, "fake") < 0);
    observed(t, f, e, "MediaWiki:Common.js", 25);
}
fn test_checked_in_skill(t: Test&) {
    let text = embed_file("../../../pypoe/wiki/poe2/site/Skill.lua");
    var f = profiling::Facts {}; var e: u8[>..] = [];
    t.truth(maintainer::scan_code(f, e, "Module:Skill", 17, text));
    for name in ["skill", "skill_levels", "skill_stats_per_level", "skill_quality", "skill_quality_stats"] {
        t.truth(find(f.rows, str("CargoTable:", name, "\tdeclared_by\tPage:Module:Skill")) >= 0, name);
    }
    t.truth(find(f.rows, "CargoField:skill_quality.stat_text\tdeclared_by") >= 0);
    t.truth(find(f.rows, "queries\tCargoTable:skill_stats_per_level") >= 0);
    observed(t, f, e, "Module:Skill", 17);
}
fn test_malformed_and_explicit_models(t: Test&) {
    var f = profiling::Facts {}; var e: u8[>..] = [];
    for model in ["Scribunto", "javascript", "css", "wikitext"] {
        for text in ["", "(", "--[[abc", "{{#cargo_query:}}", "{{#cargo_store:_table=", "mw.ext.cargo.query(\"x", "require('[foo')", "{{{#cargo_store:_table=fake}}}"] {
            t.truth(maintainer::scan_code(f, e, "Module:X", 1, text, model));
        }
    }
    t.truth(find(f.rows, "CargoTable:fake") < 0);
    f.rows.clear(); e.clear();
    t.truth(maintainer::scan_code(f, e, "Example.css", 3, "{{#cargo_attach:_table=ok}}", "wikitext"));
    t.truth(find(f.rows, "attaches\tCargoTable:ok") >= 0);
    t.truth(!maintainer::scan_code(f, e, "Bad\tTitle", 3, ""));
    t.truth(!maintainer::scan_code(f, e, "Bad", 0, ""));
}

fn test_shadowed_builtins_and_utf8_note(t: Test&) {
    var f = profiling::Facts {}; var e: u8[>..] = [];
    let fake = "local function require(n) return n end; require('Module:Fake')\nlocal mw={ext={cargo={query=function() end}}}; mw.ext.cargo.query('skill','id')";
    t.truth(maintainer::scan_code(f, e, "Module:X", 99, fake));
    t.truth(find(f.rows, "Page:Module:Fake\n") < 0);
    t.truth(find(f.rows, "CargoTable:skill") < 0);
    t.truth(find(f.rows, "requires_unresolved\t='Module:Fake'") >= 0);
    t.truth(find(f.rows, "cargo_binding_unresolved\t='skill'") >= 0);
    observed(t, f, e, "Module:X", 99);
    f.rows.clear(); e.clear();
    var text = str("require('Module:");
    text.push_n('a', 502); text.append("🌹' .. suffix)");
    t.truth(maintainer::scan_code(f, e, "Module:X", 100, text));
    let note = split(f.rows, '\t')[2];
    // 512 would land in the middle of the four-byte non-ASCII scalar.
    t.truth(note.len < 515);
    t.truth(find(note, "🌹") < 0);
    observed(t, f, e, "Module:X", 100);
}

fn test_nonbinding_and_parameter_aliases(t: Test&) {
    let source = "local m = require('Module:Cargo')\nfunction f(m) m.query('wrong','id') end\nlocal x = mw.ext.cargo.query\nx.query('fake', 'id')\nlocal z = enabled and require('Module:Cargo/sandbox') or require('Module:Other')\nz.query('not_proven','id')\nlocal ok = mw.loadJsonData('Data:Example.json')";
    var f = profiling::Facts {}; var e: u8[>..] = [];
    t.truth(maintainer::scan_code(f, e, "Module:X", 50, source));
    t.truth(find(f.rows, "CargoTable:") < 0);
    t.truth(find(f.rows, "loads_json_data\tPage:Data:Example.json") >= 0);
    observed(t, f, e, "Module:X", 50);
}

fn test_scoped_cargo_queries(t: Test&) {
    let source = "local c = require('Module:Cargo')\nfunction a()\n local fields = {'first.id'}\n local tables = {'first'}\n local q = {groupBy='first.name'}\n if test then q.where=dynamic() end\n c.query(tables, fields, q)\n c.query(tables, fields, q)\nend\nfunction b()\n local fields = {'second.id'}\n local tables = dynamic_tables()\n table.insert(tables,1,'second')\n c.query(tables, fields, {})\nend\nfunction c2()\n local fields = {'wrong.id'}\n mutate(fields)\n c.query('wrong', fields)\nend\nfunction c3()\n local fields = {'hidden.id'}\n if cond then local fields = {'inner.id'}\n c.query('inner', fields) end\n c.query('hidden', fields)\nend";
    var f = profiling::Facts {}; var e: u8[>..] = [];
    t.truth(maintainer::scan_code(f, e, "Module:X", 7, source));
    for wanted in ["queries\tCargoTable:first", "reads_field\tCargoField:first.id", "reads_field\tCargoField:first.name",
        "queries\tCargoTable:second", "reads_field\tCargoField:second.id", "reads_field\tCargoField:inner.id", "reads_field\tCargoField:hidden.id",
        "cargo_tables_unresolved\t=tables", "cargo_fields_unresolved\t=fields"] {
        t.truth(find(f.rows, wanted) >= 0, wanted);
    }
    t.truth(find(f.rows, "reads_field\tCargoField:wrong.id") < 0);
    observed(t, f, e, "Module:X", 7);
}
fn test_cargo_store_ownership(t: Test&) {
    let source = "local c = require('Module:Cargo')\nfunction a()\n local props = {_table='actual', id=3, ['display_name']='x', ignored=nil}\n c.store(props)\nend\nfunction b()\n local props = {_table='stale', id=3}\n props._table=new_table\n c.store(props)\nend\nfunction c2()\n local props = {_table='escaped', id=3}\n helper(props)\n c.store(props)\nend";
    var f = profiling::Facts {}; var e: u8[>..] = [];
    t.truth(maintainer::scan_code(f, e, "Module:X", 8, source));
    for wanted in ["CargoField:actual.id\tpopulated_by\tPage:Module:X", "CargoField:actual.display_name\tpopulated_by\tPage:Module:X"] {
        t.truth(find(f.rows, wanted) >= 0, wanted);
    }
    for bad in ["CargoField:actual.ignored", "CargoField:stale.id", "CargoField:escaped.id"] { t.truth(find(f.rows, bad) < 0, bad); }
    t.truth(find(f.rows, "CargoTable:stale") < 0);
    t.truth(find(f.rows, "CargoTable:escaped") < 0);
    observed(t, f, e, "Module:X", 8);
}
fn test_direct_lua_exports(t: Test&) {
    let source = "local p = {}\nfunction p.main(frame) return frame end\np.other = function(frame) return frame end\nfunction p.overwritten() end\np.overwritten = nil\np.dynamic = helper()\nlocal function private() end\nfunction p.nested() local q = {}; function q.fake() end end\nreturn p";
    var f = profiling::Facts {}; var e: u8[>..] = [];
    t.truth(maintainer::scan_code(f, e, "Module:X", 9, source));
    for key in ["main", "other", "nested"] { t.truth(find(f.rows, str("LuaFunction:Module:X#", key, "\tdeclared_by\tPage:Module:X")) >= 0, key); }
    for key in ["overwritten", "dynamic", "private", "fake"] { t.truth(find(f.rows, str("LuaFunction:Module:X#", key)) < 0, key); }
    observed(t, f, e, "Module:X", 9);
}

fn test_scope_abstains_on_nondominating_mutation(t: Test&) {
    let source = "local c = require('Module:Cargo')\nlocal defs = {}\ndefs.static={table='stale'}\ndefs=other\nfunction a()\n local fields={'id'}\n local tables={'safe'}\n if cond then table.insert(tables,1,'maybe') end\n c.query(tables,fields)\n c.query({defs.static.table},fields)\nend\nfunction b()\n local fields={'id'}\n local tables={'another'}\n table.insert(tables,computed_position,'unknown')\n c.query(tables,fields)\nend";
    var f = profiling::Facts {}; var e: u8[>..] = [];
    t.truth(maintainer::scan_code(f, e, "Module:X", 7, source));
    for name in ["stale", "maybe", "unknown"] { t.truth(find(f.rows, str("CargoTable:", name)) < 0, name); }
    observed(t, f, e, "Module:X", 7);
}

fn test_multilhs_and_block_alias_safety(t: Test&) {
    let source = "local p={}\nfunction p.foo() end\np.foo, other = nil,nil\nlocal c, x = {query=function()return {} end},nil\ndo local c=require('Module:Cargo') end\nc.query('ghost','id')\ndo local a=require('Module:Cargo') end\na.query('ghost2','id')\nrequire, unused = local_loader, nil\nrequire('Module:Fake')\nreturn p";
    var f = profiling::Facts {}; var e: u8[>..] = [];
    t.truth(maintainer::scan_code(f, e, "Module:X", 7, source));
    for false_edge in ["LuaFunction:Module:X#foo", "CargoTable:ghost", "Page:Module:Fake"] {
        t.truth(find(f.rows, false_edge) < 0, false_edge);
    }
    observed(t, f, e, "Module:X", 7);
    f.rows.clear(); e.clear();
    let rebound = "local tables={}\ntables.static={table='old'}\ntables={static={table='new'}}\nlocal c=require('Module:Cargo')\nc.store{_table=tables.static.table,id=1}";
    t.truth(maintainer::scan_code(f, e, "Module:X", 8, rebound));
    t.truth(find(f.rows, "CargoField:old.id") < 0);
    t.truth(find(f.rows, "CargoTable:old") < 0);
    observed(t, f, e, "Module:X", 8);
}

fn test_review_shortcircuit_and_fake_writers(t: Test&) {
    for source in ["local fields = {'id'}\nlocal skipped = false and table.insert(fields, 'ghost')\nmw.ext.cargo.query('skill', fields)",
        "table.insert, other = function() end, nil\nlocal fields = {'id'}\ntable.insert(fields, 'ghost')\nmw.ext.cargo.query('skill', fields)",
        "mw, other = {ext={cargo={query=function() end}}}, nil\nmw.ext.cargo.query('ghost','id')",
        "local fake={callParserFunction=function() return '' end}\nfake:callParserFunction('#cargo_store:', {_table='ghost',id=1})",
        "local c=require('Module:Cargo')\nc.store{_table='old',['_table']='new',id=42}",
        "local c=require('Module:Cargo')\nc.store{_table='skill',id=1,id=nil}"] {
        var f = profiling::Facts {}; var e: u8[>..] = [];
        t.truth(maintainer::scan_code(f, e, "Module:X", 7, source));
        for forbidden in ["CargoTable:ghost", "CargoField:skill.ghost", "CargoTable:old", "CargoTable:new", "populated_by"] {
            t.truth(find(f.rows, forbidden) < 0, forbidden);
        }
        observed(t, f, e, "Module:X", 7);
    }
    var f = profiling::Facts {}; var e: u8[>..] = [];
    let actual = "mw.getCurrentFrame():callParserFunction('#cargo_store:', {['_table']='real',id=3})";
    t.truth(maintainer::scan_code(f, e, "Module:X", 7, actual));
    t.truth(find(f.rows, "CargoField:real.id\tpopulated_by\tPage:Module:X") >= 0);
    observed(t, f, e, "Module:X", 7);
}
