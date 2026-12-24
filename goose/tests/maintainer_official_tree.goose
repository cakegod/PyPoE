import maintainer from "../maintainer";
import source from "../source";
import game from "../game";
import profiling from "../profiling";
import formats from "../formats";
import storage from "../storage";
import gems from "../gems";
import std;
import testing from "../../tools/vendor/goose-test/testing";

const revision="1a72b08b75823aae3110523a81f164a99511e7e7";
fn tree(fields:u8[:]="",overrides:u8[:]="{}",classes:u8[:]="[{\"ascendancies\":[]}]")->u8[>..]{
    return str("{\"tree\":\"Default\",\"classes\":",classes,",\"nodes\":{\"root\":{\"out\":[\"1\"],\"in\":[]},\"1\":{\"skill\":1,\"in\":[],\"out\":[\"2\",\"2\"]",fields,"}},\"skillOverrides\":",overrides,"}");
}
fn test_tree_exact(t:Test&) {
    let prop="{\"type\":5,\"name\":\"Attack Damage\",\"values\":[[\"25%\",0],[null,-1],[\"\",null]],\"displayMode\":0}";
    let grant=str("{\"name\":\"\",\"typeLine\":\"Display\",\"secDescrText\":\"A [Skill]\\nline\",\"properties\":[",prop,"],\"gemTabs\":[{\"name\":null,\"pages\":[{\"skillName\":\"Child\",\"description\":\"<underline>{text}\",\"stats\":[\"First\\nsecond\",\"Same\",\"Same\"]},{\"stats\":[],\"properties\":[]}]}]}");
    let raw=tree(str(",\"stats\":[\"[Charm|Charms]\\ntext\",\"Same\",\"Same\"],\"unlockConstraint\":{\"nodes\":[2,1,99,2],\"ascendancy\":\"A\"},\"grantedSkill\":",grant,",\"variantEffects\":[{\"effect\":2,\"stats\":[\"Variant\"],\"grantedSkill\":",grant,"}]"),str("{\"2\":{\"skill\":2,\"stats\":[],\"grantedSkill\":",grant,"}}"),"[{\"ascendancies\":[{\"id\":\"A\",\"overridePairs\":{\"1\":2}}]}]");
    let digest=source::sha256_hex(raw);let c=maintainer::OfficialTreeCapture{revision,digest};var calls=0;
    t.truth(maintainer::with_official_tree(c,raw) {sources,rows=>
        calls++;
        t.truth(find(sources,digest)>=0);
        for piece in [
            "nodes/root/out/0\tTreeNode:root\tout\tTreeNode:1",
            "nodes/1/out/0\tTreeNode:1\tout\t=2\twrong_reference_map\tunresolved",
            "nodes/1/out/1\tTreeNode:1\tout\t=2\twrong_reference_map\tunresolved",
            "nodes/1/unlockConstraint/nodes/0\tTreeNode:1\tunlockConstraint.nodes\tTreeSkillOverride:2",
            "nodes/1/unlockConstraint/nodes/2\tTreeNode:1\tunlockConstraint.nodes\t=99\tunresolved_numeric_id",
            "nodes/1/unlockConstraint/ascendancy\tTreeNode:1\tunlockConstraint.ascendancy\tTreeAscendancy:A",
            "nodes/1/stats/0\tTreeNode:1\tstats\t=\"[Charm|Charms]\\ntext\"",
            "nodes/1/stats/2\tTreeNode:1\tstats\t=\"Same\"",
            "skillOverrides/2/stats\tTreeSkillOverride:2\tstats\t=[]\tempty_array",
            "nodes/1/variantEffects/0/stats/0\tTreeNode:1\tvariantEffects.stats\t=\"Variant\"",
            "classes/0/ascendancies/0/overridePairs/1\tTreeAscendancy:A\toverridePairs.source\tTreeNode:1",
            "nodes/1/grantedSkill/gemTabs/0/pages/0/stats/2\tTreeNode:1\tgrantedSkill.gemTabs.pages.stats\t=\"Same\"",
            "nodes/1/grantedSkill/gemTabs/0/pages/1/properties\tTreeNode:1\tgrantedSkill.gemTabs.pages.properties\t=[]",
            "nodes/1/grantedSkill/gemTabs/0/name\tTreeNode:1\tgrantedSkill.gemTabs.name\t=null\tnull_text\tunresolved",
            "nodes/1/variantEffects/0/grantedSkill/gemTabs/0/pages/0/description\tTreeNode:1\tvariantEffects.grantedSkill.gemTabs.pages.description\t=\"<underline>{text}\"",
        ] {t.truth(find(rows,piece)>=0);}
        for path,i in ["nodes/1/grantedSkill","nodes/1/variantEffects/0/grantedSkill","skillOverrides/2/grantedSkill"] {
            let entity=if i==2 {"TreeSkillOverride:2"}else{"TreeNode:1"};let rel=if i==1 {"variantEffects.grantedSkill"}else{"grantedSkill"};
            t.truth(find(rows,str(path,"/properties/0\t",entity,"\t",rel,".properties\t=",prop,"\tjson_display_property\traw"))>=0);
        }
        t.truth(find(rows,"\tprerequisite\t")<0);t.truth(find(rows,"\tgrants skill\t")<0);
    });
    t.equal(calls,1);
    let wrong=maintainer::OfficialTreeCapture{revision,"0000000000000000000000000000000000000000000000000000000000000000"};
    t.is_false(maintainer::with_official_tree(wrong,raw){s,r=>calls++;});t.equal(calls,1);
}
fn test_tree_reject(t:Test&) {
    var calls=0;
    fn reject(raw:u8[:]) {
        let digest=source::sha256_hex(raw);let c=maintainer::OfficialTreeCapture{revision,digest};
        t.is_false(maintainer::with_official_tree(c,raw){s,r=>calls++;});
    }
    reject("not json");reject(str(tree(),"{}"));
    for field in [",\"stats\":null",",\"stats\":[1]",",\"stats\":[null]",",\"sta\\u0074s\":[],\"stats\":[]",",\"isFree\":1",
        ",\"unlockConstraint\":{\"nodes\":[\"1\"]}",",\"variantEffects\":[{\"effect\":\"1\"}]",",\"grantedSkill\":null",
        ",\"grantedSkill\":{\"gemTabs\":[{\"pages\":[{\"stats\":[1]}]}]}",
        ",\"grantedSkill\":{\"properties\":[{\"name\":\"a\",\"na\\u006de\":\"b\"}]}",
        ",\"grantedSkill\":{\"properties\":[{\"values\":[[\"1\",1e0]]}]}",
        ",\"grantedSkill\":{\"properties\":[{\"values\":[[]]}]}",
        ",\"grantedSkill\":{\"properties\":[{\"values\":[[\"1\",true]]}]}",
        ",\"grantedSkill\":{\"properties\":[{\"values\":[[\"1\",0,2]]}]}",
        ",\"grantedSkill\":{\"properties\":[{\"unknown\":1}]}" ] {reject(tree(field));}
    reject(tree("","{\"2\":{\"skill\":2},\"2\":{\"skill\":2}}"));
    reject(tree("","{\"02\":{\"skill\":2}}"));
    reject(tree("","{\"2\":{\"skill\":3}}"));
    reject(tree("","{}","[{\"ascendancies\":[{\"id\":\"A\"},{\"id\":\"A\"}]}]"));
    t.equal(calls,0);
}
