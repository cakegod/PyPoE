import maintainer from "../maintainer";
import game from "../game";
import storage from "../storage";
import source from "../source";
import profiling from "../profiling";
import std;
import testing from "../../tools/vendor/goose-test/testing";

const game_data = "Skill:FireballPlayer\tname\t=Fireball\nSkill:FireballPlayer\tprimary\tStatSet:Fireball\nStatSet:Fireball\tstat\tStat:damage_fire\nStatSet:Fireball\tvalue\t=30\n";
const wiki_data = "Page:Fireball\tgame identity\tSkill:FireballPlayer\nPage:Fireball\ttranscludes\tTemplate:Item\nPage:Fireball\tgame identity unresolved\t=Historical\nTemplate:Item\ttranscluded from\tPage:Fireball\nPage:Fireball\trevision\t=42\nPage:Template:Item\trevision\t=13\n";
const proof = "Page:Fireball\tgame identity\tSkill:FireballPlayer\tFireball\t42\t5\tdirect\nPage:Fireball\ttranscludes\tTemplate:Item\tFireball\t42\t1\tdirect\nPage:Fireball\tgame identity unresolved\t=Historical\tFireball\t42\t2\tunresolved\nTemplate:Item\ttranscluded from\tPage:Fireball\tTemplate:Item\t13\t4\tcandidate\nPage:Fireball\trevision\t=42\tFireball\t42\t0\tdirect\nPage:Template:Item\trevision\t=13\tTemplate:Item\t13\t0\tdirect\n";

fn test_exact_retrieval_graph_and_provenance(t: Test&) {
    var out = str("");
    t.truth(maintainer::retrieve(game_data, wiki_data, proof, "Skill:FireballPlayer", 20, out));
    t.truth(find(out,"Skill:FireballPlayer\texact_id\t1\tSkill:FireballPlayer\tname\t=Fireball\tgame\t\t\t\tgame_fact\t") >= 0);
    t.truth(find(out,"Skill:FireballPlayer\texact_id\t1\tPage:Fireball\tgame identity\tSkill:FireballPlayer\twiki\tFireball\t42\t5\tdirect\tdirect\tverified\t") >= 0);
    t.truth(find(out,"StatSet:Fireball\tstat\tStat:damage_fire\tgame\t\t\t\tgame_fact\t") >= 0);
    t.truth(find(out,"Template:Item\ttranscluded from\tPage:Fireball\twiki\tTemplate:Item\t13\t4\tcandidate\tcandidate\tverified\t") >= 0);
    t.truth(find(out,"Page:Fireball\tgame identity unresolved\t=Historical\twiki\tFireball\t42\t2\tunresolved\t") >= 0);
    let lines = split(out,'\n');
    for line, i in lines {
        if i == 0 || line.len == 0 { continue; }
        let fields = split(line,'\t'); t.equal(fields.len,16);
        let rank, valid = parse_int(fields[0]); t.truth(valid); t.equal(rank,i);
        let distance, ok = parse_int(fields[1]); t.truth(ok && distance >= 0 && distance <= 2);
    }
    var again = str("");
    t.truth(maintainer::retrieve(game_data,wiki_data,proof,"Skill:FireballPlayer",20,again));
    t.equal(out[..],again[..]);
}
fn test_lexical_and_ambiguity(t: Test&) {
    let game = str(game_data,"Gem:AltFireball\tname\t=Fireball\n");
    var out = str("");
    t.truth(maintainer::retrieve(game,wiki_data,proof,"How do I find Fireball?",10,out));
    // Page, Skill, Gem and StatSet all have that exact display label.
    t.truth(find(out,"\tGem:AltFireball\texact_label\t4\t") >= 0);
    t.truth(find(out,"\tPage:Fireball\texact_label\t4\t") >= 0);
    out.clear();
    t.truth(maintainer::retrieve(game,wiki_data,proof,"Skill:Missing",10,out));
    t.equal(out[..],maintainer::retrieval_header);
    out.clear();
    t.truth(maintainer::retrieve(game,wiki_data,proof,"fireball player",10,out));
    t.truth(find(out,"Skill:FireballPlayer\tlexical\t1\t") >= 0);
}
fn test_budget_cycles_and_large_hub(t: Test&) {
    var game = str("Skill:Hub\tname\t=Hub\nSkill:Hub\tself\tSkill:Hub\n");
    for i in 4096 { format(game,"Skill:Other",i,"\tuses\tSkill:Hub\nSkill:Hub\tuses\tSkill:Other",i,"\n"); }
    var out = str("");
    t.truth(maintainer::retrieve(game,"","","Skill:Hub",4,out));
    t.equal(split(out,'\n').len,6);
    t.truth(find(out,"\ttruncated\n") >= 0);
    t.truth(find(out,"Skill:Hub\tuses\tSkill:Other4095") >= 0);
    t.truth(find(out,"Skill:Other4095\tuses\tSkill:Hub") >= 0);
    out.clear();
    t.truth(maintainer::retrieve(game,"","","Skill:Hub",1000,out));
    // Hub is bounded to 16 edges in each direction and 8 literal rows; even
    // though edges point back and forth no fact is repeated.
    t.equal(split(out,'\n').len,35);
    t.truth(find(out,"\ttruncated\n") >= 0);
}
fn test_citations_and_strict_validation(t: Test&) {
    let row = "Skill:S\tprimary\tStatSet:S";
    let game = str(row,"\n"); let wiki = str(row,"\nPage:Unverified\tclaims\tSkill:S\n");
    let e = str(row,"\tS\t2\t1\tcandidate\n",row,"\tS\t4\t1\tdirect\n",row,"\tS\t4\t1\tdirect\n",row,"\tS\t6\t3\tdirect\n",row,"\tS\t7\t4\tdirect\n");
    var out = str("");
    t.truth(maintainer::retrieve(game,wiki,e,"Skill:S",20,out));
    t.truth(find(out,"\tgame\t\t\t\tgame_fact\t") >= 0);
    t.truth(find(out,"\twiki\tS\t4\t1\tdirect\tunresolved\tconflict\t") >= 0);
    t.truth(find(out,"\twiki\tS\t6\t3\tdirect\t") >= 0);
    t.truth(find(out,"\twiki\tS\t7\t4\tdirect\t") < 0);
    t.truth(find(out,"\twiki\tS\t2\t1\tcandidate\t") >= 0);
    t.truth(find(out,"Page:Unverified\tclaims\tSkill:S\twiki\t\t\t\tunresolved\t") >= 0);
    out.clear(); out.append("unchanged");
    for bad in ["missing", "Skill:A\tuses\t", "Skill:A\tuses\tSkill:", "Skill:A\t\tSkill:B", "Skill:A\tuses\tSkill:B\textra", "Skill:A\tuses\tSkill:B\r", "Skill:A\tname\t=\x00bad"] {
        t.is_false(maintainer::retrieve(bad,wiki,e,"Skill:S",10,out));
        t.equal(out[..],"unchanged");
    }
    t.is_false(maintainer::retrieve(game,"",e,"Skill:S",10,out));
    t.is_false(maintainer::retrieve(game,wiki,str(row,"\tS\t0\t1\tdirect"),"Skill:S",10,out));
    t.is_false(maintainer::retrieve(game,wiki,str(row,"\tS\t1\t0\tdirect"),"Skill:S",10,out));
    t.is_false(maintainer::retrieve(game,wiki,str(row,"\tS\t1\t1\tguessed"),"Skill:S",10,out));
    t.is_false(maintainer::retrieve(game,wiki,e,"Skill:S",0,out));
    t.is_false(maintainer::retrieve(game,wiki,e,"Skill:S",1001,out));
    t.is_false(maintainer::retrieve(game,wiki,e,"the a and",10,out));
    t.is_false(maintainer::retrieve(game,wiki,e,"Skill:S\n",10,out));
    t.equal(out[..],"unchanged");
}

fn test_page_revision_zero_line(t: Test&) {
    let fact = "Page:Arc\trevision\t=17";
    let wiki = str(fact,"\n");
    var out = str("");
    t.truth(maintainer::retrieve("",wiki,str(fact,"\tArc\t17\t0\tdirect"),"Page:Arc",1,out));
    t.truth(find(out,"Page:Arc\trevision\t=17\twiki\tArc\t17\t0\tdirect\tdirect\tverified\twithin_bounds\n") >= 0);
    t.is_false(maintainer::retrieve("",wiki,str(fact,"\tArc\t18\t0\tdirect"),"Page:Arc",1,out));
    t.is_false(maintainer::retrieve("",wiki,str(fact,"\tOther\t17\t0\tdirect"),"Page:Arc",1,out));
    t.is_false(maintainer::retrieve("",wiki,str(fact,"\tArc\t17\t0\tcandidate"),"Page:Arc",1,out));
}


fn test_revision_provenance_conflict(t: Test&) {
    let game = "Skill:A\tname\t=A skill\n";
    let identity = "Page:P\tgame identity\tSkill:A";
    let proof = str(identity, "\tP\t42\t2\tdirect\n");
    let metadata = "Page:P\trevision\t=42";
    let verified = str(metadata, "\tP\t42\t0\tdirect\n");
    var out = str("");
    t.truth(maintainer::retrieve(game, identity, proof, "Skill:A", 20, out));
    t.truth(find(out,"\tP\t42\t2\tdirect\tcandidate\tmissing\t") >= 0);
    out.clear();
    t.truth(maintainer::retrieve(game,str(identity,"\n",metadata),proof,"Skill:A",20,out));
    t.truth(find(out,"\tP\t42\t2\tdirect\tunresolved\tunverified\t") >= 0);
    out.clear();
    t.truth(maintainer::retrieve(game,str(identity,"\n",metadata),str(proof,verified),"Skill:A",20,out));
    t.truth(find(out,"\tP\t42\t2\tdirect\tdirect\tverified\t") >= 0);
    out.clear();
    t.truth(maintainer::retrieve(game,str(identity,"\nPage:P\trevision\t=41"),proof,"Skill:A",20,out));
    t.truth(find(out,"\tP\t42\t2\tdirect\tunresolved\tconflict\t") >= 0);
    out.clear();
    t.truth(maintainer::retrieve(game,str(identity,"\n",metadata,"\nPage:P\trevision\t=41"),str(proof,verified),"Skill:A",20,out));
    t.truth(find(out,"\tP\t42\t2\tdirect\tunresolved\tconflict\t") >= 0);
    out.clear();
    // The conflict is discovered in a third witness that is beyond the
    // display cap. It still invalidates the first witness's certification.
    let conflicting = str(proof,identity,"\tP\t42\t3\tdirect\n",identity,"\tP\t43\t4\tdirect\n",verified);
    t.truth(maintainer::retrieve(game,str(identity,"\n",metadata),conflicting,"Page:P",1,out));
    t.equal(split(out,'\n').len,3);
    t.truth(find(out,"\tdirect\tunresolved\tconflict\ttruncated\n") >= 0);
    out.clear();
    t.truth(maintainer::retrieve(game,str(identity,"\n",metadata),conflicting,"Skill:A",20,out));
    t.truth(find(out,"\tP\t42\t2\tdirect\tunresolved\tconflict\ttruncated\n") >= 0);
    t.is_false(maintainer::retrieve(game,str(identity,"\n",metadata),str(proof,metadata,"\tP\t42\t3\tdirect\n"),"Skill:A",20,out));
    // Same exact relationship claimed by a different page is a candidate,
    // even if that other revision is independently verified.
    let other = "Page:Other\trevision\t=17";
    out.clear();
    t.truth(maintainer::retrieve(game,str(identity,"\n",other),str(identity,"\tOther\t17\t2\tdirect\n",other,"\tOther\t17\t0\tdirect\n"),"Skill:A",20,out));
    t.truth(find(out,"\tOther\t17\t2\tdirect\tcandidate\tverified\t") >= 0);
}

fn test_origin_domain_guard(t: Test&) {
    let game = "Skill:A\tname\t=A skill\n";
    var out = str("");
    for kind in ["Page", "CargoTable", "CargoField", "CSSClass", "CSSId", "ResourceLoader", "Article"] {
        t.is_false(maintainer::retrieve(str(kind,":A\tclaims\tSkill:A"),"","","Skill:A",5,out));
        t.is_false(maintainer::retrieve(str("Skill:A\tclaims\t",kind,":A"),"","","Skill:A",5,out));
    }
    t.truth(maintainer::retrieve(str(game,"Skill:A\tnote\t=Page:B"),"","","Skill:A",5,out));
    t.truth(find(out,"game_fact\tgame_fact\tnot_applicable\t") >= 0);
}
