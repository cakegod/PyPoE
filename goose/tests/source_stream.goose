import game from "../game";
import profiling from "../profiling";
import testing from "../../tools/vendor/goose-test/testing";
import std;

fn test_validated_record_stream(t: Test&) {
    let source = "{{Mod\n|id=First\n|name=Strong\n|stat_text=before\nafter\n|granted_skill=Alpha, Beta\n}}\n\n{{Mod\n|id=Second\n|stat1_id=damage\n|stat1_value=3\n}}\n";
    var result = str(""); var facts = profiling::Facts {};
    let ok = profiling::each_record(source, "mod") { id, page, fields =>
        format(result, id, ":");
        for key in fields.names { let value = fields.values.get(key); guard value else { abort(key); } format(result, key, "=", value, ";"); }
        result.push('\n');
        facts.attributes("Modifier", id, fields);
        true
    };
    t.truth(ok);
    t.equal(result[..], "First:id=First;name=Strong;stat_text=before\nafter;granted_skill=Alpha, Beta;\nSecond:id=Second;stat1_id=damage;stat1_value=3;\n");
    t.equal(facts.rows[..], "Modifier:First\tname\t=Strong\nModifier:First\tstat_text\t=before after\nModifier:First\tgrants\tSkill:Alpha\nModifier:First\tgrants\tSkill:Beta\nModifier:Second\tstat1\tStat:damage\nModifier:Second\tstat1_value\t=3\n");
    for invalid in ["", "{{Mod\n|id=First\n|id=Second\n}}", "{{Mod\n|id=First\n}}\n\n{{Mod\n|id=First\n}}", "{{Mod\n|id=First\n|name=Missing close", "{{Mod\n|name=Missing id\n}}", "{{Mod\n|id=First\n|x\n}}"] {
        let valid = profiling::each_record(invalid, "mod") { id, page, values => true };
        t.is_false(valid);
    }
    let invalid_item = profiling::each_record("{{Item\n|metadata_id=Metadata/items/Foo\n}}", "item") { id, page, values => true };
    t.is_false(invalid_item);
}

fn test_streamed_skill_sources(t: Test&) {
    let mods = "{{Mod\n|id=One\n|granted_skill=A, B, A\n}}\n\n{{Mod\n|id=Two\n|granted_skill=B\n}}\n\n{{Mod\n|id=Ignored\n| granted_skill=Unmarked\n}}";
    let items = "{{Item\n|metadata_id=Metadata/Items/X\n|name=First\n|implicit1=One\n|implicit2=Two\n}}\n\n{{Item\n|metadata_id=Metadata/Items/Y\n|name=Second\n| implicit1=One\n}}";
    var graph = profiling::SkillSources {};
    t.truth(graph.read_sources(mods, items));
    t.equal(graph.source_kind("A"), "item implicit"); t.equal(graph.source_kind("B"), "item implicit");
    t.equal(graph.source_kind("Unmarked"), "unresolved");
    t.equal(graph.edges[..], "skill\tkind\tsource\tvia\nA\tmodifier\tOne\t\nB\tmodifier\tOne\t\nA\tmodifier\tOne\t\nB\tmodifier\tTwo\t\nA\titem\tMetadata/Items/X\tOne\nB\titem\tMetadata/Items/X\tOne\nA\titem\tMetadata/Items/X\tOne\nB\titem\tMetadata/Items/X\tTwo\n");
    t.equal(graph.table[..], "{| class=\"wikitable sortable\"\n! Base item !! Granted skill\n|-\n| [[First]] || {{sl|id=A}}\n|-\n| [[First]] || {{sl|id=B}}\n|-\n| [[First]] || {{sl|id=A}}\n|-\n| [[First]] || {{sl|id=B}}\n|}\n");
    var bad = profiling::SkillSources {};
    t.is_false(bad.read_sources(mods, "{{Item\n|metadata_id=Metadata/Items/X\n|description=mentions |implicit\n}}"));
}
